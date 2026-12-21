// One set of action icons for the whole app. An element marked data-act="x|minus|plus|pencil|folder" shows only its icon: x closes or cancels, the minus removes
// or deletes, the plus adds, the small pencil edits or renames, the folder opens a folder. The old words stay as the tooltip, as the aria-label and as hidden text
// for screen readers. Elements the page builds later are upgraded as they appear. Words that must be read before a risky action simply carry no data-act.
(() => {
  const PATHS = {"x": "<path d=\"M18 6 6 18\" /> <path d=\"m6 6 12 12\" />", "minus": "<path d=\"M5 12h14\" />", "plus": "<path d=\"M5 12h14\" /> <path d=\"M12 5v14\" />", "pencil": "<path d=\"M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z\" /> <path d=\"m15 5 4 4\" />", "folder": "<path d=\"M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z\" />"};
  const esc = (t) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  const svg = (k) => '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' + PATHS[k] + '</svg>';
  const wording = (el) => (el.getAttribute('aria-label') || el.getAttribute('title') || el.textContent || '').replace(/[\u2212+\u00d7]/g, ' ').replace(/\s+/g, ' ').trim();
  function upgrade(el) {
    if (!el || el.nodeType !== 1 || el.getAttribute('data-act-done')) return;
    const kind = el.getAttribute('data-act');
    if (!PATHS[kind]) return;
    const words = wording(el);
    el.setAttribute('data-act-done', '1');
    el.classList.add('ia', 'ia-' + kind);
    el.innerHTML = svg(kind) + '<span class="sr-only">' + esc(words) + '</span>';
    if (words && !el.getAttribute('title')) el.setAttribute('title', words);
    if (words && !el.getAttribute('aria-label')) el.setAttribute('aria-label', words);
  }
  const all = (root) => { if (root.matches && root.matches('[data-act]')) upgrade(root); if (root.querySelectorAll) root.querySelectorAll('[data-act]').forEach(upgrade); };
  all(document);
  new MutationObserver((list) => list.forEach((m) => {
    if (m.type === 'attributes') { m.target.removeAttribute('data-act-done'); upgrade(m.target); return; }
    m.addedNodes.forEach((n) => { if (n.nodeType === 1) all(n); });
  })).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-act'] });
  window.PhantomActions = { upgrade, icon: svg };
})();
