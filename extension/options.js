const input = document.getElementById('origin');
chrome.storage.sync.get({ origin: 'http://127.0.0.1:8000' }, (v) => (input.value = v.origin));
document.getElementById('save').onclick = () => {
  chrome.storage.sync.set({ origin: input.value.trim().replace(/\/+$/, '') }, () => (document.getElementById('ok').textContent = 'Saved'));
};
