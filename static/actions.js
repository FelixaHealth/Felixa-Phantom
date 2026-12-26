// One set of action icons for the whole app. An element marked data-act="<kind>" shows only its icon (the kinds are the PATHS below: x closes or cancels, the minus
// removes or deletes, the plus adds, run starts an analysis, and so on). The old words stay as the tooltip, as the aria-label and as hidden text for screen readers.
// Elements the page builds later are upgraded as they appear, and a button whose words a script rewrites is drawn again with the new words.
(() => {
  const PATHS = {"help": "<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M9.6 9.4a2.5 2.5 0 1 1 3.6 2.2c-.8.4-1.2 1-1.2 1.8\"/><path d=\"M12 17h.01\"/>", "ticket": "<path d=\"M3 6h18v4a2 2 0 0 0 0 4v4H3v-4a2 2 0 0 0 0-4z\"/><path d=\"M9 12h.01\"/><path d=\"M15 12h.01\"/>", "hide": "<path d=\"M3 3l18 18\"/><path d=\"M10.6 5.1A11 11 0 0 1 12 5c6 0 10 7 10 7a18 18 0 0 1-3 3.8\"/><path d=\"M6.6 6.6A18 18 0 0 0 2 12s4 7 10 7a10 10 0 0 0 4-.8\"/><path d=\"M9.9 9.9a3 3 0 0 0 4.2 4.2\"/>", "x": "<path d=\"M18 6 6 18\" /> <path d=\"m6 6 12 12\" />", "minus": "<path d=\"M5 12h14\" />", "plus": "<path d=\"M5 12h14\" /> <path d=\"M12 5v14\" />", "pencil": "<path d=\"M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z\" /> <path d=\"m15 5 4 4\" />", "folder": "<path d=\"M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z\" />", "run": "<path d=\"M7 4.5 19 12 7 19.5z\"/>", "next": "<path d=\"M5 12h14\"/><path d=\"m13 6 6 6-6 6\"/>", "back": "<path d=\"M19 12H5\"/><path d=\"m11 6-6 6 6 6\"/>", "check": "<path d=\"M20 6 9 17l-5-5\"/>", "save": "<path d=\"M5 3h11l5 5v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z\"/><path d=\"M7 3v5h8\"/><path d=\"M7 21v-7h10v7\"/>", "chart": "<path d=\"M5 20V11\"/><path d=\"M12 20V4\"/><path d=\"M19 20v-6\"/>", "report": "<path d=\"M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z\"/><path d=\"M14 3v5h5\"/><path d=\"M9 13h6\"/><path d=\"M9 17h6\"/>", "download": "<path d=\"M12 4v12\"/><path d=\"m7 11 5 5 5-5\"/><path d=\"M5 20h14\"/>", "upload": "<path d=\"M12 16V4\"/><path d=\"M7 9l5-5 5 5\"/><path d=\"M5 20h14\"/>", "table": "<path d=\"M4 5h16v14H4z\"/><path d=\"M4 10h16\"/><path d=\"M10 5v14\"/>", "trend": "<path d=\"M3 17l6-6 4 4 8-8\"/><path d=\"M15 7h6v6\"/>", "eye": "<path d=\"M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z\"/><circle cx=\"12\" cy=\"12\" r=\"3\"/>", "alert": "<path d=\"M12 3l10 18H2L12 3z\"/><path d=\"M12 10v5\"/><path d=\"M12 18h.01\"/>", "send": "<path d=\"m22 2-7 20-4-9-9-4z\"/><path d=\"M22 2 11 13\"/>", "link": "<path d=\"M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1\"/><path d=\"M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1\"/>", "copy": "<path d=\"M9 9h11v11H9z\"/><path d=\"M5 15H4V4h11v1\"/>", "mail": "<path d=\"M3 6h18v12H3z\"/><path d=\"m3 7 9 6 9-6\"/>", "refresh": "<path d=\"M20 11a8 8 0 0 0-14-4.5L4 9\"/><path d=\"M4 4v5h5\"/><path d=\"M4 13a8 8 0 0 0 14 4.5L20 15\"/><path d=\"M20 20v-5h-5\"/>", "plug": "<path d=\"M9 3v5\"/><path d=\"M15 3v5\"/><path d=\"M6 8h12v3a6 6 0 0 1-12 0z\"/><path d=\"M12 17v4\"/>", "read": "<path d=\"M12 6a7 7 0 0 0-9-1v13a7 7 0 0 1 9 1 7 7 0 0 1 9-1V5a7 7 0 0 0-9 1z\"/><path d=\"M12 6v13\"/>", "chat": "<path d=\"M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z\"/>", "mic": "<path d=\"M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0z\"/><path d=\"M5 11a7 7 0 0 0 14 0\"/><path d=\"M12 18v3\"/>", "grid": "<path d=\"M4 4h6v6H4z\"/><path d=\"M14 4h6v6h-6z\"/><path d=\"M4 14h6v6H4z\"/><path d=\"M14 14h6v6h-6z\"/>", "paste": "<path d=\"M9 4h6v3H9z\"/><path d=\"M9 5H6v16h12V5h-3\"/><path d=\"M9 12h6\"/><path d=\"M9 16h6\"/>", "login": "<path d=\"M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4\"/><path d=\"m10 17 5-5-5-5\"/><path d=\"M15 12H3\"/>", "logout": "<path d=\"M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4\"/><path d=\"m16 17 5-5-5-5\"/><path d=\"M21 12H9\"/>", "lock": "<path d=\"M5 11h14v9H5z\"/><path d=\"M8 11V8a4 4 0 0 1 8 0v3\"/>", "unlock": "<path d=\"M5 11h14v9H5z\"/><path d=\"M8 11V8a4 4 0 0 1 7.5-2\"/>", "key": "<circle cx=\"8\" cy=\"15\" r=\"4\"/><path d=\"m11 12 9-9\"/><path d=\"m16 7 3 3\"/>", "home": "<path d=\"M3 11l9-8 9 8\"/><path d=\"M5 10v10h14V10\"/>", "spark": "<path d=\"M12 3l2.2 5.8L20 11l-5.8 2.2L12 19l-2.2-5.8L4 11l5.8-2.2z\"/>", "clock": "<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M12 7v5l3.5 2\"/>", "gear": "<circle cx=\"12\" cy=\"12\" r=\"3\"/><path d=\"M12 2v3\"/><path d=\"M12 19v3\"/><path d=\"M2 12h3\"/><path d=\"M19 12h3\"/><path d=\"m4.9 4.9 2.1 2.1\"/><path d=\"m17 17 2.1 2.1\"/><path d=\"m4.9 19.1 2.1-2.1\"/><path d=\"m17 7 2.1-2.1\"/><circle cx=\"12\" cy=\"12\" r=\"7\"/>", "collapse": "<path d=\"m7 20 5-5 5 5\"/><path d=\"m7 4 5 5 5-5\"/>", "expand": "<path d=\"m7 15 5 5 5-5\"/><path d=\"m7 9 5-5 5 5\"/>", "install": "<path d=\"M7 2h10a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1z\"/><path d=\"M12 7v7\"/><path d=\"m9 11 3 3 3-3\"/><path d=\"M11 19h2\"/>", "request": "<path d=\"M4 4h16v12H9l-5 4z\"/><path d=\"M8 8.5h8\"/><path d=\"M8 12h5\"/>", "shield": "<path d=\"M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z\"/><path d=\"m9 12 2 2 4-4\"/>", "member": "<circle cx=\"9\" cy=\"8\" r=\"4\"/><path d=\"M2 21a7 7 0 0 1 14 0\"/><path d=\"M19 8v6\"/><path d=\"M16 11h6\"/>"};
  const esc = (t) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  const svg = (k) => '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' + PATHS[k] + '</svg>';
  const wording = (el) => (el.getAttribute('aria-label') || el.getAttribute('title') || el.textContent || '').replace(/[\u2212+\u00d7\u2190\u2192\u2197]/g, ' ').replace(/\s+/g, ' ').trim();
  function upgrade(el) {
    if (!el || el.nodeType !== 1 || el.getAttribute('data-act-done')) return;
    const kind = el.getAttribute('data-act');
    if (!PATHS[kind]) return;
    const words = wording(el);
    el.setAttribute('data-act-done', '1');
    el.classList.add('ia', 'ia-' + kind);
    const fields = el.querySelectorAll(':scope > input');                 // a label that holds a file input keeps it
    el.innerHTML = svg(kind) + '<span class="sr-only">' + esc(words) + '</span>';
    fields.forEach((f) => el.appendChild(f));
    if (words && !el.getAttribute('title')) el.setAttribute('title', words);
    if (words && !el.getAttribute('aria-label')) el.setAttribute('aria-label', words);
  }
  const all = (root) => { if (root.matches && root.matches('[data-act]')) upgrade(root); if (root.querySelectorAll) root.querySelectorAll('[data-act]').forEach(upgrade); };
  all(document);
  // a script wrote new words into an icon button: they become its name, and the icon is drawn again
  function relabel(el) {
    if (el.nodeType !== 1 || !el.hasAttribute('data-act-done') || el.querySelector(':scope > svg.ic')) return;
    const words = el.textContent.replace(/\s+/g, ' ').trim();
    if (words) { el.setAttribute('aria-label', words); el.setAttribute('title', words); }
    el.removeAttribute('data-act-done');
    upgrade(el);
  }
  new MutationObserver((list) => list.forEach((m) => {
    if (m.type === 'attributes') { relabel(m.target); m.target.removeAttribute('data-act-done'); upgrade(m.target); return; }
    relabel(m.target);
    m.addedNodes.forEach((n) => { if (n.nodeType === 1) all(n); });
  })).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-act'] });
  window.PhantomActions = { upgrade, icon: svg };
})();
