import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const REPO_ROOT = path.resolve(import.meta.dirname, '..');
const WEB_CLIENT_DIR = path.join(REPO_ROOT, 'web-client');
const CONCEPT_DIR = path.join(REPO_ROOT, 'assets', 'concept');
const SCRATCH_DIR = 'C:\\Users\\derek\\.gemini\\antigravity\\brain\\7d66fba6-643b-4fa1-b23e-2ca95c386fb9\\scratch\\trailer';
const FRAMES_DIR = path.join(SCRATCH_DIR, 'frames');
const CHROME_PROFILE = path.join(SCRATCH_DIR, 'chrome_profile');
const CHROME_EXE = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const PORT = 4179;
const EXPECTED_FRAMES = 450;

const MIME_MAP = {
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
};

function readRawBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

async function main() {
  fs.rmSync(FRAMES_DIR, { recursive: true, force: true });
  fs.mkdirSync(FRAMES_DIR, { recursive: true });
  fs.mkdirSync(CHROME_PROFILE, { recursive: true });

  const viteEntry = pathToFileURL(path.join(WEB_CLIENT_DIR, 'node_modules', 'vite', 'dist', 'node', 'index.js')).href;
  const { createServer } = await import(viteEntry);

  let resolveCapture;
  let rejectCapture;
  const capturePromise = new Promise((res, rej) => {
    resolveCapture = res;
    rejectCapture = rej;
  });

  const capturePlugin = {
    name: 'starsim-trailer-capture',
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        try {
          const url = new URL(req.url || '/', `http://127.0.0.1:${PORT}`);
          if (!url.pathname.startsWith('/__capture/frame') && !url.pathname.startsWith('/__capture/log')) {
            console.log(`[http] ${req.method} ${url.pathname}`);
          }

          if (req.method === 'GET' && url.pathname.startsWith('/trailer-assets/')) {
            const rel = decodeURIComponent(url.pathname.slice('/trailer-assets/'.length));
            const safePath = path.resolve(CONCEPT_DIR, rel);
            if (!safePath.startsWith(CONCEPT_DIR + path.sep) || !fs.existsSync(safePath)) {
              res.statusCode = 404;
              res.end('Not found');
              return;
            }
            const ext = path.extname(safePath).toLowerCase();
            res.setHeader('Content-Type', MIME_MAP[ext] || 'application/octet-stream');
            fs.createReadStream(safePath).pipe(res);
            return;
          }

          if (req.method === 'POST' && url.pathname === '/__capture/log') {
            const body = (await readRawBody(req)).toString('utf8');
            console.log(`[page] ${body}`);
            res.statusCode = 200;
            res.end('ok');
            return;
          }

          if (req.method === 'POST' && url.pathname === '/__capture/frame') {
            const idx = url.searchParams.get('idx') || '';
            if (!/^\d{4}$/.test(idx)) {
              res.statusCode = 400;
              res.end('Invalid idx');
              return;
            }
            const buf = await readRawBody(req);
            const outPath = path.join(FRAMES_DIR, `frame_${idx}.jpg`);
            fs.writeFileSync(outPath, buf);
            const num = Number(idx);
            if (num % 30 === 0 || num === EXPECTED_FRAMES - 1) {
              console.log(`[capture] Saved frame ${num + 1}/${EXPECTED_FRAMES} (${buf.length} bytes)`);
            }
            res.statusCode = 200;
            res.end('ok');
            return;
          }

          if (req.method === 'POST' && url.pathname === '/__capture/done') {
            res.statusCode = 200;
            res.end('done');
            resolveCapture();
            return;
          }

          if (req.method === 'POST' && url.pathname === '/__capture/error') {
            const body = (await readRawBody(req)).toString('utf8');
            res.statusCode = 200;
            res.end('logged');
            rejectCapture(new Error(`Browser error:\n${body}`));
            return;
          }

          next();
        } catch (err) {
          rejectCapture(err);
          res.statusCode = 500;
          res.end('error');
        }
      });
    },
  };

  const server = await createServer({
    root: WEB_CLIENT_DIR,
    plugins: [capturePlugin],
    server: {
      port: PORT,
      strictPort: true,
      host: '127.0.0.1',
    },
    logLevel: 'warn',
  });

  await server.listen();
  console.log(`[capture] Vite server listening at http://127.0.0.1:${PORT}/trailer.html`);

  const useSwiftShader = process.argv.includes('--swiftshader');
  const chromeArgs = [
    '--headless=new',
    '--no-sandbox',
    '--disable-gpu-sandbox',
    '--use-gl=angle',
    ...(useSwiftShader ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : []),
    '--enable-webgl',
    '--ignore-gpu-blocklist',
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-extensions',
    '--disable-background-timer-throttling',
    '--disable-renderer-backgrounding',
    '--window-size=1920,1080',
    `--user-data-dir=${CHROME_PROFILE}`,
    `http://127.0.0.1:${PORT}/trailer.html`,
  ];

  const chrome = spawn(CHROME_EXE, chromeArgs, { stdio: ['ignore', 'pipe', 'pipe'] });
  let chromeErr = '';
  chrome.stdout.on('data', (d) => {
    console.log(`[chrome-out] ${d.toString().trim()}`);
  });
  chrome.stderr.on('data', (d) => {
    chromeErr += d.toString();
  });
  chrome.on('exit', (code) => {
    if (code !== null && code !== 0) {
      console.warn(`[capture] Chrome exited with code ${code}`);
    }
  });

  const timeout = setTimeout(() => {
    rejectCapture(new Error(`Timed out after 180s waiting for trailer capture. Chrome stderr:\n${chromeErr.slice(-1500)}`));
  }, 180_000);

  try {
    await capturePromise;
  } finally {
    clearTimeout(timeout);
    try {
      chrome.kill();
    } catch {
      // ignore
    }
    await server.close();
  }

  for (let i = 0; i < EXPECTED_FRAMES; i++) {
    const f = path.join(FRAMES_DIR, `frame_${String(i).padStart(4, '0')}.jpg`);
    if (!fs.existsSync(f) || fs.statSync(f).size === 0) {
      throw new Error(`Missing or empty frame: ${f}`);
    }
  }
  console.log(`[capture] Verified all ${EXPECTED_FRAMES} frames in ${FRAMES_DIR}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
