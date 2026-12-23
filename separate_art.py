#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
圖案分色：把 ref/artwork-source.webp 分成「紅版」與「黑版」兩張網版遮罩。

用法（在專案根目錄）：
    python3 tools/separate_art.py            # 寫出 assets/ 底下的七個檔案
    python3 tools/separate_art.py --debug D  # 另外把中間結果存到資料夾 D（除錯用）

輸出（規格見 blender-source/SPEC.md 第 2、5 節）：
    assets/art.jpg            原圖縮到 600 × 826，JPEG 品質 85
    assets/ink_red.png        1040 × 1120 灰階，白＝印紅墨
    assets/ink_black.png      1040 × 1120 灰階，白＝印黑墨
    assets/stencil_red.png    ink_red 的反相（白＝塑膠擋墨、黑＝開口）
    assets/stencil_black.png  ink_black 的反相
    assets/sep_preview.png    奶油底＋紅＋黑的合成預覽
    assets/sep_stats.json     尺寸與覆蓋率

流程：
    1. 讀圖，修掉螢幕截圖留下的上下漸暗與左右霧化，裁掉雜邊。
    2. 把每個像素拆成「紙／紅／黑」三種成分的比例（線性拆色）；金色、褐色算紙。
    3. 縮到 4 px/mm（圖案區 600 × 826）。黑：門檻隨附近深淺小幅調整，並加強
       局部對比。紅：看紅佔「紅＋紙」的比例；光環內圈先沿半徑方向平滑。
    4. 依 3D 列印的極限簡化：油墨區（模板開口）最窄 4 px、擋墨線最窄 3 px，
       夠長的細線加粗保留，其餘細節與雜點清掉。
    5. 紅版往黑色底下延伸 2 px 做疊印（先印紅、後印黑）。
    6. 寫檔，再把檔案讀回來自我檢查（尺寸、純黑白、反相、寬度規則、疊印）。

寬度規則的定義：對遮罩做 k×k 方形開運算後不能少任何像素（油墨 k = 4，
擋墨 k = 3）。也就是每個像素都落在某個完全在同一區域內的 k×k 方塊裡。

需要：numpy、Pillow、opencv-python-headless。
"""
import argparse
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image

# ───────────────────────── 路徑與尺寸 ─────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "ref", "artwork-source.webp")
OUT = os.path.join(ROOT, "assets")

PX_PER_MM = 4
PLATE_MM = (260, 280)             # 模板外尺寸（X、Y）
IMAGE_MM = (150, 206.5)           # 圖案區
CANVAS_W, CANVAS_H = 1040, 1120   # 遮罩畫布
ART_W, ART_H = 600, 826           # 圖案區像素
OFF_X = (CANVAS_W - ART_W) // 2   # 220
OFF_Y = (CANVAS_H - ART_H) // 2   # 147

# 預覽圖的三個顏色
COL_PAPER = (0xEF, 0xE6, 0xD2)
COL_RED = (0xB3, 0x26, 0x1E)
COL_BLACK = (0x16, 0x12, 0x14)

# ───────────────────────── 原圖修正參數 ─────────────────────────
# 原圖是螢幕截圖：最左邊一欄是黑線、上緣約 130 列與下緣約 170 列被介面的
# 漸層壓暗、右半邊多了一層淡淡的霧。以下座標都是原圖（1453 × 2000）的像素。
CROP = (27, 0, 1448, 1956)        # 左、上、右、下；1421 × 1956，長寬比 0.7265
TOP_FADE_ROWS = 140               # 上緣漸暗的範圍
TOP_REF_COLS = (1428, 1450)       # 右側純紙色的直條，用來量上緣漸暗
TOP_REF_ROWS = (140, 260)
BOT_FADE_START = 1800             # 下緣漸暗從這一列開始
BOT_REF_COLS = (80, 140)          # 左下純紅色的直條，用來量下緣漸暗
BOT_REF_ROWS = (1700, 1800)
HAZE_RIGHT = 18.0                 # 最右邊比最左邊多出來的霧（0–255）
ART_FIX_FADE = True               # art.jpg 也修掉上下漸暗（False＝只裁切，像素不動）

# 三種成分的代表色（修正後的 RGB）
EM_PAPER = (190, 163, 126)
EM_RED = (130, 30, 26)
EM_BLACK = (14, 15, 17)

# ───────────────────────── 列印極限 ─────────────────────────
MIN_INK = 4       # 油墨區（模板開口）最窄 1.0 mm
MIN_GAP = 3       # 擋墨線（模板塑膠）最窄 0.8 mm ≈ 3 px
TRAP = 2          # 紅色往黑色底下延伸 0.4 mm ≈ 2 px

MIN_INK_AREA = 40  # 小於這個面積（px²）的孤立墨點清掉
MIN_GAP_AREA = 24  # 小於這個面積的孤立留白點填掉

# ───────────────────────── 分類參數 ─────────────────────────
GOLD_LIFT = 0.30   # 金色花紋提亮的幅度（黑的比例最多減這麼多）
K_THR, K_ADAPT, K_THR_MIN, K_THR_MAX = 0.50, 0.30, 0.38, 0.56   # 黑的門檻與隨區域調整的幅度
K_DETAIL = 1.0     # 黑的局部對比加強倍率
K_DETAIL_GOLD_CUT = 1.0  # 金色區域把局部對比加強關掉的程度（0＝不關、1＝全關）
R_THR = 0.50       # 紅的門檻：紅佔「紅＋紙」的比例
R_THR_RAY = 0.34   # 光環內圈（細密放射線）用的門檻
R_PRESENCE = 0.12  # 半徑約 5 px 內的平均紅墨比例要超過這個值才算紅
SIGMA_SHARP = 0.9  # 找細線用的銳利門檻圖，先糊這麼多（px）
SIGMA_BASE = 1.5   # 找大塊形狀用的底層，先糊這麼多（px）
DENS_WIN = 7       # 判斷「細密花紋」的視窗邊長
DENS_TEXTURE = 0.5 # 視窗裡太細的像素超過這個比例就算細密花紋
LINE_MIN_LEN = 14  # 細線至少這麼長（px，3.5 mm）才保留並加粗
LINE_DETECT_INK = 6  # 比這個寬度窄的深色筆畫都算「線」
LINE_DETECT_GAP = 5  # 比這個寬度窄的留白筆畫都算「線」

# 光環（圖案區像素座標；圓心與半徑是對奶油色環帶做圓擬合量出來的）
HALO_C = (290.6, 301.5)
HALO_R_RAYS = 166.0       # 半徑小於這個值的是細密放射線的區域
RAY_SIGMA_R = 9.0         # 沿半徑方向平滑（px）
RAY_SIGMA_THETA = 1.2     # 沿角度方向平滑（極座標影像的列數；1440 列＝一圈）


# ════════════════════════ 形態學工具 ════════════════════════
def _box(k):
    return np.ones((k, k), np.uint8)


def opening(m, k, outside=False):
    """方形開運算：留下「至少被一個完全落在區域內的 k×k 方塊蓋到」的像素。

    偶數邊長的核在 OpenCV 裡錨點不置中，所以侵蝕用左上角錨點、膨脹用右下角
    錨點（等於把核翻面），結果才不會位移。outside 是畫布以外視為真或假。
    """
    p = k
    mm = np.pad(m.astype(np.uint8), p, constant_values=int(outside))
    e = cv2.erode(mm, _box(k), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT, borderValue=int(outside))
    d = cv2.dilate(e, _box(k), anchor=(k - 1, k - 1), borderType=cv2.BORDER_CONSTANT, borderValue=0)
    return d[p:-p, p:-p].astype(bool)


def dilate(m, k=3, shape=cv2.MORPH_RECT):
    ker = cv2.getStructuringElement(shape, (k, k))
    return cv2.dilate(m.astype(np.uint8), ker).astype(bool)


def components(m, connectivity=8):
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=connectivity)
    return n, lab, stats


def drop_small(m, min_area, connectivity=8):
    """去掉面積小於 min_area 的孤立區塊。"""
    n, lab, stats = components(m, connectivity)
    keep = stats[:, cv2.CC_STAT_AREA] >= min_area
    keep[0] = False
    return keep[lab]


def thin_violation(ink):
    """回傳（太細的油墨像素、太細的擋墨像素）。"""
    v_ink = ink & ~opening(ink, MIN_INK)
    gap = ~ink
    v_gap = gap & ~opening(gap, MIN_GAP, outside=True)
    return v_ink, v_gap


def enforce(ink, rounds=4, max_grow=40):
    """讓油墨區同時滿足「開口 ≥ MIN_INK」與「擋墨線 ≥ MIN_GAP」。

    先交替做開運算（刪掉太細的油墨）與閉運算（把太細的擋墨線填成油墨）。
    兩者偶爾會互相打架（閉運算補出一條太細的橋，開運算又把它刪掉），
    所以之後改成只加不減：把太細的橋加粗，直到兩個條件都成立。
    """
    ink = ink.copy()
    for _ in range(rounds):
        ink = opening(ink, MIN_INK)
        ink = ~opening(~ink, MIN_GAP, outside=True)
        v_ink, v_gap = thin_violation(ink)
        if not v_ink.any() and not v_gap.any():
            return ink
    for _ in range(max_grow):
        v_ink, v_gap = thin_violation(ink)
        if not v_ink.any() and not v_gap.any():
            return ink
        if v_gap.any():
            ink = ~opening(~ink, MIN_GAP, outside=True)
        else:
            ink = ink | dilate(v_ink, 3)
    # 萬一還沒收斂：以開口規則為準
    return opening(ink, MIN_INK)


# ════════════════════════ 1. 讀圖與修正 ════════════════════════
def load_source():
    """回傳（分色用的 float32 RGB、給 art.jpg 用的 PIL 影像），兩者裁切範圍相同。

    分色用的那張修了上下漸暗與左右霧化；art.jpg 只修上下漸暗（那是截圖時
    介面疊上去的黑色漸層，不是圖稿的一部分），顏色其餘不動。
    """
    im = Image.open(SRC).convert("RGB")
    a = np.asarray(im).astype(np.float32)
    h, w = a.shape[:2]

    # 上下漸暗是乘上去的（黑色半透明漸層），逐列量出倍率再除回來。
    gain = np.ones(h, np.float32)
    top_ref = np.median(a[TOP_REF_ROWS[0]:TOP_REF_ROWS[1], TOP_REF_COLS[0]:TOP_REF_COLS[1]].mean(axis=(1, 2)))
    top = a[:, TOP_REF_COLS[0]:TOP_REF_COLS[1]].mean(axis=(1, 2)) / top_ref
    top = cv2.GaussianBlur(top.reshape(-1, 1), (1, 21), 0).ravel()
    gain[:TOP_FADE_ROWS] = np.clip(top[:TOP_FADE_ROWS], 0.3, 1.0)
    bot_ref = np.median(a[BOT_REF_ROWS[0]:BOT_REF_ROWS[1], BOT_REF_COLS[0]:BOT_REF_COLS[1], 0].mean(axis=1))
    bot = a[:, BOT_REF_COLS[0]:BOT_REF_COLS[1], 0].mean(axis=1) / bot_ref
    bot = cv2.GaussianBlur(bot.reshape(-1, 1), (1, 21), 0).ravel()
    gain[BOT_FADE_START:] = np.clip(bot[BOT_FADE_START:], 0.02, 1.0)
    b = a / gain[:, None, None]
    art = Image.fromarray(np.clip(b, 0, 255).astype(np.uint8)) if ART_FIX_FADE else im

    # 左右的霧是加上去的（紙、紅、黑三種顏色在右邊都亮了差不多的量），用減的。
    haze = HAZE_RIGHT * np.arange(w, dtype=np.float32) / w
    b = np.clip(b - haze[None, :, None], 0, 255)

    x0, y0, x1, y1 = CROP
    return b[y0:y1, x0:x1], art.crop(CROP)


# ════════════════════════ 2. 拆成三種成分 ════════════════════════
def smoothstep(x, a, b):
    """x 從 a 到 b 平滑地由 0 變 1。"""
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unmix(rgb):
    """把每個像素寫成 紙·fp + 紅·fr + 黑·fk（fp + fr + fk = 1）。

    回傳三張比例圖，外加一張「金色程度」圖（0–1，長袍的金色花紋接近 1）。
    """
    P = np.array(EM_PAPER, np.float32)
    R = np.array(EM_RED, np.float32)
    K = np.array(EM_BLACK, np.float32)
    A = np.stack([P - K, R - K], axis=1)        # 3 × 2
    pinv = np.linalg.pinv(A).astype(np.float32)  # 2 × 3
    f = (rgb - K) @ pinv.T
    fp = np.clip(f[..., 0], 0, None)
    fr = np.clip(f[..., 1], 0, None)

    # 長袍的金色、褐色不是紅墨：色相偏黃（G 明顯大於 B），紅墨的 G ≈ B。
    # 用 (G−B)/(R−B) 當色相指標，把偏黃像素的「紅」改算成紙色。
    r_, g_, b_ = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    t = (g_ - b_) / np.maximum(r_ - b_, 8.0)
    w_red = np.clip((0.52 - t) / 0.12, 0, 1)     # 紙與金色 t ≈ 0.55，三成紅的粉紅 t ≈ 0.36
    moved = fr * (1 - w_red)
    fr = fr - moved
    fp = fp + moved * 0.6                        # 褐色比紙暗，只算六成的紙

    s = fp + fr
    over = s > 1
    fp = np.where(over, fp / np.maximum(s, 1e-6), fp)
    fr = np.where(over, fr / np.maximum(s, 1e-6), fr)
    fk = 1 - fp - fr

    # 袖子的金色在原圖裡比紙暗很多，但印刷時它就是「露出紙色」的地方。
    # 金色的彩度（(R−B)/亮度 ≈ 0.55–0.75）明顯高於皮膚與紙（0.2–0.45），
    # 所以彩度高的像素把「黑」的比例往下修，免得整片金色被歸成黑。
    lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
    sat = (r_ - b_) / np.maximum(lum, 40.0)
    not_red = 1 - np.clip(fr * 2.0, 0, 1)        # 紅墨比例高的像素不算金色
    gold = smoothstep(sat, 0.45, 0.65) * smoothstep(lum, 30.0, 60.0) * not_red
    fk2 = np.clip(fk - GOLD_LIFT * gold, 0, 1)
    fp = fp + (fk - fk2)
    return fp, fr, fk2, gold


def to_target(m):
    """縮到圖案區解析度（面積平均）。"""
    return cv2.resize(m, (ART_W, ART_H), interpolation=cv2.INTER_AREA)


# ════════════════════════ 3. 分類用的連續圖 ════════════════════════
def gauss(m, sigma):
    return cv2.GaussianBlur(m, (0, 0), sigma) if sigma > 0 else m


def radial_smooth(m):
    """光環內圈：沿半徑方向做平滑（極座標），讓細密的放射線合併成較粗的放射條。

    回傳（平滑後的圖、混合權重）；權重在半徑小於 HALO_R_RAYS 的範圍是 1，
    邊緣漸變到 0，呼叫端用它決定要取代原圖多少。
    """
    cx, cy = HALO_C
    n_theta, n_r = 1440, int(HALO_R_RAYS + 24)
    flags = cv2.INTER_LINEAR + cv2.WARP_POLAR_LINEAR
    # 極座標影像：橫軸＝半徑、縱軸＝角度。沿半徑糊多一點，沿角度只糊一點。
    pm = cv2.warpPolar(m, (n_r, n_theta), (cx, cy), n_r, flags)
    pad = 32                                   # 角度方向首尾相接
    pm = np.concatenate([pm[-pad:], pm, pm[:pad]], axis=0)
    pm = cv2.GaussianBlur(pm, (0, 0), sigmaX=RAY_SIGMA_R, sigmaY=RAY_SIGMA_THETA)[pad:-pad]
    sm = cv2.warpPolar(pm, (ART_W, ART_H), (cx, cy), n_r, cv2.WARP_INVERSE_MAP + flags)
    yy, xx = np.mgrid[0:ART_H, 0:ART_W].astype(np.float32)
    rr = np.hypot(xx - cx, yy - cy)
    blend = 1 - smoothstep(rr, HALO_R_RAYS - 8, HALO_R_RAYS)
    return sm, blend


class Soft:
    """圖案區解析度的三張比例圖，以及由它們算出的「黑分數」「紅分數」。

    分數 > 0 表示歸為該色；傳入的 sigma 決定先糊多少再比門檻。
    """

    def __init__(self, fp, fr, fk, gold, dbg=None):
        self.dk = to_target(fk)
        self.dr = to_target(fr)
        self.dp = to_target(fp)
        self.gold = gauss(to_target(gold), 3)

        # ── 黑 ──
        # 門檻跟著附近的平均深淺小幅移動：亮處（臉的受光面）門檻低一點，
        # 五官的淡陰影才留得住；暗處門檻高一點，陰影裡的手與花紋才不會糊成一片。
        local = gauss(self.dk, 14)
        self.thr_k = np.clip(K_THR + K_ADAPT * (local - 0.5), K_THR_MIN, K_THR_MAX)
        # 局部對比：把比周圍深的細線（手指間的線、花瓣輪廓）往黑推，比周圍淺的往白推。
        # 金色花紋本身就很花，不加強（加強了只會多出一堆碎線）。
        detail = K_DETAIL * (1 - K_DETAIL_GOLD_CUT * np.clip(self.gold * 2, 0, 1))
        self.dk_enh = self.dk + detail * (gauss(self.dk, 0.7) - gauss(self.dk, 4.0))

        # ── 紅 ──
        # 只看「不是黑」的部分裡，紅佔（紅＋紙）的比例。
        self.w = self.dr + self.dp
        self.dr_ray, self.blend = radial_smooth(self.dr)
        self.dp_ray, _ = radial_smooth(self.dp)
        # 光環內圈是細密的奶油色放射線，紅只佔三成左右，用較低的門檻才留得住放射條。
        self.thr_r = R_THR * (1 - self.blend) + R_THR_RAY * self.blend
        # 附近要真的有紅墨才算紅（擋掉長袍裡偏紅的褐色線條）。
        self.presence = gauss(self.dr, 5)
        if dbg:
            save_gray(dbg, "t_dk.png", self.dk)
            save_gray(dbg, "t_dk_enh.png", self.dk_enh)
            save_gray(dbg, "t_thr_k.png", self.thr_k)
            save_gray(dbg, "t_ratio.png", self.red(0.8) + self.thr_r)

    def black(self, sigma):
        return gauss(self.dk_enh, sigma) - self.thr_k

    def red(self, sigma):
        num = gauss(self.dr, sigma)
        den = gauss(self.w, sigma)
        ratio = num / np.maximum(den, 1e-3)
        # 黑色蓋住的地方沒有資料，用大範圍的平均補上，避免在黑色邊緣長出碎屑。
        far = gauss(self.dr, 6) / np.maximum(gauss(self.w, 6), 1e-3)
        conf = smoothstep(den, 0.05, 0.25)
        ratio = ratio * conf + far * (1 - conf)
        # 光環內圈改用沿半徑平滑過的比例。
        sr = sigma * 0.5
        ray = gauss(self.dr_ray, sr) / np.maximum(gauss(self.dr_ray + self.dp_ray, sr), 1e-3)
        ratio = ratio * (1 - self.blend) + ray * self.blend
        return np.minimum(ratio - self.thr_r, self.presence - R_PRESENCE)


# ════════════════════════ 4. 依列印極限簡化 ════════════════════════
def long_parts(m, min_len):
    """留下外接框長邊 ≥ min_len 的連通區塊（＝夠長的線），其餘視為雜點丟掉。"""
    n, lab, stats = components(m)
    ext = np.maximum(stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT])
    keep = ext >= min_len
    keep[0] = False
    return keep[lab]


def thicken(base, lines, k, outside=False, max_iter=4):
    """把細線加到 base 上，並一圈一圈加粗到通過 k×k 開運算為止。"""
    x = base | lines
    mark = lines.copy()
    for _ in range(max_iter):
        thin = x & ~opening(x, k, outside) & dilate(mark, 3)
        if not thin.any():
            break
        add = dilate(thin, 3, cv2.MORPH_CROSS)
        x |= add
        mark |= add
    return x


def simplify(score, dbg=None, tag=""):
    """把連續的分數圖變成符合列印極限的油墨遮罩。

    直接對銳利的門檻圖做開、閉運算，細線會整條消失、細密的花紋會隨機變成
    一團。所以分層處理：
      1. 銳利門檻圖裡夠粗的油墨、夠粗的留白，直接採用。
      2. 其餘太細的部分，以及細油墨與細留白交錯的細密花紋，改看「先糊過再取
         門檻」的底層圖，等於依多數決變成整塊。
      3. 夠長的細線（深色線、留白線）加粗到列印得出來的寬度後疊回去。
    最後用 enforce() 保證兩個寬度條件，再清掉孤立雜點。
    """
    sharp = score(SIGMA_SHARP) > 0
    base = score(SIGMA_BASE) > 0

    core = opening(sharp, MIN_INK)                       # 夠粗的油墨
    t_ink = sharp & ~core                                # 太細的油墨
    gap = ~sharp
    gcore = opening(gap, MIN_GAP, outside=True)          # 夠粗的留白
    t_gap = gap & ~gcore                                 # 太細的留白

    # 細密花紋：細油墨與細留白佔了視窗的一半以上
    texture = cv2.boxFilter((t_ink | t_gap).astype(np.float32), -1, (DENS_WIN, DENS_WIN)) > DENS_TEXTURE
    x = core | (base & ~gcore)
    x = np.where(texture, base, x)

    # 找線條時用寬一點的標準（LINE_DETECT_*），這樣寬度剛好卡在極限附近的筆畫
    # 會整條一起被當成線來加粗，不會一段留、一段丟而變成虛線或方塊。
    w_ink = sharp & ~opening(sharp, LINE_DETECT_INK)
    w_gap = gap & ~opening(gap, LINE_DETECT_GAP, outside=True)
    ink_lines = long_parts(w_ink, LINE_MIN_LEN) & ~texture
    gap_lines = long_parts(w_gap, LINE_MIN_LEN) & ~texture
    x = thicken(x, ink_lines, MIN_INK)
    x = ~thicken(~x, gap_lines, MIN_GAP, outside=True)
    x = clean(x)
    if dbg:
        save_rgb(dbg, f"s_{tag}_sharp.png", compose(np.zeros_like(sharp), sharp))
        save_rgb(dbg, f"s_{tag}_base.png", compose(np.zeros_like(base), base))
        v = compose(ink_lines, core)
        v[gap_lines] = (60, 120, 255)
        v[texture & ~ink_lines & ~gap_lines & ~core] = (150, 200, 150)
        save_rgb(dbg, f"s_{tag}_lines.png", v)
        save_rgb(dbg, f"s_{tag}_final.png", compose(np.zeros_like(x), x))
    return x


def despeckle(ink):
    """清掉孤立的小墨點，填掉孤立的小留白點。"""
    ink = drop_small(ink, MIN_INK_AREA, 4)
    n, lab, stats = components(~ink, 4)
    small = stats[:, cv2.CC_STAT_AREA] < MIN_GAP_AREA
    small[0] = False
    return ink | small[lab]


def clean(ink):
    """寬度規則與清雜點交替做到不再變化。"""
    for _ in range(6):
        ink = enforce(ink)
        out = despeckle(ink)
        if (out == ink).all():
            break
        ink = out
    return enforce(ink)


def trap_zone(vis, K):
    """看得見的紅往外 TRAP px（圓形）之內、而且被黑蓋住的地方。"""
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * TRAP + 1, 2 * TRAP + 1))
    return cv2.dilate(vis.astype(np.uint8), ker).astype(bool) & K


def build_red_plate(red, K):
    """紅版＝看得見的紅 ＋ 往黑色底下延伸 TRAP px 的疊印邊，並維持寬度規則。

    紅只會往黑色底下長，不會長到紙色上；唯一的例外是寬度不到 MIN_GAP 的紙色
    細縫（塑膠太細印不出來），那些會被補成紅色。
    """
    M = red & ~K
    for _ in range(8):
        vis = drop_small(M & ~K, MIN_INK_AREA, 4)
        trap = trap_zone(vis, K)
        M2 = vis | trap
        # 疊印邊在轉角處會留下不到 MIN_INK 寬的小角；它們在黑色底下看不到，
        # 所以往黑色「裡面」補寬，而不是刪掉（刪掉就少了疊印）。補的範圍避開
        # 緊鄰紙色的黑邊，免得黑版稍微印偏時，紙色旁邊露出一條紅邊。
        inner = K & (trap | ~dilate(~(vis | K), 3))
        for _ in range(4):
            thin = M2 & ~opening(M2, MIN_INK) & K
            if not thin.any():
                break
            M2 = M2 | (dilate(thin, 3) & inner)
        M2 = enforce(M2)
        # 合成後紅與黑之間若夾著不到 MIN_GAP 寬的紙色細縫，補成紅色。
        paper = ~(M2 | K)
        sliver = paper & ~opening(paper, MIN_GAP, outside=True)
        if sliver.any():
            M2 = enforce(M2 | sliver)
        if (M2 == M).all():
            break
        M = M2
    return M


# ════════════════════════ 輸出工具 ════════════════════════
def compose(red, black):
    """先紅後黑疊在奶油底上。"""
    out = np.empty(red.shape + (3,), np.uint8)
    out[:] = COL_PAPER
    out[red] = COL_RED
    out[black] = COL_BLACK
    return out


def save_gray(d, name, m):
    Image.fromarray(np.clip(m * 255, 0, 255).astype(np.uint8)).save(os.path.join(d, name))


def save_rgb(d, name, m):
    Image.fromarray(m).save(os.path.join(d, name))


def to_canvas(m):
    """把圖案區遮罩放到 1040 × 1120 畫布中央，周圍為假。"""
    c = np.zeros((CANVAS_H, CANVAS_W), bool)
    c[OFF_Y:OFF_Y + ART_H, OFF_X:OFF_X + ART_W] = m
    return c


def write_png(path, arr):
    Image.fromarray(arr).save(path, optimize=True)


def self_check(paths, K, M):
    """寫檔後重新讀回來檢查；有任何一項不合格就丟出例外。"""
    inside = np.zeros((CANVAS_H, CANVAS_W), bool)
    inside[OFF_Y:OFF_Y + ART_H, OFF_X:OFF_X + ART_W] = True
    report = {}
    for key in ("red", "black"):
        ink_im = Image.open(paths[f"ink_{key}"])
        st_im = Image.open(paths[f"stencil_{key}"])
        for im in (ink_im, st_im):
            assert im.mode == "L" and im.size == (CANVAS_W, CANVAS_H), "遮罩必須是 1040 × 1120 的 8 位元灰階"
        ink = np.asarray(ink_im)
        st = np.asarray(st_im)
        assert set(np.unique(ink)) <= {0, 255} and set(np.unique(st)) <= {0, 255}, "遮罩只能有 0 與 255"
        assert (st == 255 - ink).all(), "stencil 必須是 ink 的反相"
        assert (ink[~inside] == 0).all() and (st[~inside] == 255).all(), "圖案區以外不能有油墨"
        b = ink > 0
        v_ink, v_gap = thin_violation(b)
        report[key] = {
            "ink_px": int(b.sum()),
            "thin_ink_px": int(v_ink.sum()),      # 4 px 開運算後消失的油墨像素
            "thin_gap_px": int(v_gap.sum()),      # 3 px 開運算後消失的擋墨像素
            "size_kb": round(os.path.getsize(paths[f"ink_{key}"]) / 1024, 1),
        }
        assert not v_ink.any(), f"{key} 版有不到 {MIN_INK} px 寬的開口"
        assert not v_gap.any(), f"{key} 版有不到 {MIN_GAP} px 寬的擋墨線"
        for k2 in (f"ink_{key}", f"stencil_{key}"):
            assert os.path.getsize(paths[k2]) < 200 * 1024, f"{k2} 超過 200 KB"
    # 疊印：黑色區域裡距離「看得見的紅」TRAP px 以內的地方，紅版都要有墨
    vis = M & ~K
    need = trap_zone(vis, K)
    report["trap_covered"] = round(float((need & M).sum()) / max(int(need.sum()), 1), 4)
    # 紅版不能印在紙色上：紅版的墨不是看得見的紅，就是被黑蓋住
    assert not (M & ~vis & ~K).any()
    art = Image.open(paths["art"])
    assert art.size == (ART_W, ART_H)
    prev = Image.open(paths["preview"])
    assert prev.size == (CANVAS_W, CANVAS_H)
    return report


def main():
    ap = argparse.ArgumentParser(description="圖案分色（紅版、黑版）")
    ap.add_argument("--debug", metavar="DIR", help="把中間結果存到這個資料夾")
    args = ap.parse_args()
    dbg = args.debug
    if dbg:
        os.makedirs(dbg, exist_ok=True)

    # 1–3. 讀圖、拆色、算分數
    rgb, art_crop = load_source()
    soft = Soft(*unmix(rgb), dbg)

    # 4. 簡化（在圖案區解析度做；圖案區以外一律視為擋墨）
    K_art = simplify(soft.black, dbg, "k")
    red_art = simplify(soft.red, dbg, "r")
    # 5. 疊印
    M_art = build_red_plate(red_art, K_art)

    K = to_canvas(K_art)
    M = to_canvas(M_art)
    if dbg:
        save_rgb(dbg, "c0_raw.png", compose(soft.red(SIGMA_SHARP) > 0, soft.black(SIGMA_SHARP) > 0))
        save_rgb(dbg, "c1_simple.png", compose(M_art, K_art))

    # 6. 寫檔
    os.makedirs(OUT, exist_ok=True)
    paths = {
        "art": os.path.join(OUT, "art.jpg"),
        "ink_red": os.path.join(OUT, "ink_red.png"),
        "ink_black": os.path.join(OUT, "ink_black.png"),
        "stencil_red": os.path.join(OUT, "stencil_red.png"),
        "stencil_black": os.path.join(OUT, "stencil_black.png"),
        "preview": os.path.join(OUT, "sep_preview.png"),
        "stats": os.path.join(OUT, "sep_stats.json"),
    }
    art_crop.resize((ART_W, ART_H), Image.LANCZOS).save(paths["art"], quality=85, optimize=True)
    for key, m in (("red", M), ("black", K)):
        ink = np.where(m, 255, 0).astype(np.uint8)
        write_png(paths[f"ink_{key}"], ink)
        write_png(paths[f"stencil_{key}"], 255 - ink)
    write_png(paths["preview"], compose(M, K))
    area = ART_W * ART_H
    stats = {
        "plate_mm": list(PLATE_MM),
        "image_mm": list(IMAGE_MM),
        "px_per_mm": PX_PER_MM,
        "red_coverage": round(float(M.sum()) / area, 4),
        "black_coverage": round(float(K.sum()) / area, 4),
    }
    with open(paths["stats"], "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
        f.write("\n")

    report = self_check(paths, K, M)
    vis = M & ~K
    print("分色完成：", json.dumps(stats, ensure_ascii=False))
    print("  看得見的紅（不含黑色底下的疊印）佔圖案區 %.4f" % (float(vis.sum()) / area))
    print("  自我檢查：", json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
