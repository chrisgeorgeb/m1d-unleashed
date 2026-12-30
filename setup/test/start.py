#!/usr/bin/env python3
"""Starts a finished program as an owner does, and sees that its page opens in the browser of this
computer. Works on Windows, Mac and Linux. No printer is needed.
    python3 test/start.py PROGRAM_OR_APP"""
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
        sys.exit("FAIL  no page in the browser after 90 s. The program said:\n" + open(log).read())
    time.sleep(.5)
print("OK    the page opened in the browser after %.0f s" % (time.time() - began))
at, key = open(log).read().split('\n')[0].split('/#')

def ask(path):
    r = urllib.request.Request(at + path, b'{}', {'X-Key': key})
    return json.load(urllib.request.urlopen(r, timeout=60))
assert ask('/progress') is None
assert ask('/quit') == 'ok'
time.sleep(3)
try:
    ask('/progress')
except OSError:
    print("OK    it ends")
else:
    sys.exit("FAIL  it still runs")
