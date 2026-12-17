"""Reads the text of a public web page from a link.

This is the one place where Felixa Phantom reaches out to the internet, and only for a link the person typed. Because the app may run on
a server, the fetch refuses anything that is not a public address: a link to localhost, a private network, or a cloud metadata service
would otherwise let a visitor use the app to read things only the server can reach. The check happens on the address the connection is
actually made to (so a name that changes its answer between the check and the connection cannot slip through), on every redirect,
and the page is cut at a size limit.
"""
import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
import urllib.parse

from vibe_check.office import html_lines  # noqa: E402

MAX_BYTES = 2_000_000
TIMEOUT = 12
MAX_REDIRECTS = 3
MAX_LINKS = 5
PORTS = {80, 443, 8080, 8443}
USER_AGENT = 'FelixaPhantom/1.0 (reads one public page a person asked for)'


class LinkError(ValueError):
    """A reason, in words for the person, why a link could not be read."""


def public_address(host, port):
    """The first public IP address `host` resolves to. Raises LinkError when it has none, or when any address it resolves to is not public."""
    try:
        found = {item[4][0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except OSError:
        raise LinkError('that address could not be found') from None
    addresses = [ipaddress.ip_address(a.split('%')[0]) for a in found]
    if not addresses or not all(a.is_global for a in addresses):
        raise LinkError('that address is not a public web page')
    return str(sorted(addresses, key=lambda a: (a.version, str(a)))[0])


class _Plain(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.create_connection((public_address(self.host, self.port), self.port), self.timeout)


class _Secure(http.client.HTTPSConnection):
    def connect(self):
        sock = socket.create_connection((public_address(self.host, self.port), self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)       # certificate checked against the NAME, connection made to the checked IP


def check_url(url):
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise LinkError('use a full web address starting with http:// or https://')
    if parts.username or parts.password:
        raise LinkError('a web address with a password in it is not accepted')
    port = parts.port or (443 if parts.scheme == 'https' else 80)
    if port not in PORTS:
        raise LinkError('that port is not allowed')
    return parts, port


def fetch_html(url, opener=None, data=False):
    """The page at `url` as text, following up to MAX_REDIRECTS redirects. `opener(scheme, host, port)` returns a connection; tests replace it.
    `data=True` asks for the JSON that a site publishes for its own public pages instead of the page."""
    for _ in range(MAX_REDIRECTS + 1):
        parts, port = check_url(url)
        make = opener or (lambda scheme, host, p: (_Secure if scheme == 'https' else _Plain)(host, p, timeout=TIMEOUT, **({'context': ssl.create_default_context()} if scheme == 'https' else {})))
        conn = make(parts.scheme, parts.hostname, port)
        try:
            path = urllib.parse.urlunsplit(('', '', parts.path or '/', parts.query, ''))
            conn.request('GET', path, headers={'Host': parts.netloc, 'User-Agent': USER_AGENT, 'Accept': 'application/json,text/javascript;q=0.9' if data else 'text/html,text/plain;q=0.9',
                                               'Accept-Encoding': 'identity', 'Connection': 'close'})
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308) and response.getheader('Location'):
                url = urllib.parse.urljoin(url, response.getheader('Location'))
                continue
            if response.status != 200:
                raise LinkError(f'the page answered with an error ({response.status})')
            kind = (response.getheader('Content-Type') or '').split(';')[0].strip().lower()
            if not (kind.startswith('text/') or kind in ('application/xhtml+xml', '') or (data and kind.endswith('json'))):
                raise LinkError('that link is not a web page or a text file')
            body = response.read(MAX_BYTES + 1)
            charset = 'utf-8'
            for piece in (response.getheader('Content-Type') or '').split(';')[1:]:
                if piece.strip().lower().startswith('charset='):
                    charset = piece.split('=', 1)[1].strip().strip('"\'') or 'utf-8'
            try:
                text = body[:MAX_BYTES].decode(charset, errors='replace')
            except LookupError:
                text = body[:MAX_BYTES].decode('utf-8', errors='replace')
            return text, kind == 'text/plain'
        except (OSError, http.client.HTTPException) as e:
            raise LinkError('the page could not be reached') from e
        finally:
            conn.close()
    raise LinkError('the link redirects too many times')


def page_text(markup, plain=False):
    """The readable lines of a page: paragraphs and list items, one per line, with menus, scripts and footers left out."""
    return html_lines(markup, plain)


def _json(url, opener):
    text, _ = fetch_html(url, opener, data=True)
    try:
        return json.loads(text)
    except ValueError:
        raise LinkError('that page answered in a form that could not be read (it may be too large)') from None


def _clean(markup):
    """The words of a post's HTML. The page reader drops short lines, which is right for a page but would lose replies such as "thanks!"."""
    text = re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', markup or '')
    text = re.sub(r'(?i)</?(p|br|li|div|blockquote)\b[^>]*>', ' ', text)
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', '', text)).split())


def _stars(n):
    return f'{n}/5 stars. ' if n else ''


def _app_store(parts, opener):
    m = re.search(r'/id(\d{5,12})', parts.path)
    if parts.hostname != 'apps.apple.com' or not m:
        return None
    country = (re.match(r'/([a-z]{2})/', parts.path) or [None, 'us'])[1]
    data = _json(f'https://itunes.apple.com/{country}/rss/customerreviews/page=1/id={m.group(1)}/sortby=mostrecent/json', opener)
    out = []
    for e in (data.get('feed') or {}).get('entry') or []:
        if 'im:rating' not in e:                                   # the first entry describes the app, not a review
            continue
        body = ((e.get('content') or {}).get('label') or '').strip()
        title = ((e.get('title') or {}).get('label') or '').strip()
        rating = int(((e.get('im:rating') or {}).get('label') or 0) or 0)
        text = ' '.join(x for x in (title + '.' if title else '', body) if x)
        if text:
            out.append(_stars(rating) + text)
    return parts.hostname, out


def _bluesky(parts, opener):
    m = re.match(r'/profile/([^/]+)/post/([A-Za-z0-9]+)', parts.path)
    if parts.hostname not in ('bsky.app', 'www.bsky.app') or not m:
        return None
    uri = urllib.parse.quote(f'at://{m.group(1)}/app.bsky.feed.post/{m.group(2)}', safe='')
    data = _json(f'https://public.api.bsky.app/xrpc/app.bsky.feed.getPostThread?uri={uri}&depth=3&parentHeight=0', opener)
    out = []

    def walk(node):
        if not isinstance(node, dict):
            return
        text = ((node.get('post') or {}).get('record') or {}).get('text')
        if text and text.strip():
            out.append(' '.join(text.split()))
        for r in node.get('replies') or []:
            walk(r)
    walk(data.get('thread'))
    return parts.hostname, out


def _mastodon(parts, opener):
    m = re.match(r'/@[^/]+/(\d{6,25})$', parts.path) or re.match(r'/users/[^/]+/statuses/(\d{6,25})$', parts.path)
    if not m:
        return None
    base = f'https://{parts.netloc}/api/v1/statuses/{m.group(1)}'
    first = _json(base, opener)
    if not isinstance(first, dict) or 'content' not in first:
        return None
    out = [_clean(first.get('content'))]
    ctx = _json(base + '/context', opener)
    out += [_clean(x.get('content')) for x in (ctx.get('descendants') or []) if isinstance(x, dict)]
    return parts.hostname, out


def _discourse(parts, opener):
    m = re.match(r'/t/(?:[^/]+/)?(\d+)(?:/\d+)?/?$', parts.path)
    if not m:
        return None
    try:
        data = _json(f'https://{parts.netloc}/t/{m.group(1)}.json', opener)
    except LinkError:
        return None                                                # not a Discourse forum: read the page as usual
    posts = ((data.get('post_stream') or {}).get('posts')) if isinstance(data, dict) else None
    if not posts:
        return None
    return parts.hostname, [_clean(p.get('cooked')) for p in posts if isinstance(p, dict)]


ADAPTERS = (_app_store, _bluesky, _mastodon, _discourse)


def fetch_lines(url, opener=None):
    """(host, lines) for a public page. Raises LinkError. Sites that publish their comments or reviews as open data (App Store, Bluesky,
    Mastodon, Discourse) are read from that data, because their pages build the comments with scripts. Every address still goes
    through the same public-address checks."""
    parts, _ = check_url(url)
    for adapter in ADAPTERS:
        found = adapter(parts, opener)
        if found:
            host, lines = found
            lines = [x for x in lines if x]
            if not lines:
                raise LinkError('no messages were found there')
            return host, lines
    markup, plain = fetch_html(url, opener)
    host = urllib.parse.urlsplit(url).hostname or 'link'
    lines = page_text(markup, plain)
    if not lines:
        raise LinkError('no readable text was found on that page (a page that needs a login or builds itself with scripts cannot be read)')
    return host, lines
