#!/bin/bash
# Starts the touchscreen with the new pages. Sovol's own program runs instead if
# - /opt/m1d-screen/off exists,
# - a Sovol update has changed its program or start script, or our copy is damaged,
# - the new screen has been started 3 times in 5 minutes, so it probably isn't working.
# Sovol's program and start script are only read, never changed.
ROOT="${M1D_ROOT:-}"
HOME_DIR="$ROOT/opt/m1d-screen"
WRAPPER="$ROOT/usr/local/bin/sovol_ui_wrapper.sh"
STARTS="$ROOT/run/m1d-screen-starts"

sovol() {
    echo "m1d-screen: starting Sovol's own screen: $1"
    exec "$WRAPPER"
}

[ -e "$HOME_DIR/off" ] && sovol "switched off"
sha256sum --status -c "$HOME_DIR/programs.sha256" || sovol "a program or the start script has changed"
[ -r "$HOME_DIR/screen/Main.qml" ] || sovol "the pages are missing"

now=$(cut -d. -f1 /proc/uptime)
recent=0
kept=""
for t in $(cat "$STARTS" 2>/dev/null); do
    if [ "$t" -gt $((now - 300)) ] 2>/dev/null; then
        recent=$((recent + 1))
        kept="$kept $t"
    fi
done
[ "$recent" -ge 3 ] && sovol "the new screen was started 3 times in 5 minutes"
echo "$kept $now" > "$STARTS"

# Qt keeps a compiled copy of Sovol's main page and can't tell ours is different, because
# the date inside the program is the same. It would show Sovol's page, so don't use copies.
# Don't delete them instead: then Sovol's own program could show our page after an undo.
export QML_DISABLE_DISK_CACHE=1

# Sovol's service lets the screen use only the first of the four cores, so the drawing waits when the pages work.
# With the last core too, both go on. Klipper stays alone on the second
[ "$(nproc --all 2>/dev/null || echo 1)" -ge 4 ] && taskset -cp 0,3 $$ > /dev/null 2>&1

# Two fingers on the bed mesh: a small reader beside the screen. Without it only the zoom with two fingers is missing
# (With "if", so that this shell is its parent: "&&" puts another shell between, and it ends at once)
if [ -r "$HOME_DIR/screen/fingers.py" ]; then python3 -I "$HOME_DIR/screen/fingers.py" $$ < /dev/null & fi

# Sovol's start script, with only the program at its last line swapped
echo "m1d-screen: starting the new screen"
exec /bin/bash -c "$(sed 's#^exec /opt/sovol_ui[[:space:]]*$#exec -a /opt/sovol_ui /opt/sovol_ui_m1d#' "$WRAPPER")"
