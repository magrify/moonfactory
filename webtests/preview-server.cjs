// Local preview for the composer repair: serves the branch's
// real studio HTML with the production public API payloads
// (config, pricing, gallery) captured from moonfactory.app,
// plus the branch's own static assets. Account actions are
// not backed locally: /api/me answers 401 like a signed-out
// visit and other API writes 404. No generation is possible
// from this preview.
const http = require('http');
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const DATA = process.env.PREVIEW_DATA
  || path.join(__dirname, '..', '..', 'moonfactory-composer-repair-output', 'preview-data');
const PORT = Number(process.env.PORT || 3210);

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css',
  '.json': 'application/json', '.webp': 'image/webp', '.png': 'image/png',
  '.woff': 'font/woff', '.svg': 'image/svg+xml', '.txt': 'text/plain' };

function send(res, code, body, type) {
  res.writeHead(code, { 'Content-Type': type || 'application/json',
    'Cache-Control': 'no-store' });
  res.end(body);
}
function sendFile(res, file) {
  fs.readFile(file, (err, buf) => {
    if (err) return send(res, 404, '{"detail":"missing"}');
    send(res, 200, buf, TYPES[path.extname(file)] || 'application/octet-stream');
  });
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://localhost');
  const p = decodeURIComponent(url.pathname);
  if (p === '/' || p === '/app') {
    return sendFile(res, path.join(__dirname,
      process.env.STUDIO_FILE || 'studio.html'));
  }
  if (p === '/api/config' || p === '/api/pricing' || p === '/api/gallery') {
    return sendFile(res, path.join(DATA, p.split('/').pop() + '.json'));
  }
  if (p === '/api/me') return send(res, 401, '{"detail":"signed out"}');
  if (p.startsWith('/api/')) return send(res, 404, '{"detail":"not backed locally"}');
  if (p === '/sw.js') return send(res, 200, '', 'text/javascript');
  if (p === '/manifest.webmanifest') return send(res, 200, '{"name":"Moonfactory","icons":[]}');
  if (p.startsWith('/cinematic/logos/')) {
    // Hashed logos (2026-12-19): the app references each mark
    // as <lab>-<sha256[:12]>.svg; the file on disk keeps the
    // plain name, so strip the hash segment to resolve it.
    const base = path.basename(p).replace(/-[0-9a-f]{12}\.svg$/, '.svg');
    return sendFile(res, path.join(ROOT, 'platform', 'cinematic', 'logos', base));
  }
  if (p.startsWith('/cinematic/')) {
    return sendFile(res, path.join(ROOT, 'platform', 'cinematic', path.basename(p)));
  }
  if (p.startsWith('/icons/')) {
    return sendFile(res, path.join(ROOT, 'platform', 'icons', path.basename(p)));
  }
  if (p.startsWith('/lottie/')) {
    return sendFile(res, path.join(ROOT, 'platform', 'lottie', path.basename(p)));
  }
  if (p === '/gallery' || p === '/library' || p === '/help') {
    return send(res, 200, '<!doctype html><title>preview stub</title><p>Preview stub for ' + p + '</p>', 'text/html');
  }
  return send(res, 404, '{"detail":"not in preview"}');
});
server.listen(PORT, () => console.log('preview on http://localhost:' + PORT + '/'));
