#!/usr/bin/env python3
"""Makes M1D Unleashed Setup for Windows, Mac and Linux. Needs Go and git.
    python3 build.py               all programs, in out/. The Mac program only on a Mac
    python3 build.py windows       one of them: windows, linux or mac
The names have no version: https://github.com/chrisgeorgeb/m1d-unleashed/releases/latest/download/NAME
always works. The programs hold no package, so a release uses the last ones again if setup/ didn't change."""
import json, os, plistlib, re, shutil, subprocess, sys, tarfile
HERE = os.path.dirname(os.path.abspath(__file__)) + '/'
REPO = os.path.dirname(HERE[:-1])
OUT = HERE + 'out/'
NAME = 'M1D Unleashed Setup'
MAC = '13.0'     # the oldest macOS that Go supports
WINRES = 'github.com/tc-hib/go-winres@v0.3.3'   # puts the icon and version into the Windows program

def run(*command, **env):
    subprocess.run(command, cwd=HERE, check=True, env=dict(os.environ, **env))

def package_version():
    with open(REPO + '/manifest.json') as f:
        return json.load(f)['version']

def go(system, machine, to, flags='', **env):
    run('go', 'build', '-trimpath', '-ldflags', '-s -w ' + flags, '-o', to, '.',
        **dict(dict(GOOS=system, GOARCH=machine, CGO_ENABLED='0'), **env))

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

def linux(_):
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
        # The window is Objective-C, so this needs the compiler of the Mac
        go('darwin', machine, OUT + machine, CGO_ENABLED='1', MACOSX_DEPLOYMENT_TARGET=MAC)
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
            LSMinimumSystemVersion=MAC, NSHighResolutionCapable=True,
            LSApplicationCategoryType='public.app-category.utilities',
            NSAppTransportSecurity=dict(NSAllowsLocalNetworking=True),     # the page comes from this program
            NSLocalNetworkUsageDescription='This is how the program finds your printer and installs M1D Unleashed on it. It connects to nothing else in your network.'), f)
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
    if what not in ('all', *make) or len(sys.argv) > 2:
        sys.exit(__doc__)
    version = package_version()
    os.makedirs(OUT, exist_ok=True)
    for name in make:
        if what == name or what == 'all' and (name != 'mac' or sys.platform == 'darwin'):
            make[name](version)
    for f in sorted(os.listdir(OUT)):
        if os.path.isfile(OUT + f):
            print("%10d  %s" % (os.path.getsize(OUT + f), f))

if __name__ == '__main__':
    main()
