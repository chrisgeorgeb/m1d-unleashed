#!/usr/bin/env python3
"""Starts a finished program as an owner does, and sees that its page opens in its own window.
Works on Windows, Mac and Linux. No printer is needed.
    python3 test/start.py PROGRAM_OR_APP [PICTURE]
With PICTURE, it saves the whole screen there."""
import json, os, subprocess, sys, tempfile, time, urllib.request
program = os.path.abspath(sys.argv[1])
log = os.path.join(tempfile.mkdtemp(), 'log.txt')
open(log, 'w').close()
began = time.time()
if program.endswith('.app'):
    subprocess.run(['open', '--stdout', log, '--stderr', log, program], check=True)
else:
    subprocess.Popen([program], stdout=open(log, 'w'), stderr=subprocess.STDOUT)
while 'The window is open' not in open(log).read():
    if time.time() - began > 90:
        sys.exit("FAIL  no window after 90 s. The program said:\n" + open(log).read())
    time.sleep(.5)
if 'No web view' in open(log).read():
    sys.exit("FAIL  it opened a browser, not its own window")
print("OK    the window opened after %.0f s" % (time.time() - began))
if len(sys.argv) > 2:
    time.sleep(4)
    if sys.platform == 'darwin':
        subprocess.run(['screencapture', '-x', sys.argv[2]])
    elif sys.platform == 'win32':
        subprocess.run(['powershell', '-c', "Add-Type -A System.Windows.Forms,System.Drawing; $s = [Windows.Forms.SystemInformation]::VirtualScreen;"
            "$b = New-Object Drawing.Bitmap $s.Width, $s.Height; [Drawing.Graphics]::FromImage($b).CopyFromScreen(0, 0, 0, 0, $b.Size); $b.Save('%s')" % os.path.abspath(sys.argv[2])])
    else:
        subprocess.run(['import', '-window', 'root', sys.argv[2]])
line = [x for x in open(log).read().split('\n') if x.startswith('http')][0]
at, key = line.split('#')
at = at.split('?')[0].rstrip('/')

def ask(path):
    r = urllib.request.Request(at + path, b'{}', {'X-Key': key})
    return json.load(urllib.request.urlopen(r, timeout=60))
assert ask('/progress') is None
assert ask('/quit') == 'ok'
for _ in range(20):
    time.sleep(.5)
    try:
        ask('/progress')
    except OSError:
        print("OK    it ends")
        break
else:
    sys.exit("FAIL  it still runs")
