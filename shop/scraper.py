"""Server-side fallback handlers for product metadata (price parsing, platform detection, HTML meta parsing)."""
import json
import re
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from urllib.parse import urlparse

PLATFORMS = {'amazon': 'Amazon', 'shein': 'SHEIN', 'iherb': 'iHerb', 'yesstyle': 'YesStyle'}
CURRENCY_SYMBOLS = {'$': 'USD', '€': 'EUR', '£': 'GBP'}
CURRENCY_CODES = ('USD', 'AED', 'SAR', 'EUR', 'GBP', 'KWD', 'QAR', 'BHD', 'OMR', 'EGP')
_CODES = '|'.join(CURRENCY_CODES)
_NUM = r'\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?'
PRICE_RE = re.compile(
    rf'(?:(?P<c1>{_CODES}|[$€£])\s*(?P<n1>{_NUM}))|(?:(?P<n2>{_NUM})\s*(?P<c2>{_CODES}))', re.I)


def detect_platform(url):
    host = (urlparse(url or '').hostname or '').lower()
    for key, name in PLATFORMS.items():
        if key in host:
            return name
    return 'Other'


def parse_price(value):
    """Return (Decimal|None, currency|None) from a number or text like '$1,299.50' or 'AED 49'."""
    if value is None or value == '':
        return None, None
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return _to_decimal(value), None
    m = PRICE_RE.search(str(value))
    if m:
        cur = m.group('c1') or m.group('c2')
        cur = CURRENCY_SYMBOLS.get(cur) or cur.upper()
        return _to_decimal(m.group('n1') or m.group('n2')), cur
    return _to_decimal(str(value)), None


def _to_decimal(value):
    try:
        d = Decimal(str(value).replace(',', '').strip())
    except (InvalidOperation, ValueError):
        return None
    return d.quantize(Decimal('0.01')) if d.is_finite() and d >= 0 else None


class _MetaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta, self.ld, self.title, self._in_title, self._in_ld = {}, [], '', False, False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'meta' and a.get('content'):
            key = a.get('property') or a.get('name') or a.get('itemprop')
            if key:
                self.meta.setdefault(key.lower(), a['content'])
        elif tag == 'title':
            self._in_title = True
        elif tag == 'script' and a.get('type') == 'application/ld+json':
            self._in_ld = True
            self.ld.append('')

    def handle_endtag(self, tag):
        self._in_title = self._in_title and tag != 'title'
        self._in_ld = self._in_ld and tag != 'script'

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._in_ld:
            self.ld[-1] += data


def _ld_offer(blocks):
    for raw in blocks:
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for node in data if isinstance(data, list) else [data]:
            if isinstance(node, dict) and 'Product' in str(node.get('@type')):
                offers = node.get('offers')
                offers = offers[0] if isinstance(offers, list) and offers else offers
                img = node.get('image')
                img = img[0] if isinstance(img, list) and img else img
                o = offers if isinstance(offers, dict) else {}
                return {'title': node.get('name'), 'image': img if isinstance(img, str) else None,
                        'price': o.get('price') or o.get('lowPrice'), 'currency': o.get('priceCurrency')}
    return {}


def extract_metadata(html, url=''):
    """Fallback extraction: OpenGraph -> Twitter card -> JSON-LD -> <title>/text regex."""
    p = _MetaParser()
    p.feed(html or '')
    m, ld = p.meta, _ld_offer(p.ld)
    title = m.get('og:title') or m.get('twitter:title') or ld.get('title') or p.title.strip()
    image = m.get('og:image') or m.get('twitter:image') or ld.get('image') or ''
    raw = (m.get('og:price:amount') or m.get('product:price:amount') or m.get('price')
           or ld.get('price'))
    currency = (m.get('og:price:currency') or m.get('product:price:currency')
                or m.get('pricecurrency') or ld.get('currency'))
    price, text_cur = parse_price(raw)
    if price is None:
        price, text_cur = parse_price(re.sub(r'<[^>]+>', ' ', html or ''))
    return {'title': title, 'price': price, 'currency': (currency or text_cur or 'USD').upper(),
            'image_url': image, 'source_url': url, 'source_platform': detect_platform(url)}


def fetch_html(url, timeout=6, limit=1_500_000):
    """Fetch a public page for metadata extraction; returns '' on any failure or non-public host."""
    import ipaddress
    import socket
    from urllib.request import Request, urlopen
    p = urlparse(url or '')
    if p.scheme not in ('http', 'https') or not p.hostname:
        return ''
    try:
        for info in socket.getaddrinfo(p.hostname, None):
            if not ipaddress.ip_address(info[4][0]).is_global:
                return ''
        req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; 1ClickCart/1.0)', 'Accept-Language': 'en'})
        with urlopen(req, timeout=timeout) as r:
            return r.read(limit).decode(r.headers.get_content_charset() or 'utf-8', 'replace')
    except (OSError, ValueError):
        return ''
