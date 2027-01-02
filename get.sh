#!/bin/bash
# Installs the newest version of M1D Unleashed. Run it on your computer, with Mac, Linux or a Raspberry Pi:
#     curl -fsSL https://raw.githubusercontent.com/chrisgeorgeb/m1d-unleashed/main/get.sh | bash
# It gets the setup program, which finds your printer and asks before it changes anything.
# The same line also works on the printer itself, as the user sovol. Options for the installer go
# after "bash -s --" there, for example: bash -s -- --without home_again
# On a computer, the address of the printer can go there: bash -s -- ADDRESS
set -eu
FROM="${M1D_FROM:-https://github.com/chrisgeorgeb/m1d-unleashed/releases/latest/download}"

stop() { echo "STOPPED, nothing was installed: $1" >&2; exit 1; }

# A file of the newest release whose name fits $1, after its checksum was compared
get() {
    curl -fsSL -o SHA256SUMS "$FROM/SHA256SUMS" || stop "the download failed. Is $2 on the internet?"
    line="$(grep -E "^[0-9a-f]{64} [ *]$1\$" SHA256SUMS)" || stop "the release has no package for $2."
    file="${line:66}"
    curl -fL --progress-bar -o "$file" "$FROM/$file" || stop "the download failed."
    # A Mac has no sha256sum
    if command -v sha256sum > /dev/null; then sum="$(sha256sum "$file")"; else sum="$(shasum -a 256 "$file")"; fi
    [ "${sum:0:64}" = "${line:0:64}" ] || stop "the download is damaged. Try again."
}

# The setup program and the installer ask questions, and the keyboard isn't connected to a piped script
with_keyboard() {
    if [ -r /dev/tty ] && (: < /dev/tty) 2> /dev/null; then "$@" < /dev/tty; else "$@"; fi
}

on_printer() {
    [ "$(id -u)" != 0 ] || [ -n "${M1D_HOME:-}" ] || stop "run it as the user sovol, not as root."
    echo "Downloading the newest version of M1D Unleashed"
    get 'm1d-unleashed-[0-9.]+\.tar\.gz' "the printer"
    tar xzf "$file"
    cd "${file%.tar.gz}"
    python3 m1d.py check || exit 1
    echo
    with_keyboard python3 m1d.py install --restart "$@"
}

on_computer() {
    case "$(uname -s) $(uname -m)" in
        Darwin*)
            [ "$(sw_vers -productVersion | cut -d. -f1)" -ge 13 ] || stop "this needs macOS 13 or newer."
            name='M1D-Unleashed-Setup-mac\.zip' program="M1D Unleashed Setup.app/Contents/MacOS/setup";;
        "Linux x86_64") name='M1D-Unleashed-Setup-linux-x86_64\.tar\.gz' program=m1d-unleashed-setup/m1d-unleashed-setup;;
        "Linux aarch64") name='M1D-Unleashed-Setup-linux-arm64\.tar\.gz' program=m1d-unleashed-setup/m1d-unleashed-setup;;
        *) stop "there is no setup program for this computer. You can run the same line on the printer, over SSH.";;
    esac
    echo "Downloading M1D Unleashed Setup"
    get "$name" "this computer"
    case "$file" in *.zip) ditto -x -k "$file" .;; *) tar xzf "$file";; esac
    with_keyboard "./$program" -text "$@"
}

main() {
    work="$(mktemp -d)"
    trap 'rm -rf "$work"' EXIT
    cd "$work"
    if [ -d "${M1D_HOME:-/home/sovol}/klipper" ]; then on_printer "$@"; else on_computer "$@"; fi
}
# Last, so that half a download does nothing
main "$@"
