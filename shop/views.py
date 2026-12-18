import base64
import json
from collections import defaultdict
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from .models import CartItem
from .scraper import extract_metadata, fetch_html
from .serializers import CartPayloadSerializer

MARKETS = [
    {'name': 'Amazon', 'url': 'https://www.amazon.com', 'color': 'from-amber-400 to-orange-500', 'tag': 'Everything store'},
    {'name': 'SHEIN', 'url': 'https://www.shein.com', 'color': 'from-neutral-800 to-neutral-950', 'tag': 'Fashion & lifestyle'},
    {'name': 'iHerb', 'url': 'https://www.iherb.com', 'color': 'from-emerald-400 to-green-600', 'tag': 'Health & wellness'},
    {'name': 'YesStyle', 'url': 'https://www.yesstyle.com', 'color': 'from-pink-400 to-rose-600', 'tag': 'K/J-beauty & fashion'},
]


def _session_key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def cart_count(request):
    key = request.session.session_key
    n = CartItem.objects.filter(session_key=key).aggregate(n=Sum('quantity'))['n'] if key else 0
    return {'cart_count': n or 0}


def _bookmarklet(request):
    js = (settings.BASE_DIR / 'shop/static/shop/bookmarklet.js').read_text(encoding='utf-8')
    js = js.replace('__ORIGIN__', request.build_absolute_uri('/').rstrip('/'))
    return 'javascript:' + quote(' '.join(line.strip() for line in js.splitlines() if line.strip()), safe="()'*!~")


def marketplace(request):
    return render(request, 'shop/marketplace.html', {'markets': MARKETS, 'bookmarklet': _bookmarklet(request)})


def cart(request):
    items = list(CartItem.objects.filter(session_key=_session_key(request)))
    totals = defaultdict(int)
    for i in items:
        if i.line_total is not None:
            totals[i.currency] += i.line_total
    return render(request, 'shop/cart.html', {'items': items, 'totals': dict(totals)})


@require_POST
def api_cart_add(request):
    try:
        data = json.loads(request.body or b'{}')
    except ValueError:
        return JsonResponse({'errors': {'body': 'Invalid JSON.'}}, status=400)
    ser = CartPayloadSerializer(data)
    if not ser.is_valid():
        return JsonResponse({'errors': ser.errors}, status=400)
    item, created = ser.save(_session_key(request))
    return JsonResponse({
        'message': 'Item added to 1Click Cart!', 'created': created, 'item': item.as_dict(),
        'cart_url': reverse('cart'), 'cart_count': cart_count(request)['cart_count'],
    }, status=201 if created else 200)


@require_GET
def bookmarklet_add(request):
    """Popup target for the on-page + button (GET so the first-party session cookie is sent)."""
    try:
        raw = request.GET.get('d', '')
        data = json.loads(base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4)))
    except ValueError:
        data = None
    ser = CartPayloadSerializer(data)
    ok = ser.is_valid()
    item = ser.save(_session_key(request))[0] if ok else None
    return render(request, 'shop/added.html', {'ok': ok, 'item': item, 'errors': ser.errors},
                  status=200 if ok else 400)


@require_POST
def cart_update(request, pk):
    item = get_object_or_404(CartItem, pk=pk, session_key=_session_key(request))
    action = request.POST.get('action')
    if action == 'inc':
        item.quantity = min(item.quantity + 1, 99)
    elif action == 'dec':
        item.quantity -= 1
    elif action == 'remove':
        item.quantity = 0
    if item.quantity <= 0:
        item.delete()
        messages.info(request, 'Item removed from your cart.')
    else:
        item.save(update_fields=['quantity'])
    return redirect('cart')


@require_POST
def cart_add_link(request):
    """'Add to cart' form: paste a product link; metadata is fetched server-side, manual fields override."""
    f = request.POST
    url = f.get('source_url', '').strip()
    meta = extract_metadata(fetch_html(url), url) if not (f.get('title') and f.get('price')) else {}
    data = {k: f.get(k) or meta.get(k) for k in ('title', 'price', 'image_url', 'currency')}
    data.update(source_url=url, price_text=f.get('price'))
    data['price'] = f.get('price') or meta.get('price')
    ser = CartPayloadSerializer(data)
    if not ser.is_valid():
        messages.error(request, 'Could not add that link. ' + ' '.join(ser.errors.values()) + ' Try filling in the title manually.')
        return redirect('marketplace')
    item, created = ser.save(_session_key(request))
    messages.success(request, 'Item added to 1Click Cart!' + ('' if item.price is not None else ' (price not found)'))
    return redirect('cart')
