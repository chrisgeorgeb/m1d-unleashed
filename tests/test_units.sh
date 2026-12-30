#!/bin/sh
# Our systemd units, on a computer with a real systemd (GitHub's). Not for a printer: it makes a user "sovol".
set -eu
test "${CI:-}" = true || { echo "Only for GitHub's computers"; exit 1; }
cd "$(dirname "$0")/.."
sudo useradd -m sovol
part=/home/sovol/m1d-unleashed-state/package/add-ons/m1d_update
list=/var/lib/dpkg/info/mp5905-client.list
sudo -u sovol mkdir -p $part
echo 'import sys; print(*sys.argv[1:], file=open("/home/sovol/ran", "a"))' | sudo -u sovol tee $part/m1d_update.py > /dev/null
trap 'test $? = 0 || { sudo ls -laR /home/sovol/m1d-unleashed-state; systemctl status --no-pager m1d-firmware.path m1d-firmware.service; sudo journalctl --no-pager -u "m1d-firmware*"; }' EXIT
units() { sudo M1D_HOME=/home/sovol python3 -B -c "import m1d; assert m1d.set_units($1)"; }
units True
systemd-analyze verify /etc/systemd/system/m1d-firmware.*
systemctl is-enabled m1d-firmware.path m1d-firmware.timer
systemctl is-active m1d-firmware.path m1d-firmware.timer
ran() { sudo sh -c 'cat /home/sovol/ran 2>/dev/null | wc -l'; }
sleep 2; before=$(ran)
echo /opt | sudo tee $list-new > /dev/null; sudo mv $list-new $list     # what dpkg does
sleep 4; test "$(ran)" -gt "$before"; sudo tail -1 /home/sovol/ran
before=$(ran)
echo /usr | sudo tee $list-new > /dev/null; sudo mv $list-new $list     # and at the next firmware
sleep 4; test "$(ran)" -gt "$before"
units False
! ls /etc/systemd/system/m1d-firmware.* 2>/dev/null
! systemctl is-active m1d-firmware.path m1d-firmware.timer
sudo rm -f $list
echo "ALL OK"
