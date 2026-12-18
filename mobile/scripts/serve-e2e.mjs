import { createReadStream, statSync } from 'node:fs';
import { createServer, request as proxyRequest } from 'node:http';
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
    if (url.pathname.startsWith('/api/')) {
      const upstream = proxyRequest({
        hostname: '127.0.0.1',
        port: 8001,
        path: req.url,
        method: req.method,
        headers: { ...req.headers, host: '127.0.0.1:8001' },
      }, (upstreamResponse) => {
        res.writeHead(upstreamResponse.statusCode ?? 502, upstreamResponse.headers);
        upstreamResponse.pipe(res);
      });
      upstream.on('error', () => {
        if (!res.headersSent) res.writeHead(502);
        res.end();
      });
      req.pipe(upstream);
      return;
    }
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
