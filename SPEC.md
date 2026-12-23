# 模型與網頁的共用規格（SPEC）

這份文件是 Blender 模型、圖案分色、網頁動畫三邊的合約。**名稱、座標、尺寸以這裡為準**，改了任何一項都要同步改另外兩邊。

- 專案根目錄：放 `index.html` 的那個資料夾
- 參考圖：`ref/machine-photo.png`（網印機原型）、`ref/artwork-source.webp`（要印的圖案）
- 模型：`assets/press.glb`（網印機）、`assets/printer.glb`（工作桌＋3D 列印機＋模板）
- 網頁：`index.html` ＋ `js/app.js`、`js/tl-stencil.js`、`js/tl-press.js`，three.js 0.170.0 由 CDN 載入
- 預覽：`node tools/preview.mjs …`（用法寫在檔案開頭）

## 0. 座標與單位

- 單位公尺。本文件一律用 **Blender 座標**：Z 朝上；操作者站在 **−Y** 面向 **+Y**；**+X 是操作者的右手邊**；地板 z = 0。
- 匯出 glTF（`export_yup=True`）後，three.js 座標 = (bx, bz, −by)。也就是 Blender 的「上」是 three 的 +Y，機台正面朝 three 的 +Z。
- 「頁面沿上下軸移動」指 Blender Z ＝ three Y；「沿 X」兩邊相同；「沿 Y」指 Blender Y ＝ three −Z。

## 1. 建模共同規則（兩個 GLB 都適用）

- 每個建模腳本可單獨執行：`python3 blender-source/build_press.py`。開頭 `bpy.ops.wm.read_factory_settings(use_empty=True)`，建完後匯出 GLB 並另存 `.blend`（`blender-source/press.blend`、`printer.blend`）。這裡的 Blender 是 Python 模組 `bpy` 5.3.1，沒有視窗。
- 匯出：`bpy.ops.export_scene.gltf(filepath=…, export_format='GLB', export_apply=True, export_yup=True)`。不用貼圖，只用材質顏色。
- **下面列出的名稱要一字不差**（小寫、底線），每個名稱是一個獨立物件。可以自由加細節零件，名稱加前綴 `press_x_`、`prn_x_`、`bench_x_`，並且掛在正確的父物件底下（會動的零件一定要掛在它的「移動用空物件」底下）。
- 標示「空物件」的是 Empty，放在指定位置、旋轉為 0、縮放為 1。子物件掛上去之後，世界位置必須維持本文件的數值。
- 沒有特別註明時，物件原點放在自己的幾何中心（網頁用原點當標註位置）。註明「原點在…」的照註明做。
- 需要 UV 的平面：`u` 從 −X 到 +X 為 0→1，`v` 從 −Y 到 +Y 為 0→1（Blender 的 UV，v 朝上）。平面法線朝 +Z。
- 外觀：方塊加 2–4 mm 倒角，圓柱 24–32 段，曲面平滑著色、平面保持銳利。比例和細節以 `ref/machine-photo.png` 為準，但**不要做任何品牌商標或文字**。
- 每個 GLB 三角面 ≤ 120,000，檔案 ≤ 2.5 MB。
- 材質用下表的名稱與數值（Principled BSDF；顏色是 sRGB 十六進位，要換算成線性再填入）。

| 材質名稱 | 顏色 | 金屬 | 粗糙 | 用途 |
|---|---|---|---|---|
| `paint_cream` | #E7E1D2 | 0 | 0.55 | 機櫃、橫樑外殼 |
| `paint_grey` | #B9B7B0 | 0 | 0.60 | 面板、次要鈑金 |
| `steel_chrome` | #D5D8DC | 1 | 0.18 | 立柱、導桿 |
| `alu_anodized` | #C5C8CC | 1 | 0.42 | 真空平台、鋁框 |
| `alu_dark` | #4A4D52 | 1 | 0.50 | 深色鋁件 |
| `stainless` | #BFC2C6 | 1 | 0.30 | 接墨盤、回墨刀 |
| `rubber_black` | #1B1B1D | 0 | 0.85 | 腳墊、管線 |
| `plastic_black` | #232326 | 0 | 0.50 | 旋鈕、外殼 |
| `squeegee_pu` | #C89B3C | 0 | 0.35 | 刮刀膠條 |
| `accent_red` | #B3261E | 0 | 0.45 | 緊急停止鈕 |
| `estop_yellow` | #E2B93B | 0 | 0.50 | 緊急停止鈕底座 |
| `lcd` | #1F3B3A | 0 | 0.30 | 控制面板螢幕 |
| `btn_green` | #3E8E5A | 0 | 0.45 | 按鈕 |
| `btn_white` | #EDEDED | 0 | 0.45 | 按鈕 |
| `paper` | #EFE6D2 | 0 | 0.90 | 被印物 |
| `ink` | #B3261E | 0 | 0.30 | 油墨（網頁會換色） |
| `stencil_plastic` | #2F7C7A | 0 | 0.45 | 模板塑膠、線材 |
| `mesh_cloth` | #F4F1E8 | 0 | 0.80 | 網布（網頁會換成半透明） |
| `tape_blue` | #3C6FB0 | 0 | 0.70 | 耐熱膠帶 |
| `bench_wood` | #B58A5A | 0 | 0.70 | 桌面 |
| `bench_steel` | #2B2C30 | 1 | 0.60 | 桌腳 |
| `pei_plate` | #3A3326 | 0.3 | 0.60 | 熱床板 |
| `brass` | #C8A24A | 1 | 0.30 | 噴嘴 |
| `printer_body` | #2A2C31 | 0.2 | 0.50 | 列印機機身 |
| `printer_accent` | #E7E1D2 | 0 | 0.50 | 列印機淺色件 |
| `screen_glow` | #20262B | 0 | 0.25 | 螢幕（網頁會換成畫面） |

## 2. 模板、被印物、油墨的共同尺寸

- 模板外尺寸 **0.26 (X) × 0.28 (Y)**；邊框寬 0.010、高 0.0036；邊框內側（油墨區）0.24 × 0.26。
- 圖案區 **0.150 × 0.2065**，置中於模板。圖案上緣朝 +Y（遠離操作者）。
- 被印物（紙）0.30 × 0.32。印刷平面與所有模板平面都是 0.26 × 0.28、UV 0–1，所以同一張遮罩圖可以直接套在每一個平面上。
- 遮罩圖 1040 × 1120 px（4 px/mm），第一列是圖案上緣。

## 3. `assets/press.glb` 網印機

根：`press_root`（空物件，(0,0,0)）。

### 3.1 固定零件（掛在 `press_root`）

| 名稱 | 位置／範圍 | 說明 |
|---|---|---|
| `press_cabinet` | X[−0.33,0.33] Y[−0.30,0.30] Z[0.10,0.84] | 機櫃本體，`paint_cream` |
| `press_feet` | 四角到地面 | 調整腳或腳輪 |
| `press_door` | 正面 X[−0.27,0.27] Z[0.14,0.60] | 門板，略凸；加把手 `press_door_handle` |
| `press_panel` | 正面上緣 X[−0.30,0.30] Z[0.64,0.82] | 控制面板，可略傾斜 |
| `press_lcd` | 面板左側 | 小螢幕，`lcd` |
| `press_btn_1` … `press_btn_5` | 面板中段一排 | 按鈕 |
| `press_estop` | 面板右側 | 紅色蘑菇頭＋黃色底座 |
| `press_tray` | X[−0.38,0.38] Y[−0.32,0.26] Z[0.86,0.90] | 接墨盤，四周有矮邊，`stainless` |
| `table_pedestal` | Z[0.89,0.92] | 平台底座，比平台小 |
| `vac_table` | X[−0.23,0.23] Y[−0.22,0.14] Z[0.92,0.95] | 真空平台，`alu_anodized`，**頂面 z = 0.950** |
| `vac_holes` | 平台頂面 z = 0.9501 | 吸氣孔：一個物件，深色小圓點格狀排列，間距 20 mm，範圍 X[−0.20,0.20] Y[−0.19,0.11] |
| `reg_pin_1` | (−0.153, −0.10, 0.952) | 定位點（左側） |
| `reg_pin_2`、`reg_pin_3` | (−0.07, −0.203, 0.952)、(0.07, −0.203, 0.952) | 定位點（前緣） |
| `press_columns` | (±0.19, 0.27)，半徑 0.022，Z[0.84,1.58] | 兩根立柱，`steel_chrome` |
| `press_column_cap` | Z[1.58,1.62] | 立柱頂部連接板 |
| `press_lift_knob` | (0, 0.27, 1.66) | 頂部手輪 |
| `air_unit` | 機櫃右側，約 (0.37, 0.12, 0.62) | 氣壓調理組：濾杯＋壓力錶＋氣管 |
| `pedal_base` | (0.30, −0.62, 0.01)，0.11 × 0.17 × 0.02 | 腳踏開關底座，放在地上 |
| `pedal_plate` | **原點在鉸鏈線** (0.30, −0.545, 0.035) | 踏板，從鉸鏈往 −Y 伸出 0.15。物件旋轉設為 `rotation_euler.x = radians(−12)`（靠操作者的那端翹起）。旋轉留在物件上，不要套用到網格；網頁把這個角度轉回 0 就是踩下 |
| `pedal_cable` | 從踏板到機櫃底部 | 電線，`rubber_black` |

### 3.2 印刷頭（會動）

所有會動的零件都以「**已下降、刮刀和回墨刀都放下**」的狀態建模。

`head`：空物件 (0,0,0)，掛在 `press_root`。網頁沿上下軸移動它：0 ＝下降（印刷位置），+0.12 ＝升起。掛在 `head` 底下的有：

| 名稱 | 位置／範圍 | 說明 |
|---|---|---|
| `head_slide` | 兩根立柱上 Z[1.10,1.30] | 滑座：包住立柱的滑塊＋背板 |
| `head_beam` | X[−0.52,0.52] Y[0.08,0.22] Z[1.13,1.27] | 橫樑外殼，`paint_cream` |
| `head_rods` | Y = 0.04，Z = 1.16 與 1.24，X[−0.50,0.50]，半徑 0.008 | 兩支導桿，兩端有固定座 |
| `frame_arm_L`、`frame_arm_R` | X = ∓0.335 | 網框夾臂：從橫樑兩端垂下，接一支沿 Y[−0.29,0.21]、Z[0.985,1.010] 的橫桿 |
| `clamp_knob_L1`、`clamp_knob_L2`、`clamp_knob_R1`、`clamp_knob_R2` | (∓0.335, −0.20, 1.03)、(∓0.335, 0.12, 1.03) | 夾臂上的鎖緊旋鈕，螺桿朝下 |
| `screen_anchor` | 空物件 (0, −0.04, 0.951) | 模板底面中心的安裝位置 |
| `adapter_frame` | 空物件 (0, −0.04, 0.951) | 轉接框（見 3.3） |
| `carriage` | 空物件 (0,0,0) | 刮刀座（見 3.4）。網頁沿 X 移動，範圍 −0.095 到 +0.095 |

### 3.3 轉接框（掛在 `adapter_frame`，以下是相對它的座標）

| 名稱 | 範圍（相對座標） | 說明 |
|---|---|---|
| `adapter_profile` | 外 0.62 × 0.50，型材寬 0.025，z[0.004,0.029] | 鋁框，`alu_anodized` |
| `adapter_plate` | 外 0.62 × 0.50，z[0.002,0.004]，中央開窗 0.264 × 0.284 | 轉接板，`alu_dark` |
| `adapter_tabs` | 窗口四邊 | 壓住模板邊框的小扣片 |
| `ink_film` | 平面 0.26 × 0.28，z = 0.0006，UV 0–1 | 覆墨後的油墨薄層，`ink` |

模板本體由網頁從 `printer.glb` 的 `stencil_unit` 複製後掛到 `adapter_frame` 原點，這裡不用建。

### 3.4 刮刀座（掛在 `carriage`）

| 名稱 | 位置／範圍 | 說明 |
|---|---|---|
| `carriage_block` | X[−0.07,0.07] Y[−0.01,0.07] Z[1.12,1.28] | 套在導桿上的滑塊 |
| `carriage_arm` | X[−0.05,0.05] Y[−0.17,0.00] Z[1.09,1.13] | 往前伸出的懸臂 |
| `cyl_squeegee`、`cyl_flood` | 懸臂上方，兩支在 Y 方向錯開 | 氣壓缸本體（不含活塞桿） |
| `squeegee` | **空物件，原點在膠條刃口中心** (−0.015, −0.04, 0.9516) | 網頁沿上下軸移動：0 ＝下壓，+0.03 ＝抬起 |
| `squeegee_holder` | 掛在 `squeegee` | 鋁夾座，沿 Y 長 0.25 |
| `squeegee_blade` | 掛在 `squeegee` | 膠條 `squeegee_pu`：厚 0.009、沿 Y 長 0.25（Y[−0.165,0.085]）、露出 0.035。整組以刃口為軸傾斜 15°，**上端倒向 +X** |
| `squeegee_rod` | 掛在 `squeegee` | 活塞桿，垂直往上伸進 `cyl_squeegee` |
| `floodbar` | **空物件，原點在刀刃中心** (0.015, −0.04, 0.9520) | 網頁沿上下軸移動：0 ＝放下，+0.03 ＝抬起 |
| `floodbar_blade` | 掛在 `floodbar` | 回墨刀 `stainless`：厚 0.002、沿 Y 長 0.25、高 0.045，直立 |
| `floodbar_holder`、`floodbar_rod` | 掛在 `floodbar` | 夾座與活塞桿 |
| `ink_bead` | 原點 (0, −0.04, 0.9565)，掛在 `carriage` | 刮刀和回墨刀之間的一條油墨：沿 Y 長 0.20、寬 0.012、高 0.008 的圓頭長條，`ink` |

### 3.5 被印物

`substrate`：空物件 (0, −0.04, 0.950)，掛在 `press_root`。底下：

| 名稱 | 範圍（相對座標） | 說明 |
|---|---|---|
| `paper` | 0.30 × 0.32，z[0,0.0004] | 紙張，`paper` |
| `print_red` | 平面 0.26 × 0.28，z = 0.0006，UV 0–1 | 紅色印刷層 |
| `print_black` | 平面 0.26 × 0.28，z = 0.0008，UV 0–1 | 黑色印刷層 |

## 4. `assets/printer.glb` 工作桌與 3D 列印機

### 4.1 工作桌與桌上物品（世界座標）

| 名稱 | 位置／範圍 | 說明 |
|---|---|---|
| `bench_top` | X[−2.35,−0.95] Y[−0.36,0.36] Z[0.71,0.75] | 桌面，`bench_wood`，**頂面 z = 0.750** |
| `bench_legs` | 到地面 | 桌腳＋橫撐，`bench_steel` |
| `laptop_base` | 中心約 (−2.05, −0.05, 0.758)，0.31 × 0.21 × 0.015 | 筆電底座，螢幕朝操作者，可略轉向列印機 |
| `laptop_lid` | 打開約 105° | 螢幕蓋 |
| `laptop_screen` | 貼在螢幕蓋上的平面，約 0.29 × 0.18，UV 0–1（操作者看到的左→右、下→上） | `screen_glow`，網頁會貼上畫面 |
| `prop_mesh_roll` | 約 (−1.12, 0.25, 0.75) | 一捲網布，`mesh_cloth` |
| `prop_tape` | 約 (−1.00, −0.26, 0.75) | 一捲膠帶，`tape_blue` |
| `bench_anchor` | 空物件 (−1.13, −0.04, 0.751) | 印好的模板暫放位置 |

### 4.2 3D 列印機

`printer_root`：空物件 (−1.60, 0, 0.75)。以下是**相對 `printer_root`** 的座標。外型是通用的開放式龍門機（熱床前後移動、噴頭左右移動、橫樑上下移動），不要做品牌特徵。

| 名稱 | 位置／範圍 | 說明 |
|---|---|---|
| `prn_base` | X[−0.26,0.26] Y[−0.27,0.27] Z[0,0.06] | 底座，`printer_body` |
| `prn_y_rails` | 底座上方，沿 Y | 熱床導軌 |
| `prn_screen` | 底座正面右側 | 小螢幕，`screen_glow` |
| `prn_uprights` | X = ±0.275，Y[0.02,0.06]，Z[0.06,0.56] | 兩支立柱型材 |
| `prn_topbar` | Z[0.54,0.58]，X[−0.295,0.295] | 頂部橫桿 |
| `prn_spool_holder`、`prn_spool`、`prn_filament` | 頂部橫桿上，線軸軸心沿 X | 線軸架、線軸、捲在上面的線材（`stencil_plastic`） |
| `prn_bed` | **空物件 (0, 0, 0.110)＝熱床頂面中心** | 網頁沿 Y 移動，範圍 ±0.13 |
| `prn_bed_plate` | 掛在 `prn_bed`，0.31 × 0.31，頂面在相對 z = 0 | 熱床板，`pei_plate`；底下加加熱板與滑座 |
| `prn_gantry` | 空物件 (0,0,0) | 網頁沿上下軸移動：0 ＝噴嘴貼著第 1 層，最多 +0.15 |
| `prn_xbeam` | 掛在 `prn_gantry`，X[−0.30,0.30] Y[0.02,0.06] Z[0.20,0.24] | X 橫樑，兩端接立柱滑座 |
| `prn_head` | 空物件 (0,0,0)，掛在 `prn_gantry` | 網頁沿 X 移動，範圍 ±0.13 |
| `prn_head_body` | 掛在 `prn_head`，約 X[−0.035,0.035] Y[−0.045,0.02] Z[0.135,0.235] | 噴頭外殼＋風扇罩 |
| `prn_nozzle` | 掛在 `prn_head`，**原點在噴嘴尖端** (0, 0, 0.1102) | 黃銅噴嘴，尖端朝下 |

### 4.3 模板（掛在 `prn_bed`，以下是相對 `prn_bed` 的座標）

| 名稱 | 範圍（相對座標） | 說明 |
|---|---|---|
| `stencil_unit` | 空物件 (0,0,0) | 一片模板的群組，網頁會複製它 |
| `su_layer1` | 掛在 `stencil_unit`：平面 0.26 × 0.28，z = 0.0002，UV 0–1 | 第 1 層，`stencil_plastic` |
| `su_mesh` | 掛在 `stencil_unit`：平面 0.26 × 0.28，z = 0.0003，UV 0–1 | 修剪後的網布，`mesh_cloth` |
| `su_layer2` | 掛在 `stencil_unit`：平面 0.26 × 0.28，z = 0.0004，UV 0–1 | 第 2 層，`stencil_plastic` |
| `su_rim` | 掛在 `stencil_unit`：外 0.26 × 0.28、寬 0.010、z[0.0004,0.0040]，**原點在 z = 0.0004 的底面中心** | 邊框（網頁用 Z 縮放讓它長高） |
| `su_mesh_excess` | 掛在 `prn_bed`：平面 0.30 × 0.30，z = 0.00028，UV 0–1 | 修剪前鋪滿熱床的網布 |
| `tape_1` … `tape_4` | 掛在 `prn_bed`：0.02 × 0.10 的薄片，X = ±0.143，每側兩片，z = 0.0005 | 耐熱膠帶 |

## 5. 圖案分色輸出（`assets/`）

| 檔案 | 內容 |
|---|---|
| `art.jpg` | 原圖縮到 600 × 826 px，JPEG 品質 85 |
| `ink_red.png`、`ink_black.png` | 1040 × 1120 灰階。白＝這裡印上油墨，黑＝不印。圖案區 600 × 826 置中，圖案區以外全黑 |
| `stencil_red.png`、`stencil_black.png` | 1040 × 1120 灰階。白＝有塑膠（擋墨），黑＝開口。等於對應 `ink_*.png` 的反相 |
| `sep_preview.png` | 奶油底＋紅＋黑的合成預覽，用來和原圖比對 |
| `sep_stats.json` | `{"plate_mm":[260,280],"image_mm":[150,206.5],"px_per_mm":4,"red_coverage":…,"black_coverage":…}` |

規則：開口最窄 1.0 mm（4 px），擋墨線最窄 0.8 mm（約 3 px）；紅色往黑色底下多延伸 0.4 mm 做疊印；紙色＝不印。

## 6. 網頁結構

### 6.1 檔案

- `index.html`：樣式、版面、文字內容，以及最上面的「① 設定 CONFIG」（一般 `<script>`，定義 `window.SHOW_CONFIG = { SITE, SECTIONS, STUDIO, QUALITY, VIEW }`），最後 `<script type="module" src="js/app.js">`。
- `js/app.js`：引擎（載入、捲動進度、鏡頭、自由視角、標註、`?check`、無 3D 時的純文字模式）。
- `js/tl-stencil.js`、`js/tl-press.js`：兩章各自的動畫與推薦鏡位。
- three.js 用 importmap：`three` → `https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js`，`three/addons/` → `https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/`。

### 6.2 動畫模組合約（`tl-*.js`）

```js
export const CAMERAS = {            // 推薦鏡位，three.js 座標
  layer1: { pos: [x, y, z], target: [x, y, z], portrait: { pos: [...], target: [...] } },
};
export function setup(ctx) {}       // 模型與貼圖載入後呼叫一次：建立材質、複製模板、記住初始姿態
export function update(ctx, p) {}   // 每一格呼叫；p 是捲動進度（第幾段，帶小數）
```

- `update` 必須是 **p 的純函數**：同一個 p 永遠得到同一個畫面，往回捲要能完整倒帶，直接跳到任何 p 也要正確。不能累加狀態、不能用時間。
- `SECTIONS[].camera` 有寫就蓋過 `CAMERAS`；兩邊都沒有時用整體預設鏡位。
- `ctx` 提供：
  - `THREE`、`scene`、`renderer`
  - `nodes`：名稱 → Object3D（兩個 GLB 的所有節點）
  - `tex`：`{ art, inkRed, inkBlack, stencilRed, stencilBlack }`（已設 `flipY = false`、正確色彩空間，可直接套在 GLB 平面上）
  - `index(id)`：段落編號
  - `local(p, id)`：該段落的動作進度 0–1。段落 i 佔 p ∈ [i, i+1)；動作在小數部分 0.12–0.82 之間播放，之前是 0、之後是 1；0.80–1.00 是飛往下一段鏡位的時間
  - `span(p, a, b)`：p 從 a 到 b 對應 0–1（夾住）
  - `ease(t)`、`clamp(t,a,b)`、`lerp(a,b,t)`
- 節點的初始位置、旋轉在 `setup` 前已存進 `node.userData.base`（`{ position, quaternion, scale }` 的複本）。動畫請寫成「初始值＋位移」。

### 6.3 除錯介面

- `window.__show.ready`：模型載入、第一格畫完後變成 `true`。
- `window.__show.go(p)`：立刻跳到進度 p（不做阻尼），例如 `__show.go(3.5)`。
- `window.__show.p`：目前進度。
- 網址加 `?check`：左下角列出設定錯誤（段落 id 沒有鏡位、標註指到不存在的零件等）。

## 7. 段落（`SECTIONS`，順序就是捲動順序）

| # | id | 章 | 標籤 | 標題 |
|---|---|---|---|---|
| 0 | `intro` | — | START | 不用感光膠的網版印刷 |
| 1 | `art` | 一 | A-1 | 圖稿分色 |
| 2 | `slice` | 一 | A-2 | 建模與切片 |
| 3 | `layer1` | 一 | A-3 | 列印第 1 層 |
| 4 | `mesh` | 一 | A-4 | 暫停，鋪上網布 |
| 5 | `layer2` | 一 | A-5 | 列印第 2 層 |
| 6 | `rim` | 一 | A-6 | 邊框長高 |
| 7 | `trim` | 一 | A-7 | 取下、修剪，再印第二片 |
| 8 | `press` | 二 | B-1 | 認識網印機 |
| 9 | `mount` | 二 | B-2 | 裝版 |
| 10 | `load` | 二 | B-3 | 放料、對位、吸附 |
| 11 | `ink` | 二 | B-4 | 上墨 |
| 12 | `down` | 二 | B-5 | 踩下踏板，印刷頭下降 |
| 13 | `flood` | 二 | B-6 | 覆墨 |
| 14 | `print` | 二 | B-7 | 刮印 |
| 15 | `lift` | 二 | B-8 | 抬版 |
| 16 | `second` | 二 | B-9 | 換黑版，套印第二色 |
| 17 | `done` | 二 | B-10 | 取件與清洗 |

第一章＝「3D 列印製作模板」（`tl-stencil.js`，段落 1–7，另負責段落 0 時列印機這一側的畫面）。
第二章＝「上機印刷」（`tl-press.js`，段落 8–17，另負責段落 0–7 時網印機的待機狀態）。

各段的文案與參數寫在 `blender-source/SECTIONS-content.md`。
