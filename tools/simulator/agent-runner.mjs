/* Headless badge for agents: the simulator's MicroPython core under Node, with
   no browser. Started and driven by tools/agent-sim; see that script and
   .claude/skills/agent-sim/SKILL.md. Separate from tools/sim, which is the
   human-facing simulator page.

   It loads the same Emscripten build of MicroPython the web simulator runs
   (Asyncify flavour, which Node supports without flags), copies the firmware's
   Python files and the build's files into its in-memory filesystem, runs one
   app (or the menu), and serves a small control API on 127.0.0.1:

     GET  /status                    JSON: app, frames, size, caselights, crashed
     GET  /screenshot?scale=N        PNG of the latest frame, scaled N times (default 4)
     POST /press?buttons=a,c&ms=N    hold those buttons for N ms, reply once released
     POST /hold?buttons=a,c          hold exactly those buttons until changed ('' lets go)
     GET  /log?since=N               JSON: console lines numbered from N on, and the next N
     POST /quit                      save /state and exit

   --slowdown K paces frames to roughly the badge's speed: each frame's CPU time
   (process.cpuUsage, so sleeps don't count) is stretched K times by blocking
   the thread. Slow frames stay proportionally slow and badge.ticks keeps real
   time, so animations and hold timers behave as on the hardware.

   The thread is blocked while it waits, so API calls are answered between
   frames: slower at high slowdowns, but they always get through.

   /state (State.save) is mirrored to a folder on disk, so app settings survive
   a restart like they do on the badge. */

import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import zlib from 'node:zlib';
import { parseArgs } from 'node:util';

const { values: opt } = parseArgs({
  options: {
    sim:    { type: 'string' },   // .sim/web-simulator/simulator
    files:  { type: 'string' },   // JSON: the build, path under /system -> file on disk
    state:  { type: 'string' },   // folder mirrored to /state
    app:    { type: 'string', default: '' },   // app folder name; '' runs main.py (the menu)
    port:   { type: 'string', default: '8351' },
    // Run as if on a CPU this many times slower: after each frame, block for
    // (slowdown - 1) x the CPU time it took. 1 = as fast as this machine goes.
    slowdown: { type: 'string', default: '1' },
  },
});

// Same bit layout as the simulator's machine.py shim reads.
const BUTTONS = { a: 0x10, b: 0x08, c: 0x04, up: 0x02, down: 0x01, home: 0x20 };

/* -- Console ----------------------------------------------------------- */
const lines = [];
const log = (text) => {
  lines.push(text);
  process.stdout.write(text + '\n');
};

/* -- Hardware the firmware's Python shims call through the `js` module ---- */
let frame = null, frames = 0, input = 0;
const caselights = [0, 0, 0, 0];
const slowdown = Math.max(1, parseFloat(opt.slowdown) || 1);
const sleeper = new Int32Array(new SharedArrayBuffer(4));
const cpuMs = () => { const u = process.cpuUsage(); return (u.user + u.system) / 1000; };
let lastCpu = cpuMs();
const frameTimes = [];   // performance.now() of recent frames, for fps
globalThis.blitrgba = (addr, w, h) => {
  frame = { rgba: globalThis.Module.HEAPU8.slice(addr, addr + w * h * 4), w, h };
  frames++;
  const now = performance.now();
  frameTimes.push(now);
  while (frameTimes[0] < now - 2000) frameTimes.shift();
  // not the first frame: its CPU time is mostly booting and imports
  if (slowdown > 1 && frames > 1) {
    const work = cpuMs() - lastCpu;
    if (work > 0) Atomics.wait(sleeper, 0, 0, Math.min(2000, work * (slowdown - 1)));
  }
  lastCpu = cpuMs();
};
const fps = () => {
  if (frameTimes.length < 2) return 0;
  const span = frameTimes[frameTimes.length - 1] - frameTimes[0];
  return span > 0 ? Math.round(((frameTimes.length - 1) * 1000 / span) * 10) / 10 : 0;
};
globalThis.sim_buttons = () => input;
globalThis.sim_pwm_set = (gpio, _freq, duty) => {
  if (gpio >= 0 && gpio <= 3) caselights[gpio] = Math.max(0, Math.min(65535, duty)) / 65535;
};
globalThis.backlight = () => {};

const { loadMicroPython } = await import(path.join(opt.sim, 'asyncify', 'micropython.mjs'));
const mp = await loadMicroPython({
  heapsize: 7 * 1024 * 1024,
  linebuffer: true,
  stdout: log,
  stderr: log,
});

/* -- Filesystem: firmware files, then the build, then saved /state ------- */
const mkdir = (p) => { try { mp.FS.mkdir(p); } catch { /* exists */ } };
const copyIn = (src, dst) => {
  for (const e of fs.readdirSync(src, { withFileTypes: true })) {
    if (e.name.startsWith('.')) continue;
    const s = path.join(src, e.name), d = `${dst}/${e.name}`;
    if (fs.statSync(s).isDirectory()) { mkdir(d); copyIn(s, d); }
    else mp.FS.writeFile(d, fs.readFileSync(s));
  }
};
const firmware = path.join(opt.sim, 'filesystem');
for (const e of fs.readdirSync(firmware, { withFileTypes: true })) {
  if (e.name === 'system' || e.name.startsWith('.')) continue;   // its demo system/ is replaced by ours
  const s = path.join(firmware, e.name);
  if (e.isDirectory()) { mkdir('/' + e.name); copyIn(s, '/' + e.name); }
  else mp.FS.writeFile('/' + e.name, fs.readFileSync(s));
}
mkdir('/system');
for (const [rel, file] of Object.entries(JSON.parse(fs.readFileSync(opt.files, 'utf8')))) {
  let dir = '/system';
  for (const part of rel.split('/').slice(0, -1)) mkdir(dir += '/' + part);
  mp.FS.writeFile(`/system/${rel}`, fs.readFileSync(file));
}
fs.mkdirSync(opt.state, { recursive: true });
mkdir('/state');
copyIn(opt.state, '/state');

const saveState = () => {
  try {
    for (const name of mp.FS.readdir('/state')) {
      if (name === '.' || name === '..') continue;
      const p = `/state/${name}`;
      if (mp.FS.isFile(mp.FS.stat(p).mode)) fs.writeFileSync(path.join(opt.state, name), mp.FS.readFile(p));
    }
  } catch (err) { log(`agent-runner: couldn't save /state: ${err}`); }
};
setInterval(saveState, 1000).unref();

/* -- PNG -------------------------------------------------------------- */
const crcTable = Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});
const crc32 = (buf) => {
  let c = 0xffffffff;
  for (const b of buf) c = crcTable[(c ^ b) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
};
const chunk = (type, data) => {
  const out = Buffer.alloc(12 + data.length);
  out.writeUInt32BE(data.length, 0);
  out.write(type, 4, 'ascii');
  data.copy(out, 8);
  out.writeUInt32BE(crc32(out.subarray(4, 8 + data.length)), 8 + data.length);
  return out;
};
const png = ({ rgba, w, h }, scale) => {
  const W = w * scale, H = h * scale, row = W * 3 + 1;
  const raw = Buffer.alloc(row * H);   // RGB, alpha dropped: the screen is opaque
  for (let y = 0; y < H; y++) {
    const sy = Math.floor(y / scale);
    for (let x = 0; x < W; x++) {
      const i = (sy * w + Math.floor(x / scale)) * 4, o = y * row + 1 + x * 3;
      raw[o] = rgba[i]; raw[o + 1] = rgba[i + 1]; raw[o + 2] = rgba[i + 2];
    }
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(W, 0); ihdr.writeUInt32BE(H, 4);
  ihdr[8] = 8; ihdr[9] = 2;   // 8-bit RGB
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0)),
  ]);
};

/* -- Control API ------------------------------------------------------ */
let crashed = null;
const mask = (list) => (list || '').split(',').filter(Boolean).reduce((m, n) => {
  if (!(n in BUTTONS)) throw new Error(`unknown button '${n}' (use ${Object.keys(BUTTONS).join(', ')})`);
  return m | BUTTONS[n];
}, 0);
const reply = (res, status, body, type = 'application/json') => {
  res.writeHead(status, { 'Content-Type': type });
  res.end(type === 'application/json' ? JSON.stringify(body) + '\n' : body);
};

const quit = () => { saveState(); process.exit(0); };
process.on('SIGTERM', quit);
process.on('SIGINT', quit);

http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://x');
  const q = url.searchParams;
  try {
    switch (url.pathname) {
      case '/status':
        return reply(res, 200, {
          app: opt.app || 'menu', frames, fps: fps(), slowdown, crashed,
          size: frame ? [frame.w, frame.h] : null,
          held: Object.keys(BUTTONS).filter((n) => input & BUTTONS[n]),
          caselights,
        });
      case '/screenshot': {
        if (!frame) return reply(res, 503, { error: 'no frame drawn yet' });
        const scale = Math.max(1, Math.min(8, parseInt(q.get('scale') || '4', 10)));
        return reply(res, 200, png(frame, scale), 'image/png');
      }
      case '/press': {
        const m = mask(q.get('buttons'));
        const ms = Math.max(0, parseInt(q.get('ms') || '150', 10));
        input |= m;
        await new Promise((r) => setTimeout(r, ms));
        input &= ~m;
        // give the app a couple of frames to see the release before replying
        const seen = frames;
        const until = Date.now() + 500;
        while (frames < seen + 2 && Date.now() < until) await new Promise((r) => setTimeout(r, 5));
        return reply(res, 200, { ok: true });
      }
      case '/hold':
        input = mask(q.get('buttons'));
        return reply(res, 200, { ok: true });
      case '/log': {
        const since = Math.max(0, parseInt(q.get('since') || '0', 10));
        return reply(res, 200, { lines: lines.slice(since), next: lines.length });
      }
      case '/quit':
        reply(res, 200, { ok: true });
        return setTimeout(quit, 10);
      default:
        return reply(res, 404, { error: 'not found' });
    }
  } catch (err) {
    return reply(res, 400, { error: String(err.message || err) });
  }
}).listen(parseInt(opt.port, 10), '127.0.0.1', () => log(`agent-runner: listening on 127.0.0.1:${opt.port}`));

/* -- Run -------------------------------------------------------------- */
const program = opt.app
  ? `launch(${JSON.stringify('/system/apps/' + opt.app)})`
  : 'exec(open("/system/main.py").read())';
try {
  await mp.runPython('import sys\nsys.path.insert(0, "/")\nimport badgeware');
  await mp.runPython(program);
  // an app that returned without blocking: drive its frame loop, as the web simulator does
  await mp.runPython('try:\n    while True:\n        _update(update)\nexcept NameError:\n    pass\n');
  log('agent-runner: the program ended');
} catch (err) {
  crashed = String(err.message || err);
  log(crashed);
  log('agent-runner: the program crashed; the last frame stays up');
}
