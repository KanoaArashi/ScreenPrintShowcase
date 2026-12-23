// 本機預覽工具（不屬於發布的網頁）
// 1) 看模型： node tools/preview.mjs --glb assets/press.glb --out /tmp/x.png --bpos 1.6,-2.2,1.6 --btarget 0,0,0.9
//    --bpos / --btarget 用 Blender 座標（Z 朝上，操作者站在 -Y）；--pos / --target 用 three.js 座標（Y 朝上）。
//    --glb 可用逗號接多個檔；--hide 名稱,名稱 可隱藏節點；--size 1200x800；--fov 35；--light 亮背景
// 2) 看網頁： node tools/preview.mjs --page --go 3.5 --out /tmp/p.png [--size 1440x900] [--query "?check"]
//    --go 是捲動進度（第幾段，可帶小數）；--wait 毫秒（預設 900）；--mobile 用手機直式尺寸
//    --eval "JS 運算式" 會在截圖前執行並把結果印出來
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const TOOLS = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(TOOLS, '..');
const THREE_DIR = path.join(TOOLS, 'node_modules', 'three');
const THREE_VER = JSON.parse(fs.readFileSync(path.join(THREE_DIR, 'package.json'), 'utf8')).version;

const args = {};
for (let i = 2; i < process.argv.length; i++) {
  const a = process.argv[i];
  if (!a.startsWith('--')) continue;
  const next = process.argv[i + 1];
  if (next === undefined || next.startsWith('--')) args[a.slice(2)] = true;
  else { args[a.slice(2)] = next; i++; }
}

const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.glb': 'model/gltf-binary', '.png': 'image/png',
  '.jpg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml' };

const VIEWER = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{margin:0;height:100%;overflow:hidden}canvas{display:block}</style>
<script type="importmap">{"imports":{"three":"/__three/build/three.module.js","three/addons/":"/__three/examples/jsm/"}}</script></head><body>
<script type="module">
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
const q = new URLSearchParams(location.search);
const v3 = s => new THREE.Vector3(...s.split(',').map(Number));
const light = q.get('light') === '1';
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setSize(innerWidth, innerHeight); renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping; document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(light ? 0xd9d6cf : 0x2a2826);
const pmrem = new THREE.PMREMGenerator(renderer); scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.75;
const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(2.5, 4.5, 3.5); sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -3.5, right: 3.5, top: 3.5, bottom: -3.5, near: 0.1, far: 14 });
sun.shadow.bias = -0.0004; scene.add(sun);
const floor = new THREE.Mesh(new THREE.PlaneGeometry(30, 30), new THREE.MeshStandardMaterial({ color: light ? 0xcfcbc3 : 0x3a3735, roughness: 0.95 }));
floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);
const camera = new THREE.PerspectiveCamera(Number(q.get('fov') || 35), innerWidth / innerHeight, 0.01, 100);
const loader = new GLTFLoader(); const names = [];
const hide = (q.get('hide') || '').split(',').filter(Boolean);
try {
  for (const url of q.get('glb').split(',')) {
    const g = await loader.loadAsync('/' + url);
    g.scene.traverse(o => { names.push(o.name); if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } if (hide.includes(o.name)) o.visible = false; });
    scene.add(g.scene);
  }
  const box = new THREE.Box3().setFromObject(scene.children[scene.children.length - 1]);
  const size = box.getSize(new THREE.Vector3());
  let target = box.getCenter(new THREE.Vector3());
  let pos = target.clone().add(new THREE.Vector3(1, 0.7, 1.4).normalize().multiplyScalar(size.length() * 1.5));
  if (q.get('target')) target = v3(q.get('target'));
  if (q.get('pos')) pos = v3(q.get('pos'));
  camera.position.copy(pos); camera.lookAt(target);
  window.__info = { nodes: names.length, tris: renderer.info.render.triangles, bbox: [box.min.toArray(), box.max.toArray()] };
  renderer.render(scene, camera); window.__info.tris = renderer.info.render.triangles;
  requestAnimationFrame(() => { renderer.render(scene, camera); window.__ready = true; });
} catch (e) { window.__error = String(e && e.stack || e); window.__ready = true; }
</script></body></html>`;

const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://x');
  let p = decodeURIComponent(url.pathname);
  if (p === '/__viewer.html') { res.writeHead(200, { 'content-type': MIME['.html'] }); return res.end(VIEWER); }
  let file;
  if (p.startsWith('/__three/')) file = path.join(THREE_DIR, p.slice('/__three/'.length));
  else { if (p.endsWith('/')) p += 'index.html'; file = path.join(ROOT, p); }
  if (!file.startsWith(ROOT)) { res.writeHead(403); return res.end(); }
  fs.readFile(file, (err, buf) => {
    if (err) { res.writeHead(404); return res.end('not found'); }
    res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream', 'cache-control': 'no-store' });
    res.end(buf);
  });
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const base = `http://127.0.0.1:${server.address().port}`;

const b2t = s => { const [x, y, z] = s.split(',').map(Number); return [x, z, -y].join(','); };
let [w, h] = (args.size || (args.mobile ? '390x844' : '1280x800')).split('x').map(Number);
const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: Number(args.dpr || 1),
  isMobile: !!args.mobile, hasTouch: !!args.mobile });
const page = await ctx.newPage();
const logs = [];
page.on('console', m => { if (['error', 'warning'].includes(m.type())) logs.push(`[${m.type()}] ${m.text()}`); });
page.on('pageerror', e => logs.push(`[pageerror] ${e.message}`));
// 網頁從 CDN 載入 three.js；本機預覽時改由 node_modules 提供，字體等其他外部請求直接略過
await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, route => {
  const u = route.request().url();
  const m = u.match(/\/npm\/three@[^/]+\/(.*)$/) || u.match(/unpkg\.com\/three@[^/]+\/(.*)$/);
  if (m) {
    const f = path.join(THREE_DIR, m[1].split('?')[0]);
    if (fs.existsSync(f)) return route.fulfill({ status: 200, contentType: 'text/javascript', body: fs.readFileSync(f) });
  }
  return route.abort();
});

const out = args.out || path.join(TOOLS, 'preview.png');
try {
  if (args.page) {
    await page.goto(base + '/index.html' + (args.query || ''), { waitUntil: 'load' });
    await page.waitForFunction(() => window.__show && window.__show.ready === true, null, { timeout: 60000 }).catch(() => logs.push('[preview] __show.ready 沒有在 60 秒內變成 true'));
    if (args.go !== undefined) await page.evaluate(p => window.__show && window.__show.go(Number(p)), args.go);
    await page.waitForTimeout(Number(args.wait || 900));
    if (args.eval) console.log('eval:', JSON.stringify(await page.evaluate(args.eval)));
  } else {
    const q = new URLSearchParams({ glb: args.glb });
    if (args.bpos) q.set('pos', b2t(args.bpos)); else if (args.pos) q.set('pos', args.pos);
    if (args.btarget) q.set('target', b2t(args.btarget)); else if (args.target) q.set('target', args.target);
    for (const k of ['fov', 'hide']) if (args[k]) q.set(k, args[k]);
    if (args.light) q.set('light', '1');
    await page.goto(base + '/__viewer.html?' + q, { waitUntil: 'load' });
    await page.waitForFunction(() => window.__ready === true, null, { timeout: 60000 });
    const err = await page.evaluate(() => window.__error);
    if (err) logs.push('[viewer] ' + err);
    console.log('info:', JSON.stringify(await page.evaluate(() => window.__info)));
  }
  await page.screenshot({ path: out });
  console.log('saved', out, `(three ${THREE_VER})`);
} finally {
  if (logs.length) console.log(logs.slice(0, 30).join('\n'));
  await browser.close(); server.close();
}
