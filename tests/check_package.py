#!/usr/bin/env python3
"""Checks the files of this package. Changes nothing, needs no printer.
    python3 tests/check_package.py            links, checksums, Python, private data
    python3 tests/check_package.py v0.1.0     and that this is the version
    python3 tests/check_package.py --update   writes new checksums after a change"""
import hashlib, json, os, re, sys
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/'
PICTURES = ('.png', '.jpg', '.ttf', '.ico', '.onnx', '.npz', '.woff2')
wrong = []

def read(path):
    with open(REPO + path, 'rb') as f:
        return f.read()

def sha(path):
    return hashlib.sha256(read(path)).hexdigest()

def files():
    for d, dirs, names in os.walk(REPO):
        dirs[:] = [n for n in dirs if n not in ('.git', '__pycache__')]
        for n in sorted(names):
            yield os.path.relpath(os.path.join(d, n), REPO)

def compare(what, known, path, update):
    if not os.path.isfile(REPO + path):
        wrong.append("%s: %s is missing" % (what, path))
    elif known != sha(path) and not update:
        wrong.append("%s: %s has another checksum" % (what, path))
    else:
        return sha(path)
    return known

def checksums(update):
    n = 0
    manifest = json.loads(read('manifest.json'))
    if set(manifest['order']) != set(manifest['add_ons']):
        wrong.append("manifest.json: 'order' and 'add_ons' name different add-ons")
    for name, a in manifest['add_ons'].items():
        if set(a['files']) != set(a['sha256']):
            wrong.append("manifest.json: the files and checksums of %s differ" % (name,))
        for f in a['sha256']:
            a['sha256'][f] = compare(name, a['sha256'][f], 'add-ons/%s/%s' % (name, f), update)
            n += 1
    manifest['patch_sha256'] = compare('patch', manifest['patch_sha256'],
                                       'patches/Macro.cfg.patch', update)
    pages = json.loads(read('touchscreen/files.json'))
    for f in pages:
        pages[f] = compare('touchscreen', pages[f], os.path.normpath('touchscreen/screen/' + f), update)
        n += 1
    device = json.loads(read('device-page/files.json'))
    for f in device:
        device[f] = compare('device-page', device[f], 'device-page/page/' + f, update)
        n += 1
    if update:
        for path, data in (('manifest.json', manifest), ('touchscreen/files.json', pages),
                           ('device-page/files.json', device)):
            with open(REPO + path, 'w') as f:
                f.write(json.dumps(data, indent=1) + '\n')
    return n + 1, manifest['version']

def titles(text):
    text = re.sub(r'(?ms)^```.*?^```', '', text)
    return {re.sub(r'[^\w\- ]', '', l.lstrip('#').strip().lower()).replace(' ', '-')
            for l in text.split('\n') if l.startswith('#')}

def links():
    n = 0
    for path in files():
        if not path.endswith('.md'):
            continue
        for link in re.findall(r'\]\(([^)\s]+)\)', read(path).decode()):
            # ../../ from the first page is GitHub's own address of the repository
            if re.match(r'https?:|mailto:|(\.\./)+(actions|issues|releases|security)', link):
                continue
            n += 1
            file, _, title = link.partition('#')
            to = os.path.normpath(os.path.join(os.path.dirname(path), file)) if file else path
            if not os.path.exists(REPO + to):
                wrong.append("%s: the link %s goes nowhere" % (path, link))
            elif title and title not in titles(read(to).decode()):
                wrong.append("%s: no title for the link %s" % (path, link))
    return n

# What must never be published. An example may use PRINTER
PRIVATE = [
    ('an e-mail address', r'\b[\w.+-]+@(?!PRINTER)[\w-]+\.(com|net|org|de|uk|io|me|dev)\b'),
    ('a network address', r'\b(192\.168|10\.\d{1,3}|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b'),
    ('a hardware address', r'\b([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b'),
    ('a key', r'(ghp_|github_pat_|sk-|AKIA)[A-Za-z0-9_]{16,}|BEGIN [A-Z ]*PRIVATE KEY'),
    ('a password', r'''(?i)\b(password|passwd|api_key|token)\s*[:=]\s*['"][^'"\s]{6,}['"]'''),
    ('a private folder', r'/(Users|home)/(?!sovol\b|user\b|runner\b)\w+/'),
]
def private():
    n = 0
    for path in files():
        if path.endswith(PICTURES):
            continue
        n += 1
        for i, line in enumerate(read(path).decode(errors='replace').split('\n'), 1):
            for what, pattern in PRIVATE:
                if re.search(pattern, line) and path not in (
                            'tests/check_package.py', 'tests/test_reports.py', 'receiver/tests/test.mjs'):
                    wrong.append("%s line %d: looks like %s" % (path, i, what))
    return n

def python():
    n = 0
    for path in files():
        if path.endswith('.py'):
            n += 1
            try:
                compile(read(path), path, 'exec')
            except SyntaxError as e:
                wrong.append("%s: %s" % (path, e))
    return n

def changes(version=None):
    """One text for GitHub and the touchscreen. The touchscreen shows the bold start of the list lines"""
    version = version or json.loads(read('manifest.json').decode())['version']
    title = '## ' + version + (' Beta' if version.startswith('0.') else '')
    parts = re.split(r'(?m)^(?=## )', read('CHANGELOG.md').decode())
    mine = [p for p in parts if p.split('\n')[0] == title]
    if len(mine) != 1:
        return wrong.append("CHANGELOG.md needs one title %r" % (title,))
    short = re.findall(r'(?m)^\s*[-*+]\s+\*\*(.+?)\*\*', mine[0])
    if not 1 <= len(short) <= 5:
        wrong.append("CHANGELOG.md: %d lines for the touchscreen in %s, not 1 to 5" % (len(short), version))
    wrong.extend("CHANGELOG.md: too long for the touchscreen: " + x for x in short if len(x) > 60)

def setup_program():
    """The programs of an old release install this one, so both must agree what they can do"""
    manifest, code = json.loads(read('manifest.json')), read('setup/release.go').decode()
    for name, mine in (('setupNumber', manifest['setup']), ('reportsText', manifest['reports']['text'])):
        if not re.search(r'(?m)^\t%s\s+= %d$' % (name, mine), code):
            wrong.append("setup/release.go: %s isn't the %d of manifest.json" % (name, mine))
    # The installers name the address, and m1d_report.py sends to it
    part, r = read('add-ons/m1d_report/m1d_report.py').decode(), manifest['reports']
    if "os.environ.get('M1D_REPORTS', '%s')" % r['address'] not in part or not re.search(r'(?m)^TEXT = %d ' % r['text'], part):
        wrong.append("m1d_report.py: ENDPOINT or TEXT isn't the one of manifest.json")

def main():
    args = sys.argv[1:]
    sums, version = checksums('--update' in args)
    print("%d checksums, %d links, %d Python files, %d files read for private data"
          % (sums, links(), python(), private()))
    for tag in args:
        if not tag.startswith('-') and tag != 'v' + version:
            wrong.append("the tag %s isn't the version, v%s" % (tag, version))
    changes()
    setup_program()
    if wrong:
        sys.exit("WRONG:\n  " + "\n  ".join(wrong))
    print("OK, version " + version)

if __name__ == '__main__':
    main()
