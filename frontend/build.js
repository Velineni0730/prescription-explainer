// Copies the site into dist/ and writes the backend address into it.
const fs = require('fs');
let url = process.env.BACKEND_URL || '';
if (!url && fs.existsSync('.env')) url = (fs.readFileSync('.env', 'utf8').match(/^BACKEND_URL=(.*)$/m) || [])[1] || '';
url = url.trim().replace(/\/+$/, '');
if (!url && process.env.VERCEL) { console.error('Set BACKEND_URL in Vercel > Settings > Environment Variables'); process.exit(1); }
fs.mkdirSync('dist', {recursive: true});
for (const f of fs.readdirSync('.')) if (/\.(html|css|png)$/.test(f) || ['app.js', 'batch.js', 'common.js'].includes(f)) fs.copyFileSync(f, 'dist/' + f);
fs.writeFileSync('dist/config.js', `window.BACKEND_URL = ${JSON.stringify(url)};\n`);
console.log('Built for backend:', url || '(same address)');
