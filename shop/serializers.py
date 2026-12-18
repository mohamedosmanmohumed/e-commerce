from urllib.parse import urlparse

from .scraper import CURRENCY_CODES, detect_platform, parse_price


class PayloadError(ValueError):
    def __init__(self, errors):
        super().__init__(errors)
        self.errors = errors


def _http_url(value):
    p = urlparse(value or '')
    return p.scheme in ('http', 'https') and bool(p.hostname)


class CartPayloadSerializer:
    """Validates/normalises the payload sent by the + button.

    Accepts `price` (number or text) and optional `price_text` as fallback.
    """

    def __init__(self, data):
        self.data = data if isinstance(data, dict) else {}
        self.errors, self.validated_data = {}, None

    def is_valid(self):
        d, errors = self.data, {}
        title = str(d.get('title') or '').strip()[:300]
        source_url = str(d.get('source_url') or '').strip()
        image_url = str(d.get('image_url') or '').strip()
        if not title:
            errors['title'] = 'Title is required.'
        if not _http_url(source_url) or len(source_url) > 2000:
            errors['source_url'] = 'A valid http(s) source_url is required.'
        if image_url and (not _http_url(image_url) or len(image_url) > 2000):
            image_url = ''
        price, cur = parse_price(d.get('price'))
        if price is None:
            price, cur = parse_price(d.get('price_text'))
        currency = str(d.get('currency') or cur or 'USD').strip().upper()
        if currency not in CURRENCY_CODES:
            currency = cur if cur in CURRENCY_CODES else 'USD'
        self.errors = errors
        if errors:
            return False
        self.validated_data = {
            'title': title, 'price': price, 'currency': currency, 'image_url': image_url,
            'source_url': source_url, 'source_platform': detect_platform(source_url),
        }
        return True

    def save(self, session_key):
        from .models import CartItem
        if self.validated_data is None and not self.is_valid():
            raise PayloadError(self.errors)
        item, created = CartItem.objects.get_or_create(
            session_key=session_key, source_url=self.validated_data['source_url'],
            defaults=self.validated_data)
        if not created:
            item.quantity += 1
            item.save(update_fields=['quantity'])
        return item, created
