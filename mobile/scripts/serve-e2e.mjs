import { createReadStream, statSync } from 'node:fs';
import { createServer } from 'node:http';
import { extname, resolve, sep } from 'node:path';

const root = resolve(process.env.ORDERFIT_E2E_WEB_DIR || 'dist');
const port = Number(process.env.ORDERFIT_E2E_WEB_PORT || 4173);
const index = resolve(root, 'index.html');
if (!statSync(index).isFile()) throw new Error('Export the production web bundle first.');
const contentTypes = {
  '.css': 'text/css', '.html': 'text/html', '.js': 'text/javascript',
  '.json': 'application/json', '.png': 'image/png', '.svg': 'image/svg+xml',
  '.ttf': 'font/ttf', '.woff2': 'font/woff2',
};

createServer((req, res) => {
  try {
    const url = new URL(req.url, 'http://127.0.0.1');
    const path = resolve(root, '.' + decodeURIComponent(url.pathname));
    if (path !== root && !path.startsWith(root + sep)) {
      res.writeHead(404).end();
      return;
    }
    const asset = statSync(path, { throwIfNoEntry: false })?.isFile();
    if (!asset && extname(path)) {
      res.writeHead(404).end();
      return;
    }
    const file = asset ? path : index;
    res.writeHead(200, {
      'Content-Type': contentTypes[extname(file)] ?? 'application/octet-stream',
      'X-Content-Type-Options': 'nosniff',
      'Referrer-Policy': 'no-referrer',
    });
    createReadStream(file).pipe(res);
  } catch {
    res.writeHead(400).end();
  }
}).listen(port, '127.0.0.1');
