// Two kinds of file are opened here, on the person's own device, before anything is sent: a copy of the Apple Messages database (chat.db) and screenshots of a chat.
// The file box they were chosen in is emptied at once, so neither is ever uploaded. What goes to the app instead is a small JSON file: the messages of the one chat
// the person picked, or the lines of words found in the pictures. It goes up the same way as any other file.
(() => {
  const tag = document.currentScript;
  const base = new URL('.', tag.src);                       // <base>/static/, so it also works behind the website, where the app lives under /phantom/app
  const limit = Number(tag.dataset.maxUnits) || 5000;
  const MAX_PICTURES = 60, MAX_DB_BYTES = 1.5e9;
  const DB = /\.(db|sqlite|sqlite3)$/i, WAL = /\.(db|sqlite|sqlite3)-wal$/i, SHM = /\.(db|sqlite|sqlite3)-shm$/i;
  const PICTURE = /\.(png|jpe?g|webp|gif|bmp|heic|heif|tiff?)$/i;
  const isPicture = (f) => PICTURE.test(f.name) || (/^image\//.test(f.type || '') && !/svg/.test(f.type));
  const fail = (message) => { const e = new Error(message); e.plain = true; return e; };
  const count = (n, word) => `${n.toLocaleString('en-US')} ${word}${n === 1 ? '' : 's'}`;

  const loaded = new Map();
  const load = (name) => {
    if (!loaded.has(name)) loaded.set(name, new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = new URL(name, base).href + tag.src.slice(tag.src.indexOf('?') < 0 ? tag.src.length : tag.src.indexOf('?'));
      s.onload = resolve;
      s.onerror = () => { loaded.delete(name); s.remove(); reject(fail('This page could not load what it needs. Check the connection and try again.')); };
      document.head.appendChild(s);
    }));
    return loaded.get(name);
  };

  // ---- screenshots -------------------------------------------------------------
  async function picture(file) {
    let bitmap;
    try { bitmap = await createImageBitmap(file); } catch (e) { throw fail(`${file.name} cannot be opened in this browser. Save it as PNG or JPG and add it again.`); }
    // small pictures are read better enlarged; very large ones are held to what a phone browser can draw
    const k = Math.min(3, Math.max(1, 1000 / bitmap.width), Math.sqrt(16e6 / (bitmap.width * bitmap.height)), 30000 / bitmap.height);
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * k));
    canvas.height = Math.max(1, Math.round(bitmap.height * k));
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.fillStyle = '#fff'; context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    if (bitmap.close) bitmap.close();
    const image = context.getImageData(0, 0, canvas.width, canvas.height);
    window.PhantomFlatten(image.data, canvas.width, canvas.height);      // dark words on white, whatever the bubble behind them was (flatten.js)
    context.putImageData(image, 0, 0);
    return canvas;
  }

  async function screenshots(files, language, say) {
    if (files.length > MAX_PICTURES) throw fail(`Add at most ${MAX_PICTURES} pictures at a time.`);
    files.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));      // screenshots are named in the order they were taken
    say('Getting ready. The first time, this downloads a few MB.');
    await Promise.all([load('ocr/tesseract.min.js'), load('flatten.js')]);
    let worker;
    const pages = [];
    try {
      worker = await window.Tesseract.createWorker(language, 1, {
        workerPath: new URL('ocr/worker.min.js', base).href, corePath: new URL('ocr/tesseract-core-simd-lstm.wasm.js', base).href,
        langPath: new URL('../text-data', base).href, workerBlobURL: false,
      });
      await worker.setParameters({ tessedit_pageseg_mode: '11' });      // words wherever they stand: a chat is not a page of columns
      for (let i = 0; i < files.length; i++) {
        say(`Reading picture ${i + 1} of ${files.length}. Keep this page open.`);
        const canvas = await picture(files[i]);
        const { data } = await worker.recognize(canvas, {}, { blocks: true });
        const lines = [];
        for (const block of data.blocks || []) for (const paragraph of block.paragraphs) for (const line of paragraph.lines) {
          const words = line.words.filter((w) => w.text.trim()).map((w) => [w.text, Math.round(w.confidence), w.bbox.x0, w.bbox.y0, w.bbox.x1, w.bbox.y1]);
          if (words.length) lines.push(words);
        }
        pages.push({ width: canvas.width, height: canvas.height, lines });
      }
    } catch (e) {
      throw e && e.plain ? e : fail('The pictures could not be read in this browser. Check the connection and try again, or use another browser.');
    } finally {
      if (worker) await worker.terminate().catch(() => {});
    }
    if (!pages.some((p) => p.lines.length)) throw fail('No words were found in the pictures. Try clearer or larger screenshots.');
    return new File([JSON.stringify({ schema: 'phantom.screens.v1', pages })], 'Screenshots.json', { type: 'application/json' });
  }

  // ---- the Messages database ----------------------------------------------------
  function choose(chats) {
    const day = (ms) => (ms === null ? '' : new Date(ms).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }));
    const span = (c) => { const a = day(c.from), b = day(c.to); return a === b ? a : `${a} to ${b}`; };
    return new Promise((resolve) => {
      const d = document.createElement('dialog');
      d.className = 'dr-pick';
      d.setAttribute('aria-labelledby', 'dr-pick-h');
      d.innerHTML = '<div class="dr-ph"><h3 id="dr-pick-h">Choose one chat</h3><button type="button" class="sp-x" data-act="x" aria-label="Close without adding">&times;</button></div>'
        + '<p class="dr-note">Only the chat you choose is read. Names and numbers are not shown or kept.</p><ul class="dr-list"></ul>';
      d.querySelector('.dr-note').textContent += ` A longer chat adds its newest ${limit.toLocaleString('en-US')} messages.`;
      const list = d.querySelector('ul');
      let picked = null;
      const show = (from) => {
        chats.slice(from, from + 50).forEach((c, i) => {
          const li = document.createElement('li'), b = document.createElement('button'), name = document.createElement('b'), detail = document.createElement('span');
          b.type = 'button'; b.className = 'dr-chat';
          name.textContent = `Chat ${from + i + 1}`;
          detail.textContent = `${count(c.count, 'message')} · ${c.people === 1 ? '1 person' : `${c.people} people`} · ${span(c)}`;
          b.append(name, detail);
          b.addEventListener('click', () => { picked = c; d.close(); });
          li.appendChild(b); list.appendChild(li);
        });
        if (chats.length > from + 50) {
          const li = document.createElement('li'), more = document.createElement('button');
          more.type = 'button'; more.className = 'dr-chat dr-more'; more.textContent = `Show older chats (${chats.length - from - 50})`;
          more.addEventListener('click', () => { li.remove(); show(from + 50); });
          li.appendChild(more); list.appendChild(li);
        }
      };
      show(0);
      d.querySelector('.sp-x').addEventListener('click', () => d.close());
      d.addEventListener('keydown', (e) => { if (e.key === 'Escape' || e.key === 'Tab') e.stopPropagation(); });     // or the window underneath would close
      d.addEventListener('close', () => { d.remove(); resolve(picked); });
      document.body.appendChild(d);
      d.showModal();
    });
  }

  async function chatFile(database, log, say) {
    if (database.size > MAX_DB_BYTES) throw fail('This database is too large to open in a browser.');
    say('Reading the file on your device…');
    await load('chatdb.js');
    const api = window.PhantomChatDB;
    let db, chats;
    try {
      db = api.open(await database.arrayBuffer(), log ? await log.arrayBuffer() : null);
      chats = api.chats(db);
    } catch (e) {
      throw fail(e && e.plain ? e.message : 'This database could not be read. It may be damaged or copied only in part.');
    }
    if (!chats.length) throw fail('No chats with text were found in this file.');
    say('Choose one chat.');
    const chat = await choose(chats);
    if (!chat) return null;
    const messages = api.messages(db, chat.id, limit);
    return new File([JSON.stringify({ channel: 'Apple Messages', messages })], 'Apple Messages.json', { type: 'application/json' });
  }

  // ---- the file boxes ------------------------------------------------------------
  const language = (form) => {
    const select = form.querySelector('[data-pic-lang]');
    let kept = 'eng';
    try { kept = localStorage.getItem('phantom-pic-lang') || 'eng'; } catch (e) { /* not kept */ }
    return select ? select.value : kept;
  };
  document.querySelectorAll('[data-pic-lang]').forEach((select) => {
    try { select.value = localStorage.getItem('phantom-pic-lang') || 'eng'; } catch (e) { /* not kept */ }
    if (!select.value) select.value = 'eng';
    select.addEventListener('change', () => { try { localStorage.setItem('phantom-pic-lang', select.value); } catch (e) { /* not kept */ } });
  });

  async function read(form, input, files) {
    const zone = input.closest('.dropzone'), note = zone && zone.querySelector('.dz-picked');
    const say = (text, bad) => { if (note) { note.textContent = text; note.classList.toggle('dr-error', !!bad); } };
    const done = () => { delete form.dataset.reading; if (zone) zone.classList.remove('busy'); };
    form.dataset.reading = '1';
    if (zone) zone.classList.add('busy', 'has-files');
    try {
      const databases = files.filter((f) => DB.test(f.name)), logs = files.filter((f) => WAL.test(f.name)), pictures = files.filter(isPicture);
      const others = files.filter((f) => !isPicture(f) && !DB.test(f.name) && !WAL.test(f.name) && !SHM.test(f.name));
      if (databases.length > 1) throw fail('Choose one database at a time.');
      if (!databases.length && !pictures.length && !others.length) throw fail('Choose chat.db itself. The other files only go with it.');
      const out = others.slice();
      if (databases.length) {
        const chat = await chatFile(databases[0], logs.find((f) => f.name === databases[0].name + '-wal') || logs[0], say);
        if (!chat) { say('Nothing was added.'); done(); zone && zone.classList.remove('has-files'); return; }
        out.push(chat);
      }
      if (pictures.length) out.push(await screenshots(pictures, language(form), say));
      const transfer = new DataTransfer();
      out.forEach((f) => transfer.items.add(f));
      input.files = transfer.files;
      input.setCustomValidity('');
      delete form.dataset.reading;
      say('Adding the messages…');
      form.requestSubmit();
    } catch (e) {
      done();
      say(e && e.plain ? e.message : 'That did not work. Try again, or add the chat another way.', true);
    }
  }

  // Heard before the file box's own listeners, which would send the file off at once.
  document.addEventListener('change', (e) => {
    const input = e.target, form = input && input.form;
    if (!form || input.type !== 'file' || !/\/upload$/.test(form.getAttribute('action') || '')) return;
    const files = [...input.files];
    if (!files.some((f) => isPicture(f) || DB.test(f.name) || WAL.test(f.name) || SHM.test(f.name))) return;
    e.stopPropagation();
    input.value = '';                                        // nothing chosen here can leave with the form
    if (!form.dataset.reading) read(form, input, files);
  }, true);
  document.addEventListener('submit', (e) => { if (e.target.dataset && e.target.dataset.reading) e.preventDefault(); }, true);
})();
