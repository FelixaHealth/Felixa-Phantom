// The Report button on a recording's page: the report is made on this device from the recording as it was saved.
const key = document.querySelector('[data-report]');
if (key) key.addEventListener('click', async () => {
  key.disabled = true;
  try {
    const { show } = await import(new URL('report.js' + new URL(import.meta.url).search, import.meta.url).href);
    const d = key.dataset, player = document.querySelector('.rcd audio');
    await show(document.querySelector('[data-report-box]'), {
      name: d.name, date: d.date, seconds: Number(d.seconds),
      lines: JSON.parse(d.lines).map(([start, who, text]) => ({ start: Number(start) || 0, who, text })),
      sound: () => (player && player.src ? fetch(player.src).then((r) => (r.ok ? r.blob() : null)) : Promise.resolve(null)),
    }, '#14572b');
  } catch (e) { document.querySelector('[data-report-box]').textContent = 'The report could not be made.'; }
  key.disabled = false;
});
