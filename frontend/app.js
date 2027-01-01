let image = null, compared = {};

connect();

async function busy(msg, fn) {
  document.querySelectorAll('button').forEach(b => b.disabled = true);
  $('status').className = ''; $('status').textContent = msg;
  try { await fn(); $('status').textContent = ''; }
  catch (e) { $('status').className = 'error'; $('status').textContent = e.message; }
  document.querySelectorAll('button').forEach(b => b.disabled = false);
}
function reset() { $('output').innerHTML = ''; $('compareBox').hidden = $('askBox').hidden = true; $('confirmed').checked = false; compared = {}; $('answer').textContent = ''; }
$('text').oninput = reset;

$('file').onchange = () => {
  const f = $('file').files[0]; if (!f) return;
  const rd = new FileReader();
  rd.onload = () => { image = {mime: f.type, data: rd.result.split(',')[1]}; $('preview').src = rd.result; $('preview').hidden = false; $('text').value = ''; $('diffs').innerHTML = ''; reset(); };
  rd.readAsDataURL(f);
};
$('read').onclick = () => busy('Reading the image…', async () => {
  if (!image) throw new Error('Choose an image first.');
  reset();
  const d = await api('/api/transcribe', {mime: image.mime, image: image.data, double_read: $('double').checked});
  $('text').value = d.text;
  $('diffs').innerHTML = d.disagreements.length ? '<div class="flag danger"><b>The two readings disagree. Check these on the paper:</b><ul>' +
    d.disagreements.map(x => `<li>"${esc(x.first)}" or "${esc(x.second)}"</li>`).join('') + '</ul></div>'
    : ($('double').checked ? '<p class="note">Both readings match. This does not prove they are right.</p>' : '');
});
$('demo').onclick = () => busy('Loading demo…', async () => {
  const d = await api('/api/demo', {});
  reset(); image = null; $('diffs').innerHTML = ''; $('file').value = '';
  $('preview').src = 'sample.png'; $('preview').hidden = false; $('text').value = d.text;
  render(d.result);
  $('output').insertAdjacentHTML('afterbegin', '<div class="flag warn"><b>DEMO:</b> invented prescription with a hand-written stand-in for the model reply. No AI was called. The dose maths and safety checks are real.</div>');
});

const need = () => { if (!$('text').value.trim()) throw new Error('No transcription yet.'); if (!$('confirmed').checked) throw new Error('Check the transcription against the paper, then tick "I checked the transcription".'); };
const analyze = (mode, model) => api('/api/analyze', {model, text: $('text').value, mode, language: $('language').value});

$('explain').onclick = () => busy('Analysing…', async () => { need(); $('output').innerHTML = ''; render(await analyze($('mode').value)); $('askBox').hidden = false; });
$('compare').onclick = () => busy('Running all three methods…', async () => {
  need(); compared = await runThree((m, model) => analyze(m, model), m => $('status').textContent = `Running ${m}…`);
  renderCompare(); $('compareBox').hidden = false;
});
$('ask').onclick = () => busy('Thinking…', async () => {
  need(); const d = await api('/api/ask', {text: $('text').value, question: $('question').value, language: $('language').value});
  $('answer').textContent = d.answer;
});
const num = n => n == null ? '?' : Number(n.toFixed(2));
const slot = (m, k) => m.dose.schedule && k in m.dose.schedule ? (m.dose.schedule[k] == null ? '✓' : num(m.dose.schedule[k])) : '–';

function render(r) {
  const meds = r.medications;
  let h = '<section class="card"><h2>Your prescription, explained</h2>';
  h += r.flags.map(f => `<div class="flag ${f.level}">${esc(f.text)}</div>`).join('');
  h += `<div class="stats"><div><b>${meds.length}</b>medicines</div><div><b>${num(r.pills_per_day)}${r.undetermined.length ? '+' : ''}</b>tablets/capsules a day</div></div>`;
  if (r.undetermined.length) h += `<div class="flag warn">Daily count is incomplete. Not determined for: ${esc(r.undetermined.join(', '))}</div>`;
  h += `${meds.some(m => m.dose.assumed) ? '<div class="flag warn">Where the number per dose was not written, 1 tablet/capsule is assumed. Confirm with your pharmacist.</div>' : ''}<p class="note">Diagnosis written on the prescription: ${esc(r.diagnosis || 'none')}. As-needed medicines are not counted in the daily total.</p>`;
  h += '<h3>Daily schedule</h3>' + table(['Medicine','Morning','Afternoon','Evening','Night','Times a day','How long','Note'],
    meds.map(m => [m.name, slot(m,'morning'), slot(m,'afternoon'), slot(m,'evening'), slot(m,'night'), m.dose.times_per_day ?? '?', m.days ? m.days + ' days' : 'not written',
      [m.dose.note, m.course_total ? `${num(m.course_total)} needed for the course` : ''].filter(Boolean).join(' ')]));
  h += meds.map(m => `<article class="${m.issues.length ? 'attention' : ''}"><h3>${esc(m.name)} <small>${esc(m.generic)} ${esc(m.strength)}</small></h3>
    <p class="note">Written: ${esc([m.dose_qty, m.frequency_raw, m.duration_raw, m.instructions_raw].filter(Boolean).join(' · ') || 'no directions')}</p>
    ${m.why ? `<p><b>Why it is likely prescribed:</b> ${esc(m.why)} <span class="tag">${esc(m.why_source)}</span></p>` : ''}
    ${m.how_to_take ? `<p><b>How to take:</b> ${esc(m.how_to_take)} <span class="tag">AI wording</span></p>` : ''}
    ${m.cautions.length ? `<ul>${m.cautions.map(c => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
    ${m.issues.map(i => `<div class="flag warn">${esc(i)}</div>`).join('')}</article>`).join('');
  if (r.advice.length) h += `<p><b>Other advice written:</b> ${esc([].concat(r.advice).join('; '))}</p>`;
  if (r.translation) h += `<h3>${esc(r.translation.language)}</h3>` + r.translation.items.map(i =>
    `<div class="tr ${i.ok ? '' : 'bad'}" dir="auto">${esc(i.text || '(missing)')}${i.ok ? '' : `<div class="flag danger">Numbers do not match the English. Do not rely on this line: ${esc(i.source)}</div>`}</div>`).join('')
    + '<p class="note">Only the numbers are checked automatically. Ask a speaker of the language to check meaning.</p>';
  h += '<p class="note">Confirm with your doctor or pharmacist before taking anything based on this page.</p></section>';
  $('output').insertAdjacentHTML('beforeend', h);
}

function renderCompare() {
  const rows = Object.values(compared);
  $('compareTable').innerHTML = table(['Method','Model','Medicines found','Tablets a day','Not determined','Warnings raised','Time (s)'],
    rows.map(r => [r.mode_label, r.models.join(', '), r.medications.length, num(r.pills_per_day), r.undetermined.length, r.flags.length + r.medications.reduce((n,m) => n + m.issues.length, 0), r.seconds]))
    + '<p class="note">More warnings is not a higher error rate: only the domain row runs the checks. Use ground-truth scoring for accuracy.</p>';
  $('output').innerHTML = ''; render(compared.domain); $('askBox').hidden = false;
}
