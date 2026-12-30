"""Loads the changed add-on in Klipper's own Python, without Klipper, and builds its helper
in C. The installer runs this in a temporary folder before it writes anything:
    python try_it.py KLIPPY_FOLDER FOLDER_WITH_THE_ADD_ON"""
import importlib, sys, types
klippy, folder = sys.argv[1:3]
with open(klippy + 'chelper/steppersync.h') as f:
    if 'syncemitter_set_stepper_kinematics' not in f.read():
        sys.exit("this Klipper is too old for it")
chelper = types.ModuleType('chelper')
chelper.__file__ = klippy + 'chelper/__init__.py'
sys.modules['chelper'] = chelper
sys.path.insert(0, folder)
import numpy, cffi
from phase_correction import core
include = core._chelper_dir()
defines = core._defines(include)
library = core._build(include, defines, core._fingerprint(include, defines))
ffi = cffi.FFI()
ffi.cdef('void phase_sk_limits(int *a, int *b);')
ffi.dlopen(library)
for name in ('measure', 'calibrate', 'verify', 'idex', 'linkguard', 'stepper',
             'split_calibrate', 'wobblescope', 'shaketune', 'drivers', 'switch'):
    importlib.import_module('phase_correction.' + name)
