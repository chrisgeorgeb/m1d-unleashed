#!/usr/bin/env python3
"""Looks if Sovol published new firmware for the M1D, and compares it with what this package knows.
    python3 tools/sovol_firmware.py look              the newest firmware, from the list the printer reads
    python3 tools/sovol_firmware.py get FILE          download it, and check its MD5
    python3 tools/sovol_firmware.py compare FILE DIR  unpack it to DIR and write DIR/report.md,
                                                      DIR/firmware-NUMBER.json and DIR/files for the tests
Needs dpkg-deb. Nothing of Sovol's goes into this repository: only fingerprints do."""
import hashlib, importlib.util, json, os, re, shutil, struct, subprocess, sys, urllib.request, zlib
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.dont_write_bytecode = True
import m1d

LIST = 'https://device.sovol3d.com/ota/files/mp5905/ver.json'       # in Sovol's program sovol_app
FILES = 'https://device.sovol3d.com/ota/files/mp5905/'
HOME, SCREEN = '/home/sovol/', '/opt/sovol_ui'
WRAPPER = '/usr/local/bin/sovol_ui_wrapper.sh'

def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'curl/7.74.0'}), timeout=60) as r:
        return r.read()

def newest():
    row = json.loads(fetch(LIST).decode())['rows']
    row = row[0] if isinstance(row, list) else row
    text = json.dumps(row)
    name = re.search(r'MP5905_V(\d+)_\d+_\d+_release\.deb', text)
    code = re.match(r'(\d+)(_\d+)*\Z', row['versionCode'])
    if not name or not code or name.group(1) != code.group(1):
        sys.exit("STOPPED: Sovol's list looks different now:\n" + text[:3000])
    return dict(number=code.group(1), file=name.group(0), md5=row['firmwareMD5'].lower())

def known():
    return {re.sub(r'\D', '', n): json.load(open(REPO + '/sovol-versions/' + n)) for n in sorted(os.listdir(REPO + '/sovol-versions'))}

def screen_installer():
    spec = importlib.util.spec_from_file_location('install', REPO + '/touchscreen/install.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module

def main_page(program, tool):
    """Is Sovol's main page in the program still the one that our pages hang on?"""
    at = -1
    while True:
        at = program.find(b'\x78', at + 1)
        if at < 0:
            return False
        if program[at - 4:at] == struct.pack('>I', tool.PAGE_SIZE):
            try:
                if tool.sha(zlib.decompress(program[at:at - 4 + struct.unpack('>I', program[at - 8:at - 4])[0]])) == tool.PAGE_SHA:
                    return True
            except zlib.error:
                pass

def compare(deb, out):
    os.makedirs(out)
    subprocess.run(['dpkg-deb', '-x', deb, out + '/deb'], check=True)
    top, old = out + '/deb', known()
    number = re.search(r'^firmware_version\s*=\s*(\d+)', open(top + '/usr/local/etc/sovol_app.ini', errors='replace').read(), re.M).group(1)
    config, klippy = top + HOME + 'patch/config/', top + HOME + 'klipper/klippy/'
    shutil.copytree(config, out + '/files/config'); shutil.copytree(klippy, out + '/files/klippy')
    names = {part: sorted(set(n for k in old.values() for n in k[part])) for part in ('macros', 'python')}
    now = {'macros': {}, 'python': {}}
    for f in m1d.SOVOL_FILES:
        for section, lines in m1d.split(m1d.read(config + f)):
            key = m1d.macro_key(section)
            if key in names['macros']:
                now['macros'][key] = m1d.fingerprint(lines)
    for n in names['python']:
        if os.path.exists(klippy + n):
            now['python'][n] = m1d.sha(open(klippy + n, 'rb').read())
    diffs = ['%s: %s' % (n, 'changed' if n in now[p] else 'missing') for p in names for n in names[p]
             if now[p].get(n) not in [k[p].get(n) for k in old.values()]]
    pkg = m1d.Package(); problem = ''
    try:
        m1d.patch_macro(m1d.read(config + 'Macro.cfg'), pkg.patch)
    except m1d.Stop as e:
        problem = str(e)
    tool, program = screen_installer(), open(top + SCREEN, 'rb').read()
    same = tool.sha(program) == tool.PROGRAM_SHA
    page, start = main_page(program, tool), open(top + WRAPPER).read().count('exec /opt/sovol_ui\n') == 1
    ours = [f for a in pkg.add_ons.values() for f in a['files'] if os.path.exists(klippy + 'extras/' + f)]
    lines = ['# Sovol firmware %s, compared with %s' % (number, ', '.join(sorted(old))), '',
             '- Macros and Python files we build on: ' + ('the same' if not diffs else '%d of %d are different' % (len(diffs), sum(map(len, names.values())))),
             '- Our change of `Macro.cfg`: ' + ('fits' if not problem else 'does NOT fit. ' + problem),
             '- Screen program: ' + ('the same' if same else 'another version. Its main page is %s. Test the pages, then add its checksum to `touchscreen/install.py`'
                                     % ('the same' if page else 'DIFFERENT')),
             '- Start script of the screen: ' + ('fits' if start else 'DIFFERENT'),
             '- Files of ours that Sovol now has too: ' + (', '.join(ours) or 'none'), '']
    lines += ['## Different', ''] + ['- `%s`' % d for d in diffs] + [''] if diffs else []
    fits = not diffs and not problem and same and start and not ours
    lines += ['**%s**' % ('Everything fits. Try it on a printer, then add `firmware-%s.json` to `sovol-versions/`.' % number if fits
                          else 'This firmware needs work before a release.')]
    open(out + '/report.md', 'w').write('\n'.join(lines) + '\n')
    json.dump(now, open(out + '/firmware-%s.json' % number, 'w'), indent=1, sort_keys=True)
    print('\n'.join(lines))
    if number in old and now != old[number]:
        sys.exit("STOPPED: these are not the fingerprints we have for %s" % number)

def main():
    what, args = (sys.argv + [''])[1], sys.argv[2:]
    if what == 'look':
        n = newest(); new = n['number'] not in known()
        print("Newest firmware by Sovol: %s (%s). %s" % (n['number'], n['file'], "NEW" if new else "We know it"))
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
                f.write('new=%s\nnumber=%s\n' % (str(new).lower(), n['number']))
    elif what == 'get' and len(args) == 1:
        n = newest(); data = fetch(FILES + n['file'])
        if hashlib.md5(data).hexdigest() != n['md5']:
            sys.exit("STOPPED: the download is damaged")
        open(args[0], 'wb').write(data)
        print("%s, %d bytes, the MD5 is right" % (n['file'], len(data)))
    elif what == 'compare' and len(args) == 2:
        compare(*args)
    else:
        sys.exit(__doc__)

if __name__ == '__main__':
    main()
