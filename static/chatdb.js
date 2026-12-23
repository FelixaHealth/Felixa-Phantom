// Reads a copy of the Apple Messages database (chat.db) on the person's own device. The file is never uploaded: the page lists the chats as
// counts and dates, and only the messages of the chat the person picks are built and sent. No contact name, number, address or chat title is read.
// The same small SQLite reader as Felixa Hermit's, plus the write-ahead log (chat.db-wal), where the newest messages wait before macOS moves them into chat.db.
// A plain script with no page in it, so tests can run it with node.
((root) => {
  const bytes = (b) => (b instanceof Uint8Array ? b : new Uint8Array(b));
  const bad = (message) => { const e = new Error(message); e.plain = true; return e; };

  // ---- the write-ahead log ------------------------------------------------------
  // Frames are applied up to the last commit whose salts and running checksum are right, which is what SQLite itself would read.
  function withLog(db, wal) {
    if (!wal || wal.length < 32) return db;
    const v = new DataView(wal.buffer, wal.byteOffset, wal.byteLength);
    const magic = v.getUint32(0);
    if (magic !== 0x377f0682 && magic !== 0x377f0683) return db;
    const little = magic === 0x377f0682, size = v.getUint32(8), salt1 = v.getUint32(16), salt2 = v.getUint32(20);
    if (size < 512 || size > 65536 || size & (size - 1)) return db;
    let s0 = 0, s1 = 0;
    const sum = (from, length) => {
      for (let o = from; o < from + length; o += 8) {
        s0 = (s0 + v.getUint32(o, little) + s1) >>> 0;
        s1 = (s1 + v.getUint32(o + 4, little) + s0) >>> 0;
      }
    };
    sum(0, 24);
    if (s0 !== v.getUint32(24) || s1 !== v.getUint32(28)) return db;
    const done = new Map();
    let pending = [], pages = 0;
    for (let o = 32; o + 24 + size <= wal.length; o += 24 + size) {
      if (v.getUint32(o + 8) !== salt1 || v.getUint32(o + 12) !== salt2) break;
      sum(o, 8); sum(o + 24, size);
      if (s0 !== v.getUint32(o + 16) || s1 !== v.getUint32(o + 20)) break;
      pending.push([v.getUint32(o), o + 24]);
      const commit = v.getUint32(o + 4);
      if (commit) { pending.forEach(([page, at]) => done.set(page, at)); pending = []; pages = commit; }
    }
    if (!pages) return db;
    const out = new Uint8Array(pages * size);
    out.set(db.subarray(0, Math.min(db.length, out.length)));
    done.forEach((at, page) => { if (page >= 1 && page <= pages) out.set(wal.subarray(at, at + size), (page - 1) * size); });
    return out;
  }

  // ---- the database file ----------------------------------------------------------
  function open(main, wal) {
    let u8 = bytes(main);
    const notIt = () => bad('This is not a Messages database. Choose the copy of chat.db.');
    if (u8.length < 100 || String.fromCharCode(...u8.subarray(0, 15)) !== 'SQLite format 3') throw notIt();
    u8 = withLog(u8, wal ? bytes(wal) : null);
    const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
    let pageSize = dv.getUint16(16); if (pageSize === 1) pageSize = 65536;
    const usable = pageSize - u8[20], encoding = dv.getUint32(56);
    if (encoding > 1) throw bad('This database uses a text format that is not supported.');
    const utf8 = new TextDecoder('utf-8');
    const start = (n) => (n - 1) * pageSize;
    const varint = (from, o) => {
      let v = 0;
      for (let i = 0; i < 8; i++) { const b = from[o + i]; v = v * 128 + (b & 127); if (!(b & 128)) return [v, i + 1]; }
      return [v * 256 + from[o + 8], 9];
    };
    const payload = (cell, total) => {                     // a long row goes on in overflow pages
      const most = usable - 35;
      if (total <= most) return u8.subarray(cell, cell + total);
      const least = (((usable - 12) * 32 / 255) | 0) - 23, k = least + ((total - least) % (usable - 4)), local = k <= most ? k : least;
      const out = new Uint8Array(total);
      out.set(u8.subarray(cell, cell + local));
      let got = local, next = dv.getUint32(cell + local);
      while (next && got < total) {
        const o = start(next), take = Math.min(usable - 4, total - got);
        out.set(u8.subarray(o + 4, o + 4 + take), got);
        got += take;
        next = dv.getUint32(o);
      }
      return out;
    };
    const integer = (p, o, length) => {
      if (length <= 6) { let v = 0; for (let i = 0; i < length; i++) v = v * 256 + p[o + i]; const half = Math.pow(2, 8 * length - 1); return v >= half ? v - 2 * half : v; }
      let x = BigInt(0);
      for (let i = 0; i < length; i++) x = x * BigInt(256) + BigInt(p[o + i]);
      return Number(BigInt.asIntN(8 * length, x));
    };
    // One row. `wanted` is the set of column positions to decode: the others are stepped over, so their words are never turned into text.
    const record = (p, wanted) => {
      let [header, o] = varint(p, 0);
      const types = [];
      while (o < header) { const [t, n] = varint(p, o); types.push(t); o += n; }
      const values = [];
      for (let c = 0; c < types.length; c++) {
        const t = types[c];
        const length = t >= 12 ? Math.floor((t - 12) / 2) : [0, 1, 2, 3, 4, 6, 8, 8, 0, 0, 0, 0][t];
        let v = null;
        if (!wanted || wanted.has(c)) {
          if (t >= 1 && t <= 6) v = integer(p, o, length);
          else if (t === 7) v = new DataView(p.buffer, p.byteOffset + o, 8).getFloat64(0);
          else if (t === 8 || t === 9) v = t - 8;
          else if (t >= 12) v = t % 2 ? utf8.decode(p.subarray(o, o + length)) : p.subarray(o, o + length);
        }
        values.push(v);
        o += length;
      }
      return values;
    };
    function* rows(rootPage, wanted) {
      const seen = new Set();                              // a damaged file must not send the walk round in circles
      function* walk(n) {
        if (n < 1 || start(n) + pageSize > u8.length || seen.has(n)) throw bad('This database is damaged or was copied only in part.');
        seen.add(n);
        const base = start(n) + (n === 1 ? 100 : 0), type = u8[base], count = dv.getUint16(base + 3);
        if (type === 0x0d) {
          for (let i = 0; i < count; i++) {
            const c = start(n) + dv.getUint16(base + 8 + 2 * i);
            const [length, a] = varint(u8, c), [rowid, b] = varint(u8, c + a);
            yield [rowid, record(payload(c + a + b, length), wanted)];
          }
        } else if (type === 0x05) {
          for (let i = 0; i < count; i++) yield* walk(dv.getUint32(start(n) + dv.getUint16(base + 12 + 2 * i)));
          yield* walk(dv.getUint32(base + 8));
        } else throw bad('This database has a shape that is not supported.');
      }
      yield* walk(rootPage);
    }
    const columnsOf = (sql) => {
      const inside = /\(([\s\S]*)\)/.exec(sql || '');
      if (!inside) return [];
      const parts = [];
      let depth = 0, current = '', quote = '';
      for (const ch of inside[1]) {
        if (quote) { current += ch; if (ch === quote) quote = ''; continue; }
        if (ch === '"' || ch === "'" || ch === '`') { quote = ch; current += ch; continue; }
        if (ch === '(') depth++;
        if (ch === ')') depth--;
        if (ch === ',' && depth === 0) { parts.push(current); current = ''; } else current += ch;
      }
      parts.push(current);
      return parts.map((x) => x.trim()).filter((x) => x && !/^(PRIMARY|UNIQUE|FOREIGN|CHECK|CONSTRAINT)\b/i.test(x))
        .map((x) => x.split(/\s+/)[0].replace(/^["'`[]|["'`\]]$/g, ''));
    };
    const schema = {};
    for (const [, r] of rows(1)) if (r[0] === 'table') schema[r[1]] = { root: r[3], columns: columnsOf(r[4]) };
    // The rows of a table, holding only the named columns. ROWID is the row's own number.
    function* table(name, names) {
      const t = schema[name];
      if (!t) throw notIt();
      const at = names.map((n) => t.columns.indexOf(n));
      for (const [rowid, r] of rows(t.root, new Set(at.filter((i) => i >= 0)))) {
        const o = { ROWID: rowid };
        names.forEach((n, i) => { const v = at[i] < 0 ? null : r[at[i]]; if (n !== 'ROWID' || v !== null) o[n] = v === undefined ? null : v; });
        yield o;
      }
    }
    return { table };
  }

  // ---- messages --------------------------------------------------------------------
  // The words of a message: the text column, else the encoded attributedBody that newer macOS versions use. \uFFFC stands where an attachment was.
  function textOf(m) {
    const clean = (s) => s.replace(/[\uFFFC\uFFFD]/g, ' ').replace(/\s+/g, ' ').trim();
    if (typeof m.text === 'string' && clean(m.text)) return clean(m.text);
    const b = m.attributedBody;
    if (!(b instanceof Uint8Array)) return '';
    const key = [78, 83, 83, 116, 114, 105, 110, 103];       // "NSString"
    let i = -1;
    outer: for (let k = 0; k + 8 <= b.length; k++) {
      for (let j = 0; j < 8; j++) if (b[k + j] !== key[j]) continue outer;
      i = k + 8;
      break;
    }
    if (i < 0) return '';
    let p = i;
    while (p < b.length && p < i + 10 && b[p] !== 0x2b) p++;
    if (b[p] !== 0x2b) return '';
    p++;
    let length = b[p++];
    if (length === 0x81) { length = b[p] + b[p + 1] * 256; p += 2; }
    else if (length === 0x82) { length = b[p] + b[p + 1] * 256 + b[p + 2] * 65536 + b[p + 3] * 16777216; p += 4; }
    return clean(new TextDecoder().decode(b.subarray(p, p + length)));
  }

  const MESSAGE = ['ROWID', 'text', 'attributedBody', 'associated_message_type', 'date', 'is_from_me', 'handle_id'];
  // Apple counts from 1 January 2001, in seconds (old macOS) or nanoseconds.
  const millis = (d) => (d === null ? null : (Math.abs(d) > 1e12 ? d / 1e9 : d) * 1000 + 978307200000);

  // The chats of the file as counts and dates only, newest first. No message text is kept from this pass.
  function chats(db) {
    const known = new Map();                                  // message -> [date, sender]
    for (const m of db.table('message', MESSAGE)) {
      if (m.associated_message_type || !textOf(m)) continue;   // a reaction, or nothing written
      known.set(m.ROWID, [millis(m.date), m.is_from_me ? 'me' : 'h' + m.handle_id]);
    }
    const found = new Map();
    for (const j of db.table('chat_message_join', ['chat_id', 'message_id'])) {
      const m = known.get(j.message_id);
      if (!m) continue;
      let c = found.get(j.chat_id);
      if (!c) found.set(j.chat_id, (c = { id: j.chat_id, count: 0, from: null, to: null, senders: new Set() }));
      c.count++;
      c.senders.add(m[1]);
      if (m[0] !== null) { if (c.from === null || m[0] < c.from) c.from = m[0]; if (c.to === null || m[0] > c.to) c.to = m[0]; }
    }
    return [...found.values()].map((c) => ({ id: c.id, count: c.count, people: c.senders.size, from: c.from, to: c.to })).sort((a, b) => (b.to || 0) - (a.to || 0));
  }

  const two = (n) => String(n).padStart(2, '0');
  const stamp = (ms) => {                                      // the person's own clock, as their phone showed it
    if (ms === null) return '';
    const d = new Date(ms);
    return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())}:${two(d.getSeconds())}`;
  };

  // The newest `limit` messages of one chat, oldest first. Who wrote is a meaningless token per person; the app turns it into P1, P2 ...
  function messages(db, chatId, limit) {
    const mine = new Set();
    for (const j of db.table('chat_message_join', ['chat_id', 'message_id'])) if (j.chat_id === chatId) mine.add(j.message_id);
    const list = [];
    for (const m of db.table('message', MESSAGE)) {
      if (!mine.has(m.ROWID) || m.associated_message_type) continue;
      const text = textOf(m);
      if (text) list.push({ row: m.ROWID, at: millis(m.date), who: m.is_from_me ? 'me' : 'h' + m.handle_id, text });
    }
    list.sort((a, b) => (a.at || 0) - (b.at || 0) || a.row - b.row);
    const people = new Map();
    return list.slice(-Math.max(1, limit)).map((m) => {
      if (!people.has(m.who)) people.set(m.who, 'zzspk' + String(people.size + 1).padStart(4, '0'));
      return { sender: people.get(m.who), text: m.text, timestamp: stamp(m.at) };
    });
  }

  const api = { open, chats, messages, textOf };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.PhantomChatDB = api;
})(typeof window !== 'undefined' ? window : globalThis);
