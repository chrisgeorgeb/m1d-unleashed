#!/usr/bin/env python3
"""Downloads the original of the motor noise cancelling as the installer does, and puts our
changes on it. This needs internet.
    python3 tests/test_noise_cancelling.py             the download, the changes, the checksums
    python3 tests/test_noise_cancelling.py KLIPPY      also builds and loads it, with the folder
                                                       klippy/ of the printer's Klipper, numpy,
                                                       cffi and gcc"""
import os, py_compile, sys, tempfile
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import m1d

x = m1d.Package().fetched['noise_cancelling']
data = x._load()
files = x._changed(data)
assert len(files) == len(x.about['original']) + len(x.about['new'])
tmp = tempfile.mkdtemp()
for name, text in files.items():
    if name.endswith('.py'):
        with open(tmp + '/' + name, 'wb') as f:
            f.write(text)
        py_compile.compile(tmp + '/' + name, tmp + '/x.pyc', doraise=True)
print("OK  %d bytes from GitHub, %d files with our changes, all as expected" % (len(data), len(files)))
if len(sys.argv) > 1:
    m1d.KLIPPY, m1d.KLIPPY_PYTHON = os.path.join(os.path.abspath(sys.argv[1]), ''), sys.executable
    print("OK  it loads in Klipper's Python, and it built " + ', '.join(x._try(files)))
