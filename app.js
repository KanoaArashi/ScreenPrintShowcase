/* js/app.js — 引擎
   載入模型與貼圖 → 依捲動進度 p 呼叫兩個動畫模組 → 算鏡頭（推薦鏡位＋自由視角）→ 擺標註 → 繪製。
   文字與版面在 index.html（window.SHOW_CONFIG、window.SHOW_UI）；各步驟的動作在 tl-stencil.js、tl-press.js。
   three.js 用動態 import 載入，載不到時改成純文字模式（body.no3d），不會讓整頁壞掉。 */

/* @region:基本設定與工具 */
const CFG = window.SHOW_CONFIG;
const UI = window.SHOW_UI;
const { SECTIONS, STUDIO, QUALITY, VIEW } = CFG;
const N = SECTIONS.length;
const CHECK = new URLSearchParams(location.search).has('check');
const REDUCED = window.matchMedia('(prefers-reduced-motion: reduce)');

// 段落內的時間分配（小數部分）：0.12–0.82 播放動作，0.80–1.00 飛往下一段鏡位
const ACT_START = 0.12;
const ACT_END = 0.82;
const FLY_START = 0.80;
const SNAP_JUMP = 1.25;        // 進度一次跳超過這麼多段（點步驟列、拖捲軸）就直接切過去，不做阻尼
const DEG = Math.PI / 180;

const ASSET_GLB = [
  { key: 'press', url: 'assets/press.glb' },
  { key: 'printer', url: 'assets/printer.glb' },
];
const ASSET_TEX = [
  { key: 'art', url: 'assets/art.jpg', srgb: true, fallback: [150, 140, 125] },
  { key: 'inkRed', url: 'assets/ink_red.png', fallback: [0, 0, 0] },            // 白 = 印上油墨
  { key: 'inkBlack', url: 'assets/ink_black.png', fallback: [0, 0, 0] },
  { key: 'stencilRed', url: 'assets/stencil_red.png', fallback: [255, 255, 255] },   // 白 = 有塑膠
  { key: 'stencilBlack', url: 'assets/stencil_black.png', fallback: [255, 255, 255] },
];
// 整體預設鏡位（段落在 SECTIONS 和 CAMERAS 都沒寫鏡位時使用）：全景
const DEFAULT_CAMERA = { pos: [0.1, 2.23, 4.7], target: [-0.9, 0.85, 0], portrait: { pos: [0.4, 3.12, 9.22], target: [-0.9, 0.8, 0] } };

const clamp = (t, a = 0, b = 1) => Math.min(b, Math.max(a, t));
const lerp = (a, b, t) => a + (b - a) * t;
const ease = (t) => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };
const span = (p, a, b) => (b === a ? (p >= b ? 1 : 0) : clamp((p - a) / (b - a), 0, 1));
const indexOfId = new Map(SECTIONS.map((s, i) => [s.id, i]));
const sectionIndex = (id) => (indexOfId.has(id) ? indexOfId.get(id) : -1);
const secOf = (p) => clamp(Math.floor(p), 0, N - 1);
const warned = new Set();
function warnOnce(msg, extra) {
  if (warned.has(msg)) return;
  warned.add(msg);
  if (extra !== undefined) console.warn('[show] ' + msg, extra); else console.warn('[show] ' + msg);
}
/* @endregion:基本設定與工具 */

/* @region:狀態 */
let THREE = null;
let renderer = null, scene = null, camera = null, composer = null;
let canvas = document.getElementById('stage');
let modelRoot = null, dome = null, keyLight = null;
let ctx = null;

const nodes = Object.create(null);      // 名稱 → Object3D（兩個 GLB 的所有節點）
const tex = {};                         // art / inkRed / inkBlack / stencilRed / stencilBlack
const missing = [];                     // 載不到的檔案
const moduleIssues = [];                // 動畫模組的問題（載入失敗、執行時丟例外）
const nodeMisses = new Set();           // ?check 時記下動畫模組找過但不存在的節點名稱
const timelines = [];                   // { name, mod }
let CAMERAS = {};                       // 兩個模組的 CAMERAS 合併

let p = UI.progress();                  // 目前畫面用的進度（加了阻尼）
let pinned = null;                      // __show.go() 之後暫時固定的進度
let W = 1, H = 1, isPortrait = false, isMobile = false;
let poses = [];                         // 每段的推薦鏡位（已換成球座標）
let started = false, dirty = true, rafId = 0, lastT = 0, prevRendered = false;
let bloomOn = false, bloomLoading = false;
const info = { nodes: 0, meshes: 0, triangles: 0 };
/* @endregion:狀態 */

/* @region:除錯介面 */
/* window.__show：
   ready   模型載入、第一格畫完後變成 true（改成純文字模式時也會是 true，此時 mode === 'no3d'）
   mode    'loading' | '3d' | 'no3d'
   p       目前進度（唯讀）
   go(p)   立刻跳到進度 p（不做阻尼），同時把頁面捲到對應位置
   view(az, pol, zoom)  設定自由視角的偏移：az 水平角（度，正值＝鏡頭往右繞）、pol 仰角（度，正值＝鏡頭往上）、
                        zoom 縮放倍率（1 = 推薦距離，2 = 放大兩倍）。不給參數就只回傳目前的值。
   bloom(on)            開關柔光
   issues  ?check 列出的問題；missing 載不到的檔案；ctx 傳給動畫模組的同一個物件 */
const show = {
  ready: false,
  mode: 'loading',
  issues: [],
  missing,
  ctx: null,
  go(value) {
    const target = clamp(Number(value) || 0, 0, N);
    UI.measure();
    window.scrollTo(0, UI.scrollYFor(target));
    UI.sync();
    if (show.mode !== '3d') return target;
    pinned = { p: target, raw: UI.progress() };
    p = target;
    snapView();
    renderNow();
    return target;
  },
  view(az, pol, zoom) {
    if (show.mode === '3d' && (az !== undefined || pol !== undefined || zoom !== undefined)) {
      setView((Number(az) || 0) * DEG, (Number(pol) || 0) * DEG, zoom === undefined ? 1 : Number(zoom) || 1);
      renderNow();
    }
    return { az: view.az / DEG, pol: view.el / DEG, zoom: view.zoom };
  },
  bloom(on) { setBloom(!!on); return !!on; },
};
Object.defineProperty(show, 'p', { get: () => p, enumerable: true });
window.__show = show;
/* @endregion:除錯介面 */

/* @region:啟動 */
const loadHint = document.getElementById('loadhint');
const loadBar = loadHint.querySelector('.bar i');
const loadTxt = loadHint.querySelector('.txt');
function setLoad(frac) {
  const pct = Math.round(clamp(frac) * 100);
  loadBar.style.width = pct + '%';
  loadTxt.textContent = '載入 3D 模型 ' + pct + '%';
}
function hideLoad() {
  loadHint.classList.add('is-done');
  setTimeout(() => { loadHint.hidden = true; }, 500);
}

// 改成純文字模式
function fail(reason, err) {
  if (err !== undefined) console.warn('[show] ' + reason, err); else console.warn('[show] ' + reason);
  show.mode = 'no3d';
  started = false;
  UI.setNo3d(reason);
  hideLoad();
  runCheck();
  show.ready = true;
}

function hasWebGL2() {
  try { return !!document.createElement('canvas').getContext('webgl2'); } catch (e) { return false; }
}
function withTimeout(promise, ms) {
  return new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error('逾時')), ms);
    promise.then((v) => { clearTimeout(t); resolve(v); }, (e) => { clearTimeout(t); reject(e); });
  });
}

async function boot() {
  if (UI.isNo3d()) { show.mode = 'no3d'; show.ready = true; return; }
  loadHint.hidden = false;
  setLoad(0.02);
  if (!hasWebGL2()) return fail('這個瀏覽器不支援 WebGL');

  // 1. three.js（從 CDN，經 importmap）
  let GLTFLoader, RoomEnvironment;
  try {
    const [core, gltf, room] = await withTimeout(Promise.all([
      import('three'),
      import('three/addons/loaders/GLTFLoader.js'),
      import('three/addons/environments/RoomEnvironment.js'),
    ]), 30000);
    THREE = core; GLTFLoader = gltf.GLTFLoader; RoomEnvironment = room.RoomEnvironment;
  } catch (err) {
    return fail('three.js 載入失敗', err);
  }
  setLoad(0.2);

  // 2. 兩個動畫模組（其中一個壞掉時，另一個照常運作）
  for (const name of ['tl-stencil', 'tl-press']) {
    try {
      timelines.push({ name, mod: await import(`./${name}.js`) });
    } catch (err) {
      moduleIssues.push(`動畫模組 ${name}.js 載入失敗：${err && err.message ? err.message : err}`);
      console.error(`[show] 動畫模組 ${name}.js 載入失敗`, err);
    }
  }
  for (const t of timelines) {
    const cams = t.mod.CAMERAS || {};
    for (const id of Object.keys(cams)) {
      if (CAMERAS[id]) moduleIssues.push(`CAMERAS 的 ${id} 在兩個動畫模組都有定義（以 ${t.name}.js 為準）`);
      CAMERAS[id] = cams[id];
    }
  }

  // 3. 繪圖器與攝影棚
  try {
    buildRenderer();
    buildStudio(RoomEnvironment);
  } catch (err) {
    return fail('無法建立 3D 畫面', err);
  }
  buildCallouts();
  resize();

  // 4. 模型與貼圖
  const loadedGlb = await loadAssets(GLTFLoader);
  if (loadedGlb === 0) return fail('3D 模型載入失敗');

  // 5. 交給動畫模組
  ctx = makeContext();
  show.ctx = ctx;
  for (const t of timelines) {
    if (typeof t.mod.setup !== 'function') { moduleIssues.push(`動畫模組 ${t.name}.js 沒有匯出 setup(ctx)`); continue; }
    try { await t.mod.setup(ctx); } catch (err) {
      moduleIssues.push(`${t.name}.js 的 setup 丟出例外：${err && err.message ? err.message : err}`);
      console.error(`[show] ${t.name}.js setup`, err);
    }
  }

  // 6. 開始
  show.mode = '3d';
  started = true;
  bindCallouts();
  bindInput();
  p = UI.progress();
  document.body.classList.add('is-3d');
  if (QUALITY.bloom) setBloom(true);
  renderNow();
  renderNow();            // 第二格：陰影與環境貼圖都就緒
  info.triangles = renderer.info.render.triangles;
  hideLoad();
  runCheck();
  if (missing.length) console.warn('[show] 檔案缺漏：' + missing.join('、'));
  requestAnimationFrame(() => { show.ready = true; });
}
/* @endregion:啟動 */

/* @region:載入 */
/* 兩個 GLB 和五張貼圖一起載；任何一個檔案缺少都不會中斷，缺的記在 missing。回傳載到幾個 GLB。 */
async function loadAssets(GLTFLoader) {
  const loader = new GLTFLoader();
  const texLoader = new THREE.TextureLoader();
  const weight = { glb: 3, tex: 0.5 };
  const total = ASSET_GLB.length * weight.glb + ASSET_TEX.length * weight.tex;
  const part = new Map();
  const bump = (key, w, frac) => {
    part.set(key, w * clamp(frac));
    let sum = 0;
    part.forEach((v) => { sum += v; });
    setLoad(0.2 + 0.8 * (sum / total));
  };

  const glbJobs = ASSET_GLB.map((a) => loader.loadAsync(a.url, (ev) => {
    if (ev && ev.lengthComputable && ev.total > 0) bump(a.key, weight.glb, ev.loaded / ev.total * 0.95);
  }).then((gltf) => { bump(a.key, weight.glb, 1); return gltf; }, (err) => {
    missing.push(a.url); bump(a.key, weight.glb, 1);
    console.warn(`[show] 載不到 ${a.url}`, err && err.message ? err.message : err);
    return null;
  }));

  const texJobs = ASSET_TEX.map((a) => texLoader.loadAsync(a.url).then((t) => t, () => {
    missing.push(a.url);
    console.warn(`[show] 載不到 ${a.url}（改用單色代替）`);
    const t = new THREE.DataTexture(new Uint8Array([...a.fallback, 255]), 1, 1);
    t.userData.missing = true;
    return t;
  }).then((t) => {
    t.flipY = false;                       // GLB 的 UV 原點在左上，貼圖不翻轉才能直接套
    t.colorSpace = a.srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
    t.needsUpdate = true;
    tex[a.key] = t;
    bump(a.key, weight.tex, 1);
  }));

  const gltfs = await Promise.all(glbJobs);
  await Promise.all(texJobs);

  let count = 0;
  gltfs.forEach((gltf, i) => {
    if (!gltf) return;
    count++;
    registerModel(gltf, ASSET_GLB[i].key);
  });
  return count;
}

/* 把 GLB 加進場景：登記節點名稱、開啟陰影、記下初始姿態。
   名稱用 glTF 檔裡的原始節點名稱（GLTFLoader 遇到重複名稱會自動加 _1、_2，這裡不受影響）。 */
function registerModel(gltf, key) {
  const json = gltf.parser.json;
  const assoc = gltf.parser.associations;
  gltf.scene.name = key + '_scene';
  gltf.scene.traverse((o) => {
    o.userData.base = { position: o.position.clone(), quaternion: o.quaternion.clone(), scale: o.scale.clone() };
    if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; info.meshes++; }
    const a = assoc.get(o);
    let name = o.name;
    if (a && a.nodes !== undefined && json.nodes[a.nodes] && json.nodes[a.nodes].name) name = json.nodes[a.nodes].name;
    else if (a && a.nodes === undefined) name = '';        // 多材質物件拆出來的子網格，不是獨立節點
    if (!name) return;
    if (nodes[name]) { moduleIssues.push(`節點名稱重複：${name}（${key}.glb）`); return; }
    nodes[name] = o;
    info.nodes++;
  });
  modelRoot.add(gltf.scene);
}
/* @endregion:載入 */

/* @region:攝影棚 */
function buildRenderer() {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: 'high-performance' });
  const maps = { aces: THREE.ACESFilmicToneMapping, neutral: THREE.NeutralToneMapping, agx: THREE.AgXToneMapping };
  renderer.toneMapping = maps[STUDIO.toneMapping] || THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = STUDIO.exposure === undefined ? 1 : STUDIO.exposure;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const size = shadowSize();
  renderer.shadowMap.enabled = size > 0;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); });
  canvas.addEventListener('webglcontextrestored', () => invalidate());
}

function shadowSize() {
  const mobile = window.matchMedia('(max-width: 720px)').matches;
  const q = mobile && QUALITY.mobile ? { ...QUALITY, ...QUALITY.mobile } : QUALITY;
  return Math.max(0, Number(q.shadowMap) || 0);
}

function buildStudio(RoomEnvironment) {
  scene = new THREE.Scene();
  const horizon = new THREE.Color(STUDIO.background.horizon);
  const top = new THREE.Color(STUDIO.background.top);
  renderer.setClearColor(top, 1);

  // 環境反射：柔光棚
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = STUDIO.envIntensity;
  pmrem.dispose();

  // 霧：顏色跟地平線一樣，遠處的地面就會融進背景
  scene.fog = new THREE.Fog(horizon, STUDIO.fog.near, STUDIO.fog.far);

  // 背景：跟著鏡頭走的大圓頂，地平線到頭頂的漸層
  const cv = document.createElement('canvas');
  cv.width = 4; cv.height = 256;
  const g = cv.getContext('2d');
  const grad = g.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0, '#' + top.getHexString());
  grad.addColorStop(0.24, '#' + top.getHexString());
  grad.addColorStop(0.5, '#' + horizon.getHexString());
  grad.addColorStop(1, '#' + horizon.getHexString());
  g.fillStyle = grad; g.fillRect(0, 0, 4, 256);
  const domeTex = new THREE.CanvasTexture(cv);
  domeTex.colorSpace = THREE.SRGBColorSpace;
  domeTex.generateMipmaps = false;
  domeTex.minFilter = THREE.LinearFilter;
  // three.js 的霧是在色調映射之後才混色的，所以圓頂也不做色調映射，地平線的顏色才會和霧一模一樣
  dome = new THREE.Mesh(
    new THREE.SphereGeometry(90, 32, 24),
    new THREE.MeshBasicMaterial({ map: domeTex, side: THREE.BackSide, fog: false, depthWrite: false, toneMapped: false, dithering: true })
  );
  dome.renderOrder = -10;
  dome.frustumCulled = false;
  scene.add(dome);

  // 地面：深色、略帶反光；陰影另外用一片只畫陰影的平面，濃度由 STUDIO.floor.shadow 控制
  const floor = new THREE.Mesh(
    new THREE.CircleGeometry(70, 72),
    new THREE.MeshStandardMaterial({ color: STUDIO.floor.color, roughness: STUDIO.floor.roughness, metalness: 0,
      envMapIntensity: STUDIO.floor.reflect === undefined ? 0.4 : STUDIO.floor.reflect, dithering: true,
      polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 2 })
  );
  floor.rotation.x = -Math.PI / 2;
  scene.add(floor);
  const catcher = new THREE.Mesh(
    new THREE.CircleGeometry(9, 48),
    new THREE.ShadowMaterial({ opacity: STUDIO.floor.shadow, color: 0x000000 })
  );
  catcher.rotation.x = -Math.PI / 2;
  catcher.position.set(-0.9, 0.001, 0);
  catcher.receiveShadow = true;
  catcher.renderOrder = -5;
  scene.add(catcher);

  // 主燈（投影）
  const k = STUDIO.key;
  keyLight = new THREE.DirectionalLight(k.color, k.intensity);
  keyLight.position.fromArray(k.pos);
  keyLight.target.position.fromArray(k.target);
  const size = shadowSize();
  if (size > 0) {
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(size, size);
    Object.assign(keyLight.shadow.camera, { left: -2.9, right: 2.9, top: 2.6, bottom: -2.6, near: 0.5, far: 16 });
    keyLight.shadow.bias = -0.0004;
    keyLight.shadow.normalBias = 0.004;
  }
  scene.add(keyLight, keyLight.target);

  // 兩盞彩色聚光燈（邊緣光）
  (STUDIO.spots || []).forEach((s) => {
    const spot = new THREE.SpotLight(s.color, s.intensity, 0, (s.angle || 34) * DEG, s.penumbra === undefined ? 0.8 : s.penumbra, 2);
    spot.position.fromArray(s.pos);
    spot.target.position.fromArray(s.target);
    scene.add(spot, spot.target);
  });

  modelRoot = new THREE.Group();
  modelRoot.name = 'models';
  scene.add(modelRoot);

  camera = new THREE.PerspectiveCamera(VIEW.fov, 1, 0.05, 300);
}

/* 柔光（可選）：第一次開啟時才載入後製模組 */
async function setBloom(on) {
  bloomOn = on;
  if (!on || composer || bloomLoading || !renderer) { invalidate(); return; }
  bloomLoading = true;
  try {
    const base = 'three/addons/postprocessing/';
    const [ec, rp, ub, op] = await Promise.all([
      import(base + 'EffectComposer.js'), import(base + 'RenderPass.js'),
      import(base + 'UnrealBloomPass.js'), import(base + 'OutputPass.js'),
    ]);
    const target = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4 });
    composer = new ec.EffectComposer(renderer, target);
    composer.addPass(new rp.RenderPass(scene, camera));
    const b = STUDIO.bloom || {};
    composer.addPass(new ub.UnrealBloomPass(new THREE.Vector2(W, H), b.strength === undefined ? 0.22 : b.strength,
      b.radius === undefined ? 0.5 : b.radius, b.threshold === undefined ? 0.92 : b.threshold));
    composer.addPass(new op.OutputPass());
    composer.setPixelRatio(renderer.getPixelRatio());
    composer.setSize(W, H);
  } catch (err) {
    bloomOn = false;
    warnOnce('柔光模組載入失敗，維持關閉', err);
  }
  bloomLoading = false;
  invalidate();
}
/* @endregion:攝影棚 */

/* @region:動畫模組 */
/* 傳給 setup(ctx)／update(ctx, p) 的物件（SPEC 6.2）。 */
function makeContext() {
  // ?check 時記下模組找過但不存在的節點名稱，方便抓打錯字
  const nodeView = CHECK ? new Proxy(nodes, {
    get(target, key) {
      if (typeof key === 'string' && !(key in target)) nodeMisses.add(key);
      return target[key];
    },
  }) : nodes;
  return {
    THREE, scene, renderer, camera,
    nodes: nodeView,
    tex,
    config: CFG,
    sections: SECTIONS,
    missing,
    timing: { actStart: ACT_START, actEnd: ACT_END, flyStart: FLY_START },
    index: sectionIndex,
    // 段落 id 的動作進度 0–1：小數部分 0.12 之前是 0、0.82 之後是 1（之後的段落也一直是 1）
    local(progress, id) {
      const i = sectionIndex(id);
      if (i < 0) { warnOnce(`local()：沒有 ${id} 這個段落`); return 0; }
      const t = (progress - i - ACT_START) / (ACT_END - ACT_START);
      return t < 1e-9 ? 0 : t > 1 - 1e-9 ? 1 : t;        // 邊界吸附，避免浮點誤差讓 0 和 1 差一點點
    },
    span, ease, clamp, lerp,
    // 某個節點底下的所有網格（多材質物件會被拆成好幾個子網格）
    meshes(name) {
      const out = [];
      const root = nodes[name];
      if (root) root.traverse((o) => { if (o.isMesh) out.push(o); });
      return out;
    },
    // 模組非同步改了東西（例如畫好一張畫布貼圖）之後呼叫，要求重畫一格
    invalidate,
  };
}

function updateTimelines() {
  for (const t of timelines) {
    if (t.dead || typeof t.mod.update !== 'function') continue;
    try { t.mod.update(ctx, p); } catch (err) {
      if (!t.errored) {
        t.errored = true;
        moduleIssues.push(`${t.name}.js 的 update 丟出例外（p = ${p.toFixed(3)}）：${err && err.message ? err.message : err}`);
        console.error(`[show] ${t.name}.js update`, err);
        runCheck();
      }
    }
  }
}
/* @endregion:動畫模組 */

/* @region:推薦鏡位 */
/* 每段一組 { pos, target }：SECTIONS[i].camera 優先，其次動畫模組的 CAMERAS[id]，再其次整體預設。
   直式螢幕（高大於寬）有 cameraPortrait／portrait 就用它，沒有就把橫式鏡位拉遠代替。 */
const okVec = (v) => Array.isArray(v) && v.length === 3 && v.every((n) => typeof n === 'number' && isFinite(n));
const okPose = (c) => !!c && okVec(c.pos) && okVec(c.target);

function cameraSources(s) {
  const mod = CAMERAS[s.id];
  return {
    landscape: okPose(s.camera) ? s.camera : okPose(mod) ? mod : null,
    portrait: okPose(s.cameraPortrait) ? s.cameraPortrait : mod && okPose(mod.portrait) ? mod.portrait : null,
  };
}

function toPose(c, pull) {
  const dx = c.pos[0] - c.target[0], dy = c.pos[1] - c.target[1], dz = c.pos[2] - c.target[2];
  const r = Math.max(0.05, Math.hypot(dx, dy, dz));
  return { t: [c.target[0], c.target[1], c.target[2]], r: r * pull, th: Math.atan2(dx, dz), el: Math.asin(clamp(dy / r, -1, 1)) };
}

function resolvePoses() {
  // 橫式鏡位是照 16:10 左右的畫面抓的；視窗比較窄時自動拉遠一點，主體才不會被左右裁掉
  const aspect = W / Math.max(1, H);
  const fit = isPortrait ? 1 : Math.pow(clamp(1.6 / aspect, 1, 1.8), 0.8);
  poses = SECTIONS.map((s) => {
    const src = cameraSources(s);
    if (isPortrait) {
      if (src.portrait) return toPose(src.portrait, 1);
      if (src.landscape) return toPose(src.landscape, VIEW.portraitPullback || 1.6);
      return toPose(DEFAULT_CAMERA.portrait, 1);
    }
    return toPose(src.landscape || DEFAULT_CAMERA, fit);
  });
}

const basePose = { t: [0, 0, 0], r: 1, th: 0, el: 0 };

/* 進度 p 的推薦鏡位。段落 i 的小數部分 0.80–1.00 飛往段落 i+1：
   注視點走直線，鏡頭繞著注視點轉（方位角、仰角、距離各自內插）；
   兩個鏡位離得遠時，中途把鏡頭拉高、拉遠一點，避免穿過模型。 */
function poseAt(progress, out) {
  const i = secOf(progress);
  const f = progress - i;
  const A = poses[i];
  if (f <= FLY_START || i >= N - 1) {
    out.t[0] = A.t[0]; out.t[1] = A.t[1]; out.t[2] = A.t[2];
    out.r = A.r; out.th = A.th; out.el = A.el;
    return 0;
  }
  const B = poses[i + 1];
  const t = ease((f - FLY_START) / (1 - FLY_START));
  for (let k = 0; k < 3; k++) out.t[k] = lerp(A.t[k], B.t[k], t);
  let dth = (B.th - A.th) % (Math.PI * 2);
  if (dth > Math.PI) dth -= Math.PI * 2;
  if (dth < -Math.PI) dth += Math.PI * 2;
  out.th = A.th + dth * t;
  out.el = lerp(A.el, B.el, t);
  out.r = Math.exp(lerp(Math.log(A.r), Math.log(B.r), t));
  const far = Math.hypot(B.t[0] - A.t[0], B.t[1] - A.t[1], B.t[2] - A.t[2]);
  const lift = ease(span(far, 0.5, 1.6)) * Math.sin(Math.PI * t);
  out.r *= 1 + 0.3 * lift;
  out.el = Math.min(out.el + 0.2 * lift, 1.35);
  return t;
}
/* @endregion:推薦鏡位 */

/* @region:自由視角 */
/* 三個偏移量：az 水平角、el 仰角、zoom 縮放倍率，疊在推薦鏡位上（繞著注視點的球座標）。
   g 開頭的是目標值，畫面用的值每一格往目標靠近，所以按鈕縮放和「回到推薦視角」都是平滑的。 */
const view = { az: 0, el: 0, zoom: 1, gAz: 0, gEl: 0, gZoom: 1, rate: 18 };
const RATE_DRAG = 20, RATE_RESET = 5.5;
const DRAG_K = 0.005;                 // 每拖 1px 轉幾弧度
let lastSec = -1, lastFlying = false;
let baseEl = 0;                       // 目前推薦鏡位的仰角（用來限制上下角度）
const resetBtn = document.getElementById('vc-reset');

function pitchRange() {
  return [Math.min(VIEW.pitchMin * DEG, baseEl), Math.max(VIEW.pitchMax * DEG, baseEl)];
}
function clampGoals() {
  const [lo, hi] = pitchRange();
  view.gEl = clamp(view.gEl, lo - baseEl, hi - baseEl);
  view.gZoom = clamp(view.gZoom, VIEW.zoomMin, VIEW.zoomMax);
}
function viewTouched() {
  return Math.abs(view.gAz) > 0.01 || Math.abs(view.gEl) > 0.01 || Math.abs(Math.log(view.gZoom)) > 0.02;
}
function syncResetButton() {
  const want = viewTouched();
  if (resetBtn.hidden === !want) return;
  if (!want && document.activeElement === resetBtn) document.getElementById('vc-in').focus();
  resetBtn.hidden = !want;
}
function rotateBy(dAz, dEl) {
  view.gAz += dAz; view.gEl += dEl; view.rate = RATE_DRAG;
  clampGoals(); syncResetButton(); requestTick();
}
function zoomBy(factor) {
  view.gZoom *= factor; view.rate = RATE_DRAG;
  clampGoals(); syncResetButton(); requestTick();
}
function resetView() {
  // 先把水平角收進 ±180°，才會走最短的方向轉回去
  const turns = Math.round(view.az / (Math.PI * 2)) * Math.PI * 2;
  view.az -= turns;
  view.gAz = 0; view.gEl = 0; view.gZoom = 1; view.rate = RATE_RESET;
  syncResetButton(); requestTick();
}
function setView(az, el, zoom) {
  view.gAz = az; view.gEl = el; view.gZoom = zoom;
  clampGoals();
  view.az = view.gAz; view.el = view.gEl; view.zoom = view.gZoom;
  syncResetButton();
}
function snapView() { setView(0, 0, 1); }

// 每一格：畫面用的偏移量往目標靠近。回傳這一格有沒有變。
function stepView(dt) {
  const dz = Math.log(view.gZoom / view.zoom);
  const dAz = view.gAz - view.az, dEl = view.gEl - view.el;
  if (dAz === 0 && dEl === 0 && dz === 0) return false;
  if (REDUCED.matches || (Math.abs(dAz) < 0.0004 && Math.abs(dEl) < 0.0004 && Math.abs(dz) < 0.0004)) {
    view.az = view.gAz; view.el = view.gEl; view.zoom = view.gZoom;
    return true;
  }
  const k = 1 - Math.exp(-view.rate * dt);
  view.az += dAz * k; view.el += dEl * k; view.zoom *= Math.exp(dz * k);
  return true;
}

function applyCamera() {
  const flying = poseAt(p, basePose);
  baseEl = basePose.el;

  // 換到新段落（或開始飛往下一段）時，自由視角平滑歸零
  const sec = secOf(p), isFlying = flying > 0;
  if (lastSec >= 0 && (sec !== lastSec || (isFlying && !lastFlying)) && VIEW.resetOnStep !== false && viewTouched() && !dragging()) resetView();
  lastSec = sec; lastFlying = isFlying;

  // 推薦鏡位（球座標）＋偏移量
  const [lo, hi] = pitchRange();
  let el = clamp(basePose.el + view.el, lo, hi);
  const r = basePose.r / clamp(view.zoom, VIEW.zoomMin, VIEW.zoomMax);
  const floorSin = (0.06 - basePose.t[1]) / r;            // 鏡頭至少離地 6 公分
  if (Math.sin(el) < floorSin) el = Math.asin(clamp(floorSin, -1, 1));
  const th = basePose.th + view.az;
  const ce = Math.cos(el);
  camera.position.set(basePose.t[0] + r * Math.sin(th) * ce, basePose.t[1] + r * Math.sin(el), basePose.t[2] + r * Math.cos(th) * ce);
  camera.lookAt(basePose.t[0], basePose.t[1], basePose.t[2]);

  // 近裁面跟著距離調整（近拍不被切掉、遠景的深度精度夠用）
  const near = clamp(r * 0.04, 0.02, 0.4);
  if (Math.abs(near - camera.near) / camera.near > 0.2) { camera.near = near; camera.updateProjectionMatrix(); }
  camera.updateMatrixWorld();
  dome.position.copy(camera.position);
}

/* 輸入：滑鼠拖曳旋轉（水平＋垂直）；觸控水平拖曳旋轉、垂直滑動交給瀏覽器捲頁（touch-action: pan-y）；
   兩指捏合或 Ctrl＋滾輪縮放；鍵盤左右鍵旋轉、加減鍵縮放、0 歸零。 */
const pointers = new Map();
let pinchDist = 0;
const dragging = () => pointers.size > 0;

function bindInput() {
  const pinch = () => {
    const pts = [...pointers.values()];
    return pts.length >= 2 ? Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y) : 0;
  };
  canvas.addEventListener('pointerdown', (e) => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, touch: e.pointerType === 'touch' });
    try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* 有些瀏覽器在觸控時不給抓，沒關係 */ }
    pinchDist = pinch();
    document.body.classList.add('is-dragging');
  });
  canvas.addEventListener('pointermove', (e) => {
    const pt = pointers.get(e.pointerId);
    if (!pt) return;
    const dx = e.clientX - pt.x, dy = e.clientY - pt.y;
    pt.x = e.clientX; pt.y = e.clientY;
    if (pointers.size >= 2) {
      const d = pinch();
      if (pinchDist > 0 && d > 0) zoomBy(d / pinchDist);
      pinchDist = d;
      return;
    }
    rotateBy(-dx * DRAG_K, pt.touch ? 0 : dy * DRAG_K);
  });
  const release = (e) => {
    if (!pointers.delete(e.pointerId)) return;
    pinchDist = 0;
    if (!pointers.size) document.body.classList.remove('is-dragging');
  };
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', release);
  canvas.addEventListener('lostpointercapture', release);

  // 滾輪照常捲動頁面；Ctrl＋滾輪（含觸控板捏合）才縮放
  canvas.addEventListener('wheel', (e) => {
    if (!e.ctrlKey) return;
    e.preventDefault();
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? H : 1;
    zoomBy(Math.exp(-clamp(e.deltaY * unit, -120, 120) * 0.01));
  }, { passive: false });
  // Safari 的觸控板捏合
  let gestureStart = 1;
  canvas.addEventListener('gesturestart', (e) => { e.preventDefault(); gestureStart = view.gZoom; });
  canvas.addEventListener('gesturechange', (e) => {
    e.preventDefault();
    if (e.scale > 0) { view.gZoom = gestureStart * e.scale; zoomBy(1); }
  });

  canvas.addEventListener('keydown', (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === 'ArrowLeft') rotateBy(-8 * DEG, 0);
    else if (e.key === 'ArrowRight') rotateBy(8 * DEG, 0);
    else if (e.key === '+' || e.key === '=') zoomBy(1.2);
    else if (e.key === '-' || e.key === '_') zoomBy(1 / 1.2);
    else if (e.key === '0') resetView();
    else return;
    e.preventDefault();
  });

  document.getElementById('vc-in').addEventListener('click', () => zoomBy(1.25));
  document.getElementById('vc-out').addEventListener('click', () => zoomBy(1 / 1.25));
  resetBtn.addEventListener('click', resetView);

  window.addEventListener('scroll', requestTick, { passive: true });
  if (window.ResizeObserver) new ResizeObserver(onResize).observe(canvas);
  window.addEventListener('resize', onResize);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => { measureCallouts(); invalidate(); });
}
/* @endregion:自由視角 */

/* @region:標註 */
/* SECTIONS[i].callouts 的 part 是節點名稱：取節點的世界座標投影到螢幕，畫圓點、引線和文字標籤。
   只在該段落停在推薦鏡位時顯示；在畫面外、鏡頭後方、或會壓到說明卡／步驟列時隱藏；互相重疊時上下錯開。 */
const SVGNS = 'http://www.w3.org/2000/svg';
const calloutLayer = document.getElementById('callouts');
const callouts = [];
const cards = UI.sections.map((s) => s.querySelector('.card'));
const navEl = document.getElementById('steps');
const viewCtl = document.getElementById('viewctl');
const topEl = document.getElementById('top');
const progText = document.getElementById('mprog-text');
const LABEL_DX = 30, LABEL_DY = 22, DOT_R = 3.5;
let vA = null, vB = null;

function buildCallouts() {
  vA = new THREE.Vector3(); vB = new THREE.Vector3();
  const svg = document.createElementNS(SVGNS, 'svg');
  calloutLayer.appendChild(svg);
  SECTIONS.forEach((s, i) => (s.callouts || []).forEach((c) => {
    const plastic = /^su_(layer|rim)/.test(c.part);       // 藍綠色只留給模板塑膠
    const g = document.createElementNS(SVGNS, 'g');
    g.setAttribute('class', 'co-g' + (plastic ? ' is-plastic' : ''));
    const line = document.createElementNS(SVGNS, 'line');
    const dot = document.createElementNS(SVGNS, 'circle');
    dot.setAttribute('r', DOT_R);
    g.appendChild(line); g.appendChild(dot);
    svg.appendChild(g);
    const label = document.createElement('div');
    label.className = 'co-label' + (plastic ? ' is-plastic' : '');
    label.textContent = c.text;
    calloutLayer.appendChild(label);
    callouts.push({ sec: i, part: c.part, offset: Array.isArray(c.offset) ? c.offset : null, node: null, g, line, dot, label, w: 60, h: 22, x: 0, y: 0, lx: 0, ly: 0, side: 1, vy: -1, on: false, show: false });
  }));
  measureCallouts();
}
function bindCallouts() { callouts.forEach((c) => { c.node = nodes[c.part] || null; }); }
function measureCallouts() { callouts.forEach((c) => { c.w = c.label.offsetWidth || c.w; c.h = c.label.offsetHeight || c.h; }); }

// 節點（和它的上層）有沒有被隱藏、或材質是不是完全透明
function nodeShown(o) {
  if (o.isMesh && o.material && !Array.isArray(o.material) && o.material.transparent && o.material.opacity < 0.03) return false;
  for (let n = o; n; n = n.parent) if (!n.visible) return false;
  return true;
}

const hit = (r, l, t, rr, b) => l < r.right && rr > r.left && t < r.bottom && b > r.top;
function grow(rect, m) { return { left: rect.left - m, top: rect.top - m, right: rect.right + m, bottom: rect.bottom + m }; }

function obstacles(sec) {
  const out = [];
  const card = cards[sec] && cards[sec].getBoundingClientRect();
  if (card && card.width) out.push(grow(card, 8));
  if (progText.offsetParent !== null) {
    // 精簡頁首（手機、矮視窗）：避開頂部那一條
    out.push(grow(topEl.getBoundingClientRect(), 2));
  } else {
    // 步驟列：只算真的有字的那一欄
    let l = Infinity, t = Infinity, b = -Infinity;
    navEl.querySelectorAll('.grp').forEach((gEl) => {
      const r = gEl.getBoundingClientRect();
      if (!r.width) return;
      l = Math.min(l, r.left); t = Math.min(t, r.top); b = Math.max(b, r.bottom);
    });
    if (l < Infinity) out.push({ left: l - 8, top: t - 8, right: W + 8, bottom: b + 8 });
  }
  const vc = viewCtl.getBoundingClientRect();
  if (vc.width) out.push(grow(vc, 6));
  return out;
}

function updateCallouts() {
  const sec = secOf(p), f = p - sec;
  const live = f < FLY_START - 0.005 || sec === N - 1;
  const act = [];
  let obs = null;
  for (const c of callouts) {
    let ok = live && c.sec === sec && !!c.node && nodeShown(c.node);
    if (ok) {
      vA.setFromMatrixPosition(c.node.matrixWorld);
      if (c.offset) { vA.x += c.offset[0]; vA.y += c.offset[1]; vA.z += c.offset[2]; }   // 標註位置的微調（世界座標，公尺）
      vB.copy(vA).applyMatrix4(camera.matrixWorldInverse);
      if (vB.z > -camera.near) ok = false;
      else {
        vA.project(camera);
        c.x = (vA.x * 0.5 + 0.5) * W;
        c.y = (-vA.y * 0.5 + 0.5) * H;
        if (c.x < 6 || c.x > W - 6 || c.y < 6 || c.y > H - 6) ok = false;
      }
    }
    if (ok) {
      if (!obs) obs = obstacles(sec);
      if (obs.some((r) => hit(r, c.x - DOT_R, c.y - DOT_R, c.x + DOT_R, c.y + DOT_R))) ok = false;
    }
    c.show = ok;
    if (ok) act.push(c);
  }

  if (act.length) {
    // 標籤往外放：圓點在整組重心右邊的放右邊、左邊的放左邊；偏下的往下拉
    let cx = 0, cy = 0;
    act.forEach((c) => { cx += c.x; cy += c.y; });
    cx /= act.length; cy /= act.length;
    const top = progText.offsetParent !== null ? topEl.getBoundingClientRect().bottom + 4 : 8;
    const place = (c) => {
      c.lx = c.side > 0 ? c.x + LABEL_DX : c.x - LABEL_DX - c.w;
      c.ly = clamp(c.y + c.vy * LABEL_DY - c.h / 2, top, H - 8 - c.h);
    };
    const bad = (c) => c.lx < 8 || c.lx + c.w > W - 8 || obs.some((r) => hit(r, c.lx, c.ly, c.lx + c.w, c.ly + c.h));
    for (const c of act) {
      c.side = act.length === 1 ? (c.x > W * 0.7 ? -1 : 1) : (c.x >= cx ? 1 : -1);
      c.vy = act.length > 1 && c.y > cy + 24 ? 1 : -1;
      place(c);
      if (bad(c)) { c.side = -c.side; place(c); }
      if (bad(c)) { c.vy = -c.vy; place(c); }
      if (bad(c)) { c.side = -c.side; place(c); }
    }
    // 重疊的往下錯開
    const sorted = act.slice().sort((a, b) => a.ly - b.ly);
    for (let k = 1; k < sorted.length; k++) {
      const cur = sorted[k];
      for (let pass = 0; pass < 4; pass++) {
        let moved = false;
        for (let j = 0; j < k; j++) {
          const o = sorted[j];
          if (cur.lx < o.lx + o.w + 6 && cur.lx + cur.w + 6 > o.lx && cur.ly < o.ly + o.h + 4 && cur.ly + cur.h + 4 > o.ly) {
            cur.ly = o.ly + o.h + 4; moved = true;
          }
        }
        if (!moved) break;
      }
    }
    for (const c of act) {
      if (c.ly + c.h > H - 4 || bad(c)) { c.show = false; continue; }
      // 引線：從圓點邊緣到標籤靠近圓點那一側的中點
      const ex = c.side > 0 ? c.lx : c.lx + c.w, ey = c.ly + c.h / 2;
      const d = Math.hypot(ex - c.x, ey - c.y) || 1;
      const sx = c.x + (ex - c.x) / d * (DOT_R + 1.5), sy = c.y + (ey - c.y) / d * (DOT_R + 1.5);
      c.line.setAttribute('x1', sx.toFixed(1)); c.line.setAttribute('y1', sy.toFixed(1));
      c.line.setAttribute('x2', ex.toFixed(1)); c.line.setAttribute('y2', ey.toFixed(1));
      c.dot.setAttribute('cx', c.x.toFixed(1)); c.dot.setAttribute('cy', c.y.toFixed(1));
      c.label.style.transform = `translate(${Math.round(c.lx)}px, ${Math.round(c.ly)}px)`;
    }
  }
  for (const c of callouts) {
    if (c.show === c.on) continue;
    c.on = c.show;
    c.g.classList.toggle('on', c.on);
    c.label.classList.toggle('on', c.on);
  }
}
/* @endregion:標註 */

/* @region:繪製 */
/* 只有在進度、鏡頭、尺寸或載入狀態改變時才重畫：平常不排下一格，有事件進來才叫醒。 */
function invalidate() { dirty = true; requestTick(); }
function requestTick() { if (started && !rafId) rafId = requestAnimationFrame(tick); }

function stepProgress(dt) {
  const raw = UI.progress();
  let target = raw;
  if (pinned) {
    if (Math.abs(raw - pinned.raw) < 0.003) target = pinned.p; else pinned = null;
  }
  if (target === p) return false;
  const d = target - p;
  const damping = clamp(Number(QUALITY.damping) || 1, 0.01, 1);
  if (Math.abs(d) > SNAP_JUMP) {
    p = target;
    snapView();
    if (!REDUCED.matches) {       // 直接切鏡頭時畫面閃暗一下，蓋掉跳接
      canvas.classList.add('is-cut');
      requestAnimationFrame(() => requestAnimationFrame(() => canvas.classList.remove('is-cut')));
    }
  } else if (REDUCED.matches || damping >= 1) {
    p = target;
  } else {
    p += d * (1 - Math.pow(1 - damping, dt * 60));
    if (Math.abs(target - p) < 0.0005) p = target;
  }
  return true;
}

function draw() {
  updateTimelines();
  applyCamera();
  scene.updateMatrixWorld();
  updateCallouts();
  if (composer && bloomOn) composer.render(); else renderer.render(scene, camera);
}

function tick(now) {
  rafId = 0;
  if (!started) return;
  const real = lastT ? (now - lastT) / 1000 : 1 / 60;
  const dt = clamp(real, 0.001, 0.1);
  lastT = now;
  let moving = stepProgress(dt);
  moving = stepView(dt) || moving;
  if (dirty || moving) {
    dirty = false;
    draw();
    if (prevRendered) perfSample(real);
    prevRendered = true;
  } else {
    prevRendered = false;
  }
  if (moving || dirty) requestTick(); else lastT = 0;
}

// 立刻畫一格（除錯介面和啟動時用）
function renderNow() {
  if (!started) return;
  dirty = false;
  draw();
}

function resize() {
  const w = Math.max(1, canvas.clientWidth), h = Math.max(1, canvas.clientHeight);
  W = w; H = h;
  isPortrait = h > w;
  isMobile = window.matchMedia('(max-width: 720px)').matches;
  renderer.setPixelRatio(pixelRatio());
  renderer.setSize(w, h, false);
  if (composer) { composer.setPixelRatio(renderer.getPixelRatio()); composer.setSize(w, h); }
  camera.aspect = w / h;
  camera.fov = isPortrait ? (VIEW.fovPortrait || VIEW.fov) : VIEW.fov;
  // 說明卡遮住畫面的一部分：桌機把主體往右移、手機往上移
  const sx = isMobile ? 0 : Math.round(w * (VIEW.shiftDesktop || 0));
  const sy = isMobile ? Math.round(h * (VIEW.shiftMobile || 0)) : 0;
  if (sx || sy) camera.setViewOffset(w, h, -sx, sy, w, h); else camera.clearViewOffset();
  camera.updateProjectionMatrix();
  resolvePoses();
}
function onResize() {
  if (!started) return;
  if (canvas.clientWidth === W && canvas.clientHeight === H) return;
  resize();
  measureCallouts();
  invalidate();
}
/* @endregion:繪製 */

/* @region:效能 */
/* 像素比上限來自 QUALITY（手機用 QUALITY.mobile）；autoLower：連續繪製時平均低於約 22 fps 就降一級，最多兩級。 */
const perf = { level: 0, n: 0, acc: 0 };
function pixelRatio() {
  const mobile = window.matchMedia('(max-width: 720px)').matches;
  const cap = (mobile && QUALITY.mobile && QUALITY.mobile.maxPixelRatio) || QUALITY.maxPixelRatio || 2;
  const base = Math.min(window.devicePixelRatio || 1, cap);
  if (perf.level === 1) return Math.max(1, base * 0.66);
  if (perf.level >= 2) return Math.min(base, 0.75);
  return base;
}
function perfSample(dt) {
  if (!QUALITY.autoLower || perf.level >= 2) return;
  perf.n++; perf.acc += Math.min(dt, 0.5);
  if (perf.n < 45) return;
  const fps = perf.n / perf.acc;
  perf.n = 0; perf.acc = 0;
  if (fps >= 22) return;
  perf.level++;
  if (bloomOn) bloomOn = false;
  if (perf.level >= 2 && keyLight && keyLight.castShadow && keyLight.shadow.mapSize.x > 1024) {
    keyLight.shadow.mapSize.set(1024, 1024);
    if (keyLight.shadow.map) { keyLight.shadow.map.dispose(); keyLight.shadow.map = null; }
  }
  console.info(`[show] 畫面更新只有約 ${fps.toFixed(0)} fps，已降低畫質（第 ${perf.level} 級）`);
  resize();
  invalidate();
}
/* @endregion:效能 */

/* @region:檢查 */
/* 網址加 ?check：列出設定錯誤（段落 id 重複、沒有鏡位、標註找不到節點、圖解代號不存在、檔案缺漏…）。
   結果同時放在 __show.issues。 */
function runCheck() {
  const out = [];
  const seen = new Set();
  const haveModels = info.nodes > 0;
  SECTIONS.forEach((s, i) => {
    const name = s.id || `第 ${i} 段`;
    if (!s.id) out.push(`第 ${i} 段沒有 id`);
    else if (seen.has(s.id)) out.push(`段落 id 重複：${s.id}`);
    seen.add(s.id);
    if (!s.tag || !s.title || !s.copy) out.push(`段落 ${name} 缺少 tag、title 或 copy`);
    if (!CFG.SITE.chapters[s.chapter]) out.push(`段落 ${name} 的 chapter（${s.chapter}）不在 SITE.chapters 裡`);
    if (s.diagram && UI.diagrams.indexOf(s.diagram) < 0) out.push(`段落 ${name} 的圖解代號不存在：${s.diagram}`);
    if (s.camera && !okPose(s.camera)) out.push(`段落 ${name} 的 camera 格式不對（要 { pos: [x, y, z], target: [x, y, z] }）`);
    if (s.cameraPortrait && !okPose(s.cameraPortrait)) out.push(`段落 ${name} 的 cameraPortrait 格式不對`);
    if (show.mode !== 'no3d' || timelines.length) {
      const src = cameraSources(s);
      if (!src.landscape) out.push(`段落 ${name} 沒有對應鏡位（使用整體預設）`);
      else if (!src.portrait) out.push(`段落 ${name} 沒有直式鏡位（用橫式鏡位拉遠代替）`);
    }
    (s.callouts || []).forEach((c) => {
      if (!c.part || !c.text) out.push(`段落 ${name} 有標註缺少 part 或 text`);
      else if (haveModels && !nodes[c.part]) out.push(`段落 ${name} 的標註找不到節點：${c.part}`);
    });
  });
  Object.keys(CAMERAS).forEach((id) => { if (!indexOfId.has(id)) out.push(`CAMERAS 裡的 ${id} 不是任何段落的 id`); });
  missing.forEach((f) => out.push(`檔案缺漏：${f}`));
  moduleIssues.forEach((m) => out.push(m));
  if (nodeMisses.size) out.push(`動畫模組找過但不存在的節點：${[...nodeMisses].join('、')}`);
  show.issues = out;
  if (CHECK) renderCheck(out);
  return out;
}

function renderCheck(list) {
  const box = document.getElementById('check');
  box.textContent = '';
  const title = document.createElement('b');
  title.textContent = list.length ? `設定檢查：${list.length} 個問題` : '設定檢查：沒有問題';
  box.appendChild(title);
  if (list.length) {
    const ul = document.createElement('ul');
    list.forEach((t) => { const li = document.createElement('li'); li.textContent = t; ul.appendChild(li); });
    box.appendChild(ul);
  }
  const meta = document.createElement('div');
  meta.className = 'ok';
  meta.textContent = `模式 ${show.mode}｜段落 ${N}｜節點 ${info.nodes}｜網格 ${info.meshes}｜三角面 ${info.triangles}`;
  box.appendChild(meta);
  box.hidden = false;
}
/* @endregion:檢查 */

boot().catch((err) => fail('啟動時發生錯誤', err));
