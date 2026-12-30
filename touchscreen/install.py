#!/usr/bin/env python3
"""New touchscreen pages for the Sovol M1D.
    python3 install.py check         look only, changes nothing
    sudo python3 install.py          install
    sudo python3 install.py undo     back to Sovol's own screen
Nothing is restarted. The new or old screen shows after
    sudo systemctl restart sovol_ui
Sovol's program and start script are only read. A copy of the program, with one line
added that opens our pages, is started instead."""
import hashlib, json, os, shutil, struct, subprocess, sys, urllib.request, zlib

ROOT = os.environ.get('M1D_ROOT', '')
MOONRAKER = os.environ.get('M1D_MOONRAKER', 'http://127.0.0.1:7125')
PROGRAM = '/opt/sovol_ui'
OURS = '/opt/sovol_ui_m1d'
HOME = '/opt/m1d-screen'
WRAPPER = '/usr/local/bin/sovol_ui_wrapper.sh'
DROPIN = '/etc/systemd/system/sovol_ui.service.d/m1d-screen.conf'
HERE = os.path.dirname(os.path.abspath(__file__))
# The program these pages were tested with
PROGRAM_SHA = os.environ.get('M1D_PROGRAM_SHA',
    'c3b06e86ca2a37f579e048f33f5b05c66f46b20e13623ce17f7d0295c4056a2c')
# Sovol's main page inside it
PAGE_SIZE = 10256
PAGE_SHA = '92017b8f654b4a4094f0d34955d0e765c1b9ec8ae45eba13ae844999d37e57a2'
LOADER = ('                Loader { anchors.fill: parent; source: "file://' + HOME
          + '/screen/Main.qml"; visible: status === Loader.Ready'
          ' && !rootMain.isFactoryMode }\n')

def stop(text):
    sys.exit("STOPPED, nothing was changed: " + text)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read(path):
    with open(ROOT + path, 'rb') as f:
        return f.read()

def write(path, data, mode=0o644):
    # Written next to the file first, so that a failure can't leave half a file
    path = ROOT + path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.new', 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(path + '.new', mode)
    os.replace(path + '.new', path)

def check_idle():
    try:
        url = MOONRAKER + '/printer/objects/query?print_stats'
        with urllib.request.urlopen(url, timeout=5) as reply:
            state = json.load(reply)['result']['status']['print_stats']['state']
    except Exception as e:
        stop("can't ask the printer if it is printing (%s)" % (e,))
    if state in ('printing', 'paused'):
        stop("a print is %s" % (state,))

def new_page(text):
    # An unused preview picture makes room for the line that opens our pages
    start = text.index('                CustomImage {\n                    id: yulantuImage')
    end = text.index('                Pages.RootMainFunctionalInterface{')
    text = text[:start] + text[end:]
    after = ('                        return profile.restore_factory_state'
             ' || rootMain.isFactoryMode\n                    }\n                }\n')
    if text.count(after) != 1:
        stop("Sovol's main page isn't the expected one")
    return text.replace(after, after + LOADER)

def new_program(data):
    if sha(data) != PROGRAM_SHA:
        stop("the screen program isn't the tested version")
    # A page is stored as its packed length, its real length and the packed text
    found, at = [], -1
    mark = struct.pack('>I', PAGE_SIZE) + b'\x78'
    while True:
        at = data.find(mark, at + 1)
        if at < 0:
            break
        length = struct.unpack('>I', data[at - 4:at])[0]
        try:
            page = zlib.decompress(data[at + 4:at + length])
        except zlib.error:
            continue
        if sha(page) == PAGE_SHA:
            found.append((at, length, page))
    if len(found) != 1:
        stop("Sovol's main page was found %d times" % (len(found),))
    at, length, page = found[0]
    page = new_page(page.decode('utf-8')).encode('utf-8')
    packed = struct.pack('>I', len(page)) + zlib.compress(page, 9)
    if len(packed) > length:
        stop("the new page doesn't fit (%d of %d)" % (len(packed), length))
    new = (data[:at - 4] + struct.pack('>I', len(packed)) + packed
           + bytes(length - len(packed)) + data[at + length:])
    if len(new) != len(data) or zlib.decompress(new[at + 4:at + len(packed)]) != page:
        stop("the new program didn't come out right")
    print("Sovol's main page found, the new one takes %d of %d bytes"
          % (len(packed), length))
    return new

def pages():
    files = {}
    top = os.path.join(HERE, 'screen')
    for folder, _, names in os.walk(top):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, 'rb') as f:
                files[os.path.relpath(path, top)] = f.read()
    with open(os.path.join(HERE, 'files.json')) as f:
        wanted = json.load(f)
    have = {name: sha(data) for name, data in files.items()}
    with open(os.path.join(HERE, 'start.sh'), 'rb') as f:
        starter = f.read()
    have['../start.sh'] = sha(starter)
    if have != wanted:
        stop("the package isn't complete: %s" % (', '.join(sorted(
            n for n in set(have) | set(wanted) if have.get(n) != wanted.get(n))),))
    return files, starter

def reload_services():
    if not ROOT:
        subprocess.run(['systemctl', 'daemon-reload'], check=True)

def undo():
    for path in (DROPIN, OURS):
        if os.path.exists(ROOT + path):
            os.remove(ROOT + path)
    folder = os.path.dirname(ROOT + DROPIN)
    if os.path.isdir(folder) and not os.listdir(folder):
        os.rmdir(folder)
    reload_services()
    if os.path.isdir(ROOT + HOME):
        shutil.rmtree(ROOT + HOME)
    print("OK, Sovol's own screen comes back with: sudo systemctl restart sovol_ui")

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'install'
    if len(sys.argv) > 2 or mode not in ('install', 'check', 'undo'):
        stop("use it with check, with undo, or with nothing")
    if mode != 'check' and not ROOT and os.geteuid() != 0:
        stop("run it with sudo")
    check_idle()
    if mode == 'undo':
        return undo()
    files, starter = pages()
    data, wrapper = read(PROGRAM), read(WRAPPER)
    if [l.strip() for l in wrapper.split(b'\n')].count(b'exec /opt/sovol_ui') != 1:
        stop("Sovol's start script isn't the expected one")
    new = new_program(data)
    if shutil.disk_usage(ROOT + '/opt').free < 100e6:
        stop("less than 100 MB free")
    if mode == 'check':
        print("OK to install: %d pages and pictures, program %d bytes. Nothing was"
              " changed." % (len(files), len(new)))
        return
    if os.path.isdir(ROOT + HOME + '/screen'):
        shutil.rmtree(ROOT + HOME + '/screen')
    for name, content in files.items():
        write(HOME + '/screen/' + name, content)
    write(HOME + '/start.sh', starter, 0o755)
    write(OURS, new, 0o775)
    sums = [(sha(data), PROGRAM), (sha(new), OURS), (sha(wrapper), WRAPPER)]
    write(HOME + '/programs.sha256',
          ''.join('%s  %s%s\n' % (s, ROOT, p) for s, p in sums).encode())
    for path in (PROGRAM, WRAPPER):
        if sha(read(path)) != dict((p, s) for s, p in sums)[path]:
            stop("Sovol's files changed while installing")
    # Last, so that a stop before this leaves Sovol's screen in use
    write(DROPIN, ('[Service]\nExecStart=\nExecStart=%s/start.sh\n' % (HOME,)).encode())
    reload_services()
    print("OK, %d files installed. The new screen shows after:"
          " sudo systemctl restart sovol_ui" % (len(files) + 4,))
    print("If you installed the upgrades with m1d.py, later versions install by themselves when the"
          " printer is idle. To switch that off on the screen: Settings, System, M1D Unleashed"
          " Updates.")

if __name__ == '__main__':
    main()
