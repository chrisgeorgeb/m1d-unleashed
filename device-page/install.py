#!/usr/bin/env python3
# Puts the Device page of the Sovol M1D on the printer, or takes it away. Run it on the printer:
#   sudo python3 install.py check      looks only, changes nothing
#   sudo python3 install.py install    puts the page at http://<printer>/m1d/
#   sudo python3 install.py undo       takes the page away and puts the web server's file back
# Nothing restarts: the web server only reads its file again. Klipper, Moonraker and Mainsail stay as they are.
import hashlib, json, os, pwd, re, shutil, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('M1D_ROOT', '')                 # only for tests
SITE = os.environ.get('M1D_SITE', ROOT + '/etc/nginx/sites-available/mainsail')
HOME = os.environ.get('M1D_HOME', '/home/sovol')
PAGE = os.path.join(HOME, 'm1d-device')
KEEP = os.path.join(HOME, 'm1d-device-undo')        # the web server's file from before
NGINX = os.environ.get('M1D_NGINX', 'nginx').split()
URL = os.environ.get('M1D_URL', 'http://127.0.0.1/m1d/')
BEGIN, END = '    # m1d-device begin', '    # m1d-device end'
BLOCK = '\n'.join([BEGIN, '    location = /m1d { return 301 /m1d/; }', '    location ^~ /m1d/ {',
                   '        alias %s/;' % PAGE, '        index index.html;',
                   '        add_header Cache-Control "no-cache";', '    }', END, ''])

def stop(text):
    sys.exit("STOPPED: " + text)
def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()
def write(path, text):
    # A new file first, so that a power cut can't leave half a file. The place and rights stay
    real = os.path.realpath(path)
    new = real + '.m1d-new'
    with open(new, 'w', encoding='utf-8') as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    if os.path.exists(real):
        shutil.copystat(real, new)
        st = os.stat(real)
        os.chown(new, st.st_uid, st.st_gid)
    os.replace(new, real)
def without(text):
    return re.sub(re.escape(BEGIN) + r'\n.*?' + re.escape(END) + r'\n', '', text, flags=re.S)
def with_block(text):
    text = without(text)
    # Before the first "location" of the only server part
    if len(re.findall(r'(?m)^\s*server\s*\{', text)) != 1:
        stop("the web server's file has not exactly one server part")
    m = re.search(r'(?m)^[ \t]*location\s', text)
    if not m:
        stop("the web server's file has no location part")
    return text[:m.start()] + BLOCK + text[m.start():]
def files():
    want = json.loads(read(os.path.join(HERE, 'files.json')))
    for name, digest in want.items():
        with open(os.path.join(HERE, 'page', name), 'rb') as f:
            if hashlib.sha256(f.read()).hexdigest() != digest:
                stop("%s is damaged" % name)
    return want
def nginx(*args):
    r = subprocess.run(NGINX + list(args), capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()
def apply(old, new):
    # Test before the web server reads it. If the test fails, the file from before goes back
    write(SITE, new)
    good, said = nginx('-t')
    if good:
        good, said = nginx('-s', 'reload')
    if not good:
        write(SITE, old)
        nginx('-s', 'reload')
        stop("the web server refused the change, so its file is as before.\n" + said)
def answer(digest):
    # "reload" comes back before the new set-up is active. Until then Mainsail answers, also with 200
    last = "no answer"
    for i in range(40):
        try:
            with urllib.request.urlopen(URL, timeout=3) as r:
                got = hashlib.sha256(r.read()).hexdigest()
            if got == digest:
                return None
            last = "another page answers"
        except Exception as e:
            last = str(e)
        time.sleep(.25)
    return last
def check():
    want = files()
    if not os.path.isfile(SITE):
        stop("there is no " + SITE)
    text = read(SITE)
    with_block(text)
    good, said = nginx('-t')
    if not good:
        stop("the web server's file has a fault already:\n" + said)
    if os.path.isdir(PAGE) and not os.path.isfile(os.path.join(PAGE, '.m1d-device')):
        stop("%s is not ours" % PAGE)
    print("The package is complete (%d files)." % len(want))
    print("The page is %s." % ("ON" if BEGIN in text else "not on the printer yet"))
    return want, text
def install():
    want, old = check()
    os.makedirs(KEEP, exist_ok=True)
    kept = os.path.join(KEEP, 'mainsail.before')
    if BEGIN not in old:
        write(kept, old)
    os.makedirs(PAGE, exist_ok=True)
    for name in want:
        shutil.copyfile(os.path.join(HERE, 'page', name), os.path.join(PAGE, name + '.new'))
        os.replace(os.path.join(PAGE, name + '.new'), os.path.join(PAGE, name))
        os.chmod(os.path.join(PAGE, name), 0o644)
    write(os.path.join(PAGE, '.m1d-device'), 'Device page\n')
    os.chmod(PAGE, 0o755)
    try:
        who = pwd.getpwnam('sovol')
        for path in [PAGE, KEEP] + [os.path.join(d, n) for d in (PAGE, KEEP) for n in os.listdir(d)]:
            os.chown(path, who.pw_uid, who.pw_gid)
    except (KeyError, PermissionError):
        pass
    new = with_block(old)
    if new != old:
        apply(old, new)
    fault = answer(want['index.html'])
    if fault:
        if BEGIN not in old:
            apply(new, old)
            stop("%s, so the web server's file is as before." % fault)
        stop("%s. The web server's file was not changed." % fault)
    print("DONE. The page is at http://<printer>/m1d/")
def undo():
    text = read(SITE)
    if BEGIN in text:
        apply(text, without(text))
    if os.path.isfile(os.path.join(PAGE, '.m1d-device')):
        shutil.rmtree(PAGE)
    kept = os.path.join(KEEP, 'mainsail.before')
    if os.path.isfile(kept):
        print("The web server's file is %s." % ("as before" if read(kept) == read(SITE) else
              "without our part, but someone else changed it since"))
    print("DONE. The page is gone.")

if __name__ == '__main__':
    what = sys.argv[1] if len(sys.argv) == 2 else ''
    if what not in ('check', 'install', 'undo'):
        sys.exit("Use: sudo python3 install.py check | install | undo")
    globals()[what]()
