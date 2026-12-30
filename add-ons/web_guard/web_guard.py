# Keeps strange web pages away from the printer. Version 1
#
# Moonraker trusts every device on the home network, and a browser on such a device
# sends a request for any page that asks for it. So a page from the internet, open on
# your computer, could write a file into the printer's configuration folder. The
# browser only keeps the answer from the page.
#
# This part refuses two kinds of requests, before Moonraker acts on them:
#  - from a page that isn't the printer's own: its address (Origin) isn't the printer,
#    an address in the home network, or one of the cors_domains in moonraker.conf
#  - for a printer with a foreign name (Host), a known trick to look like its own page
# Programs send no Origin, so slicers and apps go on as before. So do SimplyPrint,
# Mainsail and all programs on the printer itself. It is no login: a device on the home
# network can still do everything.
#
# This is a Moonraker component. It goes in moonraker/components/, and moonraker.conf
# needs the line [web_guard]. It changes no other file. If you gave the printer a name
# of your own, such as printer.example.com, add it:
#     [web_guard]
#     names: printer.example.com
#
# This file may be distributed under the terms of the GNU GPLv3 license.
from __future__ import annotations
import ipaddress, logging, re, time
from urllib.parse import urlsplit
import tornado.web

HOME_NAMES = ('.local', '.lan', '.home', '.home.arpa', '.internal', '.localdomain',
              '.fritz.box')
LOG_TIME = 60.          # seconds between two lines in the log

def host_of(address):
    try:
        return (urlsplit(address).hostname or '').rstrip('.')
    except ValueError:
        return ''

def ip_of(host):
    try:
        return ipaddress.ip_address(host.split('%')[0])
    except ValueError:
        return None

@tornado.web.stream_request_body
class Refused(tornado.web.RequestHandler):
    # Answers before the body is read, so that a large file isn't kept in memory
    def prepare(self):
        self.set_status(403)
        self.finish({'error': {'code': 403, 'message':
                               "Refused by web_guard: not a page of this printer"}})
    def data_received(self, chunk):
        pass

class WebGuard:
    def __init__(self, config):
        self.server = config.get_server()
        self.names = [n.lower() for n in config.getlist('names', [])]
        self.auth = self.server.load_component(config, 'authorization')
        self.refused, self.logged = 0, 0.
        self.router = self.server.lookup_component('application').mutable_router
        self.find_handler = self.router.find_handler
        self.router.find_handler = self._find_handler
    def _find_handler(self, request, **kwargs):
        try:
            why = self._why_not(request)
        except Exception:
            # A fault here must not lock anybody out
            logging.exception("web_guard")
            why = None
        if why is None:
            return self.find_handler(request, **kwargs)
        self.refused += 1
        if time.monotonic() - self.logged > LOG_TIME or not self.logged:
            self.logged = time.monotonic()
            logging.info("web_guard: refused %s %s, %s (%d so far)" % (
                request.method, request.path, why, self.refused))
        return self.router.tornado_app.get_handler_delegate(request, Refused)
    def _why_not(self, request):
        headers = request.headers
        client = ip_of(request.remote_ip or '')
        if (client is not None and client.is_loopback
            and 'X-Real-Ip' not in headers and 'X-Forwarded-For' not in headers):
            # A program on the printer itself. The web server always adds these two
            return None
        host = host_of('//' + headers.get('Host', ''))
        if host and not self._is_ours(host):
            return "for the name %r" % (host[:80],)
        origin = headers.get('Origin') or headers.get('Sec-Websocket-Origin')
        if origin is None or self._is_known(origin):
            return None
        page = host_of(origin)
        address = ip_of(page)
        if page and page == host or address is not None and address.is_private:
            return None
        return "from the page %r" % (origin[:80],)
    def _is_ours(self, host):
        return (ip_of(host) is not None or '.' not in host or host in self.names
                or host.endswith(HOME_NAMES) or self._is_known('http://' + host))
    def _is_known(self, origin):
        return any(re.fullmatch(d, origin) for d in self.auth.cors_domains)

def load_component(config):
    return WebGuard(config)
