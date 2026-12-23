# -*- coding: utf-8 -*-
"""
build_printer.py — 工作桌＋桌上型 FDM 3D 列印機＋網版模板 → assets/printer.glb

用法（在專案根目錄）：
    python3 blender-source/build_printer.py

做的事：
    1. 清空場景，依下面的尺寸常數建模（對應 blender-source/SPEC.md 第 0、1、2、4 節）
    2. 匯出 assets/printer.glb，另存 blender-source/printer.blend
    3. 重新讀回 GLB，檢查名稱、父子關係、世界座標、UV、行程內有沒有互撞

閱讀順序：
    1 尺寸常數 → 2 材質表 → 3 小工具 → 4 工作桌 → 5 筆電 → 6 道具
    → 7 列印機機架 → 8 熱床 → 9 龍門與噴頭 → 10 模板 → 11 匯出 → 12 自我檢查

座標：Blender 座標，Z 朝上，操作者站在 −Y 面向 +Y，+X 是操作者的右手邊，地板 z = 0。
      列印機零件的數值都是「相對 printer_root」；工作桌與桌上物品是世界座標。
命名：規格裡列出的名稱一字不差；自己加的細節零件用 prn_x_／bench_x_ 開頭。
"""
import json
import os
import struct
import sys
from math import radians, sin, cos, pi

import bpy
import bmesh
from mathutils import Vector, Matrix, Euler, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT_GLB = os.path.join(ROOT, 'assets', 'printer.glb')
OUT_BLEND = os.path.join(HERE, 'printer.blend')


# ════════════════════════════════════════════════════════════════════
# 1. 尺寸常數（單位：公尺）
# ════════════════════════════════════════════════════════════════════

# ── 1-1 工作桌（世界座標，SPEC 4.1）──
BENCH_X = (-2.35, -0.95)
BENCH_Y = (-0.36, 0.36)
BENCH_Z = (0.71, 0.75)              # 桌面厚 4 cm，頂面 z = 0.750
BENCH_TOP = BENCH_Z[1]
LEG = 0.05                          # 桌腳方管邊長
LEG_INSET = 0.06                    # 桌腳中心離桌面邊緣

# ── 1-2 桌上物品（世界座標，SPEC 4.1）──
# 筆電：規格寫「中心約 (−2.05, −0.05, 0.758)」。立柱外緣在世界 X = −1.895，
# 和 0.31 寬的筆電右緣剛好相碰，所以往 −X 挪 3 cm，並朝列印機轉 8°。
LAPTOP_POS = (-2.08, -0.05, 0.758)
LAPTOP_YAW = 8.0                    # 度；正值＝螢幕略轉向 +X（列印機那一側）
LAPTOP_SIZE = (0.31, 0.21, 0.015)   # 底座 寬 × 深 × 厚
LID_OPEN = 105.0                    # 螢幕蓋打開角度（度）
LID_H = 0.205                       # 螢幕蓋高
LID_T = 0.006                       # 螢幕蓋厚
SCREEN_W, SCREEN_H = 0.29, 0.18     # laptop_screen 畫面大小

MESH_ROLL_POS = (-1.12, 0.25)       # 網布捲中心 (x, y)
MESH_ROLL_R = 0.026                 # 半徑
MESH_ROLL_L = 0.18                  # 長度
MESH_ROLL_YAW = 12.0                # 度；軸線大致沿 Y，稍微歪一點比較自然

TAPE_POS = (-1.00, -0.26)           # 膠帶捲中心 (x, y)
TAPE_R_OUT, TAPE_R_IN, TAPE_H = 0.036, 0.027, 0.020

ANCHOR_POS = (-1.13, -0.04, 0.751)  # bench_anchor：印好的模板暫放位置

# ── 1-3 列印機（相對 printer_root，SPEC 4.2）──
PRN = Vector((-1.60, 0.0, 0.75))    # printer_root 的世界座標

BASE_HX, BASE_HY, BASE_H = 0.26, 0.27, 0.06     # 底座 X[−0.26,0.26] Y[−0.27,0.27] Z[0,0.06]

PROFILE = 0.04                      # 鋁擠型邊長（立柱、頂桿、X 橫樑都是 40 × 40）
FRAME_Y = 0.04                      # 龍門平面的 Y 中心（型材佔 Y[0.02,0.06]）
UPR_X = 0.275                       # 立柱 X = ±0.275
UPR_Z = (0.06, 0.56)                # 立柱 Z 範圍
TOP_HX = 0.295                      # 頂桿 X[−0.295,0.295]
TOP_Z = 0.56                        # 頂桿 Z 中心（佔 Z[0.54,0.58]）

BED_Z = 0.110                       # prn_bed 原點＝熱床頂面中心
BED_SIZE = 0.31                     # 熱床板 0.31 × 0.31
PLATE_T = 0.003                     # 熱床板厚
HEATER_T = 0.004                    # 加熱板厚
RAIL_X = 0.07                       # 熱床導軌 X = ±0.07
RAIL_Z = 0.078                      # 熱床導軌中心高
RAIL_R = 0.005

XBEAM_HX = 0.30                     # X 橫樑 X[−0.30,0.30]
XBEAM_Z = 0.22                      # X 橫樑 Z 中心（佔 Z[0.20,0.24]）
NOZZLE_Z = 0.1102                   # 噴嘴尖端高度＝熱床頂面 + 0.2 mm（第 1 層）

SPOOL_C = (0.0, FRAME_Y, 0.71)      # 線軸中心（軸心沿 X）
SPOOL_R = 0.100                     # 線軸外半徑
SPOOL_HW = 0.034                    # 線軸半寬
SPOOL_HUB_R = 0.026                 # 線軸中心孔半徑
FILAMENT_R = 0.080                  # 線材捲到的半徑

# 網頁會用到的行程（只拿來做自我檢查，不影響建模）
TRAVEL_HEAD_X = 0.13                # prn_head 沿 X ±0.13
TRAVEL_BED_Y = 0.13                 # prn_bed 沿 Y ±0.13
TRAVEL_GANTRY_Z = 0.15              # prn_gantry 往上最多 0.15

# ── 1-4 模板（相對 prn_bed，SPEC 第 2 節與 4.3）──
ST_W, ST_L = 0.26, 0.28             # 模板外尺寸 X × Y
RIM_W, RIM_H = 0.010, 0.0036        # 邊框寬、高
Z_LAYER1 = 0.0002
Z_EXCESS = 0.00028
Z_MESH = 0.0003
Z_LAYER2 = 0.0004                   # 也是邊框底面
Z_TAPE = 0.0005
EXCESS_SIZE = 0.30                  # 修剪前的網布 0.30 × 0.30
TAPE_W, TAPE_L = 0.02, 0.10         # 耐熱膠帶 X × Y
TAPE_X, TAPE_Y = 0.143, 0.075       # 膠帶中心 (±X, ±Y)

# ── 1-5 外觀 ──
BEVEL = 0.003                       # 方塊預設倒角
SHARP_ANGLE = 40.0                  # 夾角超過這個角度的邊保持銳利（度）


# ════════════════════════════════════════════════════════════════════
# 2. 材質表（SPEC 第 1 節；顏色是 sRGB 十六進位）
#    名稱: (顏色, 金屬, 粗糙)
# ════════════════════════════════════════════════════════════════════
MATERIALS = {
    'paint_grey':      ('#B9B7B0', 0.0, 0.60),
    'steel_chrome':    ('#D5D8DC', 1.0, 0.18),
    'alu_anodized':    ('#C5C8CC', 1.0, 0.42),
    'alu_dark':        ('#4A4D52', 1.0, 0.50),
    'rubber_black':    ('#1B1B1D', 0.0, 0.85),
    'plastic_black':   ('#232326', 0.0, 0.50),
    'accent_red':      ('#B3261E', 0.0, 0.45),
    'btn_green':       ('#3E8E5A', 0.0, 0.45),
    'btn_white':       ('#EDEDED', 0.0, 0.45),
    'paper':           ('#EFE6D2', 0.0, 0.90),
    'stencil_plastic': ('#2F7C7A', 0.0, 0.45),
    'mesh_cloth':      ('#F4F1E8', 0.0, 0.80),
    'tape_blue':       ('#3C6FB0', 0.0, 0.70),
    'bench_wood':      ('#B58A5A', 0.0, 0.70),
    'bench_steel':     ('#2B2C30', 1.0, 0.60),
    'pei_plate':       ('#3A3326', 0.3, 0.60),
    'brass':           ('#C8A24A', 1.0, 0.30),
    'printer_body':    ('#2A2C31', 0.2, 0.50),
    'printer_accent':  ('#E7E1D2', 0.0, 0.50),
    'screen_glow':     ('#20262B', 0.0, 0.25),
}
# 薄片（模板、網布、膠帶）會被拿起來翻面，要雙面顯示；其餘實體只畫正面
DOUBLE_SIDED = {'stencil_plastic', 'mesh_cloth', 'tape_blue'}


def srgb_to_linear(c):
    """sRGB 0–1 → 線性 0–1。"""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(hex_color):
    h = hex_color.lstrip('#')
    return tuple(srgb_to_linear(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4)) + (1.0,)


MAT = {}


def make_materials():
    for name, (hex_color, metallic, roughness) in MATERIALS.items():
        m = bpy.data.materials.new(name)
        if m.node_tree is None:                 # 舊版 Blender 才需要
            m.use_nodes = True
        bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        rgba = hex_to_linear(hex_color)
        bsdf.inputs['Base Color'].default_value = rgba
        bsdf.inputs['Metallic'].default_value = metallic
        bsdf.inputs['Roughness'].default_value = roughness
        m.diffuse_color = rgba                  # 實體檢視模式的顏色
        m.metallic = metallic
        m.roughness = roughness
        m.use_backface_culling = name not in DOUBLE_SIDED   # 匯出成 glTF 的 doubleSided
        MAT[name] = m


# ════════════════════════════════════════════════════════════════════
# 3. 小工具
# ════════════════════════════════════════════════════════════════════
WORLD = {}          # 物件名稱 → 原點的世界座標（掛父物件時換算區域座標用）
_collection = None  # 目前要放進哪個集合


def use_collection(name):
    """之後建立的物件都放進這個集合（只是方便在 Blender 裡整理，不影響匯出）。"""
    global _collection
    _collection = bpy.data.collections.get(name)
    if _collection is None:
        _collection = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(_collection)


def add_object(name, data, world_pos, parent=None, local=False):
    """建立物件並掛到父物件底下。
    world_pos：原點的世界座標。父物件都沒有旋轉與縮放，所以區域座標＝世界座標相減。
    local=True：world_pos 直接當成父物件的區域座標（筆電有轉向，零件用這個方式）。"""
    ob = bpy.data.objects.new(name, data)
    _collection.objects.link(ob)
    pos = Vector(world_pos)
    if parent:
        ob.parent = bpy.data.objects[parent]
        ob.location = pos if local else pos - WORLD[parent]
    else:
        ob.location = pos
    if not local:
        WORLD[name] = pos
    return ob


def empty(name, world_pos, parent=None):
    """空物件：旋轉 0、縮放 1。"""
    ob = add_object(name, None, world_pos, parent)
    ob.empty_display_type = 'PLAIN_AXES'
    ob.empty_display_size = 0.03
    return ob


def _rot4(rot):
    """rot 可以是 (rx, ry, rz) 弧度，或是一個旋轉矩陣。"""
    if isinstance(rot, Matrix):
        return rot.to_4x4()
    return Euler(rot).to_matrix().to_4x4()


def slot_profile(size=PROFILE, chamfer=0.0015, slot_w=0.007, slot_d=0.005):
    """鋁擠型截面：正方形、四角小倒角、每一面中央一條溝。回傳逆時針的 2D 點。"""
    h, c, w, d = size / 2, chamfer, slot_w / 2, slot_d
    side = [(-h + c, -h), (-w, -h), (-w, -h + d), (w, -h + d), (w, -h), (h - c, -h)]
    pts = []
    for k in range(4):                          # 底邊轉 0／90／180／270 度得到四個邊
        ca, sa = round(cos(k * pi / 2)), round(sin(k * pi / 2))
        pts += [(x * ca - y * sa, x * sa + y * ca) for x, y in side]
    return pts


class Shape:
    """把多個基本形狀累積成一個網格，最後用 done() 變成一個物件。
    frame 是這批座標的原點（列印機零件傳 PRN，就可以直接填規格裡的相對座標）。"""

    def __init__(self, frame=(0, 0, 0)):
        self.bm = bmesh.new()
        self.frame = Vector(frame)

    # ── 方塊 ──
    def box(self, lo, hi, bevel=BEVEL, seg=2, rot=None):
        """lo、hi 是兩個對角；bevel 倒角寬（0＝不倒角）；seg 倒角段數；rot 繞方塊中心旋轉。"""
        lo, hi = Vector(lo), Vector(hi)
        return self.boxc((lo + hi) / 2, hi - lo, bevel, seg, rot)

    def boxc(self, center, size, bevel=BEVEL, seg=2, rot=None):
        """用中心與尺寸建方塊。"""
        size = Vector(size)
        m = Matrix.Translation(Vector(center))
        if rot is not None:
            m = m @ _rot4(rot)
        m = m @ Matrix.Diagonal((size.x, size.y, size.z, 1.0))
        verts = bmesh.ops.create_cube(self.bm, size=1.0, matrix=m)['verts']
        self._bevel(verts, min(bevel, 0.3 * min(size)), seg)
        return self

    # ── 圓柱／圓錐 ──
    def cyl(self, a, b, r, r2=None, seg=24, bevel=0.0):
        """從 a 到 b 的圓柱；給 r2 就是圓錐台（a 端半徑 r、b 端半徑 r2）；bevel 是端面邊緣的倒角。"""
        a, b = Vector(a), Vector(b)
        d = b - a
        m = Matrix.Translation((a + b) / 2) @ Vector((0, 0, 1)).rotation_difference(d).to_matrix().to_4x4()
        verts = bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=seg,
                                      radius1=r, radius2=r if r2 is None else r2,
                                      depth=d.length, matrix=m)['verts']
        if bevel > 0:
            rim = [e for e in {e for v in verts for e in v.link_edges}
                   if any(len(f.verts) > 4 for f in e.link_faces)]
            bmesh.ops.bevel(self.bm, geom=rim, offset=bevel, offset_type='OFFSET',
                            segments=1, profile=0.5, affect='EDGES', clamp_overlap=True)
        return self

    # ── 中空圓管 ──
    def ring(self, a, b, r_out, r_in, seg=32):
        """從 a 到 b 的圓管，外半徑 r_out、內半徑 r_in。"""
        a, b = Vector(a), Vector(b)
        d = b - a
        m = Matrix.Translation(a) @ Vector((0, 0, 1)).rotation_difference(d).to_matrix().to_4x4()
        bm = self.bm
        loops = []
        for z, r in ((0, r_out), (d.length, r_out), (d.length, r_in), (0, r_in)):
            loops.append([bm.verts.new(m @ Vector((r * cos(2 * pi * i / seg), r * sin(2 * pi * i / seg), z)))
                          for i in range(seg)])
        faces = []
        for k in range(4):
            r0, r1 = loops[k], loops[(k + 1) % 4]
            for i in range(seg):
                j = (i + 1) % seg
                faces.append(bm.faces.new((r0[i], r0[j], r1[j], r1[i])))
        bmesh.ops.recalc_face_normals(bm, faces=faces)
        return self

    # ── 2D 輪廓擠出 ──
    def prism(self, pts, axis, lo, hi, bevel=0.0, seg=2):
        """把 2D 輪廓 pts 沿 axis 從 lo 擠到 hi。
        axis='X'：點是 (y, z)；axis='Y'：點是 (x, z)；axis='Z'：點是 (x, y)。
        bevel 只適合凸多邊形。"""
        def to3(p, t):
            if axis == 'X':
                return Vector((t, p[0], p[1]))
            if axis == 'Y':
                return Vector((p[0], t, p[1]))
            return Vector((p[0], p[1], t))
        bm = self.bm
        v0 = [bm.verts.new(to3(p, lo)) for p in pts]
        v1 = [bm.verts.new(to3(p, hi)) for p in pts]
        faces = [bm.faces.new(v0), bm.faces.new(v1)]
        n = len(pts)
        for i in range(n):
            j = (i + 1) % n
            faces.append(bm.faces.new((v0[i], v0[j], v1[j], v1[i])))
        bmesh.ops.recalc_face_normals(bm, faces=faces)
        if bevel > 0:
            self._bevel(v0 + v1, bevel, seg)
        return self

    def extrusion(self, axis, lo, hi, center):
        """一段 40 × 40 鋁擠型；center 是截面中心（座標順序同 prism 的 pts）。"""
        pts = [(x + center[0], y + center[1]) for x, y in slot_profile()]
        return self.prism(pts, axis, lo, hi)

    # ── 一片沒有厚度的面 ──
    def sheet(self, pts):
        """依序連接 pts 的一個面（逆時針看過去是正面）。"""
        self.bm.faces.new([self.bm.verts.new(Vector(p)) for p in pts])
        return self

    def _bevel(self, verts, width, seg):
        if width <= 0:
            return
        edges = list({e for v in verts for e in v.link_edges})
        bmesh.ops.bevel(self.bm, geom=edges, offset=width, offset_type='OFFSET',
                        segments=seg, profile=0.5, affect='EDGES', clamp_overlap=True)

    # ── 收尾：變成物件 ──
    def done(self, name, mat, parent=None, origin=None, local=False):
        """origin：物件原點（frame 座標）；不給就放在幾何中心（包圍盒中心）。
        曲面平滑、平面銳利：全部設平滑，夾角大於 SHARP_ANGLE 的邊標成銳利，
        再用「加權法線」修改器讓大平面保持平整（匯出時會套用）。"""
        bm = self.bm
        if origin is None:
            xs, ys, zs = zip(*[v.co for v in bm.verts])
            origin = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
        origin = Vector(origin)
        bmesh.ops.translate(bm, verts=bm.verts, vec=-origin)
        me = bpy.data.meshes.new('m_' + name)
        bm.to_mesh(me)
        bm.free()
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        me.set_sharp_from_angle(angle=radians(SHARP_ANGLE))
        me.materials.append(MAT[mat])
        ob = add_object(name, me, self.frame + origin, parent, local)
        mod = ob.modifiers.new('加權法線', 'WEIGHTED_NORMAL')
        mod.keep_sharp = True
        mod.weight = 100
        return ob


def plane_uv(name, corners, mat, parent=None, frame=(0, 0, 0), local=False):
    """有 UV 的平面。corners＝從正面看過去的 [左下, 右下, 右上, 左上]（frame 座標），
    UV 依序是 (0,0) (1,0) (1,1) (0,1)。原點放在四個角的中心。"""
    corners = [Vector(c) for c in corners]
    origin = sum(corners, Vector()) / 4
    me = bpy.data.meshes.new('m_' + name)
    me.from_pydata([tuple(c - origin) for c in corners], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name='UVMap')
    for loop, st in zip(me.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[loop.index].uv = st
    me.materials.append(MAT[mat])
    me.update()
    world = origin if local else Vector(frame) + origin
    return add_object(name, me, world, parent, local)


def plane_up(name, center, size_x, size_y, mat, parent, frame):
    """法線朝 +Z 的平面：u 從 −X 到 +X 為 0→1，v 從 −Y 到 +Y 為 0→1（SPEC 第 1 節）。"""
    cx, cy, cz = center
    hx, hy = size_x / 2, size_y / 2
    return plane_uv(name, [(cx - hx, cy - hy, cz), (cx + hx, cy - hy, cz),
                           (cx + hx, cy + hy, cz), (cx - hx, cy + hy, cz)], mat, parent, frame)


def stepper(body, caps, center, size, axis):
    """步進馬達：中段黑色本體加進 body，兩端的鋁端蓋加進 caps（兩個 Shape）。
    size 是整顆馬達的外尺寸；axis 是出軸方向 'X'／'Y'／'Z'。"""
    k = 'XYZ'.index(axis)
    center, size = Vector(center), Vector(size)
    cap_t = size[k] * 0.17                              # 端蓋厚度
    body_size = size - Vector((0.002, 0.002, 0.002))    # 本體比端蓋略小一圈
    body_size[k] = size[k] - 2 * cap_t
    body.boxc(center, body_size, bevel=0.0025, seg=1)
    for sign in (-1, 1):
        c = center.copy()
        c[k] += sign * (size[k] - cap_t) / 2
        cap_size = size.copy()
        cap_size[k] = cap_t
        caps.boxc(c, cap_size, bevel=0.0025, seg=1)


# ════════════════════════════════════════════════════════════════════
# 4. 工作桌（世界座標）
# ════════════════════════════════════════════════════════════════════
def build_bench():
    use_collection('bench')
    x0, x1 = BENCH_X
    y0, y1 = BENCH_Y
    z0, z1 = BENCH_Z

    # 桌面
    Shape().box((x0, y0, z0), (x1, y1, z1), bevel=0.004).done('bench_top', 'bench_wood')

    # 桌腳＋橫撐（同一個物件）
    lx = (x0 + LEG_INSET, x1 - LEG_INSET)       # 桌腳中心 X
    ly = (y0 + LEG_INSET, y1 - LEG_INSET)       # 桌腳中心 Y
    h = LEG / 2
    s = Shape()
    for x in lx:
        for y in ly:
            s.boxc((x, y, z0 / 2), (LEG, LEG, z0), seg=1)                             # 四支桌腳
    for y in ly:
        s.box((lx[0] + h, y - 0.015, z0 - 0.06), (lx[1] - h, y + 0.015, z0), seg=1)   # 桌面下長邊橫樑
    for x in lx:
        s.box((x - 0.015, ly[0] + h, z0 - 0.06), (x + 0.015, ly[1] - h, z0), seg=1)   # 桌面下短邊橫樑
        s.box((x - 0.02, ly[0] + h, 0.14), (x + 0.02, ly[1] - h, 0.18), seg=1)        # 下方短橫撐
    s.box((lx[0] + 0.02, -0.02, 0.14), (lx[1] - 0.02, 0.02, 0.18), seg=1)             # 下方中央長橫撐
    s.done('bench_legs', 'bench_steel')

    # 調整腳墊
    s = Shape()
    for x in lx:
        for y in ly:
            s.cyl((x, y, 0), (x, y, 0.012), 0.042, bevel=0.002)
    s.done('bench_x_feet', 'rubber_black')

    # 印好的模板暫放位置
    empty('bench_anchor', ANCHOR_POS)


# ════════════════════════════════════════════════════════════════════
# 5. 筆電
#    laptop_base（帶 Z 軸轉向）→ laptop_lid（帶 X 軸後仰）→ laptop_screen
#    子物件的座標都是父物件的區域座標，所以改 LAPTOP_YAW／LID_OPEN 整台會一起動。
# ════════════════════════════════════════════════════════════════════
def build_laptop():
    use_collection('bench')
    w, d, t = LAPTOP_SIZE
    hw, hd, ht = w / 2, d / 2, t / 2

    # 底座（區域座標：中心在原點）
    base = Shape().box((-hw, -hd, -ht), (hw, hd, ht), bevel=0.003).done('laptop_base', 'alu_anodized', origin=(0, 0, 0))
    base.location = LAPTOP_POS
    base.rotation_euler.z = radians(LAPTOP_YAW)
    WORLD['laptop_base'] = Vector(LAPTOP_POS)

    # 鍵盤凹槽、按鍵、觸控板
    Shape().box((-0.134, -0.025, ht), (0.134, 0.069, ht + 0.0004), bevel=0) \
        .done('bench_x_laptop_keytray', 'alu_dark', parent='laptop_base', local=True)
    s = Shape()
    cols, rows, px, py = 13, 5, 0.0200, 0.0180
    for r in range(rows):
        for c in range(cols):
            x = (c - (cols - 1) / 2) * px
            y = 0.022 + (r - (rows - 1) / 2) * py
            s.boxc((x, y, ht + 0.0009), (0.0170, 0.0150, 0.0010), bevel=0)
    s.done('bench_x_laptop_keys', 'plastic_black', parent='laptop_base', local=True)
    Shape().box((-0.048, -0.094, ht), (0.048, -0.036, ht + 0.0004), bevel=0) \
        .done('bench_x_laptop_trackpad', 'paint_grey', parent='laptop_base', local=True)

    # 轉軸（在底座後緣上方）
    hinge_y, hinge_z = hd - 0.006, ht + 0.004
    Shape().cyl((-0.12, hinge_y, hinge_z), (0.12, hinge_y, hinge_z), 0.0045) \
        .done('bench_x_laptop_hinge', 'alu_dark', parent='laptop_base', local=True)

    # 螢幕蓋：在自己的區域座標裡是一片直立的板（X 寬、Z 高、Y 厚），再整片往後仰
    tilt = radians(LID_OPEN - 90.0)             # 105° 打開＝比垂直多仰 15°
    reach = LID_H / 2 + 0.002                   # 轉軸到螢幕蓋中心的距離
    lid = Shape().box((-hw, -LID_T / 2, -LID_H / 2), (hw, LID_T / 2, LID_H / 2), bevel=0.002) \
        .done('laptop_lid', 'alu_anodized', parent='laptop_base', origin=(0, 0, 0), local=True)
    lid.location = (0, hinge_y + reach * sin(tilt), hinge_z + reach * cos(tilt))
    lid.rotation_euler.x = -tilt                # 上緣倒向 +Y（遠離操作者）

    # 螢幕黑框與畫面（螢幕蓋的 −Y 面朝向操作者）
    face_y = -LID_T / 2
    Shape().box((-hw + 0.004, face_y - 0.0006, -LID_H / 2 + 0.004), (hw - 0.004, face_y, LID_H / 2 - 0.004), bevel=0) \
        .done('bench_x_laptop_bezel', 'plastic_black', parent='laptop_lid', local=True)
    # 畫面：操作者看到的 左→右＝u 0→1（區域 −X→+X）、下→上＝v 0→1（區域 −Z→+Z）
    sy, sz = face_y - 0.0010, 0.004
    plane_uv('laptop_screen',
             [(-SCREEN_W / 2, sy, sz - SCREEN_H / 2), (SCREEN_W / 2, sy, sz - SCREEN_H / 2),
              (SCREEN_W / 2, sy, sz + SCREEN_H / 2), (-SCREEN_W / 2, sy, sz + SCREEN_H / 2)],
             'screen_glow', parent='laptop_lid', local=True)


# ════════════════════════════════════════════════════════════════════
# 6. 道具：一捲網布、一捲膠帶（世界座標）
# ════════════════════════════════════════════════════════════════════
def build_props():
    use_collection('bench')

    # 網布捲：橫躺在桌上，軸線大致沿 Y；拉出一小段攤在桌面
    yaw = radians(MESH_ROLL_YAW)
    axis = Vector((-sin(yaw), cos(yaw), 0))     # 軸向
    out = Vector((-cos(yaw), -sin(yaw), 0))     # 攤開的方向（朝列印機）
    c = Vector((MESH_ROLL_POS[0], MESH_ROLL_POS[1], BENCH_TOP + MESH_ROLL_R + 0.0002))
    a, b = c - axis * MESH_ROLL_L / 2, c + axis * MESH_ROLL_L / 2
    core_r = 0.012
    s = Shape()
    s.ring(a, b, MESH_ROLL_R, core_r)
    down = Vector((0, 0, -MESH_ROLL_R + 0.0004))
    s.sheet([a + down, a + down + out * 0.085, b + down + out * 0.085, b + down])
    s.done('prop_mesh_roll', 'mesh_cloth', origin=c)
    Shape().ring(a - axis * 0.006, b + axis * 0.006, core_r, core_r - 0.002, seg=24) \
        .done('bench_x_mesh_core', 'paper')     # 紙管

    # 膠帶捲：平放
    x, y = TAPE_POS
    z0 = BENCH_TOP + 0.0002
    Shape().ring((x, y, z0), (x, y, z0 + TAPE_H), TAPE_R_OUT, TAPE_R_IN).done('prop_tape', 'tape_blue')
    Shape().ring((x, y, z0), (x, y, z0 + TAPE_H), TAPE_R_IN, TAPE_R_IN - 0.0015, seg=24) \
        .done('bench_x_tape_core', 'paper')     # 紙芯


# ════════════════════════════════════════════════════════════════════
# 7. 列印機：不會動的部分（掛在 printer_root，相對座標）
# ════════════════════════════════════════════════════════════════════
def build_printer_frame():
    use_collection('printer')
    P = 'printer_root'
    empty(P, PRN)
    hp = PROFILE / 2
    y_front, y_back = FRAME_Y - hp, FRAME_Y + hp        # 龍門型材的前後面 Y = 0.02／0.06

    # ── 底座 ──
    Shape(PRN).box((-BASE_HX, -BASE_HY, 0), (BASE_HX, BASE_HY, BASE_H), bevel=0.004).done('prn_base', 'printer_body', P)

    # 底座正面左側：記憶卡槽、連接埠、指示燈
    yf = -BASE_HY
    s = Shape(PRN)
    s.box((-0.215, yf - 0.0012, 0.026), (-0.175, yf + 0.002, 0.031), bevel=0)
    s.box((-0.160, yf - 0.0012, 0.024), (-0.146, yf + 0.002, 0.031), bevel=0)
    s.done('prn_x_base_ports', 'plastic_black', P)
    Shape(PRN).cyl((-0.120, yf - 0.0014, 0.028), (-0.120, yf + 0.002, 0.028), 0.0025, seg=12).done('prn_x_led', 'btn_green', P)

    # 底座頂面中央的金屬蓋板（導軌與皮帶裝在上面）
    Shape(PRN).box((-0.105, -BASE_HY + 0.008, BASE_H - 0.001), (0.105, BASE_HY - 0.008, BASE_H + 0.0012), bevel=0) \
        .done('prn_x_base_deck', 'alu_dark', P)

    # 底座兩側的散熱槽（前半段，避開立柱腳座）
    s = Shape(PRN)
    for sx in (-1, 1):
        for k in range(8):
            y = -0.215 + k * 0.011
            s.boxc((sx * BASE_HX, y, 0.031), (0.0016, 0.004, 0.028), bevel=0)
    s.done('prn_x_base_vents', 'plastic_black', P)

    # 底座背面：電源插座與開關
    yb = BASE_HY
    Shape(PRN).box((0.135, yb - 0.002, 0.014), (0.185, yb + 0.0015, 0.046), bevel=0.001, seg=1) \
        .done('prn_x_power_inlet', 'plastic_black', P)
    Shape(PRN).box((0.198, yb - 0.002, 0.020), (0.218, yb + 0.003, 0.040), bevel=0.001, seg=1) \
        .done('prn_x_power_switch', 'accent_red', P)

    # ── 正面右側的螢幕座：側面輪廓是一個斜面朝上的楔形 ──
    # 輪廓點是 (y, z)；斜面從 (−0.322, 0.010) 到 (−0.288, 0.056)
    lo_pt, hi_pt = Vector((-0.322, 0.010)), Vector((-0.288, 0.056))
    Shape(PRN).prism([(-0.268, 0.002), (-0.316, 0.002), tuple(lo_pt), tuple(hi_pt), (-0.268, 0.056)],
                     'X', 0.085, 0.245, bevel=0.002).done('prn_x_screen_housing', 'printer_body', P)
    slope = (hi_pt - lo_pt).normalized()                # 沿斜面往上的方向 (y, z)
    normal = Vector((-slope.y, slope.x))                # 斜面朝外的法線 (y, z)
    mid = (lo_pt + hi_pt) / 2

    def on_slope(x, along, lift):
        """斜面上的點：x、沿斜面往上 along、離開斜面 lift。"""
        p = mid + slope * along + normal * lift
        return (x, p.x, p.y)

    def slope_quad(xc, w, h, lift):
        return [on_slope(xc - w / 2, -h / 2, lift), on_slope(xc + w / 2, -h / 2, lift),
                on_slope(xc + w / 2, h / 2, lift), on_slope(xc - w / 2, h / 2, lift)]

    s = Shape(PRN)
    s.sheet(slope_quad(0.143, 0.090, 0.046, 0.0004))
    s.done('prn_x_screen_bezel', 'plastic_black', P)                            # 螢幕黑框
    plane_uv('prn_screen', slope_quad(0.143, 0.080, 0.038, 0.0009), 'screen_glow', P, PRN)   # 小螢幕
    Shape(PRN).cyl(on_slope(0.215, 0, 0), on_slope(0.215, 0, 0.011), 0.0095, bevel=0.0012) \
        .done('prn_x_knob', 'printer_accent', P)                                # 旋鈕

    # ── 熱床導軌（兩支圓桿）與固定座 ──
    s = Shape(PRN)
    for x in (-RAIL_X, RAIL_X):
        s.cyl((x, -0.255, RAIL_Z), (x, 0.255, RAIL_Z), RAIL_R)
    s.done('prn_y_rails', 'steel_chrome', P)
    s = Shape(PRN)
    for x in (-RAIL_X, RAIL_X):
        for y in (-0.253, 0.253):
            s.boxc((x, y, 0.072), (0.028, 0.020, 0.028), bevel=0.002)
    s.done('prn_x_y_rail_mounts', 'printer_body', P)

    # ── 熱床的馬達、皮帶輪、皮帶（沿 Y）──
    body, caps = Shape(PRN), Shape(PRN)
    stepper(body, caps, (0.028, 0.250, 0.077), (0.040, 0.036, 0.038), 'X')
    body.done('prn_x_y_motor', 'plastic_black', P)
    caps.done('prn_x_y_motor_caps', 'alu_anodized', P)
    s = Shape(PRN)
    for y in (-0.25, 0.25):
        s.cyl((-0.005, y, 0.076), (0.008 if y > 0 else 0.005, y, 0.076), 0.008)
    s.done('prn_x_y_pulleys', 'alu_anodized', P)
    s = Shape(PRN)
    for x in (-0.0095, 0.0095):
        s.boxc((x, -0.251, 0.074), (0.005, 0.030, 0.032), bevel=0.0015)
    s.done('prn_x_y_idler', 'printer_body', P)                                  # 前端惰輪座
    s = Shape(PRN)
    for z in (0.068, 0.084):
        s.boxc((0, 0, z), (0.006, 0.50, 0.0012), bevel=0)
    s.done('prn_x_y_belt', 'rubber_black', P)

    # ── 兩支立柱（鋁擠型）與立柱腳座 ──
    s = Shape(PRN)
    for x in (-UPR_X, UPR_X):
        s.extrusion('Z', UPR_Z[0], UPR_Z[1], (x, FRAME_Y))
    s.done('prn_uprights', 'alu_anodized', P)
    s = Shape(PRN)
    for sx in (-1, 1):
        s.boxc((sx * 0.2795, 0.052, 0.031), (0.043, 0.128, 0.062), bevel=0.003)  # 貼在底座兩側、托住立柱與 Z 馬達
    s.done('prn_x_upright_feet', 'printer_body', P)

    # ── 頂部橫桿與轉角接頭 ──
    Shape(PRN).extrusion('X', -TOP_HX, TOP_HX, (FRAME_Y, TOP_Z)).done('prn_topbar', 'alu_anodized', P)
    s = Shape(PRN)
    for sx in (-1, 1):
        s.boxc((sx * UPR_X, FRAME_Y, 0.5505), (0.052, 0.052, 0.071), bevel=0.003)
    s.done('prn_x_top_corners', 'printer_body', P)
    s = Shape(PRN)
    for sx in (-1, 1):
        for z in (0.530, 0.571):
            s.cyl((sx * UPR_X, FRAME_Y - 0.0275, z), (sx * UPR_X, FRAME_Y - 0.024, z), 0.0032, seg=12)  # 轉角接頭正面的螺絲
    s.done('prn_x_top_bolts', 'steel_chrome', P)

    # ── Z 軸：馬達、聯軸器、螺桿、頂端軸承座（在立柱後方）──
    zs_y = y_back + 0.028                               # 螺桿的 Y
    motors, caps, couplers, screws, tops = Shape(PRN), Shape(PRN), Shape(PRN), Shape(PRN), Shape(PRN)
    for sx in (-1, 1):
        x = sx * UPR_X
        stepper(motors, caps, (x, zs_y, 0.081), (0.040, 0.040, 0.038), 'Z')
        couplers.cyl((x, zs_y, 0.100), (x, zs_y, 0.120), 0.008)
        screws.cyl((x, zs_y, 0.118), (x, zs_y, 0.548), 0.004)
        tops.boxc((x, zs_y - 0.003, 0.549), (0.036, 0.038, 0.014), bevel=0.002)
    motors.done('prn_x_z_motors', 'plastic_black', P)
    caps.done('prn_x_z_motor_caps', 'alu_anodized', P)
    couplers.done('prn_x_z_couplers', 'alu_anodized', P)
    screws.done('prn_x_z_screws', 'steel_chrome', P)
    tops.done('prn_x_z_top_brackets', 'printer_body', P)

    # ── 線軸架：夾在頂桿上的座＋一支立臂＋橫軸 ──
    cx, cy, cz = SPOOL_C
    arm_x = cx - 0.053
    s = Shape(PRN)
    s.box((arm_x - 0.032, y_front - 0.008, TOP_Z + hp - 0.006), (arm_x + 0.032, y_back + 0.008, TOP_Z + hp + 0.012))  # 夾座
    s.box((arm_x - 0.005, y_front - 0.002, TOP_Z + hp), (arm_x + 0.005, y_back + 0.002, cz))                          # 立臂
    s.cyl((arm_x - 0.005, cy, cz), (arm_x + 0.005, cy, cz), 0.024, bevel=0.001)                                       # 立臂頂端圓座
    s.cyl((arm_x, cy, cz), (cx + SPOOL_HW + 0.002, cy, cz), SPOOL_HUB_R - 0.0006)                                     # 穿過線軸的橫軸
    s.cyl((cx + SPOOL_HW + 0.002, cy, cz), (cx + SPOOL_HW + 0.008, cy, cz), SPOOL_HUB_R + 0.007, bevel=0.0015)        # 擋片
    s.done('prn_spool_holder', 'printer_body', P)

    # ── 線軸：兩片有輻條的側板＋中心筒 ──
    hub_out = SPOOL_HUB_R + 0.020                       # 中心筒外徑（線材從這裡開始捲）
    s = Shape(PRN)
    for sx in (-1, 1):
        xa, xb = sorted((cx + sx * (SPOOL_HW - 0.004), cx + sx * SPOOL_HW))
        s.ring((xa, cy, cz), (xb, cy, cz), SPOOL_R, SPOOL_R - 0.014)            # 外圈
        s.ring((xa, cy, cz), (xb, cy, cz), hub_out, SPOOL_HUB_R, seg=24)        # 內圈
        r0, r1 = hub_out - 0.002, SPOOL_R - 0.012                               # 輻條兩端（稍微插進內外圈）
        for k in range(6):
            ang = k * pi / 3 + pi / 6
            rm = (r0 + r1) / 2
            s.boxc(((xa + xb) / 2, cy + rm * cos(ang), cz + rm * sin(ang)), (xb - xa, r1 - r0, 0.014),
                   bevel=0, rot=(ang, 0, 0))
    s.ring((cx - SPOOL_HW + 0.004, cy, cz), (cx + SPOOL_HW - 0.004, cy, cz), hub_out, SPOOL_HUB_R, seg=24)
    s.done('prn_spool', 'plastic_black', P)

    # ── 捲在線軸上的線材 ──
    fw = SPOOL_HW - 0.0045
    Shape(PRN).ring((cx - fw, cy, cz), (cx + fw, cy, cz), FILAMENT_R, hub_out - 0.001) \
        .done('prn_filament', 'stencil_plastic', P)

    # ── 導線座（頂桿前方）與從線軸垂下來的一小段線材 ──
    fy = cy - FILAMENT_R                                # 線材離開線軸的位置（線軸正前方）
    s = Shape(PRN)
    s.box((cx - 0.008, fy - 0.010, TOP_Z - 0.006), (cx + 0.008, y_front + 0.002, TOP_Z + 0.006), bevel=0.002)   # 支臂
    s.box((cx - 0.012, fy - 0.014, TOP_Z - 0.002), (cx + 0.012, fy + 0.014, TOP_Z + 0.032), bevel=0.003)        # 導線盒
    s.done('prn_x_filament_guide', 'printer_body', P)
    Shape(PRN).cyl((cx, fy, TOP_Z + 0.030), (cx, fy, cz), 0.0009, seg=12).done('prn_x_filament_strand', 'stencil_plastic', P)


# ════════════════════════════════════════════════════════════════════
# 8. 熱床（掛在 prn_bed；網頁沿 Y 移動 ±0.13）
#    以下座標相對 prn_bed：z = 0 是熱床頂面，往下是負值。
# ════════════════════════════════════════════════════════════════════
def build_bed():
    use_collection('printer')
    B = 'prn_bed'
    F = PRN + Vector((0, 0, BED_Z))                     # prn_bed 的世界座標
    empty(B, F, 'printer_root')
    hb = BED_SIZE / 2
    z_plate = -PLATE_T                                  # 熱床板底面
    z_heater = z_plate - HEATER_T                       # 加熱板底面
    z_car_top = z_heater - 0.010                        # 滑座板頂面（中間隔著調平柱）
    z_car_bot = z_car_top - 0.006

    # 熱床板：頂面在 z = 0
    Shape(F).box((-hb, -hb, z_plate), (hb, hb, 0), bevel=0.0008, seg=1).done('prn_bed_plate', 'pei_plate', B)
    # 熱床板前緣的小把手（彈性鋼板常見的拉片）
    Shape(F).box((-0.030, -hb - 0.010, z_plate + 0.0015), (0.030, -hb + 0.002, -0.0003), bevel=0.0004, seg=1) \
        .done('prn_x_bed_tab', 'pei_plate', B)
    # 加熱板（比熱床板小一圈）
    Shape(F).box((-hb + 0.002, -hb + 0.002, z_heater), (hb - 0.002, hb - 0.002, z_plate), bevel=0.001, seg=1) \
        .done('prn_x_bed_heater', 'alu_dark', B)
    # 加熱板下的接線盒
    Shape(F).box((-0.060, 0.133, z_heater - 0.010), (-0.030, 0.153, z_heater), bevel=0.002, seg=1) \
        .done('prn_x_bed_connector', 'plastic_black', B)

    # 四支調平柱與下方的調平旋鈕
    posts, knobs = Shape(F), Shape(F)
    for x in (-0.100, 0.100):
        for y in (-0.085, 0.085):
            posts.cyl((x, y, z_car_top), (x, y, z_heater), 0.004)
            knobs.cyl((x, y, z_car_bot - 0.008), (x, y, z_car_bot - 0.0005), 0.012, bevel=0.001)
    posts.done('prn_x_bed_posts', 'steel_chrome', B)
    knobs.done('prn_x_bed_knobs', 'printer_accent', B)

    # 滑座板
    Shape(F).box((-0.115, -0.098, z_car_bot), (0.115, 0.098, z_car_top), bevel=0.0015, seg=1) \
        .done('prn_x_bed_carriage', 'printer_body', B)
    # 四個套在導軌上的軸承座
    s = Shape(F)
    for x in (-RAIL_X, RAIL_X):
        for y in (-0.060, 0.060):
            s.box((x - 0.013, y - 0.020, RAIL_Z - BED_Z - 0.015), (x + 0.013, y + 0.020, z_car_bot), bevel=0.002)
    s.done('prn_x_bed_bearings', 'alu_anodized', B)
    # 皮帶夾
    Shape(F).box((-0.008, -0.012, z_car_bot - 0.007), (0.008, 0.012, z_car_bot), bevel=0.0015, seg=1) \
        .done('prn_x_bed_belt_clamp', 'plastic_black', B)


# ════════════════════════════════════════════════════════════════════
# 9. 龍門與噴頭
#    prn_gantry（網頁沿上下軸移動 0～+0.15）→ X 橫樑、兩端滑座、X 馬達、prn_head
#    prn_head（網頁沿 X 移動 ±0.13）→ 噴頭外殼、風扇、加熱塊、prn_nozzle
#    座標相對 printer_root，建模姿態＝噴嘴貼著第 1 層、噴頭在正中央。
# ════════════════════════════════════════════════════════════════════
def build_gantry():
    use_collection('printer')
    G, H = 'prn_gantry', 'prn_head'
    empty(G, PRN, 'printer_root')
    empty(H, PRN, G)
    hp = PROFILE / 2
    y_front, y_back = FRAME_Y - hp, FRAME_Y + hp
    zb = XBEAM_Z                                        # 橫樑中心高

    # ── X 橫樑：兩端穿進滑座裡 ──
    Shape(PRN).extrusion('X', -XBEAM_HX, XBEAM_HX, (FRAME_Y, zb)).done('prn_xbeam', 'alu_anodized', G)

    # ── 兩端的立柱滑座：包住立柱的外殼＋後面的螺帽座 ──
    s = Shape(PRN)
    for sx in (-1, 1):
        x = sx * UPR_X
        s.boxc((x, FRAME_Y, zb), (0.064, 0.068, 0.104), bevel=0.004)
        s.boxc((x, y_back + 0.028, zb), (0.032, 0.032, 0.032), bevel=0.003)
    s.done('prn_x_xbeam_sliders', 'printer_body', G)
    s = Shape(PRN)
    for sx in (-1, 1):
        for dx in (-0.019, 0.019):
            for dz in (-0.040, 0.040):
                x, z = sx * UPR_X + dx, zb + dz
                s.cyl((x, FRAME_Y - 0.0355, z), (x, FRAME_Y - 0.032, z), 0.0032, seg=12)               # 滑座正面的螺絲
    s.done('prn_x_slider_bolts', 'steel_chrome', G)

    # ── X 馬達（左端滑座前面）與橫樑頂面溝槽裡的皮帶 ──
    body, caps = Shape(PRN), Shape(PRN)
    stepper(body, caps, (-0.285, y_front - 0.035, zb), (0.042, 0.042, 0.042), 'Y')
    body.done('prn_x_x_motor', 'plastic_black', G)
    caps.done('prn_x_x_motor_caps', 'alu_anodized', G)
    Shape(PRN).box((-0.250, FRAME_Y - 0.003, zb + hp - 0.0015), (0.250, FRAME_Y + 0.003, zb + hp + 0.0008), bevel=0) \
        .done('prn_x_x_belt', 'rubber_black', G)

    # ── 噴頭滑座：套在橫樑上的套筒 ──
    Shape(PRN).box((-0.038, y_front - 0.010, zb - 0.030), (0.038, y_back + 0.010, zb + 0.030), bevel=0.004) \
        .done('prn_x_head_carriage', 'printer_body', H)

    # ── 噴頭外殼：正面輪廓上寬下窄，往 Y 擠出；背面埋進滑座 4 mm ──
    outline = [(-0.035, 0.235), (0.035, 0.235), (0.035, 0.163), (0.021, 0.135), (-0.021, 0.135), (-0.035, 0.163)]
    body_front = -0.036
    Shape(PRN).prism(outline, 'Y', body_front, 0.016, bevel=0.004).done('prn_head_body', 'printer_accent', H)

    # ── 正面散熱風扇：方框＋圓框（風扇罩）──
    fx, fz, fr = 0.0, 0.198, 0.022                      # 風扇中心與半邊長
    fy0, fy1 = body_front - 0.010, body_front           # 風扇罩前後面
    s = Shape(PRN)
    for dz in (-1, 1):
        s.boxc((fx, (fy0 + fy1) / 2, fz + dz * (fr - 0.002)), (2 * fr, fy1 - fy0, 0.004), bevel=0.001, seg=1)
    for dx in (-1, 1):
        s.boxc((fx + dx * (fr - 0.002), (fy0 + fy1) / 2, fz), (0.004, fy1 - fy0, 2 * fr), bevel=0.001, seg=1)
    s.box((fx - fr + 0.002, fy1 - 0.002, fz - fr + 0.002), (fx + fr - 0.002, fy1 + 0.0005, fz + fr - 0.002), bevel=0)
    s.ring((fx, fy0, fz), (fx, fy1 - 0.002, fz), 0.0195, 0.0175, seg=24)
    s.done('prn_x_head_fan', 'plastic_black', H)
    # 扇葉與輪轂
    s = Shape(PRN)
    s.cyl((fx, fy0 + 0.001, fz), (fx, fy1 - 0.002, fz), 0.0065)
    for k in range(7):
        ang = k * 2 * pi / 7
        rot = Matrix.Rotation(ang, 4, 'Y') @ Matrix.Rotation(radians(35), 4, 'X')
        s.boxc((fx + 0.0115 * cos(ang), fy0 + 0.0045, fz - 0.0115 * sin(ang)), (0.0105, 0.0008, 0.0070), bevel=0, rot=rot)
    s.done('prn_x_head_fan_rotor', 'paint_grey', H)

    # ── 右側的渦輪風扇與吹向噴嘴的風道 ──
    s = Shape(PRN)
    s.cyl((0.036, -0.012, 0.185), (0.048, -0.012, 0.185), 0.019, bevel=0.0012)
    s.box((0.036, -0.024, 0.136), (0.047, -0.002, 0.176), bevel=0.002, seg=1)
    s.prism([(0.047, 0.142), (0.047, 0.128), (0.020, 0.1165), (0.0135, 0.1165), (0.0135, 0.121), (0.031, 0.142)],
            'Y', -0.024, -0.002)
    s.done('prn_x_head_duct', 'plastic_black', H)

    # ── 加熱塊與喉管 ──
    s = Shape(PRN)
    s.box((-0.011, -0.008, 0.117), (0.011, 0.010, 0.129), bevel=0.001, seg=1)
    s.cyl((0, 0, 0.129), (0, 0, 0.137), 0.004)
    s.done('prn_x_hotend', 'alu_anodized', H)

    # ── 黃銅噴嘴：原點在尖端 ──
    tip = NOZZLE_Z
    s = Shape(PRN)
    s.cyl((0, 0, tip), (0, 0, tip + 0.0040), 0.0006, 0.0040, seg=24)            # 錐形尖端
    s.cyl((0, 0, tip + 0.0040), (0, 0, 0.117), 0.0055, seg=6)                    # 六角鎖緊面，頂到加熱塊底面
    s.done('prn_nozzle', 'brass', H, origin=(0, 0, tip))

    # ── 噴頭頂端的進料接頭與一小段導管 ──
    Shape(PRN).cyl((0, -0.010, 0.234), (0, -0.010, 0.243), 0.005).done('prn_x_head_fitting', 'brass', H)
    Shape(PRN).cyl((0, -0.010, 0.243), (0, -0.010, 0.275), 0.002, seg=12).done('prn_x_head_tube', 'btn_white', H)


# ════════════════════════════════════════════════════════════════════
# 10. 模板（掛在 prn_bed，座標相對 prn_bed；SPEC 4.3）
#     四個零件由下往上疊：第 1 層 0.0002 → 網布 0.0003 → 第 2 層 0.0004 → 邊框
# ════════════════════════════════════════════════════════════════════
def build_stencil():
    use_collection('stencil')
    B, U = 'prn_bed', 'stencil_unit'
    F = PRN + Vector((0, 0, BED_Z))
    empty(U, F, B)

    plane_up('su_layer1', (0, 0, Z_LAYER1), ST_W, ST_L, 'stencil_plastic', U, F)
    plane_up('su_mesh', (0, 0, Z_MESH), ST_W, ST_L, 'mesh_cloth', U, F)
    plane_up('su_layer2', (0, 0, Z_LAYER2), ST_W, ST_L, 'stencil_plastic', U, F)

    # 邊框：原點在底面中心，網格從原點往上長（網頁用上下軸縮放讓它從 0 長高）
    ho = (ST_W / 2, ST_L / 2)
    hi = (ST_W / 2 - RIM_W, ST_L / 2 - RIM_W)
    corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    verts = []
    for z in (0.0, RIM_H):
        verts += [(sx * ho[0], sy * ho[1], z) for sx, sy in corners]            # 0–3／8–11：外圈
        verts += [(sx * hi[0], sy * hi[1], z) for sx, sy in corners]            # 4–7／12–15：內圈
    faces = []
    for i in range(4):
        j = (i + 1) % 4
        faces.append((8 + i, 8 + j, 12 + j, 12 + i))    # 頂面
        faces.append((j, i, 4 + i, 4 + j))              # 底面
        faces.append((i, j, 8 + j, 8 + i))              # 外側
        faces.append((4 + j, 4 + i, 12 + i, 12 + j))    # 內側
    me = bpy.data.meshes.new('m_su_rim')
    me.from_pydata(verts, [], faces)
    me.materials.append(MAT['stencil_plastic'])
    me.update()
    add_object('su_rim', me, F + Vector((0, 0, Z_LAYER2)), U)

    # 修剪前鋪滿熱床的網布
    plane_up('su_mesh_excess', (0, 0, Z_EXCESS), EXCESS_SIZE, EXCESS_SIZE, 'mesh_cloth', B, F)

    # 耐熱膠帶：左側 tape_1（後）、tape_2（前）；右側 tape_3（後）、tape_4（前）
    n = 1
    for sx in (-1, 1):
        for sy in (1, -1):
            plane_up('tape_%d' % n, (sx * TAPE_X, sy * TAPE_Y, Z_TAPE), TAPE_W, TAPE_L, 'tape_blue', B, F)
            n += 1


# ════════════════════════════════════════════════════════════════════
# 11. 匯出
# ════════════════════════════════════════════════════════════════════
def export():
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_yup=True)
    bpy.context.preferences.filepaths.save_version = 0      # 不要另外產生 .blend1 備份
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, check_existing=False, compress=True)


# ════════════════════════════════════════════════════════════════════
# 12. 自我檢查：讀回 GLB，對照規格
#     glTF 座標 (gx, gy, gz) ＝ Blender (bx, bz, −by)，所以 Blender ＝ (gx, −gz, gy)
# ════════════════════════════════════════════════════════════════════
# 規格列出的名稱 → 父物件（None＝最上層）
SPEC_NODES = {
    'bench_top': None, 'bench_legs': None, 'bench_anchor': None,
    'laptop_base': None, 'laptop_lid': 'laptop_base', 'laptop_screen': 'laptop_lid',
    'prop_mesh_roll': None, 'prop_tape': None,
    'printer_root': None,
    'prn_base': 'printer_root', 'prn_y_rails': 'printer_root', 'prn_screen': 'printer_root',
    'prn_uprights': 'printer_root', 'prn_topbar': 'printer_root',
    'prn_spool_holder': 'printer_root', 'prn_spool': 'printer_root', 'prn_filament': 'printer_root',
    'prn_bed': 'printer_root', 'prn_bed_plate': 'prn_bed',
    'prn_gantry': 'printer_root', 'prn_xbeam': 'prn_gantry', 'prn_head': 'prn_gantry',
    'prn_head_body': 'prn_head', 'prn_nozzle': 'prn_head',
    'stencil_unit': 'prn_bed', 'su_layer1': 'stencil_unit', 'su_mesh': 'stencil_unit',
    'su_layer2': 'stencil_unit', 'su_rim': 'stencil_unit', 'su_mesh_excess': 'prn_bed',
    'tape_1': 'prn_bed', 'tape_2': 'prn_bed', 'tape_3': 'prn_bed', 'tape_4': 'prn_bed',
}
SPEC_EMPTIES = ('printer_root', 'prn_bed', 'prn_gantry', 'prn_head', 'stencil_unit', 'bench_anchor')
# 需要 UV 的平面（法線 +Z）
SPEC_UV_PLANES = ('su_layer1', 'su_mesh', 'su_layer2', 'su_mesh_excess', 'tape_1', 'tape_2', 'tape_3', 'tape_4')
# 本來就該互相穿過或貼在一起的零件（行程檢查時略過）
TOUCH_OK = {
    frozenset(('prn_x_bed_bearings', 'prn_y_rails')),           # 軸承座套在導軌上
    frozenset(('prn_x_bed_belt_clamp', 'prn_x_y_belt')),        # 皮帶夾夾著皮帶
    frozenset(('prn_xbeam', 'prn_uprights')),                   # 橫樑兩端在滑座裡穿過立柱的位置
    frozenset(('prn_x_xbeam_sliders', 'prn_uprights')),         # 滑座包住立柱
    frozenset(('prn_x_xbeam_sliders', 'prn_x_z_screws')),       # 螺桿穿過螺帽座
    frozenset(('prn_x_head_carriage', 'prn_xbeam')),            # 噴頭滑座套在橫樑上
    frozenset(('prn_x_head_carriage', 'prn_x_x_belt')),         # 皮帶穿過噴頭滑座
}


def read_glb(path):
    with open(path, 'rb') as f:
        data = f.read()
    magic, _version, length = struct.unpack_from('<4sII', data, 0)
    assert magic == b'glTF', '不是 GLB 檔'
    off, js, binary = 12, None, b''
    while off < length:
        clen, ctype = struct.unpack_from('<I4s', data, off)
        chunk = data[off + 8: off + 8 + clen]
        off += 8 + clen
        if ctype == b'JSON':
            js = json.loads(chunk.decode('utf-8'))
        elif ctype == b'BIN\x00':
            binary = chunk
    return js, binary, len(data)


def check_glb(path):
    js, binary, size = read_glb(path)
    nodes = js['nodes']
    index = {n['name']: i for i, n in enumerate(nodes)}
    parent = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}
    problems = []

    def bad(msg):
        problems.append(msg)

    # ── 世界矩陣（glTF 座標）──
    def local_matrix(n):
        if 'matrix' in n:
            m = n['matrix']
            return Matrix([m[r::4] for r in range(4)])
        q = n.get('rotation', (0, 0, 0, 1))
        return Matrix.LocRotScale(Vector(n.get('translation', (0, 0, 0))),
                                  Quaternion((q[3], q[0], q[1], q[2])), Vector(n.get('scale', (1, 1, 1))))

    world = {}

    def world_matrix(i):
        if i not in world:
            m = local_matrix(nodes[i])
            world[i] = world_matrix(parent[i]) @ m if i in parent else m
        return world[i]

    def to_blender(v):
        return Vector((v[0], -v[2], v[1]))

    def world_pos(name):
        return to_blender(world_matrix(index[name]).translation)

    def accessor_data(ai):
        """讀出一個 accessor 的全部資料（每筆是一個 tuple）。"""
        acc = js['accessors'][ai]
        view = js['bufferViews'][acc['bufferView']]
        ncomp = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[acc['type']]
        code, width = {5121: ('B', 1), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}[acc['componentType']]
        start = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
        stride = view.get('byteStride', width * ncomp)
        return [struct.unpack_from('<%d%s' % (ncomp, code), binary, start + k * stride) for k in range(acc['count'])]

    def prim(name):
        return js['meshes'][nodes[index[name]]['mesh']]['primitives'][0]

    def bbox(name):
        """世界座標的包圍盒（Blender 座標）：(最小, 最大)。"""
        acc = js['accessors'][prim(name)['attributes']['POSITION']]
        lo, hi = acc['min'], acc['max']
        m = world_matrix(index[name])
        pts = [to_blender(m @ Vector((x, y, z))) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        return (Vector([min(p[k] for p in pts) for k in range(3)]), Vector([max(p[k] for p in pts) for k in range(3)]))

    def fmt(v, nd=4):
        return '(' + ', '.join('%.*f' % (nd, c) for c in v) + ')'

    def near(a, b, tol=2e-5):
        return all(abs(x - y) <= tol for x, y in zip(a, b))

    # ── 12-1 名稱與父子關係 ──
    for name, want in SPEC_NODES.items():
        if name not in index:
            bad('缺少節點 %s' % name)
            continue
        got = nodes[parent[index[name]]]['name'] if index[name] in parent else None
        if got != want:
            bad('%s 的父物件是 %s，應該是 %s' % (name, got, want))
    if problems:
        return report(problems)
    for name in SPEC_EMPTIES:
        n = nodes[index[name]]
        if 'mesh' in n:
            bad('%s 應該是空物件' % name)
        if not near(n.get('rotation', (0, 0, 0, 1)), (0, 0, 0, 1)) or not near(n.get('scale', (1, 1, 1)), (1, 1, 1)):
            bad('%s 的旋轉或縮放不是預設值' % name)
    tris = 0
    for n in nodes:
        if 'mesh' in n:
            prims = js['meshes'][n['mesh']]['primitives']
            if len(prims) != 1:
                bad('%s 有 %d 個材質區塊，應該只有 1 個' % (n['name'], len(prims)))
            tris += sum(js['accessors'][p['indices']]['count'] // 3 for p in prims)
        if not (n['name'] in SPEC_NODES or n['name'].startswith(('prn_x_', 'bench_x_'))):
            bad('名稱不合規則：%s' % n['name'])

    # ── 12-2 關鍵節點的世界座標 ──
    # 這一段的數字直接抄自 SPEC.md（不用上面的常數），常數改錯了才抓得到
    spec_root = Vector((-1.60, 0.0, 0.75))

    def rel(x, y, z):
        return spec_root + Vector((x, y, z))
    expect_pos = [
        ('printer_root', spec_root),
        ('prn_bed', rel(0, 0, 0.110)),
        ('prn_gantry', spec_root),
        ('prn_head', spec_root),
        ('prn_nozzle', rel(0, 0, 0.1102)),
        ('stencil_unit', rel(0, 0, 0.110)),
        ('su_layer1', rel(0, 0, 0.1102)),
        ('su_mesh', rel(0, 0, 0.1103)),
        ('su_layer2', rel(0, 0, 0.1104)),
        ('su_rim', rel(0, 0, 0.1104)),
        ('su_mesh_excess', rel(0, 0, 0.11028)),
        ('tape_1', rel(-0.143, 0.075, 0.1105)),
        ('tape_2', rel(-0.143, -0.075, 0.1105)),
        ('tape_3', rel(0.143, 0.075, 0.1105)),
        ('tape_4', rel(0.143, -0.075, 0.1105)),
        ('bench_anchor', Vector((-1.13, -0.04, 0.751))),
    ]
    print('\n── 節點原點的世界座標（Blender 座標）──')
    print('%-16s %-30s %-30s' % ('節點', '實際', '規格'))
    for name, want in expect_pos:
        got = world_pos(name)
        ok = near(got, want)
        print('%-16s %-30s %-30s %s' % (name, fmt(got, 5), fmt(want, 5), '✓' if ok else '✗'))
        if not ok:
            bad('%s 的世界座標 %s 和規格 %s 不同' % (name, fmt(got, 5), fmt(want, 5)))
    for name in ('laptop_base', 'laptop_lid', 'laptop_screen', 'prop_mesh_roll', 'prop_tape', 'prn_bed_plate', 'prn_head_body'):
        print('%-16s %-30s %s' % (name, fmt(world_pos(name), 4), '（原點在幾何中心，僅列出）'))

    # ── 12-3 包圍盒對照規格的範圍 ──
    def rng(lo, hi):
        return (spec_root + Vector(lo), spec_root + Vector(hi))
    expect_box = [
        ('bench_top', (Vector((-2.35, -0.36, 0.71)), Vector((-0.95, 0.36, 0.75)))),
        ('prn_base', rng((-0.26, -0.27, 0), (0.26, 0.27, 0.06))),
        ('prn_uprights', rng((-0.295, 0.02, 0.06), (0.295, 0.06, 0.56))),
        ('prn_topbar', rng((-0.295, 0.02, 0.54), (0.295, 0.06, 0.58))),
        ('prn_xbeam', rng((-0.30, 0.02, 0.20), (0.30, 0.06, 0.24))),
        ('prn_bed_plate', rng((-0.155, -0.155, 0.107), (0.155, 0.155, 0.110))),
        ('su_layer1', rng((-0.13, -0.14, 0.1102), (0.13, 0.14, 0.1102))),
        ('su_mesh', rng((-0.13, -0.14, 0.1103), (0.13, 0.14, 0.1103))),
        ('su_layer2', rng((-0.13, -0.14, 0.1104), (0.13, 0.14, 0.1104))),
        ('su_rim', rng((-0.13, -0.14, 0.1104), (0.13, 0.14, 0.1140))),
        ('su_mesh_excess', rng((-0.15, -0.15, 0.11028), (0.15, 0.15, 0.11028))),
        ('tape_1', rng((-0.153, 0.025, 0.1105), (-0.133, 0.125, 0.1105))),
        ('tape_4', rng((0.133, -0.125, 0.1105), (0.153, -0.025, 0.1105))),
    ]
    print('\n── 包圍盒（Blender 世界座標）──')
    for name, (lo, hi) in expect_box:
        glo, ghi = bbox(name)
        ok = near(glo, lo) and near(ghi, hi)
        print('%-15s %s ～ %s %s' % (name, fmt(glo), fmt(ghi), '✓' if ok else '✗ 規格 %s ～ %s' % (fmt(lo), fmt(hi))))
        if not ok:
            bad('%s 的範圍和規格不同' % name)
    for name in ('bench_legs', 'laptop_base', 'laptop_lid', 'laptop_screen', 'prn_head_body', 'prn_nozzle',
                 'prn_spool', 'prn_screen', 'prop_mesh_roll', 'prop_tape'):
        glo, ghi = bbox(name)
        print('%-15s %s ～ %s' % (name, fmt(glo), fmt(ghi)))
    if abs(bbox('bench_top')[1].z - 0.750) > 1e-5:
        bad('bench_top 頂面不是 z = 0.750')
    if abs(bbox('prn_nozzle')[0].z - world_pos('prn_nozzle').z) > 1e-5:
        bad('prn_nozzle 的原點不在噴嘴尖端')
    acc = js['accessors'][prim('su_rim')['attributes']['POSITION']]
    if abs(acc['min'][1]) > 1e-6 or abs(acc['max'][1] - 0.0036) > 1e-6:     # glTF 的 Y ＝ Blender 的 Z
        bad('su_rim 的網格不是從原點往上長：區域 z 範圍 %.5f～%.5f' % (acc['min'][1], acc['max'][1]))

    # ── 12-4 UV ──
    def uv_check(name, right, up):
        """right／up：這個平面「u 增加」「v 增加」應該對應的世界方向（Blender 座標）。"""
        p = prim(name)
        if 'TEXCOORD_0' not in p['attributes']:
            return bad('%s 沒有 UV' % name)
        m = world_matrix(index[name])
        pos = [to_blender(m @ Vector(v)) for v in accessor_data(p['attributes']['POSITION'])]
        uvs = [(u, 1.0 - v) for u, v in accessor_data(p['attributes']['TEXCOORD_0'])]     # glTF 的 v 朝下
        ax = [q.dot(right) for q in pos]
        ay = [q.dot(up) for q in pos]
        for (u, v), a, b in zip(uvs, ax, ay):
            eu = (a - min(ax)) / (max(ax) - min(ax))
            ev = (b - min(ay)) / (max(ay) - min(ay))
            if abs(u - eu) > 1e-3 or abs(v - ev) > 1e-3:
                return bad('%s 的 UV 方向不對：(%.2f, %.2f) 應為 (%.2f, %.2f)' % (name, u, v, eu, ev))
        normals = [to_blender(m.to_3x3() @ Vector(v)) for v in accessor_data(p['attributes']['NORMAL'])]
        facing = right.cross(up)
        if any(nrm.normalized().dot(facing) < 0.99 for nrm in normals):
            bad('%s 的法線方向不對' % name)

    X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
    for name in SPEC_UV_PLANES:
        uv_check(name, X, Y)
    # 筆電螢幕：以看螢幕的人為準（沿螢幕面的「右」與「上」）
    yaw, tilt = radians(LAPTOP_YAW), radians(LID_OPEN - 90.0)
    scr_right = Vector((cos(yaw), sin(yaw), 0))
    scr_back = Vector((-sin(yaw), cos(yaw), 0))
    uv_check('laptop_screen', scr_right, scr_back * sin(tilt) + Z * cos(tilt))
    if not any('laptop_screen' in p for p in problems):
        facing = scr_right.cross(scr_back * sin(tilt) + Z * cos(tilt))
        print('\nlaptop_screen：畫面朝向 %s（朝操作者、略偏列印機、略朝上）；UV 以看螢幕的人為準 ✓' % fmt(facing, 3))

    # ── 12-5 行程內有沒有互撞（用包圍盒粗略檢查）──
    def group_of(i):
        """節點屬於哪一組會動的零件。"""
        groups = {'prn_head': 'head', 'prn_gantry': 'gantry', 'prn_bed': 'bed'}
        while True:
            if nodes[i]['name'] in groups:
                return groups[nodes[i]['name']]
            if i not in parent:
                return 'static'
            i = parent[i]

    def islands(name):
        """把一個物件拆成一塊一塊相連的幾何，回傳每一塊的世界包圍盒。
        一個物件常常含左右兩件（例如兩支立柱），整個物件的包圍盒太粗，所以要拆開算。"""
        p = prim(name)
        m = world_matrix(index[name])
        pos = [to_blender(m @ Vector(v)) for v in accessor_data(p['attributes']['POSITION'])]
        weld = {}                                   # 同一個位置的頂點視為同一點（glTF 會依法線拆開頂點）
        root = []
        for k, q in enumerate(pos):
            root.append(weld.setdefault((round(q.x, 5), round(q.y, 5), round(q.z, 5)), k))

        def find(k):
            while root[k] != k:
                root[k] = root[root[k]]
                k = root[k]
            return k
        idx = [t[0] for t in accessor_data(p['indices'])]
        for t in range(0, len(idx), 3):
            a, b, c = find(idx[t]), find(idx[t + 1]), find(idx[t + 2])
            root[b] = a
            root[find(c)] = a
        parts = {}
        for k, q in enumerate(pos):
            lo, hi = parts.setdefault(find(k), (q.copy(), q.copy()))
            for ax in range(3):
                lo[ax] = min(lo[ax], q[ax])
                hi[ax] = max(hi[ax], q[ax])
        return list(parts.values())

    boxes = {'static': [], 'bed': [], 'gantry': [], 'head': []}
    for i, n in enumerate(nodes):
        if 'mesh' not in n:
            continue
        # 模板、網布、膠帶是動畫中陸續出現的薄片，不算進機構碰撞
        if n['name'].startswith(('su_', 'tape_')):
            continue
        for lo, hi in islands(n['name']):
            boxes[group_of(i)].append((n['name'], lo, hi))

    def overlap(a, da, b, db, gap=0.0005):
        return all(a[1][k] + da[k] < b[2][k] + db[k] - gap and b[1][k] + db[k] < a[2][k] + da[k] - gap for k in range(3))

    steps = lambda lim, n=4: [lim * (2 * k / n - 1) for k in range(n + 1)]       # −lim … +lim
    hits = set()
    for bed_y in steps(TRAVEL_BED_Y):
        d_bed = Vector((0, bed_y, 0))
        for gz in (0.0, 0.004, 0.05, 0.10, TRAVEL_GANTRY_Z):
            d_gan = Vector((0, 0, gz))
            for hx in steps(TRAVEL_HEAD_X):
                d_head = Vector((hx, 0, gz))
                moving = (('bed', d_bed), ('gantry', d_gan), ('head', d_head), ('static', Vector()))
                for ia in range(len(moving)):
                    for ib in range(ia + 1, len(moving)):
                        (ga, da), (gb, db) = moving[ia], moving[ib]
                        for a in boxes[ga]:
                            for b in boxes[gb]:
                                if frozenset((a[0], b[0])) not in TOUCH_OK and overlap(a, da, b, db):
                                    hits.add((a[0], b[0]))
    print('\n── 行程檢查：熱床 Y ±%.2f、噴頭 X ±%.2f、橫樑 Z 0～+%.2f ──' % (TRAVEL_BED_Y, TRAVEL_HEAD_X, TRAVEL_GANTRY_Z))
    if hits:
        for a, b in sorted(hits):
            bad('行程內互撞：%s ↔ %s' % (a, b))
    else:
        print('沒有互撞（預期內的接觸 %d 組已略過）' % len(TOUCH_OK))

    # ── 12-6 材質：名稱、顏色（線性）、金屬、粗糙 ──
    for m in js.get('materials', []):
        name = m['name']
        if name not in MATERIALS:
            bad('材質 %s 不在規格的表裡' % name)
            continue
        hex_color, metallic, roughness = MATERIALS[name]
        pbr = m.get('pbrMetallicRoughness', {})
        if not near(pbr.get('baseColorFactor', (1, 1, 1, 1)), hex_to_linear(hex_color), 1e-4) \
                or abs(pbr.get('metallicFactor', 1.0) - metallic) > 1e-4 \
                or abs(pbr.get('roughnessFactor', 1.0) - roughness) > 1e-4:
            bad('材質 %s 的數值和規格不同' % name)
        if bool(m.get('doubleSided', False)) != (name in DOUBLE_SIDED):
            bad('材質 %s 的雙面設定不對' % name)

    # ── 12-7 大小 ──
    print('\n節點 %d 個、網格 %d 個、材質 %d 個、三角面 %d、檔案 %.0f KB' % (
        len(nodes), len(js['meshes']), len(js.get('materials', [])), tris, size / 1024))
    if tris > 120000:
        bad('三角面 %d 超過 120,000' % tris)
    if size > 2.5 * 1024 * 1024:
        bad('檔案 %.2f MB 超過 2.5 MB' % (size / 1024 / 1024))
    return report(problems)


def report(problems):
    if problems:
        print('\n自我檢查沒過（%d 項）：' % len(problems))
        for p in problems:
            print('  ✗ ' + p)
        return False
    print('\n自我檢查全部通過 ✓')
    return True


# ════════════════════════════════════════════════════════════════════
# 主程式
# ════════════════════════════════════════════════════════════════════
def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    make_materials()
    build_bench()
    build_laptop()
    build_props()
    build_printer_frame()
    build_bed()
    build_gantry()
    build_stencil()
    export()
    print('\n已匯出 %s\n已另存 %s' % (OUT_GLB, OUT_BLEND))
    return check_glb(OUT_GLB)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
