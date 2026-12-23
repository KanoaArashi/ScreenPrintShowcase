/* js/tl-stencil.js — 第一章「3D 列印製作模板」的動畫與推薦鏡位
   負責段落 0–7（intro、art … trim）的動作，以及所有進度下 printer.glb 這一側的狀態：
   列印機（橫樑、噴頭、熱床）、筆電螢幕、熱床上的模板零件、桌上的紅版與黑版。
   合約見 blender-source/SPEC.md 第 6.2 節。update(ctx, p) 是 p 的純函數：每一格都把管轄的節點設成由 p 算出的絕對狀態。 */

/* @region:推薦鏡位 */
/* three.js 座標 = Blender 的 (x, z, −y)。每段一組 { pos, target }，portrait 是直式螢幕用的。
   工作桌頂面 y = 0.75；列印機在 x = −1.60、熱床頂面 y = 0.86；筆電螢幕中心約 (−2.10, 0.875, −0.07)，
   螢幕朝向約 (0.13, 0.26, 0.96)；桌上暫放位置 bench_anchor = (−1.13, 0.751, 0.04)。
   index.html 的 SECTIONS[i].camera／cameraPortrait 有寫時會蓋過這裡。 */
export const CAMERAS = {
  // 全景：同時看到工作桌上的列印機和右邊的網印機
  intro:  { pos: [0.1, 2.23, 4.7],      target: [-0.9, 0.85, 0],      portrait: { pos: [0.4, 3.12, 9.22],    target: [-0.9, 0.8, 0] } },
  // 筆電螢幕（分色畫面）：幾乎正對螢幕，字才讀得清楚
  art:    { pos: [-1.94, 1.05, 0.52],   target: [-2.1, 0.855, -0.07], portrait: { pos: [-1.96, 1.12, 0.72],  target: [-2.1, 0.85, -0.07] } },
  // 筆電螢幕（切片預覽），略偏向列印機一側
  slice:  { pos: [-1.84, 1.06, 0.5],    target: [-2.1, 0.855, -0.07], portrait: { pos: [-1.87, 1.13, 0.7],   target: [-2.1, 0.85, -0.07] } },
  // 熱床與噴嘴：熱床前後移動 26 公分，整段行程都要留在說明卡右邊
  layer1: { pos: [-1.16, 1.36, 0.84],   target: [-1.68, 0.87, 0.04],  portrait: { pos: [-1.07, 1.74, 1.45],  target: [-1.6, 0.92, 0] } },
  // 拉高一點，看網布從上方蓋下來
  mesh:   { pos: [-1.22, 1.58, 0.83],   target: [-1.68, 0.9, 0.02],   portrait: { pos: [-1.21, 2.04, 1.57],  target: [-1.6, 0.95, 0] } },
  // 靠近一點看噴嘴把第 2 層鋪在網布上（仰角太低的話反光會蓋掉兩層的色差）
  layer2: { pos: [-1.29, 1.29, 0.79],   target: [-1.69, 0.87, 0.1],   portrait: { pos: [-1.11, 1.65, 1.25],  target: [-1.6, 0.9, 0.05] } },
  // 較正面、較低，看邊框一圈長高
  rim:    { pos: [-1.36, 1.28, 0.87],   target: [-1.7, 0.87, 0.02],   portrait: { pos: [-1.25, 1.6, 1.42],   target: [-1.6, 0.9, 0.02] } },
  // 熱床到桌面右側暫放位置（bench_anchor）
  trim:   { pos: [-1.07, 1.61, 1.27],   target: [-1.36, 0.8, 0.1],    portrait: { pos: [-1.0, 2.45, 2.08],   target: [-1.36, 0.82, 0.02] } },
};
/* @endregion:推薦鏡位 */

/* @region:參數 */
/* 模板外觀（和 tl-press.js 用同一個配方） */
const TEAL = 0x2F7C7A;           // 模板塑膠
const CLOTH = 0xF4F1E8;          // 網布
const CLOTH_OPACITY = 0.5;

/* 列印機的行程（公尺）。熱床的數值是 Blender Y（+ = 遠離操作者）；three.js 的 z 要反號。 */
const ROWS = 14;                 // 每一層噴頭橫掃幾趟
const ROW_H = 0.28 / ROWS;       // 每一趟鋪出的帶寬
const SWEEP = 0.8;               // 一趟的時間裡，前 80% 噴頭橫移，後 20% 熱床前進到下一趟
const HALF_X = 0.13;             // 噴頭行程 ±0.13（剛好是模板的半寬）
const BED_MAX = 0.13;            // 熱床行程 ±0.13
const X_PARK = -0.13;            // 噴頭待機位置（左側）
const G_IDLE = 0.08;             // 待機時橫樑高度
const G_MESH = 0.12;             // 鋪網布時橫樑高度
const G_L2 = 0.0002;             // 列印第 2 層時的橫樑高度
const RIM_H = 0.0036;            // 邊框高度（橫樑同步上升這麼多）
const RIM_X = 0.125;             // 邊框中心線（X）
const RIM_LOOPS = 4;             // 邊框繞幾圈
const RIM_PERIM = 4 * RIM_X + 4 * BED_MAX;

/* 鋪網布、取下模板 */
const DROP_H = 0.09;             // 網布從熱床上方多高落下（要低於 G_MESH，才不會穿過噴嘴）
const DROP_TILT = 0.12;          // 網布落下時的傾斜（弧度），落到熱床時歸零
const LIFT_H = 0.05;             // 取下模板：先抬高這麼多（低於 G_IDLE，才不會撞到噴嘴）
const LIFT_SLIDE = 0.10;         // 同時往操作者方向拉出這麼多，離開橫樑和立柱
const CARRY_ARC = 0.03;          // 橫移途中再多抬一點
const BLACK_OFFSET = [-0.04, 0.12];   // 黑版疊在紅版上，相對 bench_anchor 的位移（three.js 的 x、z）
const BLACK_YAW = -5 * Math.PI / 180; // 黑版轉一點角度
const STACK_H = 0.004;           // 黑版墊在紅版邊框上的高度
const BLACK_DROP = 0.07;         // 黑版出現時從多高落下

/* 薄平面由下往上的順序。相鄰兩片只差 0.1 mm，遠鏡頭時深度精度不夠會閃爍，所以每片的材質都加一點 polygonOffset，
   越上面的越靠近鏡頭。只用固定量（units），不用隨斜率放大的 factor：factor 在遠景會把整片模板拉到它前面的東西上面。
   疊在紅版上的黑版整片再加 stack。 */
const ORDER = { layer1: 1, cloth: 2, layer2: 3, rim: 4, tape: 5, stack: 4 };

/* 交接（和 tl-press.js 的約定）：桌上的紅版在 mount 段的小數部分 0.12 被拿去裝版；
   second 段的動作進度 0.13 時紅版換下來放回桌上、黑版被拿走。 */
const TAKE_AT = 0.12;
const SWAP_AT = 0.13;
const BLACK_PARTS = ['layer1', 'layer2', 'rim'];
/* @endregion:參數 */

/* @region:建立 */
let S = null;                    // setup 建好的東西；null 表示列印機那一側的模型沒載到，update 直接略過

/* 模型與貼圖載入後呼叫一次：建立材質、複製黑版、準備筆電螢幕的畫布。
   這裡不改任何節點的位置或可見狀態（那是 update 的事），所以另一個模組在 setup 裡複製 stencil_unit 時拿到的是完整的一片。 */
export function setup(ctx) {
  S = null;
  const { THREE, nodes: n, tex } = ctx;
  const need = ['prn_bed', 'prn_gantry', 'prn_head', 'stencil_unit', 'su_layer1', 'su_mesh', 'su_layer2', 'su_rim',
    'su_mesh_excess', 'tape_1', 'tape_2', 'tape_3', 'tape_4', 'bench_anchor'];
  const lost = need.filter((k) => !n[k]);
  if (lost.length) { console.warn('[tl-stencil] 找不到節點，第一章的動畫停用：' + lost.join('、')); return; }

  const meshOf = (node) => { let m = null; node.traverse((o) => { if (!m && o.isMesh) m = o; }); return m; };
  const s = {
    bed: n.prn_bed, gantry: n.prn_gantry, head: n.prn_head, unit: n.stencil_unit,
    layer1: n.su_layer1, cloth: n.su_mesh, layer2: n.su_layer2, rim: n.su_rim, excess: n.su_mesh_excess,
    sheets: [n.su_mesh, n.su_mesh_excess],                    // 落下時要一起動的兩片網布
    tapes: [n.tape_1, n.tape_2, n.tape_3, n.tape_4],
    spool: [n.prn_spool, n.prn_filament].filter(Boolean),
    rotor: n.prn_x_head_fan_rotor || null,
    rev1: { value: 0 }, rev2: { value: 0 },                  // 第 1、2 層的顯現進度（0 … ROWS）
    v: new THREE.Vector3(), q: new THREE.Quaternion(),
    AX: new THREE.Vector3(1, 0, 0), AY: new THREE.Vector3(0, 1, 0), AZ: new THREE.Vector3(0, 0, 1),
    pose: { g: G_IDLE, x: X_PARK, b: 0 }, ras: { x: 0, b: 0, reveal: 0 },
  };

  /* ---- 紅版（熱床上的那一片）---- */
  s.matL1 = plasticMaterial(THREE, tex.stencilRed, ORDER.layer1, s.rev1);
  s.matL2 = plasticMaterial(THREE, tex.stencilRed, ORDER.layer2, s.rev2);
  s.cover = { on: { value: 0 }, y: { value: 0 }, uv: { value: new THREE.Matrix3() }, mask: { value: tex.stencilBlack } };
  s.matRim = rimMaterial(THREE, ORDER.rim, s.cover);
  const weave = weaveTexture(ctx);
  const weaveFor = (w, h) => { const t = weave.clone(); t.repeat.set(w / 0.0025, h / 0.0025); t.needsUpdate = true; return t; };
  s.matCloth = clothMaterial(THREE, weaveFor(0.26, 0.28), ORDER.cloth);
  s.matExcess = clothMaterial(THREE, weaveFor(0.30, 0.30), ORDER.cloth);
  s.matExcess.alphaMap = frameTexture(THREE);                // 中間 0.26 × 0.28 挖空：那一塊由 su_mesh 負責
  meshOf(s.layer1).material = s.matL1;
  meshOf(s.layer2).material = s.matL2;
  meshOf(s.rim).material = s.matRim;
  meshOf(s.cloth).material = s.matCloth;
  meshOf(s.excess).material = s.matExcess;
  for (const o of [s.cloth, s.excess]) { const m = meshOf(o); m.renderOrder = 2; m.castShadow = false; }

  /* ---- 膠帶：每片一個半透明材質，才能各自淡入淡出 ---- */
  const tapeColor = meshOf(s.tapes[0]).material.color;
  s.matTapes = s.tapes.map((node) => {
    const m = new THREE.MeshStandardMaterial({ color: tapeColor, roughness: 0.7, metalness: 0, transparent: true, opacity: 1,
      side: THREE.DoubleSide, polygonOffset: true, polygonOffsetUnits: -4 * ORDER.tape });
    m.name = 'tape_fade';
    const mesh = meshOf(node);
    mesh.material = m; mesh.renderOrder = 3; mesh.castShadow = false;
    return m;
  });

  /* ---- 黑版：複製一份 stencil_unit，塑膠層改用黑版的遮罩，放在桌上紅版的旁邊 ---- */
  const black = s.unit.clone(true);
  black.name = 'stencil_unit_black';
  const part = {};
  s.unit.children.forEach((child, i) => {
    const key = child === s.layer1 ? 'layer1' : child === s.layer2 ? 'layer2' : child === s.cloth ? 'cloth' : child === s.rim ? 'rim' : null;
    if (key) part[key] = meshOf(black.children[i]);
  });
  s.black = black;
  s.blackMesh = part;
  s.blackSolid = { layer1: plasticMaterial(THREE, tex.stencilBlack, ORDER.stack + ORDER.layer1), layer2: plasticMaterial(THREE, tex.stencilBlack, ORDER.stack + ORDER.layer2),
    rim: rimMaterial(THREE, ORDER.stack + ORDER.rim) };
  s.blackFade = {};                                           // 出現時淡入用的半透明版本
  for (const k of Object.keys(s.blackSolid)) {
    const m = s.blackSolid[k].clone();
    m.transparent = true; m.name += '_fade';
    s.blackFade[k] = m;
  }
  s.matBlackCloth = clothMaterial(THREE, s.matCloth.map, ORDER.stack + ORDER.cloth);
  part.cloth.material = s.matBlackCloth;
  part.layer1.renderOrder = 5; part.cloth.renderOrder = 6; part.layer2.renderOrder = 7; part.rim.renderOrder = 8;
  const bench = n.bench_anchor.parent;
  bench.add(black);
  bench.updateWorldMatrix(true, false);
  s.anchorW = n.bench_anchor.getWorldPosition(new THREE.Vector3());
  s.blackBase = bench.worldToLocal(s.anchorW.clone().add(new THREE.Vector3(BLACK_OFFSET[0], 0, BLACK_OFFSET[1])));
  black.position.copy(s.blackBase);
  black.quaternion.setFromAxisAngle(s.AY, BLACK_YAW);
  black.visible = false;
  black.updateWorldMatrix(true, true);
  coverMatrix(THREE, part.layer1, s.cover.uv.value);
  s.cover.y.value = s.anchorW.y + 0.0004 + RIM_H - 0.0006;    // 只管邊框最頂上 0.6 mm（頂面），側壁照常畫

  /* ---- 取下模板的路徑起點：邊框印完時熱床停在最靠近操作者的位置 ---- */
  s.liftFromW = s.bed.getWorldPosition(new THREE.Vector3());
  s.liftFromW.z += BED_MAX;

  /* ---- 給標註用的定位點（空物件，登記在 ctx.nodes；index.html 的 callouts 可以改掛這幾個名稱）---- */
  const mark = (name, parent, x, y, z) => {
    const o = new THREE.Object3D();
    o.name = name; o.position.set(x, y, z);
    o.userData.base = { position: o.position.clone(), quaternion: o.quaternion.clone(), scale: o.scale.clone() };
    parent.add(o);
    n[name] = o;
    return o;
  };
  s.markRim = mark('su_rim_edge', s.unit, RIM_X, 0.0004 + RIM_H, 0.07);       // 右側邊框的頂面
  s.markL2 = mark('su_layer2_front', s.unit, 0.1, 0.0004, 0.1);               // 第 2 層最先鋪好的那一角（圖案區外的實心區）
  mark('prn_bed_corner', s.bed, 0.145, 0, 0.145);                             // 熱床露在模板外面的前右角
  if (n.laptop_lid) mark('laptop_screen_corner', n.laptop_lid, 0.139, 0.09, 0.004);   // 筆電螢幕右上角
  s.markBench = mark('bench_stencils', bench, s.blackBase.x + 0.02, s.blackBase.y + 0.008, s.blackBase.z - 0.1);   // 桌上兩片模板交疊的地方

  /* ---- 筆電螢幕、列印機的小螢幕 ---- */
  s.screen = n.laptop_screen ? makeScreen(ctx, meshOf(n.laptop_screen)) : null;
  s.panel = n.prn_screen ? makePanel(ctx, meshOf(n.prn_screen)) : null;
  if (document.fonts && document.fonts.load) {
    // 網頁字體載好之後重畫一次畫布（第一次畫的時候可能還是系統字體）
    document.fonts.load(`700 48px ${FONT}`, '原圖紅版黑版切片預覽第層共暫停列印中已鋪網布邊框完成待機高噴嘴後').then(() => {
      if (s.screen) s.screen.key = '';
      if (s.panel) s.panel.key = '';
      ctx.invalidate();
    }, () => {});
  }

  S = s;
}

/* 模板塑膠層：遮罩白 = 有塑膠、黑 = 開口。order 見上面的 ORDER。
   reveal 有給的話，加上「逐趟顯現」：第 k 趟以前的橫帶全部顯示，第 k 趟顯示到噴嘴走到的位置。 */
function plasticMaterial(THREE, mask, order, reveal) {
  const m = new THREE.MeshStandardMaterial({ color: TEAL, roughness: 0.45, metalness: 0, alphaMap: mask, alphaTest: 0.5,
    side: THREE.DoubleSide, polygonOffset: true, polygonOffsetUnits: -4 * order });
  m.name = 'stencil_layer';
  if (!reveal) return m;
  m.onBeforeCompile = (shader) => {
    shader.uniforms.uReveal = reveal;
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform float uReveal;')
      .replace('#include <alphamap_fragment>', `#include <alphamap_fragment>
        {
          // uv.y = 1 是模板靠操作者的那一端（第 0 趟），uv.x = 0 是 −X 端
          float row = min( floor( ( 1.0 - vAlphaMapUv.y ) * ${ROWS}.0 ), ${ROWS - 1}.0 );
          float k = floor( uReveal );
          float f = uReveal - k;
          float along = mod( k, 2.0 ) < 0.5 ? vAlphaMapUv.x : 1.0 - vAlphaMapUv.x;   // 偶數趟由左往右，奇數趟由右往左
          if ( row > k || ( row == k && along >= f ) ) diffuseColor.a = 0.0;
        }`);
  };
  m.customProgramCacheKey = () => 'stencil-reveal';
  return m;
}

/* 邊框。cover 有給的話（桌上那片紅版）：黑版疊上來之後，被黑版塑膠正好蓋住的那一段邊框頂面不畫。
   那一段本來就看不到；但黑版只比邊框頂面高 0.2 mm，開了反鋸齒時頂面邊緣的取樣點會穿出來，在黑版上露出一條虛線。 */
function rimMaterial(THREE, order, cover) {
  const m = new THREE.MeshStandardMaterial({ color: TEAL, roughness: 0.45, metalness: 0,
    polygonOffset: true, polygonOffsetUnits: -4 * order });
  m.name = 'stencil_rim';
  if (!cover) return m;
  m.onBeforeCompile = (shader) => {
    shader.uniforms.uCover = cover.on;
    shader.uniforms.uCoverY = cover.y;
    shader.uniforms.uCoverUv = cover.uv;
    shader.uniforms.uCoverMask = cover.mask;
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vCoverPos;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvCoverPos = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vCoverPos;\nuniform float uCover;\nuniform float uCoverY;\nuniform mat3 uCoverUv;\nuniform sampler2D uCoverMask;')
      .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
        {
          vec2 cuv = ( uCoverUv * vec3( vCoverPos.xz, 1.0 ) ).xy;
          float plastic = texture2D( uCoverMask, cuv ).g;      // 黑版遮罩：白 = 有塑膠
          if ( uCover > 0.5 && vCoverPos.y > uCoverY && cuv.x > 0.0 && cuv.x < 1.0 && cuv.y > 0.0 && cuv.y < 1.0 && plastic > 0.5 ) discard;
        }`);
  };
  m.customProgramCacheKey = () => 'stencil-rim-cover';
  return m;
}

/* 算出「世界座標 (x, z, 1) → 這片平面的 uv」的 3×3 矩陣（平面要已經擺在定位、世界矩陣是新的） */
function coverMatrix(THREE, plane, out) {
  const pos = plane.geometry.attributes.position, uv = plane.geometry.attributes.uv;
  let x0 = 0, x1 = 0, z0 = 0, z1 = 0;
  for (let i = 1; i < pos.count; i++) {
    if (pos.getX(i) < pos.getX(x0)) x0 = i;
    if (pos.getX(i) > pos.getX(x1)) x1 = i;
    if (pos.getZ(i) < pos.getZ(z0)) z0 = i;
    if (pos.getZ(i) > pos.getZ(z1)) z1 = i;
  }
  const au = (uv.getX(x1) - uv.getX(x0)) / (pos.getX(x1) - pos.getX(x0)), bu = uv.getX(x0) - au * pos.getX(x0);
  const av = (uv.getY(z1) - uv.getY(z0)) / (pos.getZ(z1) - pos.getZ(z0)), bv = uv.getY(z0) - av * pos.getZ(z0);
  const e = new THREE.Matrix4().copy(plane.matrixWorld).invert().elements;
  const wy = plane.matrixWorld.elements[13];
  out.set(au * e[0], au * e[8], au * (e[4] * wy + e[12]) + bu,
          av * e[2], av * e[10], av * (e[6] * wy + e[14]) + bv,
          0, 0, 1);
}

function clothMaterial(THREE, map, order) {
  const m = new THREE.MeshStandardMaterial({ color: CLOTH, roughness: 0.8, metalness: 0, map, transparent: true, opacity: CLOTH_OPACITY,
    side: THREE.DoubleSide, depthWrite: false, polygonOffset: true, polygonOffsetUnits: -4 * order });
  m.name = 'stencil_cloth';
  return m;
}

/* 網布的織紋：2.5 mm 一格的細格線（示意用，比真的網目粗很多），只讓顏色略深一點，不改透明度 */
function weaveTexture(ctx) {
  const { THREE } = ctx;
  const c = document.createElement('canvas');
  c.width = c.height = 32;
  const g = c.getContext('2d');
  g.fillStyle = '#ffffff'; g.fillRect(0, 0, 32, 32);
  g.fillStyle = '#c9c5ba'; g.fillRect(0, 0, 32, 5); g.fillRect(0, 0, 5, 32);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.flipY = false;
  t.anisotropy = Math.min(8, ctx.renderer.capabilities.getMaxAnisotropy());
  return t;
}

/* 多餘網布的透明度遮罩：0.30 × 0.30 的平面，中間 0.26 × 0.28 挖空（1 px = 1 mm） */
function frameTexture(THREE) {
  const c = document.createElement('canvas');
  c.width = c.height = 300;
  const g = c.getContext('2d');
  g.fillStyle = '#ffffff'; g.fillRect(0, 0, 300, 300);
  g.fillStyle = '#000000'; g.fillRect(20, 10, 260, 280);
  const t = new THREE.CanvasTexture(c);
  t.flipY = false;
  t.generateMipmaps = false;
  t.minFilter = t.magFilter = THREE.NearestFilter;
  return t;
}
/* @endregion:建立 */

/* @region:筆電螢幕 */
/* 筆電螢幕是一張畫布貼圖（1024 × 636，比例和 0.29 × 0.18 的螢幕相同）。內容由進度換算成一個字串 key，
   key 變了才重畫，所以同一個進度永遠是同一個畫面，捲動時也不會每一格都重畫。 */
const SW = 1024, SH = 636;
const FONT = '"Noto Sans TC", "PingFang TC", "Microsoft JhengHei", "Noto Sans CJK TC", sans-serif';
const PAPER = '#EFE6D2';
const UI = { bg: '#14171A', bar: '#1F2328', panel: '#0E1113', line: 'rgba(255,255,255,0.07)', text: '#EFE6D2', dim: '#8D949B',
  teal: '#3FA9A4', tealHi: '#63C7C1', amber: '#F0B546', red: '#D8483C', ink: '#1B1B1D' };
const LAYERS = 20;               // 4 mm ÷ 0.2 mm

const drawable = (t) => (t && t.image && !(t.userData && t.userData.missing) && t.image.width > 1 ? t.image : null);
const hexRgb = (hex) => { const v = parseInt(hex.slice(1), 16); return [(v >> 16) & 255, (v >> 8) & 255, v & 255]; };

function canvasOf(w, h) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  return c;
}

/* 單色分色層：紙色底＋油墨色（遮罩白 = 有油墨），只取中間的圖案區，框線和原圖一樣 */
function inkLayer(maskTex, ink) {
  const w = 450, h = 620;
  const c = canvasOf(w, h), g = c.getContext('2d');
  g.fillStyle = PAPER; g.fillRect(0, 0, w, h);
  const img = drawable(maskTex);
  if (!img) return c;
  try {
    const m = canvasOf(w, h), mg = m.getContext('2d', { willReadFrequently: true });
    const sw = img.width * 150 / 260, sh = img.height * 206.5 / 280;
    mg.drawImage(img, (img.width - sw) / 2, (img.height - sh) / 2, sw, sh, 0, 0, w, h);
    const d = mg.getImageData(0, 0, w, h), px = d.data, [r, gr, b] = hexRgb(ink);
    for (let i = 0; i < px.length; i += 4) { px[i + 3] = px[i]; px[i] = r; px[i + 1] = gr; px[i + 2] = b; }
    mg.putImageData(d, 0, 0);
    g.drawImage(m, 0, 0);
  } catch (err) { /* 讀不到像素（例如跨網域）就只留紙色 */ }
  return c;
}

/* 切片預覽裡的模板俯視圖：藍綠色 = 塑膠、深色 = 開口，外圍一圈邊框 */
function slicePlate(maskTex) {
  const w = 464, h = 500;
  const c = canvasOf(w, h), g = c.getContext('2d');
  g.fillStyle = UI.teal; g.fillRect(0, 0, w, h);
  const img = drawable(maskTex);
  if (img) {
    try {
      const m = canvasOf(w, h), mg = m.getContext('2d', { willReadFrequently: true });
      mg.drawImage(img, 0, 0, w, h);
      const d = mg.getImageData(0, 0, w, h), px = d.data, [r, gr, b] = hexRgb(UI.panel);
      for (let i = 0; i < px.length; i += 4) { px[i + 3] = 255 - px[i]; px[i] = r; px[i + 1] = gr; px[i + 2] = b; }
      mg.putImageData(d, 0, 0);
      g.drawImage(m, 0, 0);
    } catch (err) { /* 只留實心薄板 */ }
  }
  const bw = w * 10 / 260;                                   // 邊框寬 10 mm
  g.strokeStyle = UI.tealHi; g.lineWidth = bw;
  g.strokeRect(bw / 2, bw / 2, w - bw, h - bw);
  g.strokeStyle = 'rgba(0,0,0,0.35)'; g.lineWidth = 2;
  g.strokeRect(bw, bw, w - 2 * bw, h - 2 * bw);
  return c;
}

function makeScreen(ctx, mesh) {
  const { THREE, tex } = ctx;
  const cv = canvasOf(SW, SH);
  const map = new THREE.CanvasTexture(cv);
  map.flipY = false;
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = Math.min(8, ctx.renderer.capabilities.getMaxAnisotropy());
  const mat = new THREE.MeshBasicMaterial({ map, toneMapped: false });
  mat.name = 'laptop_screen_live';
  mesh.material = mat;
  mesh.castShadow = false;
  return { cv, g: cv.getContext('2d'), map, key: null, tmp: canvasOf(SW, SH),
    art: drawable(tex.art), red: inkLayer(tex.inkRed, '#B3261E'), black: inkLayer(tex.inkBlack, UI.ink), plate: slicePlate(tex.stencilRed) };
}

function chrome(g, title) {
  g.globalAlpha = 1;
  g.fillStyle = UI.bg; g.fillRect(0, 0, SW, SH);
  g.fillStyle = UI.bar; g.fillRect(0, 0, SW, 44);
  ['#E0655A', '#E2B93B', '#5BAA6F'].forEach((c, i) => { g.fillStyle = c; g.beginPath(); g.arc(26 + i * 22, 22, 6, 0, Math.PI * 2); g.fill(); });
  g.fillStyle = UI.dim; g.font = `500 21px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.fillText(title, SW / 2, 23);
}

/* 分色畫面。s = 0：一張原圖；s = 1：紅、黑兩層並排，各有標示。 */
function drawArt(scr, g, s, ease, span) {
  chrome(g, '圖稿分色');
  const split = ease(span(s, 0.22, 0.72));
  const h = 452 - 36 * split, w = h * 600 / 826, y = 290 - h / 2, dx = 196 * split;
  const sheet = (layer, cx) => {
    const x = cx - w / 2;
    g.globalAlpha = 1;
    g.fillStyle = 'rgba(0,0,0,0.45)'; g.fillRect(x + 6, y + 8, w, h);
    if (scr.art) g.drawImage(scr.art, x, y, w, h); else { g.fillStyle = PAPER; g.fillRect(x, y, w, h); }
    if (split > 0) { g.globalAlpha = split; g.drawImage(layer, x, y, w, h); g.globalAlpha = 1; }
  };
  sheet(scr.red, SW / 2 - dx);
  sheet(scr.black, SW / 2 + dx);

  const label = (text, cx, alpha, swatch) => {
    if (alpha <= 0) return;
    g.globalAlpha = alpha;
    g.font = `700 54px ${FONT}`; g.textBaseline = 'middle'; g.textAlign = 'left';
    const tw = g.measureText(text).width, sq = swatch ? 36 : 0, gap = swatch ? 16 : 0;
    const x0 = cx - (tw + sq + gap) / 2;
    if (swatch) {
      g.fillStyle = swatch; g.fillRect(x0, 584 - sq / 2, sq, sq);
      g.strokeStyle = 'rgba(239,230,210,0.75)'; g.lineWidth = 2; g.strokeRect(x0, 584 - sq / 2, sq, sq);
    }
    g.fillStyle = UI.text; g.fillText(text, x0 + sq + gap, 586);
    g.globalAlpha = 1;
  };
  label('原圖', SW / 2, 1 - span(s, 0.2, 0.4), null);
  const a = span(s, 0.6, 0.8);
  label('紅版', SW / 2 - dx, a, '#B3261E');
  label('黑版', SW / 2 + dx, a, UI.ink);
}

/* 切片預覽。state：plan（切片完成，第 1 層後暫停）、l1、pause、l2、r3 … r20（邊框）、done */
function slicerState(state) {
  if (state === 'plan') return { layer: 1, chip: '第 1 層後暫停', tone: UI.amber, flag: 1 };
  if (state === 'l1') return { layer: 1, chip: '列印中', tone: UI.teal, flag: 1 };
  if (state === 'pause') return { layer: 1, chip: '已暫停・鋪網布', tone: UI.amber, flag: 1 };
  if (state === 'l2') return { layer: 2, chip: '列印中', tone: UI.teal, flag: 0.4 };
  if (state === 'done') return { layer: LAYERS, chip: '列印完成', tone: UI.text, flag: 0.4 };
  return { layer: Number(state.slice(1)) || 3, chip: '列印中・邊框', tone: UI.teal, flag: 0.4 };
}

function drawSlicer(scr, g, state) {
  const st = slicerState(state);
  chrome(g, '切片預覽');
  // 左邊：熱床俯視圖
  const vx = 22, vy = 60, vw = 616, vh = 556;
  g.fillStyle = UI.panel; g.fillRect(vx, vy, vw, vh);
  g.strokeStyle = UI.line; g.lineWidth = 1;
  g.beginPath();
  for (let x = vx + 28; x < vx + vw; x += 40) { g.moveTo(x + 0.5, vy); g.lineTo(x + 0.5, vy + vh); }
  for (let y = vy + 18; y < vy + vh; y += 40) { g.moveTo(vx, y + 0.5); g.lineTo(vx + vw, y + 0.5); }
  g.stroke();
  g.drawImage(scr.plate, vx + (vw - scr.plate.width) / 2, vy + (vh - scr.plate.height) / 2);

  // 中間：層數滑桿（下 = 第 0 層，上 = 第 20 層）
  const sx = 688, y0 = 596, y1 = 96, yOf = (layer) => y0 + (y1 - y0) * layer / LAYERS;
  g.strokeStyle = '#2C3238'; g.lineWidth = 8; g.lineCap = 'round';
  g.beginPath(); g.moveTo(sx, y0); g.lineTo(sx, y1); g.stroke();
  g.strokeStyle = UI.teal;
  g.beginPath(); g.moveTo(sx, y0); g.lineTo(sx, yOf(st.layer)); g.stroke();
  g.lineCap = 'butt'; g.strokeStyle = '#4A525A'; g.lineWidth = 2;
  g.beginPath();
  for (let i = 0; i <= LAYERS; i++) { const y = Math.round(yOf(i)) + 0.5; g.moveTo(sx - 16, y); g.lineTo(sx - 8, y); }
  g.stroke();
  // 暫停旗標（第 1 層）
  const yf = yOf(1);
  g.globalAlpha = st.flag;
  g.fillStyle = UI.amber;
  g.beginPath(); g.moveTo(sx + 20, yf); g.lineTo(sx + 38, yf - 14); g.lineTo(sx + 38, yf + 14); g.closePath(); g.fill();
  g.fillRect(sx + 38, yf - 31, 136, 62);
  g.fillStyle = '#1A1408'; g.font = `700 42px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.fillText('暫停', sx + 106, yf + 2);
  g.globalAlpha = 1;
  // 滑桿把手
  g.fillStyle = '#F4F1E8'; g.beginPath(); g.arc(sx, yOf(st.layer), 15, 0, Math.PI * 2); g.fill();
  g.fillStyle = UI.teal; g.beginPath(); g.arc(sx, yOf(st.layer), 7, 0, Math.PI * 2); g.fill();

  // 右邊：目前層數與狀態
  const tx = 740;
  g.textAlign = 'left'; g.textBaseline = 'alphabetic';
  g.fillStyle = UI.dim; g.font = `500 28px ${FONT}`; g.fillText('目前層數', tx, 122);
  g.fillStyle = UI.text; g.font = `700 76px ${FONT}`; g.fillText(`第 ${st.layer} 層`, tx, 212);
  g.fillStyle = UI.dim; g.font = `500 30px ${FONT}`; g.fillText(`共 ${LAYERS} 層`, tx, 262);
  g.font = `700 34px ${FONT}`;
  const cw = Math.min(262, g.measureText(st.chip).width + 36);
  g.fillStyle = st.tone; g.fillRect(tx, 296, cw, 58);
  g.fillStyle = '#12100C'; g.textBaseline = 'middle'; g.fillText(st.chip, tx + 18, 327, cw - 30);
  g.textBaseline = 'alphabetic';
  g.fillStyle = UI.dim; g.font = `500 28px ${FONT}`;
  g.fillText('層高 0.2 mm', tx, 410);
  g.fillText('噴嘴 0.4 mm', tx, 450);
}

/* 進度 → 畫面代號。art 段把動作進度切成 48 格；slice 段開頭用 6 格從分色畫面淡入切片預覽。 */
function screenKey(ctx, p) {
  const tSlice = ctx.local(p, 'slice');
  if (tSlice <= 0) return 'art:' + Math.round(ctx.local(p, 'art') * 48);
  if (tSlice < 0.12) return 'mix:' + (1 + Math.floor(tSlice / 0.12 * 5));
  if (ctx.local(p, 'trim') > 0) return 'sl:done';
  const tRim = ctx.local(p, 'rim');
  if (tRim > 0) return 'sl:r' + Math.min(LAYERS, 3 + Math.floor(ctx.span(tRim, 0.05, 0.95) * (LAYERS - 2)));
  if (ctx.local(p, 'layer2') > 0) return 'sl:l2';
  const t1 = ctx.local(p, 'layer1');
  if (t1 >= 0.96) return 'sl:pause';
  return t1 > 0 ? 'sl:l1' : 'sl:plan';
}

function updateScreen(ctx, p) {
  const scr = S.screen;
  if (!scr) return;
  const key = screenKey(ctx, p);
  if (key === scr.key) return;
  scr.key = key;
  const [kind, arg] = key.split(':');
  if (kind === 'art') drawArt(scr, scr.g, Number(arg) / 48, ctx.ease, ctx.span);
  else if (kind === 'mix') {
    drawArt(scr, scr.g, 1, ctx.ease, ctx.span);
    drawSlicer(scr, scr.tmp.getContext('2d'), 'plan');
    scr.g.globalAlpha = Number(arg) / 6;
    scr.g.drawImage(scr.tmp, 0, 0);
    scr.g.globalAlpha = 1;
  } else drawSlicer(scr, scr.g, arg);
  scr.map.needsUpdate = true;
}

/* 列印機正面的小螢幕：待機、列印中（進度條）、暫停、完成 */
function makePanel(ctx, mesh) {
  const { THREE } = ctx;
  const cv = canvasOf(256, 96);
  const map = new THREE.CanvasTexture(cv);
  map.flipY = false;
  map.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.MeshBasicMaterial({ map, toneMapped: false });
  mat.name = 'prn_screen_live';
  mesh.material = mat;
  mesh.castShadow = false;
  return { cv, g: cv.getContext('2d'), map, key: null };
}

function panelKey(ctx, p) {
  if (ctx.local(p, 'trim') > 0) return ctx.local(p, 'trim') < 0.6 ? 'done' : 'idle';
  // 進度條：第 1 層 0–5%、第 2 層 5–10%、邊框 10–100%
  const tRim = ctx.local(p, 'rim');
  if (tRim > 0) return 'run:' + (10 + Math.round(ctx.span(tRim, 0.05, 0.95) * 18) * 5);
  const t2 = ctx.local(p, 'layer2');
  if (t2 > 0) return 'run:' + (5 + Math.round(ctx.span(t2, 0.1, 0.96) * 5));
  const t1 = ctx.local(p, 'layer1');
  if (t1 >= 0.96) return 'pause';
  return t1 > 0 ? 'run:' + Math.round(ctx.span(t1, 0.1, 0.96) * 5) : 'idle';
}

function updatePanel(ctx, p) {
  const pn = S.panel;
  if (!pn) return;
  const key = panelKey(ctx, p);
  if (key === pn.key) return;
  pn.key = key;
  const g = pn.g, [kind, arg] = key.split(':');
  const tone = kind === 'pause' ? UI.amber : kind === 'idle' ? '#5E8F8C' : UI.tealHi;
  g.fillStyle = '#0D1517'; g.fillRect(0, 0, 256, 96);
  g.fillStyle = tone; g.font = `700 40px ${FONT}`; g.textAlign = 'left'; g.textBaseline = 'middle';
  g.fillText(kind === 'pause' ? '暫停' : kind === 'idle' ? '待機' : kind === 'done' ? '完成' : '列印中', 16, 34);
  g.fillStyle = '#243033'; g.fillRect(16, 66, 224, 14);
  g.fillStyle = tone; g.fillRect(16, 66, 224 * (kind === 'run' ? Number(arg) / 100 : kind === 'done' ? 1 : kind === 'pause' ? 0.05 : 0), 14);
  pn.map.needsUpdate = true;
}
/* @endregion:筆電螢幕 */

/* @region:每格更新 */
/* 一層的列印路徑。r = 0 … ROWS（第幾趟，帶小數）：噴頭橫掃一趟，熱床前進一個帶寬，再反方向掃下一趟。
   第 k 趟的中心在模板的 y = −0.13 + 0.02k（Blender Y），熱床要移到 −y 才會讓它落在噴嘴正下方；
   k = 0 … 13 剛好用滿 ±0.13 的熱床行程。 */
function raster(r, out, ease, span) {
  const k = Math.min(Math.floor(r), ROWS - 1);
  const u = Math.min(r - k, 1);
  const sweep = Math.min(u / SWEEP, 1);
  const step = ease(span(u, SWEEP, 1));
  out.x = (k % 2 === 0 ? 1 : -1) * HALF_X * (2 * sweep - 1);
  const b0 = BED_MAX - ROW_H * k, b1 = BED_MAX - ROW_H * Math.min(k + 1, ROWS - 1);
  out.b = b0 + (b1 - b0) * step;
  out.reveal = k + sweep;
}

/* 邊框的列印路徑。s = 0 … RIM_LOOPS（第幾圈，帶小數）：從左後角出發，順著 +X → 往前 → −X → 往後 繞矩形。
   前後兩邊熱床只能到 ±0.13（邊框中心線在 ±0.135），噴嘴會落在邊框的內緣上。 */
function rimPath(s, out) {
  const q = (s - Math.floor(s)) * RIM_PERIM;
  const a = 2 * RIM_X, b = 2 * BED_MAX;
  if (q < a) { out.x = -RIM_X + q; out.b = -BED_MAX; }
  else if (q < a + b) { out.x = RIM_X; out.b = -BED_MAX + (q - a); }
  else if (q < 2 * a + b) { out.x = RIM_X - (q - a - b); out.b = BED_MAX; }
  else { out.x = -RIM_X; out.b = BED_MAX - (q - 2 * a - b); }
}

/* 每一格呼叫；p 是捲動進度（第幾段，帶小數）。各段的動作進度 t = ctx.local(p, id)：
   還沒到是 0、過了是 1，所以下面每一段都直接用自己的 t 算出狀態，後面的段落蓋過前面的。 */
export function update(ctx, p) {
  const s = S;
  if (!s) return;
  const { ease, span, lerp } = ctx;
  const t1 = ctx.local(p, 'layer1'), tM = ctx.local(p, 'mesh'), t2 = ctx.local(p, 'layer2');
  const tR = ctx.local(p, 'rim'), tT = ctx.local(p, 'trim');

  /* ---- 1. 列印機：橫樑高度 g、噴頭 x、熱床 b（Blender Y）---- */
  let g = G_IDLE, x = X_PARK, b = 0;
  let reveal1 = 0, reveal2 = 0, grow = 0;
  if (t1 > 0) {                                   // 第 1 層：降到列印高度、熱床退到最後面，然後逐趟列印
    const a = ease(span(t1, 0, 0.1));
    g = lerp(G_IDLE, 0, a); b = lerp(0, BED_MAX, a);
    if (t1 > 0.1) {
      raster(span(t1, 0.1, 0.96) * ROWS, s.ras, ease, span);
      x = s.ras.x; b = s.ras.b; reveal1 = s.ras.reveal;
    }
  }
  if (tM > 0) {                                   // 暫停：橫樑升起，熱床回到中間
    const a = ease(span(tM, 0, 0.22));
    g = lerp(0, G_MESH, a); x = X_PARK; b = lerp(-BED_MAX, 0, a);
  }
  if (t2 > 0) {                                   // 第 2 層
    const a = ease(span(t2, 0, 0.1));
    g = lerp(G_MESH, G_L2, a); b = lerp(0, BED_MAX, a);
    if (t2 > 0.1) {
      raster(span(t2, 0.1, 0.96) * ROWS, s.ras, ease, span);
      x = s.ras.x; b = s.ras.b; reveal2 = s.ras.reveal;
    }
  }
  if (tR > 0) {                                   // 邊框：繞矩形，橫樑跟著邊框長高
    grow = span(tR, 0.05, 0.95);
    rimPath(grow * RIM_LOOPS, s.ras);
    x = tR < 0.05 ? lerp(-HALF_X, -RIM_X, ease(tR / 0.05)) : s.ras.x;
    b = s.ras.b;
    g = G_L2 + RIM_H * grow;
  }
  if (tT > 0) {                                   // 完成：噴頭回待機；模板拿走之後熱床回到中間
    const a = ease(span(tT, 0, 0.1));
    g = lerp(G_L2 + RIM_H, G_IDLE, a); x = lerp(-RIM_X, X_PARK, a);
    b = lerp(-BED_MAX, 0, ease(span(tT, 0.5, 0.7)));
  }
  s.gantry.position.y = s.gantry.userData.base.position.y + g;
  s.head.position.x = s.head.userData.base.position.x + x;
  s.bed.position.z = s.bed.userData.base.position.z - b;

  // 線軸和風扇跟著列印進度轉
  const printed = (reveal1 + reveal2) / ROWS + grow * 1.5;
  for (const o of s.spool) o.quaternion.copy(o.userData.base.quaternion).multiply(s.q.setFromAxisAngle(s.AX, -printed * 1.4));
  if (s.rotor) s.rotor.quaternion.copy(s.rotor.userData.base.quaternion).multiply(s.q.setFromAxisAngle(s.AZ, printed * 47));

  /* ---- 2. 熱床上的模板零件 ---- */
  s.rev1.value = reveal1;
  s.rev2.value = reveal2;
  s.layer1.visible = reveal1 > 0;
  s.layer2.visible = reveal2 > 0;
  s.rim.visible = grow > 0;
  s.rim.scale.y = s.rim.userData.base.scale.y * Math.max(0.001, grow);
  s.markRim.visible = grow > 0.2;
  s.markL2.visible = reveal2 >= 3;

  /* ---- 3. 網布與膠帶 ---- */
  const drop = span(tM, 0.2, 0.62);                         // 網布落下
  const land = ease(drop);
  const gone = ease(span(tT, 0.03, 0.2));                   // 修剪：多餘的網布和膠帶淡出
  const clothIn = ease(span(drop, 0, 0.45));
  const dy = DROP_H * (1 - land) * (1 - land);
  s.q.setFromAxisAngle(s.AX, DROP_TILT * (1 - land) * (1 - land));   // 傾斜和高度用同一條曲線收斂，前緣才不會先插進熱床
  for (const o of s.sheets) {
    const base = o.userData.base;
    o.position.y = base.position.y + dy;
    o.quaternion.copy(base.quaternion).multiply(s.q);
  }
  s.matCloth.opacity = CLOTH_OPACITY * clothIn;
  s.cloth.visible = clothIn > 0.004;
  s.matExcess.opacity = CLOTH_OPACITY * clothIn * (1 - gone);
  s.excess.visible = s.matExcess.opacity > 0.004;
  for (let i = 0; i < 4; i++) {
    const node = s.tapes[i], base = node.userData.base;
    const on = ease(span(tM, 0.62 + 0.085 * i, 0.74 + 0.085 * i));
    const alpha = on * (1 - gone);
    s.matTapes[i].opacity = alpha;
    node.visible = alpha > 0.004;
    node.position.y = base.position.y + 0.02 * (1 - on) * (1 - on) + 0.015 * gone;
  }

  /* ---- 4. 取下模板，放到桌上；之後的交接 ---- */
  const lift = ease(span(tT, 0.2, 0.34)), carry = ease(span(tT, 0.34, 0.56));
  const backZ = ease(span(tT, 0.56, 0.68)), down = ease(span(tT, 0.59, 0.72));
  const unitBase = s.unit.userData.base;
  if (tT <= 0.2) {
    s.unit.position.copy(unitBase.position);
  } else {
    // 路徑用世界座標算（抬起並往前拉出 → 橫移到桌面右側上方 → 退回定位並放下），再換成熱床的區域座標
    const from = s.liftFromW, to = s.anchorW;
    const hi = from.y + LIFT_H * lift + CARRY_ARC * Math.sin(Math.PI * carry);
    s.v.set(lerp(from.x, to.x, carry), lerp(hi, to.y, down), lerp(from.z + LIFT_SLIDE * lift, to.z, backZ));
    s.bed.updateWorldMatrix(true, false);
    s.bed.worldToLocal(s.v);
    s.unit.position.copy(s.v);
  }
  s.unit.quaternion.copy(unitBase.quaternion).multiply(s.q.setFromAxisAngle(s.AZ, -0.1 * Math.sin(Math.PI * carry)));

  const iMount = ctx.index('mount');
  const tSecond = ctx.index('second') >= 0 ? ctx.local(p, 'second') : 0;
  const swapped = tSecond >= SWAP_AT;                        // 黑版上機、紅版放回桌上
  const taken = iMount >= 0 && p >= iMount + TAKE_AT;        // 紅版被拿去裝版
  s.unit.visible = !taken || swapped;
  s.markBench.visible = down >= 1;                           // 紅版放到桌上之後才有東西可以標

  const appear = span(tT, 0.76, 0.97);                      // 黑版出現：淡入＋落下
  const fade = ease(span(appear, 0, 0.7));
  const solid = fade >= 1;
  const settle = iMount >= 0 ? ease(span(p, iMount + TAKE_AT, iMount + TAKE_AT + 0.08)) : 0;   // 紅版抽走後，黑版落到桌面
  const bm = s.blackMesh;
  s.black.visible = appear > 0 && !swapped;
  s.black.position.y = s.blackBase.y + STACK_H * (1 - settle) + BLACK_DROP * (1 - ease(appear)) * (1 - ease(appear));
  for (const k of BLACK_PARTS) {
    const m = solid ? s.blackSolid[k] : s.blackFade[k];
    if (!solid) { m.opacity = fade; if (k !== 'rim') m.alphaTest = Math.max(0.004, 0.5 * fade); }
    if (bm[k].material !== m) bm[k].material = m;
    bm[k].castShadow = fade > 0.6;
  }
  s.matBlackCloth.opacity = CLOTH_OPACITY * fade;
  s.cover.on.value = appear >= 0.85 && !taken && !swapped ? 1 : 0;   // 黑版落定、壓在紅版上的期間

  /* ---- 5. 螢幕 ---- */
  updateScreen(ctx, p);
  updatePanel(ctx, p);
}
/* @endregion:每格更新 */
