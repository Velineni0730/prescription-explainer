const FIELDS = ['name', 'strength', 'dose_qty', 'frequency_raw', 'duration_raw'];
const LABELS = ['Medicine name', 'Strength', 'Dose per time', 'Frequency', 'Duration'];
const MODES = {standard: 'S-LLM', bilingual: 'Bilingual', domain: 'Domain-specific'};
let db, cases = [], current = null, lastScores = null;

const req = r => new Promise((ok, no) => { r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
const store = mode => db.transaction('cases', mode).objectStore('cases');
const save = c => req(store('readwrite').put(c));
const say = (msg, bad) => { $('status').textContent = msg; $('status').className = bad ? 'error' : ''; };

async function init() {
  connect();
  const open = indexedDB.open('prescriptions', 1);
  open.onupgradeneeded = () => open.result.createObjectStore('cases', {keyPath: 'id'});
  db = await req(open);
  cases = await req(store('readonly').getAll());
  list();
}

const setOf = c => c.set === 'synthetic' ? 'synthetic' : 'mine';
const chosen = () => cases.filter(c => $('which').value === 'all' || setOf(c) === $('which').value);
function list() {
  const shown = chosen().sort((a, b) => a.label.localeCompare(b.label, undefined, {numeric: true}));
  $('list').innerHTML = shown.length ? `<p class="note">${shown.length} cases, ${shown.filter(c => c.checked).length} ready, ${shown.filter(c => c.results).length} run.</p><div class="scroll"><table><tr><th>Case</th><th>Writing</th><th>Read</th><th>Ready</th><th>Run on</th><th></th></tr>` +
    shown.map(c => `<tr><td>${esc(c.label)}</td><td>${esc(c.type)}</td><td>${c.raw ? 'yes' : '–'}</td><td>${c.checked ? 'yes' : '–'}</td><td>${esc(c.model || '–')}</td><td><button class="ghost" data-open="${cases.indexOf(c)}">Open</button> <button class="ghost" data-del="${cases.indexOf(c)}">Delete</button></td></tr>`).join('') + '</table></div>' : '<p class="note">No cases yet.</p>';
}
$('which').onchange = () => { lastScores = null; $('scores').innerHTML = ''; list(); };
$('list').onclick = async e => {
  const o = e.target.dataset.open, d = e.target.dataset.del;
  if (o !== undefined) show(cases[o]);
  if (d !== undefined && confirm(`Delete ${cases[d].label}?`)) {
    await req(store('readwrite').delete(cases[d].id));
    if (current === cases[d]) { current = null; $('editor').hidden = true; }
    cases.splice(d, 1); list();
  }
};

const loadImage = src => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error('Not a readable image')); i.src = src; });

$('files').onchange = async () => {
  for (const f of $('files').files) {
    try {
      const url = URL.createObjectURL(f), img = await loadImage(url);
      const k = Math.min(1, 1800 / Math.max(img.width, img.height));       // keeps uploads small
      const cv = document.createElement('canvas'); cv.width = img.width * k; cv.height = img.height * k;
      cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height); URL.revokeObjectURL(url);
      // the file name is not kept: it often contains the patient's name
      const n = Math.max(0, ...cases.filter(c => c.set !== 'synthetic').map(c => +c.label.slice(4))) + 1;
      const c = {id: crypto.randomUUID(), label: 'case' + String(n).padStart(2, '0'), image: cv.toDataURL('image/jpeg', .9), type: 'printed', raw: '', corrected: '', gold: [{}], checked: false, hidden_ok: false};
      cases.push(c); await save(c);
    } catch (e) { say(`One file was skipped: ${e.message}`, true); }
  }
  $('files').value = ''; list();
};

async function show(c) {
  current = c; $('review').innerHTML = ''; $('editor').hidden = false; $('title').textContent = c.label;
  $('type').value = c.type; $('hidden_ok').checked = c.hidden_ok; $('checked').checked = c.checked; $('corrected').value = c.corrected;
  const img = await loadImage(c.image); const cv = $('canvas'); cv.width = img.width; cv.height = img.height; cv.getContext('2d').drawImage(img, 0, 0);
  goldTable(); $('editor').scrollIntoView();
}
function goldTable() {
  $('gold').innerHTML = `<div class="scroll"><table><tr>${LABELS.map(l => `<th>${l}</th>`).join('')}<th></th></tr>` + current.gold.map((m, i) =>
    `<tr>${FIELDS.map(f => `<td><input data-row="${i}" data-field="${f}" value="${esc(m[f])}"></td>`).join('')}<td><button class="ghost" data-remove="${i}">×</button></td></tr>`).join('') + '</table></div>';
}
// Any edit makes earlier results stale.
const changed = () => { delete current.results; delete current.model; lastScores = null; $('scores').innerHTML = ''; };
const unready = () => { changed(); current.checked = $('checked').checked = false; };
$('gold').oninput = e => { const d = e.target.dataset; current.gold[d.row][d.field] = e.target.value; unready(); save(current); list(); };
$('gold').onclick = e => { const i = e.target.dataset.remove; if (i !== undefined) { current.gold.splice(i, 1); unready(); save(current); goldTable(); list(); } };
$('addRow').onclick = () => { current.gold.push({}); unready(); save(current); goldTable(); };
$('corrected').oninput = () => { current.corrected = $('corrected').value; unready(); save(current); list(); };
$('type').onchange = () => { current.type = $('type').value; lastScores = null; save(current); list(); };
$('hidden_ok').onchange = () => { current.hidden_ok = $('hidden_ok').checked; save(current); };
$('checked').onchange = () => {
  if ($('checked').checked && !(current.raw && current.gold.some(m => m.name))) { $('checked').checked = false; return say('Read the image and type at least one medicine first.', true); }
  current.checked = $('checked').checked; save(current); list();
};

let from = null;
const point = e => { const cv = $('canvas'), r = cv.getBoundingClientRect(); return [(e.clientX - r.left) * cv.width / r.width, (e.clientY - r.top) * cv.height / r.height]; };
$('canvas').onpointerdown = e => { from = point(e); $('canvas').setPointerCapture(e.pointerId); };
$('canvas').onpointerup = e => {
  if (!from) return; const [x, y] = point(e), cv = $('canvas'), g = cv.getContext('2d');
  if (Math.abs(x - from[0]) > 5 && Math.abs(y - from[1]) > 5) {
    g.fillStyle = '#000'; g.fillRect(from[0], from[1], x - from[0], y - from[1]);
    current.image = cv.toDataURL('image/jpeg', .9); current.raw = current.corrected = $('corrected').value = ''; current.hidden_ok = $('hidden_ok').checked = false; unready(); save(current); list();
  }
  from = null;
};

async function busy(fn) {
  document.querySelectorAll('button,input,select,textarea').forEach(b => b.disabled = true);
  try { await fn(); } catch (e) { say(e.message, true); }
  document.querySelectorAll('button,input,select,textarea').forEach(b => b.disabled = false);
}
async function readCase(c) {
  const d = await api('/api/transcribe', {mime: 'image/jpeg', image: c.image.split(',')[1]});
  delete c.results; delete c.model;
  c.raw = d.text; c.ocr_model = d.models.join(', ');
  c.corrected = c.truth || d.text;          // synthetic cases carry their exact text
  c.checked = Boolean(c.truth);             // and their exact answers, so they are ready at once
  await save(c);
}
$('read').onclick = () => busy(async () => {
  if (!current.hidden_ok) throw new Error('Hide personal details, then tick the box.');
  say('Reading…');
  await readCase(current); lastScores = null;
  $('corrected').value = current.corrected; $('checked').checked = current.checked; list(); say('Read with ' + current.ocr_model + '.');
});
$('readAll').onclick = () => busy(async () => {
  const todo = chosen().filter(c => !c.raw && c.hidden_ok);
  if (!todo.length) return say('Nothing to read. Your own cases need personal details hidden first.');
  for (const [i, c] of todo.entries()) {
    say(`Reading ${c.label} (${i + 1}/${todo.length})`); await readCase(c); list(); await sleep(4000);
  }
  say('All read.');
});

// ---- judge by ticking: answers from all three methods, shown without saying which gave what ----
const NAMES = {name: 'Medicine name', strength: 'Strength', dose_qty: 'Dose per time', frequency: 'Frequency', duration: 'Duration'};
const KEY = {frequency: 'frequency_raw', duration: 'duration_raw'};
let pooled = [];
$('tick').onclick = () => busy(async () => {
  if (!current.hidden_ok) throw new Error('Hide personal details, then tick the box.');
  if (!current.raw) { say('Reading…'); await readCase(current); $('corrected').value = current.corrected; }
  if (!current.results) {
    current.results = await runThree((mode, model) => api('/api/analyze', {mode, model, text: current.raw}), m => say(`Running ${m}`));
    current.source = 'raw'; current.model = current.results.domain.models.join(', '); await save(current);
  }
  pooled = (await api('/api/pool', {results: Object.values(current.results)})).medicines;
  $('review').innerHTML = '<p class="note"><b>Look at the picture, not your memory.</b> Tick ✓ if the value is exactly what is written, ✗ if not. Where every choice is wrong but something is written, type it in the box.</p>' +
    pooled.map((m, i) => `<article><h3>Medicine ${i + 1}</h3>` + Object.entries(NAMES).map(([f, label]) =>
      `<div class="row" data-m="${i}" data-f="${f}"><b style="width:120px">${label}</b>` + (m[f].map((v, k) =>
        `<span>${esc(v)} <label class="check"><input type="radio" name="t${i}-${f}-${k}" value="yes"> ✓</label> <label class="check"><input type="radio" name="t${i}-${f}-${k}" value="no"> ✗</label></span>`).join('') || '<span class="note">no method found one</span>') +
      `<input class="fix" placeholder="correct value, if none is right" style="width:220px"></div>`).join('') + '</article>').join('') +
    '<button id="saveTicks">Save my ticks</button>';
  $('review').scrollIntoView(); say('');
});
$('review').onclick = e => {
  if (e.target.id !== 'saveTicks') return;
  const gold = pooled.map(() => ({}));
  for (const row of $('review').querySelectorAll('[data-f]')) {
    const {m, f} = row.dataset, values = pooled[m][f];
    const picks = values.map((v, k) => row.querySelector(`input[name="t${m}-${f}-${k}"]:checked`)?.value);
    if (picks.includes(undefined)) return say(`Medicine ${+m + 1}: tick every value for ${NAMES[f]}.`, true);
    if (picks.filter(p => p === 'yes').length > 1) return say(`Medicine ${+m + 1}: only one value for ${NAMES[f]} can be right.`, true);
    gold[m][KEY[f] || f] = values[picks.indexOf('yes')] || row.querySelector('.fix').value.trim();
  }
  // a medicine with no correct name was invented, so it does not belong in the answers
  current.gold = gold.filter(g => g.name);
  if (!current.gold.length) return say('No medicine has a correct name.', true);
  current.checked = $('checked').checked = true; current.corrected = $('corrected').value = '';
  lastScores = null; $('review').innerHTML = ''; goldTable(); save(current); list();
  say('Saved. If the picture has a medicine that none of the methods found, add it in the table below, then tick "Checked and ready" again.');
};

$('run').onclick = () => busy(async () => {
  const todo = chosen().filter(c => c.checked && !(c.results && c.source === $('source').value));
  if (!todo.length) return say('Nothing new to run. Mark cases as ready first.');
  for (const [i, c] of todo.entries()) {
    const text = $('source').value === 'raw' ? c.raw : c.corrected || c.raw;
    const results = await runThree((mode, model) => api('/api/analyze', {mode, model, text}), m => say(`${c.label} (${i + 1}/${todo.length}): ${m}`));
    c.results = results; c.source = $('source').value; c.model = results.domain.models.join(', '); await save(c); list();
    await sleep(4000);     // stays under per-minute limits
  }
  say('Finished.');
});

async function scores() {
  const done = chosen().filter(c => c.checked && c.results && c.source === $('source').value);
  if (!done.length) throw new Error('No cases have been run with this text option.');
  lastScores = await api('/api/evaluate', {cases: done.map(c => ({label: c.label, set: setOf(c), gold: {medications: c.gold.filter(m => m.name)}, results: c.results, type: c.type, model: c.model, raw: c.raw, corrected: c.corrected}))});
  lastScores.source = $('source').value;
  return lastScores;
}
const HEAD = ['Group', 'Method', 'Cases', 'F1', 'Recall', 'Precision', 'Exact match', 'Hallucinated medicines', 'Missed'];
const rows = s => Object.entries(s.groups).flatMap(([g, modes]) => Object.keys(MODES).filter(m => modes[m]).map(m => { const x = modes[m], pc = v => (v * 100).toFixed(1) + '%';
  return [g, MODES[m], x.cases, pc(x.f1), pc(x.recall), pc(x.precision), pc(x.exact_match), pc(x.hallucinated_medicines), x.missed_medicines]; }));
$('score').onclick = () => busy(async () => {
  const s = await scores();
  $('scores').innerHTML = table(HEAD, rows(s)) + `<p class="note">OCR character error rate against your corrected text: ${s.cer == null ? '—' : (s.cer * 100).toFixed(1) + '%'} (${s.cer_cases} cases). Only models with similar case counts should be compared.</p>` +
    (s.unchanged ? `<div class="flag warn">${s.unchanged} of ${s.cer_cases} transcriptions were left exactly as the OCR wrote them. If you did not check them against the paper, the OCR error rate means nothing.</div>` : '') +
    `<h3>Mistakes (${s.differences.length})</h3>` + table(['Case', 'Method', 'Medicine', 'Field', 'Your answer', 'Model answer'], s.differences.map(d => [d[0], MODES[d[1]], ...d.slice(2)]));
});

function download(name, text, type) { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], {type})); a.download = name; a.click(); }
$('csv').onclick = () => busy(async () => {
  const s = lastScores && lastScores.source === $('source').value ? lastScores : await scores();
  download('scores.csv', [HEAD, ...rows(s)].map(r => r.map(v => `"${String(v).replace(/"/g, '""')}"`).join(',')).join('\n'), 'text/csv');
});
$('source').onchange = () => { lastScores = null; $('scores').innerHTML = ''; };
$('backup').onclick = () => download('prescription-cases.json', JSON.stringify(cases), 'application/json');
$('restore').onchange = () => busy(async () => {
  const data = JSON.parse(await $('restore').files[0].text());
  if (!Array.isArray(data) || !data.every(c => c.id && /^case\d+$/.test(c.label) && String(c.image).startsWith('data:image/') && Array.isArray(c.gold))) throw new Error('Not a backup from this page.');
  for (const c of data) await save(c);
  cases = await req(store('readonly').getAll()); list(); say(`Restored ${data.length} cases.`);
});
init().catch(e => say('Storage is not available in this browser: ' + e.message, true));
