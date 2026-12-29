"""Public HTTPS only. Never follow a redirect or submit a form."""
import ipaddress
import re
import socket
import time
from urllib import request, error, parse
from tools.robots_check import allowed


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def validate(url, host):
    p = parse.urlsplit(url)
    if p.scheme != 'https' or p.netloc != host or not re.fullmatch(r'[a-z0-9.-]+', host):
        raise ValueError('unapproved origin')
    if '.' not in host or host.endswith(('.internal','.local','.localhost')) or re.fullmatch(r'[0-9.]+',host):
        raise ValueError('invalid public hostname')
    if not request.getproxies().get('https') and any(not ipaddress.ip_address(a[4][0]).is_global
           for a in socket.getaddrinfo(host, 443)):
        raise ValueError('nonpublic address')
    return parse.unquote(p.path + ('?' + p.query if p.query else '')) or '/'


class Public:
    def __init__(self, host):
        self.host = host
        self.last = 0
        self.delay = 1.2
        self.policy = None
        self.blocked = False

    def raw(self, url):
        time.sleep(max(0, self.last + self.delay - time.monotonic()))
        self.last = time.monotonic()
        req = request.Request(url, headers={'User-Agent':'JobDiscovery/1.0'})
        try:
            with request.build_opener(NoRedirect).open(req, timeout=16) as r:
                body = r.read(16_000_001)
                if len(body) > 16_000_000:
                    raise ValueError('size limit')
                return body.decode('utf-8', 'replace')
        except error.HTTPError as e:
            if e.code in (401,403,429):
                self.blocked = True
            raise

    def get(self, url):
        if re.search(r'/(?:apply|applybutton|preapply|application)(?:/|$)',parse.unquote(parse.urlsplit(url).path),re.I):
            raise ValueError('application route')
        if self.blocked:
            raise ValueError('host paused')
        path = validate(url, self.host)
        if self.policy is None:
            self.blocked = True
            try:
                policy = self.raw('https://' + self.host + '/robots.txt')
            except error.HTTPError as e:
                if e.code != 404:
                    raise
                policy = ''
            if '<html' in policy.lower() or (policy.strip() and 'user-agent' not in policy.lower() and 'sitemap:' not in policy.lower()):
                raise ValueError('unclear robots policy')
            self.delay = max([self.delay]+[float(v) for v in re.findall(r'(?im)^crawl-delay:\s*([\d.]+)',policy)])
            if self.delay > 15:
                raise ValueError('long crawl delay')
            self.policy = policy
            self.blocked = False
        if not all(allowed(self.policy,a,path) for a in ('*','JobDiscovery','GPTBot','ChatGPT-User')):
            raise ValueError('robots denied')
        return self.raw(url)
