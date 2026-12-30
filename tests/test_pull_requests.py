#!/usr/bin/env python3
"""Checks the rules for pull requests: which labels a change gets, and that no workflow
gives a stranger's code more than reading. Changes nothing, needs no network."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
GITHUB = os.path.join(os.path.dirname(HERE), '.github')
sys.dont_write_bytecode = True
sys.path.insert(0, GITHUB)
from label_pull_request import labels, PRINTER, OWNER, TEXT

def check(names, want, **more):
    got = labels(names, **more)
    assert got == sorted(want), "%s: %s, and should be %s" % (names, got, sorted(want))

check(['docs/fans.md', 'enhancements/print-stats.md', 'README.md', 'docs/pictures/home.jpg'], [TEXT])
check(['add-ons/quick_home/quick_home.py'], [PRINTER])
check(['patches/Macro.cfg.patch', 'docs/fans.md'], [PRINTER])
check(['touchscreen/screen/Move.qml'], [PRINTER])
check(['touchscreen/install.py'], [PRINTER, OWNER])
check(['m1d.py'], [PRINTER, OWNER])
check(['manifest.json'], [PRINTER, OWNER])
check(['add-ons/m1d_update/m1d_update.py'], [PRINTER, OWNER])
check(['setup/main.go'], [OWNER])
check(['.github/workflows/tests.yml'], [OWNER])
check(['tests/test_installer.py'], [OWNER])
check(['SECURITY.md'], [OWNER])
# What no rule knows, a name that only looks like text, and a list that isn't whole
check(['new.py'], [OWNER])
check(['docs/run.sh'], [OWNER])
check(['docs/x/../../m1d.py'], [OWNER])
check(['docs/fans.md\nm1d.py'], [OWNER])
check([], [PRINTER, OWNER])
check(['docs/fans.md'], [PRINTER, OWNER], complete=False)

folder = os.path.join(GITHUB, 'workflows')
for name in sorted(os.listdir(folder)):
    with open(os.path.join(folder, name)) as f:
        text = re.sub(r'(?m)(^|\s)#.*$', '', f.read())
    assert re.search(r'(?m)^permissions:', text), name + ": no permissions at the top"
    assert text.count('actions/checkout@') == text.count('persist-credentials: false'), \
        name + ": a checkout keeps its token"
    assert 'workflow_run' not in text, name + ": workflow_run has rights that a stranger's change must not reach"
    # Text a stranger chooses (title, branch, commit message) must not get into a command
    for used in re.findall(r'\$\{\{(.*?)\}\}', text):
        assert not re.search(r'\.(title|body|head|message|label|name|email)\b|head_ref', used), name + ": " + used
    if re.search(r'(?m)^\s+pull_request:', text):
        assert 'secrets' not in text and ': write' not in text, name + ": more than reading"
    if 'pull_request_target' in text:
        assert name == 'label.yml', name + ": only label.yml may use pull_request_target"
        assert re.findall(r'uses: (\S+)@', text) == ['actions/checkout'], name
        assert re.findall(r'(?m)^\s*ref: (.*)$', text) == ['${{ github.event.repository.default_branch }}'], name
        assert re.findall(r'(?m)\brun: (.*)$', text) == ['python3 .github/label_pull_request.py'], name
with open(os.path.join(GITHUB, 'CODEOWNERS')) as f:
    owners = [l for l in f.read().split('\n') if l and not l.startswith('#')]
assert len(owners) == 1 and re.fullmatch(r'\* @\S+', owners[0]), "CODEOWNERS must cover every file"
print("ALL OK")
