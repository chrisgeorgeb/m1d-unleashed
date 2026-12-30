#!/usr/bin/env python3
"""Labels a pull request by the files it changes. Run by .github/workflows/label.yml.
It only reads the list of file names. It never fetches or runs the files themselves.
It adds labels and never takes one off: after new changes, an earlier printer test no longer counts."""
import json, os, re, subprocess

PRINTER = 'needs a printer test'
OWNER = 'needs the owner'
TEXT = 'documentation'
MOST = 3000     # GitHub lists no more files than this

# Can move or heat the printer, or changes what runs on it
ON_PRINTER = ('add-ons/', 'patches/', 'touchscreen/', 'device-page/', 'slicer-profiles/', 'sovol-versions/',
              'm1d.py', 'manifest.json')
# The installers, the updater, the tests and rules, and who may do what
OWNERS = ('m1d.py', 'get.sh', 'manifest.json', 'sovol-versions/', 'setup/', 'tests/', '.github/',
          'device-page/install.py', 'device-page/files.json', 'touchscreen/install.py', 'touchscreen/files.json', 'touchscreen/start.sh',
          'add-ons/m1d_update/', 'add-ons/web_guard/',
          'LICENSE', 'SECURITY.md', 'docs/licences.md', '.gitattributes', '.gitignore')

def fits(name, places):
    return any(name == p or p.endswith('/') and name.startswith(p) for p in places)

def is_text(name):
    return bool(re.fullmatch(r'(docs|enhancements)/[^/]+\.md|docs/pictures/[^/]+\.(jpg|png)|[A-Z_]+\.md', name))

def labels(names, complete=True):
    """The labels for these file names. A file that no rule knows needs the owner."""
    found = set()
    for n in names:
        if fits(n, ON_PRINTER):
            found.add(PRINTER)
        if fits(n, OWNERS) or not (fits(n, ON_PRINTER) or is_text(n)):
            found.add(OWNER)
    if not names or not complete:
        found |= {PRINTER, OWNER}
    return sorted(found) or [TEXT]

def gh(*args, **more):
    return subprocess.run(('gh', 'api') + args, check=True, stdout=subprocess.PIPE, **more).stdout

def main():
    repo, number = os.environ['GITHUB_REPOSITORY'], int(os.environ['NUMBER'])
    count = json.loads(gh('repos/%s/pulls/%d' % (repo, number)))['changed_files']
    lines = gh('--paginate', 'repos/%s/pulls/%d/files?per_page=100' % (repo, number),
               '--jq', '.[] | {filename, previous_filename}').splitlines()
    files = [json.loads(l) for l in lines]
    # A renamed file counts under both names
    names = [n for f in files for n in (f['filename'], f['previous_filename']) if n]
    add = labels(names, count == len(files) < MOST)
    gh('-X', 'POST', 'repos/%s/issues/%d/labels' % (repo, number), '--input', '-',
       input=json.dumps({'labels': add}).encode())
    print('Labels:', ', '.join(add))

if __name__ == '__main__':
    main()
