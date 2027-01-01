const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const table = (head, rows) => `<div class="scroll"><table><tr>${head.map(h => `<th>${esc(h)}</th>`).join('')}</tr>${rows.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</table></div>`;
const BASE = (window.BACKEND_URL || '').replace(/\/+$/, '');
const sleep = ms => new Promise(r => setTimeout(r, ms));

function savedCode() { try { return sessionStorage.getItem('code') || ''; } catch { return ''; } }
async function connect() {
  const input = $('code');
  if (input) { input.value = savedCode(); input.oninput = () => { try { sessionStorage.setItem('code', input.value); } catch {} }; }
  try {
    const c = await (await fetch(BASE + '/api/config')).json();
    if ($('codeWrap')) $('codeWrap').hidden = !c.needs_code;
    if ($('server')) $('server').textContent = c.key_set ? `Server ready. Models: ${c.models.map(m => m.model).join(', ')}` : 'Server is up but has no API key in its environment.';
    return c;
  } catch {
    if ($('server')) $('server').textContent = 'Cannot reach the server. A free Render service can take about a minute to wake: reload shortly.';
  }
}

async function api(path, body) {
  const status = $('status'), label = status?.textContent || '', began = Date.now();
  const timer = setInterval(() => { if (status) status.textContent = `${label} ${Math.round((Date.now() - began) / 1000)}s`; }, 1000);
  let r;
  try {
    r = await fetch(BASE + path, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Access-Code': $('code')?.value || ''}, body: JSON.stringify(body), signal: AbortSignal.timeout(180000)});
  } catch (e) {
    throw new Error(e.name === 'TimeoutError' ? 'No reply after 3 minutes. Check the Render logs, then try again.' : 'Could not reach the server. Wait a minute and try again.');
  } finally {
    clearInterval(timer);
    if (status) status.textContent = label;
  }
  const d = await r.json().catch(() => ({error: `Server returned ${r.status}`}));
  if (!r.ok) throw Object.assign(new Error(d.error || r.status), {quota: d.quota});
  return d;
}

// All three methods must use the SAME model, or the comparison measures the model instead of the method.
async function runThree(call, progress) {
  const {models} = await (await fetch(BASE + '/api/config')).json();
  let last;
  for (const {model} of models.filter(m => m.available)) {
    try {
      const out = {};
      for (const mode of ['standard', 'bilingual', 'domain']) { progress(`${mode} (${model})`); out[mode] = await call(mode, model); }
      return out;
    } catch (e) { if (!e.quota) throw e; last = e; }   // quota hit: redo all three on the next model
  }
  throw last || Object.assign(new Error('All models are cooling down. Try again later.'), {quota: true});
}
