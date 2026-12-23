# 免感光膠網印流程 · 3D 流程展示

用捲動帶著看完「不用感光膠的網版印刷」的 3D 網頁：先用 3D 列印機印出夾著網布的模板，再裝上半自動平面網印機做紅、黑雙色套印。每捲到一步，鏡頭會飛到那一步的推薦視角；也可以隨時拖曳旋轉、縮放，再按「回到推薦視角」復位。

| 章 | 段落 | 畫面 |
|---|---|---|
| 開場 | START | 工作桌上的列印機和旁邊的網印機 |
| 第一章　3D 列印製作模板 | A-1 到 A-7 | 圖稿分色 → 建模與切片 → 第 1 層 → 鋪網布 → 第 2 層 → 邊框 → 取下修剪 |
| 第二章　上機印刷 | B-1 到 B-10 | 認識機台 → 裝版 → 放料 → 上墨 → 下降 → 覆墨 → 刮印 → 抬版 → 換黑版套印 → 取件清洗 |

頁面上標示「建議起點」的數值（離版間距、刮壓）沒有實機驗證，請依機台、油墨和被印物試印調整。

---

## 檔案

```
screen-print-showcase/
├─ index.html              主頁：最上面是「① 設定 CONFIG」，接著是樣式、版面、說明卡與兩張剖面圖
├─ js/
│  ├─ app.js               引擎：載入、捲動進度、鏡頭、自由視角、標註、?check、純文字模式
│  ├─ tl-stencil.js        第一章的動畫與推薦鏡位（列印機這一側）
│  └─ tl-press.js          第二章的動畫與推薦鏡位（網印機這一側）
├─ assets/
│  ├─ press.glb            網印機模型
│  ├─ printer.glb          工作桌、3D 列印機、筆電、模板零件
│  ├─ art.jpg              圖稿（筆電螢幕上顯示）
│  ├─ ink_red.png、ink_black.png          油墨遮罩：白＝印上油墨
│  ├─ stencil_red.png、stencil_black.png  模板遮罩：白＝有塑膠
│  └─ sep_preview.png、sep_stats.json     分色預覽與統計（網頁不會用到）
├─ blender-source/         模型的來源（網頁不會用到）
│  ├─ build_press.py、build_printer.py    Blender 建模腳本
│  ├─ press.blend、printer.blend          可以直接用 Blender 開啟的檔案
│  ├─ SPEC.md              零件名稱、座標、尺寸的規格
│  └─ SECTIONS-content.md  各段文案與動畫說明的原稿
├─ tools/                  本機工具（網頁不會用到）
│  ├─ separate_art.py      把圖稿分成紅版、黑版
│  └─ preview.mjs          用無頭瀏覽器截圖檢查模型或網頁
├─ ref/                    參考圖：機台照片、圖稿原檔（只留在本機，不上傳）
├─ .nojekyll、.gitignore   給 GitHub 用的設定檔
└─ README.md
```

Three.js（0.170.0）與字體從 CDN 載入，所以看頁面時需要網路。

## 在自己電腦上看

這一頁會讀取 `assets/` 裡的模型和貼圖，**不能直接用瀏覽器打開 `index.html`**，要先在這個資料夾開一個簡單的網頁伺服器，再打開 <http://localhost:8000>。Mac 用第一行；Windows 用第二行（需要先安裝 Python）。

```bash
python3 -m http.server 8000
```

```bash
py -m http.server 8000
```

## 放上 GitHub Pages

用網頁上傳，不需要安裝 Git：

1. 在 GitHub 建一個新的儲存庫（免費帳號要選 **Public**，Pages 才能用），不要勾選「Add a README file」。
2. 在儲存庫頁面點 **uploading an existing file**，把這個資料夾**裡面的全部內容**拖進去（不是拖資料夾本身，也不是拖 zip），按 **Commit changes**。`index.html` 必須在儲存庫的最上層。
   - `tools/node_modules/` 和 `ref/` 不要上傳。
   - `.nojekyll` 是隱藏檔（Mac 的 Finder 按 `Cmd + Shift + .` 才看得到），請一起上傳。
3. 儲存庫 **Settings → Pages**：Source 選 **Deploy from a branch**，Branch 選 `main`、資料夾選 `/ (root)`，按 **Save**。
4. 一兩分鐘後，網址會是 `https://<你的帳號>.github.io/<儲存庫名稱>/`。

所有檔案都用相對路徑，儲存庫叫什麼名稱都不用改。

`ref/`（機台照片、圖稿原檔）不在上傳包裡，網頁也不會用到；只有重跑 `tools/separate_art.py` 時才需要 `ref/artwork-source.webp`。

---

## 日常修改：`index.html` 的「① 設定 CONFIG」

打開 `index.html`，最上面就是設定。每張表上面都有註解說明每個欄位。

| 表 | 管什麼 |
|---|---|
| `SITE` | 頁面名稱、章名、頁尾註記、提示文字 |
| `SECTIONS` | 每一段的標籤、標題、文案、參數、3D 標註；順序就是捲動順序 |
| `STUDIO` | 背景、主燈、兩盞彩色聚光燈、地面、霧、柔光 |
| `QUALITY` | 捲動阻尼、解析度上限、陰影、柔光開關、自動降畫質 |
| `VIEW` | 鏡頭視角、自由轉動的範圍、換段落時是否自動回到推薦視角 |

**寫文字時的三個規則**（最常見的出錯原因）：

1. 每一筆之間要有逗號 `,`。
2. 文字要用成對的引號 `'…'` 包起來。
3. 文字裡面不要出現半形的單引號 `'`；需要的話改用全形的 `’`。

### 改文案或參數

找到該段的 `copy`、`params`，直接改文字。參數的數值裡寫「（建議起點）」，畫面會自動把它變成一個小標示。

### 改 3D 標註

`callouts` 的每一項是 `{ part: '節點名稱', text: '文字' }`。`part` 要和模型裡的名稱一字不差，可用的名稱列在 `blender-source/SPEC.md` 第 3、4 節。

### 改推薦鏡位

推薦鏡位寫在 `js/tl-stencil.js` 和 `js/tl-press.js` 最上面的 `CAMERAS`。想蓋過某一段，就在 `SECTIONS` 的那一段加上：

```js
camera: { pos: [1.7, 1.7, 2.8], target: [0, 0.86, 0] },          // 鏡頭位置、看向哪裡
cameraPortrait: { pos: [2.4, 2.2, 4.0], target: [0, 0.9, 0] },   // 直式螢幕（可省略）
```

座標是 three.js 座標：X ＝操作者右手邊、Y ＝上、Z ＝朝向操作者，單位公尺。網印機在原點，工作桌在 X 約 −2.35 到 −0.95。

調鏡頭的小技巧：按 F12 開主控台，`__show.go(13.5)` 直接跳到第 14 段的中間（從 0 算起），`__show.view(30, 10, 1.2)` 可以模擬把視角往右轉 30°、往上 10°、放大 1.2 倍。

### 不想讓視角自動復位

`VIEW.resetOnStep` 改成 `false`，換段落時就會保留使用者轉動後的角度。

## 改完之後檢查一下

在網址後面加上 `?check`。設定裡如果有打錯的代號（段落 id 重複、標註找不到零件、剖面圖代號不存在、檔案缺漏），左上角會出現提示，逐條說明哪裡有問題。一般訪客看不到。

## 畫面壞了怎麼辦

- **3D 沒出現，頁面變成一般文件排版**：模型或 Three.js 載不到（常見於公司防火牆擋 CDN，或是直接用瀏覽器開檔案）。文字內容與剖面圖都還在；改用上面的網頁伺服器，或換個網路。
- **某個標註不見了**：多半是 `part` 打錯，用 `?check` 看提示。零件被隱藏、在畫面外，或會壓到說明卡時，標註也不會顯示。
- **畫面變模糊**：裝置跑不動，頁面自動降了解析度。想關掉這個機制，把 `QUALITY.autoLower` 改成 `false`。

---

## 換一張圖稿

1. 把新圖放到 `ref/`，修改 `tools/separate_art.py` 開頭的輸入路徑。
2. 執行分色（需要 Python 與 `numpy`、`Pillow`、`opencv-python-headless`）：

```bash
python3 tools/separate_art.py
```

3. 打開 `assets/sep_preview.png` 和原圖比對。

要留意：這支腳本的裁切範圍、亮度修正、光環圓心等參數是針對目前這張圖調的，換圖之後要重調；它也只處理「紙色＋紅＋黑」三類。模板是 0.4 mm 噴嘴印的，所以腳本會把油墨區收斂到最窄 1 mm、擋墨線最窄 0.8 mm，更細的細節會被合併或捨去。

## 修改模型

模型由 `blender-source/` 的兩支 Python 腳本產生。需要 Blender 的 Python 模組：

```bash
pip install bpy
```

改完腳本後重新產生模型：

```bash
python3 blender-source/build_press.py
```

```bash
python3 blender-source/build_printer.py
```

也可以直接用 Blender 開啟 `press.blend`、`printer.blend` 修改，再匯出 glTF（格式選 GLB、勾選套用修改器、Y 軸朝上），覆蓋 `assets/` 裡的同名檔案。

**不能改的事**：`SPEC.md` 列出的零件名稱、原點位置、父子關係。網頁的動畫是靠這些名稱去移動零件的；改了名稱或原點，對應的動作就會失效或跑位。可以自由增加細節零件，只要掛在正確的父物件底下。

## 檢查用的截圖工具

需要 Node.js 與 Playwright。第一次使用先在 `tools/` 安裝 three.js：

```bash
cd tools && npm install
```

看網頁的某一段（`--go` 是進度，可帶小數；`--mobile` 是手機直式）：

```bash
node tools/preview.mjs --page --go 13.5 --wait 1500 --out shot.png
```

只看模型（`--bpos`、`--btarget` 是 Blender 座標）：

```bash
node tools/preview.mjs --glb assets/press.glb --bpos 1.6,-2.4,1.7 --btarget 0,0,0.85 --light --out press.png
```

## 注意事項

- 流程裡的機台參數是建議起點，不是實機驗證過的數值。3D 列印模板沒有繃網張力，頁面示範的是貼版印刷加低刮壓；實際上機前請先用廢料試印。
- 機台與列印機模型是通用外型，沒有任何品牌商標。
- 需要支援 importmap 的瀏覽器（Chrome／Edge 89、Safari 16.4、Firefox 108 以上）。不支援 3D 時仍可捲動閱讀文字與剖面圖。
