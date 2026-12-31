#!/usr/bin/env python3
"""Makes M1D Unleashed Setup for Windows, Mac and Linux. Needs Go and git.
    python3 build.py               all programs, in out/. The Mac program only on a Mac
    python3 build.py windows       one of them: windows, linux or mac
    python3 build.py package       only package.tar.gz, from the files that are committed
The names have no version, so that a link to the newest release always works."""
import json, os, plistlib, re, shutil, subprocess, sys, tarfile
HERE = os.path.dirname(os.path.abspath(__file__)) + '/'
REPO = os.path.dirname(HERE[:-1])
OUT = HERE + 'out/'
NAME = 'M1D Unleashed Setup'
WINRES = 'github.com/tc-hib/go-winres@v0.3.3'   # puts the icon and version into the Windows program
# What the printer doesn't need
LEAVE_OUT = [':(exclude)' + p for p in ('setup', 'tests', 'docs', 'enhancements', 'slicer-profiles')]

def run(*command, **env):
    subprocess.run(command, cwd=HERE, check=True, env=dict(os.environ, **env))

def package():
    with open(HERE + 'package.tar.gz', 'wb') as f:
        subprocess.run(['git', 'archive', '--format=tar.gz', '--prefix=m1d-unleashed/', 'HEAD', '--', '.']
                       + LEAVE_OUT, cwd=REPO, stdout=f, check=True)
    with open(REPO + '/manifest.json') as f:
        version = json.load(f)['version']
    print("package.tar.gz, version %s, %d bytes" % (version, os.path.getsize(HERE + 'package.tar.gz')))
    return version

def go(system, machine, to, flags=''):
    run('go', 'build', '-trimpath', '-ldflags', '-s -w ' + flags, '-o', to, '.',
        GOOS=system, GOARCH=machine, CGO_ENABLED='0')

def windows(version):
    four = version + '.0'
    with open(OUT + 'winres.json', 'w') as f:
        json.dump({
            'RT_GROUP_ICON': {'APP': {'0000': '../icon.ico'}},
            'RT_MANIFEST': {'#1': {'0409': {'identity': {'name': 'M1DUnleashedSetup', 'version': four},
                'description': NAME, 'minimum-os': 'win10', 'execution-level': 'as invoker',
                'dpi-awareness': 'system'}}},
            'RT_VERSION': {'#1': {'0000': {'fixed': {'file_version': four, 'product_version': four},
                'info': {'0409': {'FileDescription': NAME, 'ProductName': 'M1D Unleashed',
                    'FileVersion': version, 'ProductVersion': version,
                    'OriginalFilename': 'M1D-Unleashed-Setup.exe',
                    'LegalCopyright': 'M1D Unleashed contributors, GNU GPL version 3'}}}}}}, f)
    run('go', 'run', WINRES, 'make', '--in', OUT + 'winres.json', '--out', HERE + 'rsrc', '--arch', 'amd64')
    try:
        go('windows', 'amd64', OUT + 'M1D-Unleashed-Setup.exe', '-H=windowsgui')
    finally:
        os.remove(HERE + 'rsrc_windows_amd64.syso')
        os.remove(OUT + 'winres.json')

def linux(version):
    for machine, name in (('amd64', 'x86_64'), ('arm64', 'arm64')):
        go('linux', machine, OUT + 'm1d-unleashed-setup')
        with tarfile.open(OUT + 'M1D-Unleashed-Setup-linux-%s.tar.gz' % name, 'w:gz') as t:
            for f, to in ((OUT + 'm1d-unleashed-setup', 'm1d-unleashed-setup'), (REPO + '/LICENSE', 'LICENSE'),
                          (HERE + 'LICENSE-go.txt', 'LICENSE-go.txt')):
                t.add(f, 'm1d-unleashed-setup/' + to, filter=owner)
        os.remove(OUT + 'm1d-unleashed-setup')

def owner(t):
    t.uid = t.gid = 0
    t.uname = t.gname = 'root'
    return t

def mac(version):
    app = OUT + NAME + '.app/Contents/'
    shutil.rmtree(OUT + NAME + '.app', ignore_errors=True)
    os.makedirs(app + 'MacOS'); os.makedirs(app + 'Resources')
    for machine in ('amd64', 'arm64'):
        go('darwin', machine, OUT + machine)
    run('lipo', '-create', '-output', app + 'MacOS/setup', OUT + 'amd64', OUT + 'arm64')
    with open(HERE + 'icon.png', 'rb') as f:
        png = f.read()
    with open(app + 'Resources/icon.icns', 'wb') as f:     # a Mac icon with one picture, of 1024 pixels
        f.write(b'icns' + (len(png) + 16).to_bytes(4, 'big') + b'ic10' + (len(png) + 8).to_bytes(4, 'big') + png)
    for f in (REPO + '/LICENSE', HERE + 'LICENSE-go.txt'):
        shutil.copy(f, app + 'Resources/')
    with open(app + 'Info.plist', 'wb') as f:
        plistlib.dump(dict(
            CFBundleName=NAME, CFBundleDisplayName=NAME, CFBundleExecutable='setup',
            CFBundleIdentifier='io.github.chrisgeorgeb.m1d-unleashed-setup', CFBundlePackageType='APPL',
            CFBundleShortVersionString=version, CFBundleVersion=version, CFBundleIconFile='icon',
            LSMinimumSystemVersion='12.0', LSUIElement=True,     # its window is in the browser
            NSLocalNetworkUsageDescription='To find your printer and install the upgrades on it.'), f)
    # Not a paid signature. Without any, a Mac says that the program is damaged
    run('codesign', '--force', '--sign', '-', OUT + NAME + '.app')
    run('codesign', '--verify', '--strict', OUT + NAME + '.app')
    run('ditto', '-c', '-k', '--keepParent', OUT + NAME + '.app',
        OUT + 'M1D-Unleashed-Setup-mac.zip')
    for machine in ('amd64', 'arm64'):
        os.remove(OUT + machine)

def main():
    what = sys.argv[1] if len(sys.argv) > 1 else 'all'
    make = dict(windows=windows, linux=linux, mac=mac)
    if what not in ('all', 'package', *make) or len(sys.argv) > 2:
        sys.exit(__doc__)
    version = package()
    if what == 'package':
        return
    os.makedirs(OUT, exist_ok=True)
    for name in make:
        if what == name or what == 'all' and (name != 'mac' or sys.platform == 'darwin'):
            make[name](version)
    for f in sorted(os.listdir(OUT)):
        if os.path.isfile(OUT + f):
            print("%10d  %s" % (os.path.getsize(OUT + f), f))

if __name__ == '__main__':
    main()
