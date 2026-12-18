(function () {
  if (window.top !== window || document.getElementById('oneclick-fab')) return;
  const meta = (n) => document.querySelector(`meta[property="${n}"],meta[name="${n}"],meta[itemprop="${n}"]`)?.content || '';
  const text = (sel) => {
    const e = document.querySelector(sel);
    return e ? (e.getAttribute('content') || e.textContent || '').trim() : '';
  };
  function ld() {
    let out = {};
    document.querySelectorAll('script[type="application/ld+json"]').forEach((s) => {
      try {
        const d = JSON.parse(s.textContent);
        (Array.isArray(d) ? d : [d]).forEach((n) => {
          if (n && /Product/.test(String(n['@type'])) && !out.name) {
            const o = (Array.isArray(n.offers) ? n.offers[0] : n.offers) || {};
            out = { name: n.name, image: [].concat(n.image || [])[0], price: o.price || o.lowPrice, currency: o.priceCurrency };
          }
        });
      } catch (e) {}
    });
    return out;
  }
  function extract() {
    const l = ld();
    let price = meta('og:price:amount') || meta('product:price:amount') || l.price || meta('price') ||
      text('.a-price .a-offscreen, #priceblock_ourprice, #priceblock_dealprice, [itemprop="price"], [class*="price"]');
    if (!price) {
      const m = (document.body.innerText || '').match(/(?:USD|AED|SAR|[$€£])\s?\d[\d,]*(?:\.\d{1,2})?/);
      price = m ? m[0] : '';
    }
    return {
      title: meta('og:title') || meta('twitter:title') || l.name || document.title,
      price_text: String(price),
      currency: meta('og:price:currency') || meta('product:price:currency') || l.currency || '',
      image_url: meta('og:image') || meta('twitter:image') || l.image || '',
      source_url: location.href,
    };
  }
  const b = document.createElement('button');
  b.id = 'oneclick-fab';
  b.type = 'button';
  b.title = 'Add to 1Click Cart';
  b.setAttribute('aria-label', 'Add to 1Click Cart');
  b.textContent = '+';
  b.style.cssText = 'position:fixed;right:16px;bottom:calc(16px + env(safe-area-inset-bottom,0px));width:56px;height:56px;' +
    'border-radius:9999px;border:0;background:linear-gradient(135deg,#6366f1,#d946ef);color:#fff;font:700 32px/56px system-ui,sans-serif;' +
    'text-align:center;padding:0;cursor:pointer;z-index:2147483647;box-shadow:0 10px 25px rgba(79,70,229,.5)';
  b.addEventListener('click', (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    chrome.storage.sync.get({ origin: 'http://127.0.0.1:8000' }, ({ origin }) => {
      const d = btoa(unescape(encodeURIComponent(JSON.stringify(extract())))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
      window.open(`${origin}/bookmarklet/add/?d=${d}`, 'oneclick_cart', 'width=420,height=560');
    });
  });
  document.documentElement.appendChild(b);
})();
