import base64
import json
from decimal import Decimal

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .models import CartItem
from .scraper import detect_platform, extract_metadata, parse_price
from .serializers import CartPayloadSerializer

GOOD = {'title': 'Widget', 'price': 29.99, 'currency': 'USD', 'image_url': 'https://img.x.com/a.jpg',
        'source_url': 'https://www.amazon.com/dp/EXAMPLE'}


class ScraperTests(SimpleTestCase):
    def test_parse_price_variants(self):
        self.assertEqual(parse_price('$1,299.50'), (Decimal('1299.50'), 'USD'))
        self.assertEqual(parse_price('AED 49'), (Decimal('49.00'), 'AED'))
        self.assertEqual(parse_price('12.5 SAR'), (Decimal('12.50'), 'SAR'))
        self.assertEqual(parse_price(29.99), (Decimal('29.99'), None))
        self.assertEqual(parse_price('free'), (None, None))
        self.assertEqual(parse_price(''), (None, None))

    def test_detect_platform(self):
        self.assertEqual(detect_platform('https://www.amazon.com/x'), 'Amazon')
        self.assertEqual(detect_platform('https://ar.shein.com/x'), 'SHEIN')
        self.assertEqual(detect_platform('https://www.iherb.com/x'), 'iHerb')
        self.assertEqual(detect_platform('https://www.yesstyle.com/x'), 'YesStyle')
        self.assertEqual(detect_platform('https://example.com'), 'Other')

    def test_extract_opengraph(self):
        html = ('<meta property="og:title" content="OG"><meta property="og:image" content="https://i/x.jpg">'
                '<meta property="og:price:amount" content="19.99"><meta property="og:price:currency" content="AED">')
        r = extract_metadata(html, 'https://www.iherb.com/p/1')
        self.assertEqual((r['title'], r['price'], r['currency'], r['source_platform']),
                         ('OG', Decimal('19.99'), 'AED', 'iHerb'))

    def test_extract_falls_back_to_twitter_title_and_text_price(self):
        html = '<title>T</title><meta name="twitter:title" content="TW"><meta name="twitter:image" content="https://i/t.jpg"><p>Now only $5.00</p>'
        r = extract_metadata(html, 'https://www.shein.com/p')
        self.assertEqual((r['title'], r['image_url'], r['price'], r['currency']), ('TW', 'https://i/t.jpg', Decimal('5.00'), 'USD'))

    def test_extract_falls_back_to_json_ld_and_document_title(self):
        ld = '{"@type":"Product","name":"LD","image":["https://i/l.jpg"],"offers":{"price":"7.5","priceCurrency":"SAR"}}'
        r = extract_metadata(f'<script type="application/ld+json">{ld}</script>', 'https://x.com')
        self.assertEqual((r['title'], r['price'], r['currency']), ('LD', Decimal('7.50'), 'SAR'))
        r = extract_metadata('<title> Plain </title>', 'https://x.com')
        self.assertEqual((r['title'], r['price']), ('Plain', None))


class SerializerTests(SimpleTestCase):
    def test_valid_payload(self):
        s = CartPayloadSerializer(GOOD)
        self.assertTrue(s.is_valid())
        self.assertEqual(s.validated_data['price'], Decimal('29.99'))
        self.assertEqual(s.validated_data['source_platform'], 'Amazon')

    def test_price_text_fallback_and_currency_inference(self):
        s = CartPayloadSerializer({**GOOD, 'price': None, 'currency': '', 'price_text': 'AED 1,000'})
        self.assertTrue(s.is_valid())
        self.assertEqual((s.validated_data['price'], s.validated_data['currency']), (Decimal('1000.00'), 'AED'))

    def test_missing_price_allowed(self):
        s = CartPayloadSerializer({**GOOD, 'price': None})
        self.assertTrue(s.is_valid())
        self.assertIsNone(s.validated_data['price'])

    def test_rejects_bad_input(self):
        self.assertFalse(CartPayloadSerializer({**GOOD, 'title': ' '}).is_valid())
        self.assertFalse(CartPayloadSerializer({**GOOD, 'source_url': 'javascript:alert(1)'}).is_valid())
        self.assertFalse(CartPayloadSerializer(None).is_valid())

    def test_bad_image_dropped(self):
        s = CartPayloadSerializer({**GOOD, 'image_url': 'javascript:x'})
        self.assertTrue(s.is_valid())
        self.assertEqual(s.validated_data['image_url'], '')


class CartFlowTests(TestCase):
    def post(self, data):
        return self.client.post(reverse('api_cart_add'), json.dumps(data), content_type='application/json')

    def test_api_add_creates_item_with_quantity_one(self):
        r = self.post(GOOD)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()['message'], 'Item added to 1Click Cart!')
        self.assertEqual(CartItem.objects.get().quantity, 1)

    def test_duplicate_increments_quantity(self):
        self.post(GOOD)
        self.assertEqual(self.post(GOOD).status_code, 200)
        self.assertEqual(CartItem.objects.get().quantity, 2)

    def test_api_invalid(self):
        self.assertEqual(self.post({'title': ''}).status_code, 400)
        r = self.client.post(reverse('api_cart_add'), 'nope', content_type='application/json')
        self.assertEqual(r.status_code, 400)

    def test_bookmarklet_popup_and_cart_page(self):
        d = base64.urlsafe_b64encode(json.dumps({**GOOD, 'price': None, 'price_text': '$10.00'}).encode()).decode().rstrip('=')
        r = self.client.get(reverse('bookmarklet_add'), {'d': d})
        self.assertContains(r, 'Item added to 1Click Cart!')
        page = self.client.get(reverse('cart'))
        self.assertContains(page, 'Widget')
        self.assertContains(page, 'Amazon')
        self.assertContains(page, 'USD 10.00')

    def test_bookmarklet_bad_payload(self):
        self.assertEqual(self.client.get(reverse('bookmarklet_add'), {'d': '!!'}).status_code, 400)

    def test_cart_isolated_per_session_and_quantity_controls(self):
        self.post(GOOD)
        item = CartItem.objects.get()
        url = reverse('cart_update', args=[item.pk])
        self.client.post(url, {'action': 'inc'})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)
        self.client.post(url, {'action': 'dec'})
        self.client.post(url, {'action': 'dec'})
        self.assertFalse(CartItem.objects.exists())
        self.post(GOOD)
        other = self.client_class()
        self.assertEqual(other.post(reverse('cart_update', args=[CartItem.objects.get().pk]), {'action': 'remove'}).status_code, 404)


class AddLinkTests(TestCase):
    def test_manual_fields_add_without_network(self):
        r = self.client.post(reverse('cart_add_link'), {
            'source_url': 'https://www.iherb.com/pr/x/1', 'title': 'Vitamin C', 'price': '$12.00'})
        self.assertRedirects(r, reverse('cart'))
        item = CartItem.objects.get()
        self.assertEqual((item.title, item.price, item.source_platform, item.quantity), ('Vitamin C', Decimal('12.00'), 'iHerb', 1))

    def test_unfetchable_link_without_title_is_rejected(self):
        r = self.client.post(reverse('cart_add_link'), {'source_url': 'http://127.0.0.1/x'})
        self.assertRedirects(r, reverse('marketplace'))
        self.assertFalse(CartItem.objects.exists())
