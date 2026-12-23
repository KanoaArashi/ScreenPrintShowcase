/* js/tl-press.js — 第二章「上機印刷」的動畫與推薦鏡位
   負責段落 8–17（press … done），以及所有進度下 press.glb 這一側的狀態（段落 0–7 是待機）。
   合約見 blender-source/SPEC.md 第 6.2 節。

   寫法：update(ctx, p) 是 p 的純函數。每個會動的量都寫成「一串 0→1 的階梯相加減」，
   例如印刷頭高度 = 1 − 下降(down) + 升起(lift) − 下降(second) + 升起(second)。
   ctx.local(p, id) 在該段之前是 0、之後一直是 1，所以往回捲、直接跳到任何進度都會得到同一個畫面。 */

/* @region:推薦鏡位 */
/* three.js 座標 = Blender 的 (x, z, −y)。每段一組 { pos, target }，portrait 是直式螢幕用的。
   網印機在原點，正面朝 +Z；真空平台頂面 y = 0.95、中心約 (0, 0.95, 0.04)；腳踏開關在 (0.30, 0.03, 0.62)。
   印刷頭升起時轉接框離平台只有 0.12，要看平台上的東西得用低仰角。
   index.html 的 SECTIONS[i].camera／cameraPortrait 有寫時會蓋過這裡。 */
export const CAMERAS = {
  // 網印機全景（右前方，看得到右側的氣壓調理組和地上的腳踏開關）
  press:  { pos: [1.96, 1.66, 3.41],   target: [0.06, 0.78, 0.12],  portrait: { pos: [1.87, 1.8, 4.16],   target: [0.04, 0.84, 0.05] } },
  // 轉接框從正前方滑入夾臂：右前上方，看得到整段滑入的路徑和四個旋鈕
  mount:  { pos: [0.945, 2.025, 1.712], target: [0.05, 1.05, 0.28], portrait: { pos: [0.78, 2.28, 2.82],  target: [0, 1.02, 0.1] } },
  // 低仰角看平台：紙、三個定位點、吸氣孔（印刷頭升起時轉接框離平台只有 12 公分）
  load:   { pos: [-0.388, 1.281, 1.356], target: [0.02, 1.0, 0.1],  portrait: { pos: [-0.54, 1.49, 2.23], target: [0, 0.97, 0.06] } },
  // 刮刀座停在右端：從右前方看進抬起的回墨刀底下，兩把刀之間的那條油墨
  ink:    { pos: [0.488, 1.391, 0.56], target: [0.09, 1.075, 0.05], portrait: { pos: [0.782, 1.623, 0.935], target: [0.09, 1.075, 0.05] } },
  // 同時看到地上的腳踏開關和印刷頭
  down:   { pos: [1.482, 1.263, 2.805], target: [0.15, 0.66, 0.3],  portrait: { pos: [1.2, 1.39, 4.57],   target: [0.1, 0.75, 0.15] } },
  // 覆墨：右前上方，看回墨刀的背面和它身後鋪開的油墨薄層
  flood:  { pos: [0.351, 1.555, 0.711], target: [0, 0.97, 0.05],    portrait: { pos: [0.573, 1.924, 1.128], target: [0, 0.97, 0.05] } },
  // 刮印：右前方、比覆墨低一點，看得到刮刀的膠條；左邊是印好的開口，右邊是還沒刮的油墨
  print:  { pos: [0.292, 1.458, 0.773], target: [0, 0.97, 0.05],    portrait: { pos: [0.477, 1.765, 1.229], target: [0, 0.97, 0.05] } },
  // 抬版：低仰角看紙上的紅色圖案
  lift:   { pos: [0.33, 1.29, 1.21],   target: [0, 0.97, 0.05],     portrait: { pos: [0.44, 1.54, 2.13],  target: [0, 0.97, 0.05] } },
  // 換版與第二色：左前方中景，轉接框滑出來時整個在畫面裡
  second: { pos: [-0.54, 1.901, 1.557], target: [0, 1.0, 0.22],     portrait: { pos: [-0.79, 2.16, 2.88], target: [0, 1, 0.12] } },
  // 成品滑出平台、朝鏡頭傾斜 60°：鏡頭在正前方仰角 30° 附近，正對圖案
  done:   { pos: [0.077, 1.647, 1.621], target: [0, 1.06, 0.52],    portrait: { pos: [0.12, 1.965, 2.238], target: [0, 1.05, 0.52] } },
};
/* @endregion:推薦鏡位 */

/* @region:尺寸與時間表 */
/* 尺寸（公尺）。機構的移動範圍來自 SPEC 第 3 節，建模時驗證過不會碰撞。 */
const HEAD_UP = 0.12;            // 印刷頭升起的高度（0 = 下降到印刷位置）
const BLADE_UP = 0.03;           // 刮刀／回墨刀抬起的高度
const TRAVEL = 0.095;            // 刮刀座左右行程的一半（+ 是右端）
const BLADE_DX = 0.015;          // 刮刀在刮刀座左邊這麼遠、回墨刀在右邊這麼遠
const FRAME_OUT = 0.58;          // 轉接框完全滑出夾槽時，往機台正前方移多遠
const KNOB_UP = 0.012;           // 鎖緊旋鈕鬆開時抬高多少（不能超過 0.02，螺桿會露出斷頭）
const KNOB_TURNS = 3;            // 鎖緊時轉幾圈
const PAPER_OUT = 0.62;          // 紙從機台正前方多遠的地方送進來
const PAPER_HOVER = 0.006;       // 紙送進來時離平台多高（要越過 2.8 mm 高的前緣定位點）
const PAPER_NUDGE = 0.012;       // 紙先放在偏右、偏後這麼遠，再推回去靠到三個定位點
const DONE_LIFT = 0.008;         // 取件：先把紙抬高這麼多，越過定位點
const DONE_OUT = 0.50;           // 取件：往正前方滑出多遠
const DONE_RISE = 0.10;          // 取件：再抬高多少
const DONE_TILT = 60;            // 取件：朝鏡頭傾斜幾度（以紙的中心為軸）
const PLATE_W = 0.26, PLATE_D = 0.28;   // 模板、印刷層、油墨薄層的平面尺寸
const FILM_R = 0.111;            // 油墨薄層右緣（回墨刀起點）
const FILM_L = -TRAVEL + BLADE_DX;      // 油墨薄層左緣（回墨刀終點）
const FILM_D = 0.246;            // 油墨薄層前後寬度（刀長 0.25，留在邊框內側）

/* 顏色 */
const INK_RED = 0xB3261E, INK_BLACK = 0x161214;
const PLASTIC = 0x2F7C7A, CLOTH = 0xF4F1E8;
const VAC_GLOW = 0xFFE2B0;       // 真空開啟時吸氣孔的微光
const HOLE_ANCHOR = [0.18, 0.07];        // 「吸氣孔」標註指到哪一顆孔：相對平台中心的 x、z（three.js 座標）
const STAIN_OPACITY = 0.8;       // 覆墨之後，模板開口裡的網布吃了多少墨色

/* 段落 second（換黑版、套印第二色）內的時間表，t = ctx.local(p, 'second')。
   t ≥ SWAP 起：轉接框上是黑版、油墨是黑色（桌上的紅版、黑版由 tl-stencil.js 在同一個時間點交換）。 */
const SWAP = 0.13;
const T2 = {
  inkOff:       [0.00, 0.03],    // 紅色油墨收掉
  knobsOff:     [0.00, 0.035],   // 旋鈕鬆開
  vacOff:       [0.00, 0.02],    // 真空關閉
  paperUp:      [0.015, 0.03],   // 紙抬離定位點
  paperOut:     [0.03, 0.095],   // 紙往前滑出（拿去晾乾）
  paperFadeOut: [0.075, 0.10],   // 紙淡出（被拿走）
  frameOut:     [0.04, 0.12],    // 轉接框（紅版）滑出
  frameFadeOut: [0.105, 0.127],  // 轉接框淡出（被拿走）；SWAP = 0.13 時完全看不見，換版就不會跳一下
  frameFadeIn:  [0.133, 0.155],  // 轉接框（黑版）淡入
  frameIn:      [0.14, 0.22],    // 轉接框（黑版）滑入
  knobsOn:      [0.222, 0.255],  // 旋鈕鎖緊
  paperFadeIn:  [0.16, 0.185],   // 紙淡入（紅色已乾）
  paperIn:      [0.165, 0.225],  // 紙滑回平台
  paperDown:    [0.225, 0.24],   // 放下
  paperReg:     [0.24, 0.26],    // 推回去靠到同樣的三個定位點
  vacOn:        [0.25, 0.27],    // 真空開啟
  inkOn:        [0.26, 0.30],    // 黑色油墨出現
  pedalDown:    [0.275, 0.305],  // 踩下踏板
  headDown:     [0.30, 0.36],    // 印刷頭下降
  floodDown:    [0.36, 0.38],    // 回墨刀放下
  flood:        [0.38, 0.555],   // 覆墨：右 → 左
  floodUp:      [0.56, 0.575],   // 回墨刀抬起
  sqDown:       [0.572, 0.592],  // 刮刀放下
  print:        [0.595, 0.79],   // 刮印：左 → 右
  sqUp:         [0.80, 0.83],    // 刮刀抬起
  pedalUp:      [0.815, 0.85],   // 放開踏板
  headUp:       [0.84, 0.98],    // 印刷頭升起
};
/* @endregion:尺寸與時間表 */

/* @region:建立 */
/* 模型與貼圖載入後呼叫一次：建立材質、複製模板、記住初始姿態。
   每個節點的初始位置、旋轉、縮放已經存在 node.userData.base（{ position, quaternion, scale }）。
   GLB 的材質是好幾個零件共用的（油墨薄層、印刷層、油墨條共用 ink；吸氣孔和腳墊、電線共用 rubber_black），
   所以這裡一律換成自己的新材質，不去改共用的那一份。 */
let S = null;      // setup 建立的東西（節點、材質）。只放「東西」，不放任何會隨時間累加的狀態。

export function setup(ctx) {
  const { THREE, nodes, tex } = ctx;
  S = null;
  const required = ['head', 'carriage', 'squeegee', 'floodbar', 'adapter_frame', 'substrate', 'pedal_plate',
    'ink_bead', 'ink_film', 'paper', 'print_red', 'print_black', 'vac_holes',
    'clamp_knob_R1', 'clamp_knob_L1', 'clamp_knob_R2', 'clamp_knob_L2'];
  for (const name of required) {
    if (!nodes[name]) { console.warn('[tl-press] 找不到節點 ' + name + '，網印機動畫停用'); return; }
  }

  // 薄平面疊在一起只差 0.1–0.2 mm：用 polygonOffset 的 units 依「由下往上」的順序各往鏡頭推一點點，
  // 遠景深度精度不夠時就不會互相穿透閃爍。只用 units（常數偏移），不用 factor，接觸邊緣才不會歪掉。
  const stack = (mat, level) => { mat.polygonOffset = true; mat.polygonOffsetFactor = 0; mat.polygonOffsetUnits = -level; return mat; };
  // 貼圖各自複製一份（共用同一張圖，不多佔記憶體），之後改 offset／repeat 不會影響別的模組
  const own = (t) => { const c = t.clone(); c.needsUpdate = true; return c; };
  const setMat = (name, mat, order) => ctx.meshes(name).forEach((m) => {
    m.material = mat;
    if (order !== undefined) m.renderOrder = order;
  });

  const frameFade = [];      // 轉接框＋模板會一起淡入淡出的材質：{ m, o: 原本的不透明度, a: 原本的 alphaTest }
  const paperFade = [];      // 紙＋印刷層
  const fadeable = (list, mat) => {
    list.push({ m: mat, o: mat.opacity, a: mat.alphaTest });
    mat.transparent = true;            // 一直走透明流程（depthWrite 保持開啟），淡入淡出時就不必重編著色器
    mat.forceSinglePass = true;
    return mat;
  };

  /* ── 油墨：油墨條和油墨薄層各一個材質，顏色跟著目前印的是哪一色 ── */
  // 油墨薄層的明暗貼圖：模板開口的地方墨比較厚，顏色深一點，覆墨後還隱約看得出圖案
  const white = new THREE.DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1);
  white.needsUpdate = true;
  const shadeMap = (mask) => {
    const img = mask && mask.image;
    if (typeof document === 'undefined' || !img || !(img.width > 1) || (mask.userData && mask.userData.missing)) return white;
    try {
      const cv = document.createElement('canvas');
      cv.width = Math.round(img.width / 2); cv.height = Math.round(img.height / 2);
      const g = cv.getContext('2d');
      g.drawImage(img, 0, 0, cv.width, cv.height);            // 白 = 塑膠、黑 = 開口
      g.globalCompositeOperation = 'lighten';
      g.fillStyle = '#c2c2c2'; g.fillRect(0, 0, cv.width, cv.height);   // 開口的地方變成 76% 亮度
      const t = new THREE.CanvasTexture(cv);
      t.flipY = false;
      t.colorSpace = THREE.NoColorSpace;
      t.anisotropy = 4;
      return t;
    } catch (err) { return white; }
  };
  const filmMapRed = shadeMap(tex.stencilRed), filmMapBlack = shadeMap(tex.stencilBlack);
  const beadMat = new THREE.MeshStandardMaterial({ color: INK_RED, roughness: 0.25, metalness: 0 });
  const filmMat = stack(new THREE.MeshStandardMaterial({ color: INK_RED, roughness: 0.3, metalness: 0, map: filmMapRed }), 11);
  setMat('ink_bead', beadMat);
  setMat('ink_film', filmMat);
  ctx.meshes('ink_film').forEach((m) => { m.castShadow = false; });

  /* ── 被印物：紙＋兩個印刷層 ── */
  const paperSrc = ctx.meshes('paper')[0];
  const paperMat = fadeable(paperFade, stack(paperSrc ? paperSrc.material.clone()
    : new THREE.MeshStandardMaterial({ color: 0xEFE6D2, roughness: 0.9 }), 3));
  setMat('paper', paperMat, 1);
  // 印在紙上的油墨是霧面的：把反光壓低，黑色才不會在強光下泛灰
  const printMat = (color, mask, level) => fadeable(paperFade, stack(new THREE.MeshPhysicalMaterial({
    color, roughness: 0.9, metalness: 0, specularIntensity: 0.12, alphaMap: mask, alphaTest: 0.5 }), level));
  const redMask = own(tex.inkRed), blackMask = own(tex.inkBlack);
  setMat('print_red', printMat(INK_RED, redMask, 5), 2);
  setMat('print_black', printMat(INK_BLACK, blackMask, 7), 3);
  ['print_red', 'print_black'].forEach((n) => ctx.meshes(n).forEach((m) => { m.castShadow = false; }));

  /* ── 吸氣孔：真空開啟時發出微光 ── */
  const holeSrc = ctx.meshes('vac_holes')[0];
  const holeMat = stack(holeSrc ? holeSrc.material.clone() : new THREE.MeshStandardMaterial({ color: 0x1B1B1D, roughness: 0.85 }), 2);
  holeMat.emissive = new THREE.Color(VAC_GLOW);
  holeMat.emissiveIntensity = 0;
  setMat('vac_holes', holeMat);
  ctx.meshes('vac_holes').forEach((m) => { m.castShadow = false; });
  // 標註取的是節點原點。吸氣孔的原點在平台正中央，放了紙就被蓋住，也和「被印物」的標註疊在一起；
  // 所以把原點移到紙張右邊沒被蓋住的那一顆孔上（網格同時反向平移，孔的位置不變）。
  const holes = nodes.vac_holes;
  if (!holes.userData.pressAnchorMoved) {
    ctx.meshes('vac_holes').forEach((m) => { m.geometry.translate(-HOLE_ANCHOR[0], 0, -HOLE_ANCHOR[1]); });
    holes.position.x += HOLE_ANCHOR[0];
    holes.position.z += HOLE_ANCHOR[1];
    holes.userData.base.position.copy(holes.position);
    holes.userData.pressAnchorMoved = true;
  }

  /* ── 轉接框的金屬件：換成自己的材質，才能跟著模板一起淡入淡出 ── */
  const cloned = new Map();
  ['adapter_profile', 'adapter_plate', 'adapter_tabs', 'press_x_adapter_handle'].forEach((name) => {
    ctx.meshes(name).forEach((m) => {
      if (!cloned.has(m.material)) cloned.set(m.material, fadeable(frameFade, m.material.clone()));
      m.material = cloned.get(m.material);
      m.renderOrder = 4;
    });
  });

  /* ── 模板：從 printer.glb 的 stencil_unit 複製兩份（紅版、黑版）掛到轉接框上 ── */
  // 網布的細格線（重複貼圖）
  let weave = null;
  if (typeof document !== 'undefined') {
    const cv = document.createElement('canvas');
    cv.width = cv.height = 32;
    const g = cv.getContext('2d');
    g.fillStyle = '#ffffff'; g.fillRect(0, 0, 32, 32);
    g.fillStyle = '#c9c5ba'; g.fillRect(0, 0, 32, 5); g.fillRect(0, 0, 5, 32);
    weave = new THREE.CanvasTexture(cv);
    weave.colorSpace = THREE.SRGBColorSpace;
    weave.wrapS = weave.wrapT = THREE.RepeatWrapping;
    weave.flipY = false;
    weave.repeat.set(PLATE_W / 0.0025, PLATE_D / 0.0025);     // 示意用的 2.5 mm 格，和 tl-stencil.js 的網布一樣
    weave.anisotropy = Math.min(8, ctx.renderer.capabilities.getMaxAnisotropy());
  }
  const makeStencil = (label, plasticMask, openMask, inkColor) => {
    const old = nodes.adapter_frame.getObjectByName('press_stencil_' + label);
    if (old) old.removeFromParent();           // setup 被重跑時不要疊兩份
    const group = new THREE.Group();
    group.name = 'press_stencil_' + label;
    // 塑膠層：遮罩白 = 有塑膠
    const plastic = fadeable(frameFade, stack(new THREE.MeshStandardMaterial({ color: PLASTIC, roughness: 0.45, metalness: 0,
      alphaMap: own(plasticMask), alphaTest: 0.5, side: THREE.DoubleSide }), 9));
    const rim = fadeable(frameFade, new THREE.MeshStandardMaterial({ color: PLASTIC, roughness: 0.45, metalness: 0 }));
    // 網布：半透明。只畫在開口裡（被塑膠蓋住的部分本來就看不到），這樣不會和上下兩層塑膠搶深度而閃爍
    const cloth = fadeable(frameFade, stack(new THREE.MeshStandardMaterial({ color: CLOTH, roughness: 0.8, metalness: 0,
      map: weave, transparent: true, opacity: 0.5, side: THREE.DoubleSide, depthWrite: false,
      alphaMap: own(openMask), alphaTest: 0.2 }), 9));
    const mats = { su_layer1: plastic, su_layer2: plastic, su_rim: rim, su_mesh: cloth };
    Object.keys(mats).forEach((name) => {      // 只複製這四個零件，su_mesh_excess（修剪前的網布）不會跟過來
      const src = nodes[name];
      if (!src) return;
      const part = src.clone(true);
      const base = src.userData.base;
      part.position.copy(base.position);
      part.quaternion.copy(base.quaternion);
      part.scale.set(1, 1, 1);                 // 邊框是完整高度（列印機那一側會把原本那份縮放來演「長高」）
      part.traverse((o) => {
        o.visible = true;
        if (!o.isMesh) return;
        o.material = mats[name];
        o.renderOrder = name === 'su_mesh' ? 6 : 5;
      });
      group.add(part);
    });
    // 吃了墨的網布：和網布同一片平面再複製一份、染成油墨色，只蓋住回墨刀走過的範圍（update 裡用 showStrip 控制）
    const stainMask = own(openMask);
    const stainMat = fadeable(frameFade, stack(new THREE.MeshStandardMaterial({ color: inkColor, roughness: 0.5, metalness: 0,
      transparent: true, opacity: STAIN_OPACITY, side: THREE.DoubleSide, depthWrite: false,
      alphaMap: stainMask, alphaTest: 0.2 }), 9));
    const stain = nodes.su_mesh.clone(true);
    stain.name = 'press_stencil_stain_' + label;
    stain.position.copy(nodes.su_mesh.userData.base.position);
    stain.position.y += 0.00005;
    stain.quaternion.copy(nodes.su_mesh.userData.base.quaternion);
    stain.scale.set(1, 1, 1);
    stain.userData.base = { position: stain.position.clone(), quaternion: stain.quaternion.clone(), scale: stain.scale.clone() };
    stain.traverse((o) => { o.visible = true; if (o.isMesh) { o.material = stainMat; o.renderOrder = 7; o.castShadow = false; } });
    group.add(stain);
    nodes.adapter_frame.add(group);            // 區域位置 (0,0,0)、旋轉 0：模板底面中心就在轉接框原點
    // 登記成 press_stencil_red／press_stencil_black，index.html 的標註可以直接指到「現在裝著的那一塊版」
    // （引擎在所有 setup 跑完之後才綁標註；沒裝在機台上的那一塊是隱藏的，標註也會跟著隱藏）
    if (!(group.name in nodes) || nodes[group.name] === old) nodes[group.name] = group;
    return { group, stain, stainMask };
  };
  const hasStencil = !!nodes.su_layer2;
  if (!hasStencil) console.warn('[tl-press] 找不到 stencil_unit 的零件，轉接框上不會有模板');
  const stencilRed = hasStencil ? makeStencil('red', tex.stencilRed, tex.inkRed, INK_RED) : null;
  const stencilBlack = hasStencil ? makeStencil('black', tex.stencilBlack, tex.inkBlack, INK_BLACK) : null;

  S = {
    head: nodes.head, carriage: nodes.carriage, squeegee: nodes.squeegee, floodbar: nodes.floodbar,
    adapter: nodes.adapter_frame, substrate: nodes.substrate, pedal: nodes.pedal_plate,
    bead: nodes.ink_bead, film: nodes.ink_film, printRed: nodes.print_red, printBlack: nodes.print_black,
    knobs: [nodes.clamp_knob_R1, nodes.clamp_knob_L1, nodes.clamp_knob_R2, nodes.clamp_knob_L2],   // 鎖緊的順序
    stencilRed, stencilBlack, redMask, blackMask,
    beadMat, filmMat, filmMapRed, filmMapBlack, holeMat, frameFade, paperFade,
    inkRed: new THREE.Color(INK_RED), inkBlack: new THREE.Color(INK_BLACK),
    flat: new THREE.Quaternion(),              // 踏板踩到底的姿態（旋轉 0）
  };
}
/* @endregion:建立 */

/* @region:每格更新 */
/* 起步、停止都平順，中段等速（刮刀座是氣壓缸推的，走起來是等速）。 */
function glide(t) {
  const a = 0.18;
  if (t <= 0) return 0;
  if (t >= 1) return 1;
  const v = 1 / (1 - a);
  if (t < a) return 0.5 * v * t * t / a;
  if (t > 1 - a) return 1 - 0.5 * v * (1 - t) * (1 - t) / a;
  return v * (t - 0.5 * a);
}

/* 把 0.26 × 0.28 的平面縮成只蓋住左右方向 [x0, x1] 這一段（以平面中心為 0），前後寬度 depth。
   遮罩貼圖的 offset／repeat 跟著調整，所以露出來的那一段圖案位置不變、不會被壓扁。 */
function showStrip(node, mask, x0, x1, depth) {
  const base = node.userData.base;
  const w = x1 - x0;
  if (w < 0.0004) {                            // 沒有寬度：隱藏，其餘的量也回到初始值（狀態只由 p 決定）
    node.visible = false;
    node.scale.copy(base.scale);
    node.position.x = base.position.x;
    if (mask) { mask.repeat.set(1, 1); mask.offset.set(0, 0); }
    return;
  }
  const sx = w / PLATE_W, sz = depth / PLATE_D;
  node.visible = true;
  node.scale.set(base.scale.x * sx, base.scale.y, base.scale.z * sz);
  node.position.x = base.position.x + (x0 + x1) / 2;
  if (mask) {
    mask.repeat.set(sx, sz);
    mask.offset.set((x0 + PLATE_W / 2) / PLATE_W, 0.5 * (1 - sz));
  }
}

/* 時間表裡的一格 [開始, 結束]：t 走過這一格時由 0 平順地變成 1。 */
function step(ctx, t, range) {
  return ctx.ease(ctx.span(t, range[0], range[1]));
}

/* 一組材質一起淡入淡出（f：0 = 看不見、1 = 完全不透明）。 */
function fadeTo(list, f) {
  for (let i = 0; i < list.length; i++) {
    const e = list[i];
    e.m.opacity = e.o * f;
    if (e.a) e.m.alphaTest = e.a * Math.max(f, 0.02);
  }
}

/* 每一格呼叫；p 是捲動進度（第幾段，帶小數）。必須是 p 的純函數：
   同一個 p 永遠得到同一個畫面，不能累加狀態、不能用時間。 */
export function update(ctx, p) {
  const s = S;
  if (!s) return;
  const { ease, span, lerp } = ctx;
  // 各段的動作進度：段落之前是 0，之後一直是 1
  const tMount = ctx.local(p, 'mount'), tLoad = ctx.local(p, 'load'), tInk = ctx.local(p, 'ink');
  const tDown = ctx.local(p, 'down'), tFlood = ctx.local(p, 'flood'), tPrint = ctx.local(p, 'print');
  const tLift = ctx.local(p, 'lift'), t2 = ctx.local(p, 'second'), tDone = ctx.local(p, 'done');
  const black = t2 >= SWAP;                    // 目前是第二色（黑）

  /* ── 腳踏開關：踩下 → 印刷頭下降；放開 → 升起 ── */
  const pedal = ease(span(tDown, 0, 0.24)) - ease(span(tLift, 0.12, 0.30)) + step(ctx, t2, T2.pedalDown) - step(ctx, t2, T2.pedalUp);
  s.pedal.quaternion.copy(s.pedal.userData.base.quaternion).slerp(s.flat, pedal);

  /* ── 印刷頭：1 = 升起、0 = 下降到印刷位置 ── */
  const headUp = 1 - ease(span(tDown, 0.22, 0.95)) + ease(span(tLift, 0.25, 0.95)) - step(ctx, t2, T2.headDown) + step(ctx, t2, T2.headUp);
  s.head.position.y = s.head.userData.base.position.y + HEAD_UP * headUp;

  /* ── 刮刀座：覆墨往左、刮印往右，兩色各走一趟 ── */
  const flood1 = glide(span(tFlood, 0.14, 0.94)), print1 = glide(span(tPrint, 0.18, 0.95));
  const flood2 = glide(span(t2, T2.flood[0], T2.flood[1])), print2 = glide(span(t2, T2.print[0], T2.print[1]));
  const cx = TRAVEL * (1 - 2 * flood1 + 2 * print1 - 2 * flood2 + 2 * print2);
  s.carriage.position.x = s.carriage.userData.base.position.x + cx;

  /* ── 回墨刀、刮刀：1 = 抬起、0 = 放下 ── */
  const floodUp = 1 - ease(span(tFlood, 0, 0.12)) + ease(span(tPrint, 0, 0.09)) - step(ctx, t2, T2.floodDown) + step(ctx, t2, T2.floodUp);
  const sqUp = 1 - ease(span(tPrint, 0.07, 0.17)) + ease(span(tLift, 0, 0.16)) - step(ctx, t2, T2.sqDown) + step(ctx, t2, T2.sqUp);
  s.floodbar.position.y = s.floodbar.userData.base.position.y + BLADE_UP * floodUp;
  s.squeegee.position.y = s.squeegee.userData.base.position.y + BLADE_UP * sqUp;

  /* ── 轉接框＋模板：從正前方沿夾槽滑入；換版時滑出、淡出，換成黑版再淡入、滑入 ── */
  const frameIn = ease(span(tMount, 0.04, 0.60)) - step(ctx, t2, T2.frameOut) + step(ctx, t2, T2.frameIn);
  const frameFade = span(tMount, 0, 0.07) * (1 - span(t2, T2.frameFadeOut[0], T2.frameFadeOut[1])) + span(t2, T2.frameFadeIn[0], T2.frameFadeIn[1]);
  s.adapter.visible = tMount > 0 && frameFade > 0.003;
  s.adapter.position.z = s.adapter.userData.base.position.z + FRAME_OUT * (1 - frameIn);
  fadeTo(s.frameFade, frameFade);
  if (s.stencilRed) { s.stencilRed.group.visible = !black; s.stencilBlack.group.visible = black; }

  /* ── 鎖緊旋鈕：鬆開時略高，轉幾圈鎖到定位 ── */
  for (let i = 0; i < s.knobs.length; i++) {
    const knob = s.knobs[i], base = knob.userData.base;
    const tight = ease(span(tMount, 0.62 + 0.05 * i, 0.84 + 0.05 * i)) - step(ctx, t2, T2.knobsOff) + step(ctx, t2, T2.knobsOn);
    knob.position.y = base.position.y + KNOB_UP * (1 - tight);
    knob.quaternion.copy(base.quaternion);
    knob.rotateY((1 - tight) * KNOB_TURNS * Math.PI * 2);
  }

  /* ── 油墨條：出現在右端的兩把刀之間，跟著刮刀座走 ── */
  const ink = black ? step(ctx, t2, T2.inkOn) : ease(span(tInk, 0.08, 0.90)) * (1 - step(ctx, t2, T2.inkOff));
  s.beadMat.color.copy(black ? s.inkBlack : s.inkRed);
  s.filmMat.color.copy(s.beadMat.color);
  {
    const bead = s.bead, base = bead.userData.base;
    const thick = 0.45 + 0.55 * ease(span(ink, 0, 0.6));
    bead.visible = ink > 0.004;
    bead.scale.set(base.scale.x * thick, base.scale.y * thick, base.scale.z * Math.max(ink, 0.01));
    bead.position.y = base.position.y - 0.004 * (1 - thick);          // 底部貼著模板
    bead.position.z = base.position.z - 0.10 * (1 - ink);             // 從遠端往操作者這一側倒出來
  }

  /* ── 油墨薄層：回墨刀走過的地方出現（右 → 左），刮刀走過的地方收掉（左 → 右） ── */
  const flood = black ? flood2 : flood1, print = black ? print2 : print1;
  let filmL = FILM_R, filmR = FILM_R;
  if (flood > 0) {
    filmL = print > 0 ? Math.max(FILM_L, cx - BLADE_DX) : cx + BLADE_DX;
    if (!black) filmR = lerp(FILM_R, filmL, step(ctx, t2, T2.inkOff));     // 換版前把刀具之間剩下的紅墨收掉
  }
  const filmMap = black ? s.filmMapBlack : s.filmMapRed;
  if (s.filmMat.map !== filmMap) s.filmMat.map = filmMap;
  showStrip(s.film, filmMap, filmL, filmR, FILM_D);
  const spareMap = black ? s.filmMapRed : s.filmMapBlack;       // 沒在用的那一張也跟著設，狀態才只由 p 決定
  spareMap.repeat.copy(filmMap.repeat);
  spareMap.offset.copy(filmMap.offset);

  /* ── 模板開口裡的網布吃了墨：回墨刀走過之後就一直留著（紅版、黑版各算各的） ── */
  if (s.stencilRed) {
    showStrip(s.stencilRed.stain, s.stencilRed.stainMask, flood1 > 0 ? TRAVEL * (1 - 2 * flood1) + BLADE_DX : FILM_R, FILM_R, FILM_D);
    showStrip(s.stencilBlack.stain, s.stencilBlack.stainMask, flood2 > 0 ? TRAVEL * (1 - 2 * flood2) + BLADE_DX : FILM_R, FILM_R, FILM_D);
  }

  /* ── 被印物：送進來靠到三個定位點；換版時拿去晾乾再放回；最後取件展示 ── */
  const away = 1 - ease(span(tLoad, 0.02, 0.50)) + step(ctx, t2, T2.paperOut) - step(ctx, t2, T2.paperIn);     // 1 = 在機台正前方
  const hover = 1 - ease(span(tLoad, 0.50, 0.62)) + step(ctx, t2, T2.paperUp) - step(ctx, t2, T2.paperDown);   // 1 = 離開平台
  const offReg = 1 - ease(span(tLoad, 0.62, 0.80)) + (black ? 1 - step(ctx, t2, T2.paperReg) : 0);         // 1 = 還沒靠到定位點
  const paperFade = span(tLoad, 0, 0.08) * (1 - span(t2, T2.paperFadeOut[0], T2.paperFadeOut[1])) + span(t2, T2.paperFadeIn[0], T2.paperFadeIn[1]);
  const takeUp = ease(span(tDone, 0.12, 0.24)), takeOut = ease(span(tDone, 0.20, 0.62)), present = ease(span(tDone, 0.55, 1));
  {
    const sub = s.substrate, base = sub.userData.base;
    sub.visible = tLoad > 0 && paperFade > 0.003;
    sub.position.set(
      base.position.x + PAPER_NUDGE * offReg,
      base.position.y + PAPER_HOVER * hover + DONE_LIFT * takeUp + DONE_RISE * present,
      base.position.z + PAPER_OUT * away - PAPER_NUDGE * offReg + DONE_OUT * takeOut);
    sub.quaternion.copy(base.quaternion);
    sub.rotateX(DONE_TILT * Math.PI / 180 * present);                 // 遠端抬起，圖案朝向操作者
    fadeTo(s.paperFade, paperFade);
  }

  /* ── 印刷層：刮刀走到哪裡，圖案就出現到哪裡（由左往右） ── */
  const redTo = print1 >= 1 ? PLATE_W / 2 : print1 > 0 ? TRAVEL * (2 * print1 - 1) - BLADE_DX : -PLATE_W / 2;
  const blackTo = print2 >= 1 ? PLATE_W / 2 : print2 > 0 ? TRAVEL * (2 * print2 - 1) - BLADE_DX : -PLATE_W / 2;
  showStrip(s.printRed, s.redMask, -PLATE_W / 2, redTo, PLATE_D);
  showStrip(s.printBlack, s.blackMask, -PLATE_W / 2, blackTo, PLATE_D);

  /* ── 真空：開啟時吸氣孔亮一下，之後留一點微光，直到取件前關閉 ── */
  const vac = ease(span(tLoad, 0.80, 0.90)) - step(ctx, t2, T2.vacOff) + step(ctx, t2, T2.vacOn) - ease(span(tDone, 0, 0.12));
  const flash = Math.sin(Math.PI * span(tLoad, 0.80, 1)) + Math.sin(Math.PI * span(t2, T2.vacOn[0], T2.vacOn[0] + 0.05));
  s.holeMat.emissiveIntensity = 0.5 * vac + 2.2 * Math.max(0, flash);
}
/* @endregion:每格更新 */
