// Makes a screenshot easy to read: chat bubbles are white on blue, black on grey, white on black, and a text reader expects dark words on white.
// The flat areas of the picture (the page, the bubbles, the bars) are found first; every other pixel is then compared with the flat area it sits
// in, and what differs from it becomes dark on white. A plain script with no page in it, so tests can run it with node.
((root) => {
  const FLAT = 10;                                          // greys this close to their neighbour are one surface

  // `rgba` is the pixels of the picture (4 bytes each); it is changed in place.
  function flatten(rgba, width, height) {
    const n = width * height, grey = new Uint8Array(n);
    for (let i = 0, p = 0; i < n; i++, p += 4) grey[i] = (rgba[p] * 77 + rgba[p + 1] * 150 + rgba[p + 2] * 29) >> 8;
    const flat = new Uint8Array(n);
    for (let y = 1; y < height - 1; y++) for (let x = 1; x < width - 1; x++) {
      const i = y * width + x, g = grey[i];
      if (Math.abs(g - grey[i - 1]) <= FLAT && Math.abs(g - grey[i + 1]) <= FLAT && Math.abs(g - grey[i - width]) <= FLAT && Math.abs(g - grey[i + width]) <= FLAT) flat[i] = 1;
    }
    // Surfaces: connected flat pixels. Only large ones count, so the inside of a thick letter is not taken for a background.
    const least = Math.max(64, Math.round((width / 32) ** 2));
    const background = new Uint8Array(n), known = new Uint8Array(n), seen = new Uint8Array(n), stack = new Int32Array(n);
    for (let start = 0; start < n; start++) {
      if (!flat[start] || seen[start]) continue;
      let top = 0, end = 1, sum = 0;
      stack[0] = start; seen[start] = 1;
      while (top < end) {                                    // the stack doubles as the list of the surface's pixels
        const i = stack[top++];
        sum += grey[i];
        for (const j of [i - 1, i + 1, i - width, i + width]) {
          if (j >= 0 && j < n && flat[j] && !seen[j] && Math.abs(grey[j] - grey[i]) <= FLAT) { seen[j] = 1; stack[end++] = j; }
        }
      }
      if (end < least) continue;
      const mean = Math.round(sum / end);
      for (let k = 0; k < end; k++) { background[stack[k]] = mean; known[stack[k]] = 1; }
    }
    // Every other pixel takes the background of the surface nearest to it; where two meet, the one most like itself, so edges leave no line.
    const queue = stack;
    let head = 0, tail = 0;
    const around = (i) => {
      const x = i % width;
      return [x > 0 ? i - 1 : -1, x < width - 1 ? i + 1 : -1, i >= width ? i - width : -1, i < n - width ? i + width : -1];
    };
    for (let i = 0; i < n; i++) if (known[i] && around(i).some((j) => j >= 0 && !known[j])) queue[tail++] = i;
    while (head < tail) {
      const i = queue[head++];
      for (const j of around(i)) {
        if (j < 0 || known[j]) continue;
        let best = background[i];
        for (const k of around(j)) if (k >= 0 && known[k] === 1 && Math.abs(background[k] - grey[j]) < Math.abs(best - grey[j])) best = background[k];
        background[j] = best; known[j] = 1; queue[tail++] = j;
      }
    }
    for (let i = 0, p = 0; i < n; i++, p += 4) {
      const ink = known[i] ? Math.min(255, Math.max(0, (Math.abs(grey[i] - background[i]) - 12) * 2.2)) : 255 - grey[i];
      rgba[p] = rgba[p + 1] = rgba[p + 2] = 255 - ink;
      rgba[p + 3] = 255;
    }
  }

  if (typeof module !== 'undefined' && module.exports) module.exports = { flatten }; else root.PhantomFlatten = flatten;
})(typeof window !== 'undefined' ? window : globalThis);
