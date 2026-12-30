#!/usr/bin/env python3
"""Adds the setup programs to the SHA256SUMS of a release. The line of the package must stay as it is:
the printer refuses an update without it.
    python3 add_sums.py SHA256SUMS PACKAGE_NAME PROGRAM..."""
import hashlib, os, re, sys

sums, package, programs = sys.argv[1], sys.argv[2], sys.argv[3:]
with open(sums, 'rb') as f:
    before = f.read()
if not re.fullmatch(rb'[0-9a-f]{64}  %s\n' % re.escape(package.encode()), before):
    sys.exit("SHA256SUMS must have the line of %s and nothing else" % package)
if len(programs) != 4:
    sys.exit("4 programs expected, not %d" % len(programs))
after = before
for p in programs:
    with open(p, 'rb') as f:
        after += b'%s  %s\n' % (hashlib.sha256(f.read()).hexdigest().encode(), os.path.basename(p).encode())
with open(sums, 'wb') as f:
    f.write(after)
print(after.decode(), end='')
