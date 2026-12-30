#!/bin/bash
# Downloads the newest version of M1D Unleashed, checks it and installs it.
# Run it on the printer, as the user sovol:
#     curl -fsSL https://raw.githubusercontent.com/chrisgeorgeb/m1d-unleashed/main/get.sh | bash
# Add options for the installer after "bash -s --", for example: bash -s -- --without home_again
set -eu
FROM="${M1D_FROM:-https://github.com/chrisgeorgeb/m1d-unleashed/releases/latest/download}"

stop() { echo "STOPPED, nothing was installed: $1" >&2; exit 1; }

main() {
    [ -d "${M1D_HOME:-/home/sovol}/klipper" ] || stop "this isn't a Sovol M1D. Run it on the printer, over SSH."
    [ "$(id -u)" != 0 ] || [ -n "${M1D_HOME:-}" ] || stop "run it as the user sovol, not as root."
    work="$(mktemp -d)"
    trap 'rm -rf "$work"' EXIT
    cd "$work"
    echo "Downloading the newest version of M1D Unleashed"
    curl -fsSL -o SHA256SUMS "$FROM/SHA256SUMS" || stop "the download failed. Is the printer on the internet?"
    line="$(grep -E '^[0-9a-f]{64} [ *]m1d-unleashed-[0-9.]+\.tar\.gz$' SHA256SUMS)" || stop "the release has no package."
    file="${line:66}"
    curl -fL --progress-bar -o "$file" "$FROM/$file" || stop "the download failed."
    echo "$line" | sha256sum -c --quiet - || stop "the download is damaged. Try again."
    tar xzf "$file"
    cd "${file%.tar.gz}"
    python3 m1d.py check || exit 1
    echo
    # The installer can ask questions, and the keyboard isn't connected to a piped script
    if [ -r /dev/tty ] && (: < /dev/tty) 2> /dev/null; then
        python3 m1d.py install --restart "$@" < /dev/tty
    else
        python3 m1d.py install --restart "$@"
    fi
}
# Last, so that half a download does nothing
main "$@"
