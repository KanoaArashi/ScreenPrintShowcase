#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_press.py ── 半自動平面網印機（輸出 assets/press.glb、blender-source/press.blend）

執行（在專案根目錄）： python3 blender-source/build_press.py
環境： Blender 的 Python 模組 bpy 5.3.1（沒有視窗）

規格來源：blender-source/SPEC.md 第 0–3 節。
  * 座標：Blender，Z 朝上；操作者站在 −Y 面向 +Y；+X 是操作者右手邊；地板 z = 0；單位公尺。
  * 所有會動的零件以「印刷頭已下降、刮刀和回墨刀都放下」的姿態建模。
  * 網頁靠「節點名稱」移動零件，所以規格列出的名稱、原點、父子關係不能改。
    自由加的細節一律用 press_x_ 開頭，並掛在會跟著它一起動的父物件底下。

怎麼改：
  * 改尺寸 → 改第 1 節的常數；main() 一開始的 design_check() 會擋下會互撞的數字。
  * 加零件 → 在對應的 build_xxx() 裡：
        bm = bmesh.new()
        box(bm, (x0, x1), (y0, y1), (z0, z1))          # 或 cyl() / lathe() / prism()，都用世界座標
        make('press_x_名稱', bm, '材質名稱', 父物件)     # 原點預設在幾何中心
    一個物件只用一種材質（網頁可能整個換材質），要兩種顏色就拆成兩個物件。
  * 跑完會印出物件數與檔案大小；名稱、父子關係、空物件位置由 self_check() 檢查。

檔案結構：
  1. 尺寸常數        ← 要改尺寸先看這裡
  2. 材質表
  3. 小工具          ← 方塊、旋轉體（圓柱）、擠出、管線、平面、空物件、掛父物件
  4. 固定零件        （掛在 press_root）
  5. 印刷頭          （掛在 head）
  6. 轉接框          （掛在 adapter_frame）
  7. 刮刀座          （掛在 carriage）
  8. 被印物          （掛在 substrate）
  9. 自我檢查、匯出
"""
import math
import os

import bpy
import bmesh
from mathutils import Matrix, Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OUT_GLB = os.path.join(ROOT, 'assets', 'press.glb')
OUT_BLEND = os.path.join(ROOT, 'blender-source', 'press.blend')

# ══════════════════════════════════════════════════════════════════════════════
# 1. 尺寸常數（對應 SPEC.md；範圍一律寫成 (小, 大)）
# ══════════════════════════════════════════════════════════════════════════════

# ── 模板、被印物（SPEC 第 2 節）
STENCIL_W, STENCIL_D = 0.26, 0.28        # 模板外尺寸 X × Y
STENCIL_RIM_W = 0.010                    # 模板邊框寬（內側油墨區 0.24 × 0.26）
STENCIL_RIM_TOP = 0.0040                 # 邊框頂面（相對模板底面）
PAPER_W, PAPER_D, PAPER_T = 0.30, 0.32, 0.0004
WORK_Y = -0.04                           # 模板、被印物、刮刀在 Y 方向的中心

# ── 機櫃（3.1）
CAB_X, CAB_Y, CAB_Z = (-0.33, 0.33), (-0.30, 0.30), (0.10, 0.84)
DOOR_X, DOOR_Z = (-0.27, 0.27), (0.14, 0.60)
DOOR_OUT = 0.012                         # 門板凸出機櫃正面多少
PANEL_X, PANEL_Z = (-0.30, 0.30), (0.64, 0.82)
PANEL_OUT_BOTTOM, PANEL_OUT_TOP = 0.042, 0.006   # 控制面板下緣／上緣凸出量（造成約 12° 傾斜）

# ── 接墨盤、真空平台（3.1）
TRAY_X, TRAY_Y, TRAY_Z = (-0.38, 0.38), (-0.32, 0.26), (0.86, 0.90)
TRAY_FLOOR_T = 0.006                     # 盤底厚
PEDESTAL_X, PEDESTAL_Y, PEDESTAL_Z = (-0.19, 0.19), (-0.19, 0.11), (0.89, 0.92)
TABLE_X, TABLE_Y, TABLE_Z = (-0.23, 0.23), (-0.22, 0.14), (0.92, 0.95)   # 頂面 z = 0.950
HOLES_X, HOLES_Y = (-0.20, 0.20), (-0.19, 0.11)
HOLE_PITCH, HOLE_R, HOLES_Z = 0.020, 0.0018, 0.9501
REG_PINS = {                             # 定位點：半徑 3 mm，剛好貼到 0.30 × 0.32 紙張的邊
    'reg_pin_1': (-0.153, -0.10, 0.952),
    'reg_pin_2': (-0.07, -0.203, 0.952),
    'reg_pin_3': (0.07, -0.203, 0.952),
}
REG_PIN_R = 0.003
REG_PIN_TOP = 0.9528                     # 必須低於轉接板底面 0.953

# ── 立柱（3.1）
COL_X, COL_Y, COL_R = 0.19, 0.27, 0.022
COL_Z = (0.84, 1.58)
CAP_Z = (1.58, 1.62)
LIFT_KNOB = (0.0, 0.27, 1.66)
COL_BASE_Z = (0.84, 0.906)               # 立柱底座（press_x_），比接墨盤邊緣略高

# ── 氣壓調理組、腳踏開關（3.1）
AIR_UNIT = (0.37, 0.12, 0.62)
PEDAL_BASE_C = (0.30, -0.62, 0.01)
PEDAL_BASE_SIZE = (0.11, 0.17, 0.02)
PEDAL_HINGE = (0.30, -0.545, 0.035)      # 踏板原點＝鉸鏈線
PEDAL_LEN = 0.15                         # 從鉸鏈往 −Y 伸出
PEDAL_ANGLE_DEG = -12.0                  # 留在物件上的旋轉；網頁轉回 0 就是踩下

# ── 印刷頭（3.2）
HEAD_LIFT = 0.12                         # 網頁把 head 往上移的距離（只用在檢查）
SLIDE_Z = (1.10, 1.30)
BEAM_X, BEAM_Y, BEAM_Z = (-0.52, 0.52), (0.08, 0.22), (1.13, 1.27)
ROD_X, ROD_Y, ROD_ZS, ROD_R = (-0.50, 0.50), 0.04, (1.16, 1.24), 0.008
ARM_X = 0.335                            # 夾臂中心 |X|
ARM_BAR_HALF_W = 0.025                   # 夾臂橫桿半寬
ARM_BAR_Y, ARM_BAR_Z = (-0.29, 0.21), (0.985, 1.010)
CLAMP_KNOB_YS, CLAMP_KNOB_Z = (-0.20, 0.12), 1.03
ARM_HANGER_Y0 = 0.150                    # 吊架前緣（要讓開 y = 0.12 的後旋鈕，旋鈕頭半徑約 0.022）
ANCHOR = (0.0, WORK_Y, 0.951)            # screen_anchor 與 adapter_frame 的位置

# ── 轉接框（3.3，相對 adapter_frame 原點）
AD_OUT_W, AD_OUT_D = 0.62, 0.50
AD_PROFILE_W = 0.025
AD_PROFILE_Z = (0.004, 0.029)
AD_PLATE_Z = (0.002, 0.004)
AD_WINDOW_W, AD_WINDOW_D = 0.264, 0.284
INK_FILM_Z = 0.0006

# ── 刮刀座（3.4）
CARRIAGE_TRAVEL = 0.095                  # 網頁沿 X 移動 carriage 的範圍（只用在檢查）
BLOCK_X, BLOCK_Y, BLOCK_Z = (-0.07, 0.07), (-0.01, 0.07), (1.12, 1.28)
CARM_X, CARM_Y, CARM_Z = (-0.05, 0.05), (-0.17, 0.00), (1.09, 1.13)
BLADE_LIFT = 0.03                        # 刮刀／回墨刀抬起的距離（只用在檢查）
SQ_ORIGIN = (-0.015, WORK_Y, 0.9516)     # 刮刀刃口中心
SQ_T, SQ_LEN, SQ_EXPOSED, SQ_TILT_DEG = 0.009, 0.25, 0.035, 15.0
SQ_CLAMPED = 0.012                       # 膠條被夾座夾住的高度
FL_ORIGIN = (0.015, WORK_Y, 0.9520)      # 回墨刀刀刃中心
FL_T, FL_LEN, FL_H = 0.002, 0.25, 0.045
BEAD_ORIGIN = (0.0, WORK_Y, 0.9565)
BEAD_W, BEAD_LEN, BEAD_H = 0.012, 0.20, 0.008
# 氣壓缸：兩支在 Y 方向錯開；活塞桿（屬於 squeegee／floodbar）垂直伸進缸體
CYL_SQ_XY = (-0.004, -0.036)             # 刮刀氣壓缸軸心
CYL_FL_XY = (0.022, -0.084)              # 回墨刀氣壓缸軸心
CYL_BODY_Z = (CARM_Z[1], 1.25)           # 缸體立在懸臂上
CYL_R, CYL_CAP = 0.017, 0.040            # 缸筒半徑、方形端蓋邊長
ROD_TOP_Z = 1.17                         # 活塞桿頂端（放下時）；抬起 0.03 仍在缸體內
HOSE_MAST_TOP, HOSE_MAST_HW = 1.425, 0.011   # 刮刀座上方的管線立柱（press_x_）：頂端高度、半寬
PISTON_R = 0.005

# ── 被印物（3.5）
SUBSTRATE = (0.0, WORK_Y, 0.950)
PRINT_RED_Z, PRINT_BLACK_Z = 0.0006, 0.0008

# ══════════════════════════════════════════════════════════════════════════════
# 2. 材質表（名稱與數值照 SPEC 第 1 節；顏色是 sRGB，建立時換算成線性）
# ══════════════════════════════════════════════════════════════════════════════
MATERIALS = {
    #  名稱             sRGB       金屬  粗糙
    'paint_cream':   ('#E7E1D2', 0.0, 0.55),
    'paint_grey':    ('#B9B7B0', 0.0, 0.60),
    'steel_chrome':  ('#D5D8DC', 1.0, 0.18),
    'alu_anodized':  ('#C5C8CC', 1.0, 0.42),
    'alu_dark':      ('#4A4D52', 1.0, 0.50),
    'stainless':     ('#BFC2C6', 1.0, 0.30),
    'rubber_black':  ('#1B1B1D', 0.0, 0.85),
    'plastic_black': ('#232326', 0.0, 0.50),
    'squeegee_pu':   ('#C89B3C', 0.0, 0.35),
    'accent_red':    ('#B3261E', 0.0, 0.45),
    'estop_yellow':  ('#E2B93B', 0.0, 0.50),
    'lcd':           ('#1F3B3A', 0.0, 0.30),
    'btn_green':     ('#3E8E5A', 0.0, 0.45),
    'btn_white':     ('#EDEDED', 0.0, 0.45),
    'paper':         ('#EFE6D2', 0.0, 0.90),
    'ink':           ('#B3261E', 0.0, 0.30),
}


def srgb_to_linear(c):
    """sRGB 0–1 → 線性 0–1"""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear_rgba(hex_str):
    h = hex_str.lstrip('#')
    return tuple(srgb_to_linear(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4)) + (1.0,)


def build_materials():
    mats = {}
    for name, (hex_str, metallic, roughness) in MATERIALS.items():
        mat = bpy.data.materials.new(name)
        if mat.node_tree is None or mat.node_tree.nodes.get('Principled BSDF') is None:
            mat.use_nodes = True
        bsdf = mat.node_tree.nodes['Principled BSDF']
        rgba = hex_to_linear_rgba(hex_str)
        bsdf.inputs['Base Color'].default_value = rgba
        bsdf.inputs['Metallic'].default_value = metallic
        bsdf.inputs['Roughness'].default_value = roughness
        mat.diffuse_color = rgba            # 只影響 Blender 的實體檢視
        mat.metallic, mat.roughness = metallic, roughness
        mats[name] = mat
    return mats


# ══════════════════════════════════════════════════════════════════════════════
# 3. 小工具
#    做法：先在一個 bmesh 裡用「世界座標」堆幾何（box / lathe / prism …），
#    再用 make() 變成物件：原點預設移到幾何中心，位置換算成相對父物件。
# ══════════════════════════════════════════════════════════════════════════════
OBJ = {}        # 名稱 → 物件
MAT = {}        # 名稱 → 材質

SEG = 24        # 圓柱預設段數（規格：24–32 段）
SEG_BIG = 32    # 粗的圓柱（立柱、手輪、緊急停止鈕）
SEG_TINY = 12   # 半徑 5 mm 以下的小螺絲、接頭


def world_of(obj):
    """物件的世界位置。所有父物件都只有位移（旋轉 0、縮放 1），所以直接相加。"""
    p = Vector(obj.location)
    while obj.parent is not None:
        obj = obj.parent
        p += Vector(obj.location)
    return p


def _register(obj, parent, world_pos):
    assert obj.name not in OBJ, f'名稱重複：{obj.name}'
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
        obj.location = Vector(world_pos) - world_of(parent)
    else:
        obj.location = Vector(world_pos)
    OBJ[obj.name] = obj
    return obj


def empty(name, world_pos, parent=None):
    """空物件：放在指定世界位置，旋轉 0、縮放 1。"""
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = 'PLAIN_AXES'
    obj.empty_display_size = 0.03
    return _register(obj, parent, world_pos)


def make(name, bm, mat, parent, origin=None, flat=False, sharp_deg=35.0):
    """把 bmesh（世界座標）變成物件。
    origin：物件原點的世界位置；不給就用幾何的包圍盒中心。
    flat：True＝整個平面著色（薄片、平面用）；False＝曲面平滑、超過 sharp_deg 的稜線保持銳利，
          再加「加權法線」修改器，讓倒角圓滑而大平面仍然是平的。"""
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    if origin is None:
        xs = [v.co.x for v in me.vertices]
        ys = [v.co.y for v in me.vertices]
        zs = [v.co.z for v in me.vertices]
        origin = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
    origin = Vector(origin)
    me.transform(Matrix.Translation(-origin))
    me.materials.append(MAT[mat])
    obj = bpy.data.objects.new(name, me)
    if flat:
        me.shade_flat()
    else:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(sharp_deg))
        mod = obj.modifiers.new('weighted_normal', 'WEIGHTED_NORMAL')
        mod.keep_sharp = True
        mod.weight = 100
    return _register(obj, parent, origin)


def _rng(r):
    return (min(r), max(r))


def box(bm, xr, yr, zr, bevel=0.003, bevel_seg=2, M=None):
    """方塊。xr / yr / zr 是 (小, 大)；bevel 是倒角寬（太薄的方塊會自動縮小），0＝不倒角；
    bevel_seg 是倒角的段數。M：額外的變換矩陣（先用區域座標建，再轉到世界）。"""
    (x0, x1), (y0, y1), (z0, z1) = _rng(xr), _rng(yr), _rng(zr)
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret['verts']
    for v in verts:
        v.co = Vector((x0 + (v.co.x + 0.5) * (x1 - x0),
                       y0 + (v.co.y + 0.5) * (y1 - y0),
                       z0 + (v.co.z + 0.5) * (z1 - z0)))
        if M is not None:
            v.co = M @ v.co
    bevel = min(bevel, 0.3 * min(x1 - x0, y1 - y0, z1 - z0))
    if bevel > 1e-5:
        edges = list({e for v in verts for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, offset_type='OFFSET', segments=bevel_seg,
                        profile=0.5, affect='EDGES', clamp_overlap=True)


_AXIS_ROT = {
    'Z': Matrix.Identity(4),
    'X': Matrix.Rotation(math.radians(90), 4, 'Y'),     # 區域 +Z → 世界 +X
    'Y': Matrix.Rotation(math.radians(-90), 4, 'X'),    # 區域 +Z → 世界 +Y
    '-X': Matrix.Rotation(math.radians(-90), 4, 'Y'),
    '-Y': Matrix.Rotation(math.radians(90), 4, 'X'),
    '-Z': Matrix.Rotation(math.radians(180), 4, 'X'),
}


def lathe(bm, profile, base=(0, 0, 0), axis='Z', seg=SEG, loop=False, M=None):
    """旋轉體。profile 是 [(半徑, 高度), …]，從軸心底部出發、沿外側往上、回到軸心頂部
    （半徑 0 的點會收成一點）。loop=True 表示輪廓自己封閉（環、手輪外圈）。
    base 是輪廓高度 0 的位置；axis 是高度的方向。"""
    T = Matrix.Translation(Vector(base)) @ _AXIS_ROT[axis]
    if M is not None:
        T = M @ T
    rings = []
    for r, h in profile:
        if r < 1e-9:
            rings.append([bm.verts.new(T @ Vector((0, 0, h)))])
        else:
            rings.append([bm.verts.new(T @ Vector((r * math.cos(2 * math.pi * i / seg),
                                                   r * math.sin(2 * math.pi * i / seg), h)))
                          for i in range(seg)])
    pairs = list(zip(rings, rings[1:]))
    if loop:
        pairs.append((rings[-1], rings[0]))
    faces = []
    for a, b in pairs:
        for i in range(seg):
            j = (i + 1) % seg
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                faces.append(bm.faces.new((a[0], b[j], b[i])))
            elif len(b) == 1:
                faces.append(bm.faces.new((a[i], a[j], b[0])))
            else:
                faces.append(bm.faces.new((a[i], a[j], b[j], b[i])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)


def cyl(bm, base, r, h, axis='Z', seg=SEG, chamfer=0.0, M=None):
    """圓柱：base 是底面圓心，沿 axis 長 h；chamfer 是兩端的倒角。"""
    c = min(chamfer, 0.45 * r, 0.45 * h)
    if c > 1e-5:
        prof = [(0, 0), (r - c, 0), (r, c), (r, h - c), (r - c, h), (0, h)]
    else:
        prof = [(0, 0), (r, 0), (r, h), (0, h)]
    lathe(bm, prof, base=base, axis=axis, seg=seg, M=M)


def prism(bm, pts, lo, hi, plane='XY', M=None):
    """把平面多邊形擠出成柱體。plane='XY' 沿 Z 擠出，'XZ' 沿 Y，'YZ' 沿 X；
    pts 是該平面上的 (a, b) 點，lo / hi 是擠出方向的範圍。"""
    def to3(a, b, t):
        v = {'XY': Vector((a, b, t)), 'XZ': Vector((a, t, b)), 'YZ': Vector((t, a, b))}[plane]
        return M @ v if M is not None else v
    bot = [bm.verts.new(to3(a, b, lo)) for a, b in pts]
    top = [bm.verts.new(to3(a, b, hi)) for a, b in pts]
    n = len(pts)
    faces = [bm.faces.new(bot), bm.faces.new(top)]
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new((bot[i], bot[j], top[j], top[i])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)


def rect_loft(bm, rings, center=(0, 0), loop=False):
    """一圈一圈的矩形連成殼。rings 是 [(半寬 X, 半深 Y, z), …]。
    loop=False：第一圈和最後一圈各補一個面（實心盤狀）；loop=True：最後一圈接回第一圈（中空的框）。"""
    cx, cy = center
    vs = [[bm.verts.new((cx + sx * hw, cy + sy * hd, z)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
          for hw, hd, z in rings]
    faces = []
    pairs = list(zip(vs, vs[1:]))
    if loop:
        pairs.append((vs[-1], vs[0]))
    else:
        faces.append(bm.faces.new(vs[0]))
        faces.append(bm.faces.new(vs[-1]))
    for a, b in pairs:
        for i in range(4):
            j = (i + 1) % 4
            faces.append(bm.faces.new((a[i], a[j], b[j], b[i])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)


def frame4(bm, cx, cy, out_w, out_d, w, zr, bevel=0.002):
    """四支型材組成的矩形框：外尺寸 out_w × out_d，型材寬 w。
    長邊（沿 X）通到底，短邊（沿 Y）夾在中間，像鋁擠型的對接。"""
    hx, hy = out_w / 2, out_d / 2
    box(bm, (cx - hx, cx + hx), (cy - hy, cy - hy + w), zr, bevel)
    box(bm, (cx - hx, cx + hx), (cy + hy - w, cy + hy), zr, bevel)
    box(bm, (cx - hx, cx - hx + w), (cy - hy + w, cy + hy - w), zr, bevel)
    box(bm, (cx + hx - w, cx + hx), (cy - hy + w, cy + hy - w), zr, bevel)


def tube(name, pts, radius, mat, parent, sides=12, res=6):
    """沿著控制點的圓管（電線、氣管）。用 Blender 曲線算出網格再轉成一般物件。"""
    cu = bpy.data.curves.new(name + '_curve', 'CURVE')
    cu.dimensions = '3D'
    sp = cu.splines.new('NURBS')
    sp.points.add(len(pts) - 1)
    for p, co in zip(sp.points, pts):
        p.co = (co[0], co[1], co[2], 1.0)
    sp.use_endpoint_u = True
    sp.order_u = 3
    cu.bevel_depth = radius
    cu.bevel_resolution = max(0, (sides - 4) // 2)      # 斷面邊數 = 2 × bevel_resolution + 4
    cu.resolution_u = res
    cu.use_fill_caps = True
    tmp = bpy.data.objects.new(name + '_tmp', cu)
    bpy.context.scene.collection.objects.link(tmp)
    deps = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(deps))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    return make(name, bm, mat, parent, sharp_deg=50.0)


def uv_plane(name, w, d, world_center, mat, parent):
    """朝 +Z 的平面，UV 0–1：u 從 −X 到 +X、v 從 −Y 到 +Y（Blender 的 UV，v 朝上）。"""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new('UVMap')
    cx, cy, cz = world_center
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]       # 從 +Z 看是逆時針 → 法線朝 +Z
    vs = [bm.verts.new((cx + sx * w / 2, cy + sy * d / 2, cz)) for sx, sy in corners]
    f = bm.faces.new(vs)
    for loop, (sx, sy) in zip(f.loops, corners):
        loop[uv].uv = ((sx + 1) / 2, (sy + 1) / 2)
    return make(name, bm, mat, parent, origin=world_center, flat=True)


def mirror_x(s, lo, hi):
    """左右對稱的 X 範圍：s = +1 右邊、−1 左邊。"""
    return (s * lo, s * hi) if s > 0 else (s * hi, s * lo)


# ══════════════════════════════════════════════════════════════════════════════
# 4. 固定零件（掛在 press_root）
# ══════════════════════════════════════════════════════════════════════════════
def build_cabinet(root):
    front = CAB_Y[0]                                     # 機櫃正面 y = −0.30

    # 機櫃本體
    bm = bmesh.new()
    box(bm, CAB_X, CAB_Y, CAB_Z, bevel=0.004)
    make('press_cabinet', bm, 'paint_cream', root)

    # 底部內縮的深色踢腳
    bm = bmesh.new()
    box(bm, (CAB_X[0] + 0.015, CAB_X[1] - 0.015), (CAB_Y[0] + 0.015, CAB_Y[1] - 0.015),
        (0.072, CAB_Z[0] + 0.002), bevel=0.002)
    make('press_x_plinth', bm, 'alu_dark', root)

    # 四支調整腳（一個物件）
    bm = bmesh.new()
    foot = [(0, 0), (0.028, 0), (0.031, 0.004), (0.031, 0.016), (0.022, 0.025),
            (0.008, 0.025), (0.008, 0.076), (0, 0.076)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            lathe(bm, foot, base=(sx * 0.27, sy * 0.24, 0.0))
    make('press_feet', bm, 'rubber_black', root)

    # 門板：略凸，後面墊一片深色薄板做出門縫
    bm = bmesh.new()
    box(bm, DOOR_X, (front - DOOR_OUT, front + 0.001), DOOR_Z, bevel=0.003)
    make('press_door', bm, 'paint_cream', root)
    bm = bmesh.new()
    box(bm, (DOOR_X[0] - 0.005, DOOR_X[1] + 0.005), (front - 0.0015, front + 0.0005),
        (DOOR_Z[0] - 0.005, DOOR_Z[1] + 0.005), bevel=0)
    make('press_x_door_gap', bm, 'rubber_black', root, flat=True)

    # 門把：直立握把＋兩支固定腳（照片在門的左側）
    bm = bmesh.new()
    hx, hy = -0.225, front - DOOR_OUT
    box(bm, (hx - 0.009, hx + 0.009), (hy - 0.030, hy - 0.020), (0.31, 0.43), bevel=0.003)
    for z in (0.326, 0.414):
        cyl(bm, (hx, hy, z), 0.006, 0.022, axis='-Y')
    make('press_door_handle', bm, 'plastic_black', root)

    # 門鎖、鉸鏈（細節）
    bm = bmesh.new()
    cyl(bm, (hx, hy, 0.47), 0.010, 0.005, axis='-Y', chamfer=0.001)
    make('press_x_door_lock', bm, 'steel_chrome', root)
    bm = bmesh.new()
    for z in (0.20, 0.49):
        cyl(bm, (DOOR_X[1] + 0.003, hy + 0.004, z), 0.006, 0.05, chamfer=0.001)
    make('press_x_door_hinges', bm, 'alu_dark', root)

    # 兩側：搬運握槽、散熱百葉（細節）
    for s, tag in ((-1, 'L'), (1, 'R')):
        bm = bmesh.new()
        box(bm, mirror_x(s, CAB_X[1] - 0.002, CAB_X[1] + 0.0015), (-0.20, -0.08), (0.71, 0.75), bevel=0.001)
        make(f'press_x_side_grip_{tag}', bm, 'plastic_black', root)
        bm = bmesh.new()
        for i in range(7):
            z = 0.20 + 0.022 * i
            box(bm, mirror_x(s, CAB_X[1] - 0.002, CAB_X[1] + 0.002), (-0.11, 0.11), (z, z + 0.008), bevel=0.001)
        make(f'press_x_vent_{tag}', bm, 'alu_dark', root)


def panel_matrix():
    """控制面板斜面的座標系：區域 x＝世界 X，區域 y＝沿斜面往上，區域 z＝垂直斜面往外。
    面板上的零件都先用這個區域座標建，再乘上這個矩陣。"""
    front = CAB_Y[0]
    a = Vector((0, front - PANEL_OUT_BOTTOM, PANEL_Z[0] + 0.012))    # 斜面下緣
    b = Vector((0, front - PANEL_OUT_TOP, PANEL_Z[1]))               # 斜面上緣
    up = (b - a).normalized()
    ux = Vector((1, 0, 0))
    n = ux.cross(up)                                                 # 朝外（−Y、略朝上）
    R = Matrix((ux, up, n)).transposed().to_4x4()
    return Matrix.Translation((a + b) / 2) @ R


def build_panel(root):
    front = CAB_Y[0]
    z0, z1 = PANEL_Z

    # 面板外殼：楔形（側面看），下緣凸出多、上緣凸出少 → 斜面約 12°
    bm = bmesh.new()
    prof = [(front + 0.004, z0), (front - PANEL_OUT_BOTTOM, z0), (front - PANEL_OUT_BOTTOM, z0 + 0.012),
            (front - PANEL_OUT_TOP, z1), (front + 0.004, z1)]
    prism(bm, prof, PANEL_X[0], PANEL_X[1], plane='YZ')
    make('press_panel', bm, 'paint_grey', root)

    P = panel_matrix()            # 以下面板零件的座標：(沿面板左右, 沿斜面上下, 凸出面板的高度)

    # 小螢幕（左側）＋黑色外框
    bm = bmesh.new()
    box(bm, (-0.268, -0.142), (-0.012, 0.062), (0, 0.004), bevel=0.0015, M=P)
    make('press_x_lcd_bezel', bm, 'plastic_black', root)
    bm = bmesh.new()
    box(bm, (-0.259, -0.151), (-0.004, 0.054), (0.004, 0.0052), bevel=0, M=P)
    make('press_lcd', bm, 'lcd', root, flat=True)

    # 螢幕下方的薄膜按鍵（細節）
    bm = bmesh.new()
    for i in range(4):
        x = -0.252 + 0.031 * i
        box(bm, (x, x + 0.024), (-0.052, -0.034), (0, 0.0025), bevel=0.001, M=P)
    make('press_x_keypad', bm, 'btn_white', root)

    # 中段一排按鈕 ×5 ＋金屬圈
    btn_mats = ['btn_green', 'btn_white', 'btn_white', 'btn_green', 'btn_white']
    btn_x = [-0.085 + 0.043 * i for i in range(5)]
    for i, (x, m) in enumerate(zip(btn_x, btn_mats), start=1):
        bm = bmesh.new()
        lathe(bm, [(0, 0), (0.0120, 0), (0.0120, 0.008), (0.0105, 0.0095), (0, 0.0095)],
              base=(x, 0.028, 0.0), M=P)
        make(f'press_btn_{i}', bm, m, root)
    bm = bmesh.new()
    for x in btn_x:
        lathe(bm, [(0.0120, 0), (0.0160, 0), (0.0160, 0.003), (0.0120, 0.004)],
              base=(x, 0.028, 0.0), loop=True, M=P)
    make('press_x_btn_bezels', bm, 'steel_chrome', root)

    # 下排三個旋轉選擇開關（細節）
    bm = bmesh.new()
    for x in (-0.064, 0.001, 0.066):
        cyl(bm, (x, -0.040, 0.0), 0.0115, 0.006, chamfer=0.001, M=P)
        box(bm, (x - 0.0035, x + 0.0035), (-0.051, -0.029), (0.006, 0.013), bevel=0.001, M=P)
    make('press_x_selectors', bm, 'plastic_black', root)

    # 緊急停止鈕（右側）：黃色底座＋紅色蘑菇頭
    ex, ey = 0.208, 0.004
    bm = bmesh.new()
    lathe(bm, [(0, 0), (0.037, 0), (0.037, 0.002), (0.035, 0.003), (0, 0.003)], base=(ex, ey, 0), seg=SEG_BIG, M=P)
    make('press_x_estop_base', bm, 'estop_yellow', root)
    bm = bmesh.new()
    dome = [(0.0225 * math.cos(math.radians(a)), 0.022 + 0.0095 * math.sin(math.radians(a)))
            for a in (15, 30, 45, 60, 75)]                 # 蘑菇頭的圓頂
    lathe(bm, [(0, 0.003), (0.013, 0.003), (0.013, 0.015), (0.0215, 0.015), (0.0225, 0.016), (0.0225, 0.022)]
          + dome + [(0, 0.0315)], base=(ex, ey, 0), seg=SEG_BIG, M=P)
    make('press_estop', bm, 'accent_red', root)


def build_tray_and_table(root):
    # 接墨盤托架（機櫃頂 0.84 → 盤底 0.86）
    bm = bmesh.new()
    box(bm, (-0.31, 0.31), (-0.28, 0.225), (CAB_Z[1] - 0.001, TRAY_Z[0] + 0.001), bevel=0.002)
    make('press_x_tray_support', bm, 'paint_grey', root)

    # 接墨盤：往外斜張的矮邊。四圈矩形：外底 → 外緣頂 → 內緣頂 → 盤底內緣
    cx = (TRAY_X[0] + TRAY_X[1]) / 2
    cy = (TRAY_Y[0] + TRAY_Y[1]) / 2
    hw = (TRAY_X[1] - TRAY_X[0]) / 2
    hd = (TRAY_Y[1] - TRAY_Y[0]) / 2
    bm = bmesh.new()
    rect_loft(bm, [(hw - 0.012, hd - 0.012, TRAY_Z[0]),
                   (hw, hd, TRAY_Z[1]),
                   (hw - 0.005, hd - 0.005, TRAY_Z[1]),
                   (hw - 0.016, hd - 0.016, TRAY_Z[0] + TRAY_FLOOR_T)], center=(cx, cy))
    make('press_tray', bm, 'stainless', root)

    # 平台：墊高柱（細節）→ 底座 → 真空平台
    bm = bmesh.new()
    box(bm, (-0.13, 0.13), (-0.15, 0.07), (TRAY_Z[0] + TRAY_FLOOR_T - 0.001, PEDESTAL_Z[0] + 0.001), bevel=0.003)
    make('press_x_table_riser', bm, 'alu_dark', root)
    bm = bmesh.new()
    box(bm, PEDESTAL_X, PEDESTAL_Y, PEDESTAL_Z, bevel=0.003)
    make('table_pedestal', bm, 'paint_grey', root)
    bm = bmesh.new()
    box(bm, TABLE_X, TABLE_Y, TABLE_Z, bevel=0.002)
    make('vac_table', bm, 'alu_anodized', root)

    # 吸氣孔：一個物件，八角形小圓點，20 mm 間距
    bm = bmesh.new()
    nx = round((HOLES_X[1] - HOLES_X[0]) / HOLE_PITCH) + 1
    ny = round((HOLES_Y[1] - HOLES_Y[0]) / HOLE_PITCH) + 1
    for ix in range(nx):
        for iy in range(ny):
            x = HOLES_X[0] + ix * HOLE_PITCH
            y = HOLES_Y[0] + iy * HOLE_PITCH
            bm.faces.new([bm.verts.new((x + HOLE_R * math.cos(math.pi * k / 4 + math.pi / 8),
                                        y + HOLE_R * math.sin(math.pi * k / 4 + math.pi / 8), HOLES_Z))
                          for k in range(8)])
    make('vac_holes', bm, 'rubber_black', root, flat=True)

    # 定位點：矮圓柱，頂面低於轉接板底面；旁邊加一片深色底片讓它看得見
    for name, (px, py, pz) in REG_PINS.items():
        bm = bmesh.new()
        cyl(bm, (px, py, TABLE_Z[1]), REG_PIN_R, REG_PIN_TOP - TABLE_Z[1], chamfer=0.0005)
        make(name, bm, 'steel_chrome', root, origin=(px, py, pz))
        bm = bmesh.new()
        if name == 'reg_pin_1':     # 左側定位點：底片往 −X（紙的外側）伸
            box(bm, (px - 0.016, px + 0.0025), (py - 0.007, py + 0.007), (TABLE_Z[1], TABLE_Z[1] + 0.0006), bevel=0)
        else:                       # 前緣定位點：底片往 −Y 伸
            box(bm, (px - 0.007, px + 0.007), (py - 0.014, py + 0.0025), (TABLE_Z[1], TABLE_Z[1] + 0.0006), bevel=0)
        make(f'press_x_{name}_base', bm, 'alu_dark', root, flat=True)

    # 真空管：平台底座後方 → 立柱底座（細節）
    tube('press_x_vac_hose', [(0.08, PEDESTAL_Y[1] - 0.004, 0.905), (0.08, 0.15, 0.905), (0.08, 0.19, 0.892),
                              (0.08, 0.215, 0.886), (0.08, 0.245, 0.886)], 0.007, 'rubber_black', root)


def build_columns(root):
    # 立柱底座：接墨盤後緣靠在這一塊上（立柱半徑會切到盤緣，用它蓋住）
    bm = bmesh.new()
    box(bm, (-0.245, 0.245), (0.238, CAB_Y[1]), (COL_BASE_Z[0] - 0.001, COL_BASE_Z[1]), bevel=0.003)
    make('press_x_column_base', bm, 'paint_cream', root)

    # 兩根立柱（一個物件）
    bm = bmesh.new()
    for s in (-1, 1):
        cyl(bm, (s * COL_X, COL_Y, COL_Z[0]), COL_R, COL_Z[1] - COL_Z[0], seg=SEG_BIG)
    make('press_columns', bm, 'steel_chrome', root)

    # 立柱根部的法蘭（細節）
    bm = bmesh.new()
    for s in (-1, 1):
        lathe(bm, [(0, 0), (0.036, 0), (0.036, 0.008), (0.028, 0.014), (0, 0.014)],
              base=(s * COL_X, COL_Y, COL_BASE_Z[1]), seg=SEG_BIG)
    make('press_x_column_flanges', bm, 'alu_dark', root)

    # 頂部連接板
    bm = bmesh.new()
    box(bm, (-0.245, 0.245), (COL_Y - 0.040, COL_Y + 0.040), CAP_Z, bevel=0.004)
    make('press_column_cap', bm, 'paint_grey', root)

    # 高度調整螺桿：連接板 → 立柱底座，穿過滑座中央的螺帽座（細節）
    bm = bmesh.new()
    cyl(bm, (0, COL_Y, COL_BASE_Z[1]), 0.008, CAP_Z[0] - COL_BASE_Z[1])
    make('press_x_lift_screw', bm, 'steel_chrome', root)
    bm = bmesh.new()
    box(bm, (-0.030, 0.030), (COL_Y - 0.025, COL_Y + 0.025), (COL_BASE_Z[1], COL_BASE_Z[1] + 0.022), bevel=0.003)
    make('press_x_lift_bearing', bm, 'alu_dark', root)

    # 頂部手輪：軸＋輪轂＋三支輪輻＋外圈＋搖柄；原點照規格
    kx, ky, kz = LIFT_KNOB
    bm = bmesh.new()
    lathe(bm, [(0, CAP_Z[1]), (0.008, CAP_Z[1]), (0.008, kz - 0.010), (0.016, kz - 0.010),
               (0.016, kz + 0.010), (0, kz + 0.010)], base=(kx, ky, 0))
    lathe(bm, [(0.045, kz - 0.008), (0.054, kz - 0.008), (0.056, kz - 0.006), (0.056, kz + 0.006),
               (0.054, kz + 0.008), (0.045, kz + 0.008)], base=(kx, ky, 0), seg=SEG_BIG, loop=True)
    for k in range(3):
        R = Matrix.Translation((kx, ky, 0)) @ Matrix.Rotation(math.radians(30 + 120 * k), 4, 'Z')
        box(bm, (0.012, 0.048), (-0.005, 0.005), (kz - 0.004, kz + 0.004), bevel=0.001, M=R)
    ang = math.radians(-30)
    lathe(bm, [(0, kz + 0.006), (0.0055, kz + 0.006), (0.007, kz + 0.036), (0.005, kz + 0.040), (0, kz + 0.040)],
          base=(kx + 0.0505 * math.cos(ang), ky + 0.0505 * math.sin(ang), 0))
    make('press_lift_knob', bm, 'plastic_black', root, origin=LIFT_KNOB)


def build_air_unit(root):
    ax, ay, az = AIR_UNIT
    side = CAB_X[1]                                       # 機櫃右側面 x = 0.33

    # 本體：固定板＋連接座＋調壓閥方塊；原點照規格
    bm = bmesh.new()
    box(bm, (side - 0.001, side + 0.006), (ay - 0.040, ay + 0.040), (az - 0.030, az + 0.085), bevel=0.002)
    box(bm, (side + 0.005, ax - 0.020), (ay - 0.014, ay + 0.014), (az + 0.012, az + 0.050), bevel=0.002)
    box(bm, (ax - 0.022, ax + 0.022), (ay - 0.022, ay + 0.022), (az + 0.005, az + 0.057), bevel=0.003)
    make('air_unit', bm, 'alu_dark', root, origin=AIR_UNIT)
    unit = OBJ['air_unit']

    # 調壓旋鈕（上）、濾杯（下）
    bm = bmesh.new()
    lathe(bm, [(0, 0), (0.012, 0), (0.012, 0.006), (0.017, 0.008), (0.016, 0.038), (0.013, 0.041), (0, 0.041)],
          base=(ax, ay, az + 0.057))
    make('press_x_air_knob', bm, 'plastic_black', unit)
    bm = bmesh.new()
    lathe(bm, [(0, -0.074), (0.004, -0.074), (0.004, -0.066), (0.013, -0.064), (0.020, -0.054),
               (0.020, 0.000), (0, 0.000)], base=(ax, ay, az + 0.005))
    make('press_x_air_bowl', bm, 'alu_anodized', unit)

    # 壓力錶：朝外（+X）
    bm = bmesh.new()
    lathe(bm, [(0, 0), (0.021, 0), (0.021, 0.014), (0.019, 0.016), (0.019, 0.0145), (0, 0.0145)],
          base=(ax + 0.022, ay, az + 0.031), axis='X', seg=SEG_BIG)
    make('press_x_air_gauge', bm, 'plastic_black', unit)
    bm = bmesh.new()
    cyl(bm, (ax + 0.0365, ay, az + 0.031), 0.0185, 0.0006, axis='X', seg=SEG_BIG)
    make('press_x_air_gauge_face', bm, 'btn_white', unit)
    bm = bmesh.new()
    Rn = Matrix.Translation((ax + 0.0372, ay, az + 0.031)) @ Matrix.Rotation(math.radians(35), 4, 'X')
    box(bm, (0, 0.0008), (-0.0008, 0.0008), (-0.004, 0.014), bevel=0, M=Rn)
    make('press_x_air_gauge_needle', bm, 'accent_red', unit, flat=True)

    # 氣管：進氣（往後繞到地面）、出氣（進機櫃側面）
    tube('press_x_air_hose_in', [(ax, ay + 0.022, az + 0.031), (ax, ay + 0.070, az + 0.031),
                                 (ax + 0.002, ay + 0.125, az - 0.02), (ax - 0.004, 0.300, 0.45),
                                 (ax - 0.008, 0.325, 0.25), (ax - 0.008, 0.340, 0.07),
                                 (ax - 0.004, 0.380, 0.012), (ax + 0.012, 0.470, 0.007)],
         0.005, 'rubber_black', unit)
    tube('press_x_air_hose_out', [(ax, ay - 0.022, az + 0.031), (ax, ay - 0.050, az + 0.031),
                                  (ax - 0.002, ay - 0.080, az + 0.043), (ax - 0.018, ay - 0.095, az + 0.052),
                                  (side - 0.004, ay - 0.095, az + 0.052)], 0.004, 'rubber_black', unit)
    bm = bmesh.new()
    cyl(bm, (side - 0.001, ay - 0.095, az + 0.052), 0.009, 0.005, axis='X', chamfer=0.001)
    make('press_x_air_grommet', bm, 'rubber_black', unit)


def build_pedal(root):
    cx, cy, cz = PEDAL_BASE_C
    sx, sy, sz = PEDAL_BASE_SIZE
    hx, hy, hz = PEDAL_HINGE

    # 底座
    bm = bmesh.new()
    box(bm, (cx - sx / 2, cx + sx / 2), (cy - sy / 2, cy + sy / 2), (cz - sz / 2, cz + sz / 2), bevel=0.003)
    make('pedal_base', bm, 'alu_dark', root)

    # 鉸鏈耳＋軸（細節，固定在底座上）
    bm = bmesh.new()
    for s in (-1, 1):
        box(bm, (hx + s * 0.043, hx + s * 0.053), (hy - 0.011, hy + 0.009), (sz - 0.001, hz + 0.008), bevel=0.002)
    cyl(bm, (hx - 0.0535, hy, hz), 0.0035, 0.107, axis='X', seg=SEG_TINY)
    make('press_x_pedal_hinge', bm, 'alu_dark', root)

    # 踏板：用「鉸鏈線＝原點」的區域座標建模，往 −Y 伸出 PEDAL_LEN；
    # 旋轉留在物件上（rotation_euler.x = −12°，靠操作者的那端翹起）。
    bm = bmesh.new()
    box(bm, (-0.040, 0.040), (-PEDAL_LEN, 0.0), (-0.002, 0.006), bevel=0.002)                # 踏面
    for s in (-1, 1):
        box(bm, (s * 0.034, s * 0.040), (-PEDAL_LEN, -0.012), (-0.012, 0.0), bevel=0.001)    # 側裙
    box(bm, (-0.040, 0.040), (-PEDAL_LEN, -PEDAL_LEN + 0.006), (-0.012, 0.0), bevel=0.001)   # 前緣
    for i in range(6):
        y = -0.135 + 0.018 * i
        box(bm, (-0.032, 0.032), (y, y + 0.006), (0.0055, 0.0075), bevel=0.0005)             # 防滑條
    plate = make('pedal_plate', bm, 'paint_grey', root, origin=(0, 0, 0))
    plate.location = Vector(PEDAL_HINGE) - world_of(root)
    plate.rotation_euler = (math.radians(PEDAL_ANGLE_DEG), 0.0, 0.0)

    # 電線：踏板後端 → 沿地面 → 機櫃底部
    tube('pedal_cable', [(hx, cy + sy / 2 - 0.004, 0.011), (hx, -0.500, 0.006), (hx - 0.012, -0.440, 0.005),
                         (hx - 0.050, -0.385, 0.005), (hx - 0.078, -0.330, 0.008),
                         (hx - 0.082, -0.285, 0.035), (hx - 0.082, -0.262, 0.082)],
         0.004, 'rubber_black', root)


# ══════════════════════════════════════════════════════════════════════════════
# 5. 印刷頭（掛在 head；網頁把 head 往上移 0.12 就是升起）
# ══════════════════════════════════════════════════════════════════════════════
def build_head(head):
    # 滑座：包住兩根立柱的滑塊＋背板＋中央螺帽座（一個物件）
    bm = bmesh.new()
    for s in (-1, 1):
        box(bm, (s * COL_X - 0.045, s * COL_X + 0.045), (0.236, 0.312), SLIDE_Z, bevel=0.004)
    box(bm, (-0.236, 0.236), (BEAM_Y[1] - 0.001, 0.239), SLIDE_Z, bevel=0.003)
    box(bm, (-0.035, 0.035), (0.236, 0.300), (SLIDE_Z[0] + 0.05, SLIDE_Z[1] - 0.05), bevel=0.003)
    make('head_slide', bm, 'alu_dark', head)

    # 滑塊上下的導套（細節）
    bm = bmesh.new()
    for s in (-1, 1):
        for z0 in (SLIDE_Z[0] - 0.008, SLIDE_Z[1]):
            lathe(bm, [(COL_R + 0.0005, 0), (0.033, 0), (0.033, 0.008), (COL_R + 0.0005, 0.008)],
                  base=(s * COL_X, COL_Y, z0), seg=SEG_BIG, loop=True)
    make('press_x_slide_collars', bm, 'alu_anodized', head)

    # 滑塊外側的鎖緊把手（細節）
    bm = bmesh.new()
    for s in (-1, 1):
        lathe(bm, [(0, 0), (0.006, 0), (0.006, 0.010), (0.013, 0.012), (0.014, 0.024), (0.011, 0.027), (0, 0.027)],
              base=(s * (COL_X + 0.044), COL_Y + 0.004, 1.20), axis='X' if s > 0 else '-X')
    make('press_x_slide_locks', bm, 'plastic_black', head)

    # 橫樑外殼
    bm = bmesh.new()
    box(bm, BEAM_X, BEAM_Y, BEAM_Z, bevel=0.004)
    make('head_beam', bm, 'paint_cream', head)

    # 橫樑正面的深色飾條（兩支導桿之間）
    bm = bmesh.new()
    box(bm, (-0.468, 0.468), (BEAM_Y[0] - 0.003, BEAM_Y[0] + 0.001), (1.186, 1.214), bevel=0.001)
    make('press_x_beam_stripe', bm, 'plastic_black', head)

    # 兩支導桿（一個物件）＋兩端固定座
    bm = bmesh.new()
    for z in ROD_ZS:
        cyl(bm, (ROD_X[0], ROD_Y, z), ROD_R, ROD_X[1] - ROD_X[0], axis='X')
    make('head_rods', bm, 'steel_chrome', head)
    bm = bmesh.new()
    for s in (-1, 1):
        box(bm, mirror_x(s, 0.474, 0.506), (ROD_Y - 0.022, BEAM_Y[0] + 0.001),
            (ROD_ZS[0] - 0.024, ROD_ZS[1] + 0.024), bevel=0.003)
    make('press_x_rod_brackets', bm, 'alu_dark', head)

    # 行程限位環（上導桿，刮刀座行程外側；細節）
    bm = bmesh.new()
    for s in (-1, 1):
        x0 = s * 0.200 - 0.007
        lathe(bm, [(ROD_R + 0.0003, 0), (0.015, 0), (0.015, 0.014), (ROD_R + 0.0003, 0.014)],
              base=(x0, ROD_Y, ROD_ZS[1]), axis='X', loop=True)
        cyl(bm, (s * 0.200, ROD_Y, ROD_ZS[1] + 0.013), 0.004, 0.010, seg=SEG_TINY)
    make('press_x_stroke_stops', bm, 'alu_dark', head)

    # 網框夾臂 ×2：吊架從橫樑垂下，接一支沿 Y 的橫桿（規格：Z[0.985,1.010]）。
    for s, tag in ((-1, 'L'), (1, 'R')):
        w = ARM_BAR_HALF_W
        bm = bmesh.new()
        box(bm, mirror_x(s, ARM_X - 0.022, ARM_X + 0.022), (ARM_HANGER_Y0, ARM_BAR_Y[1]),
            (ARM_BAR_Z[1] - 0.002, BEAM_Z[0] + 0.001), bevel=0.003)                              # 吊架
        box(bm, mirror_x(s, ARM_X - w, ARM_X + w), ARM_BAR_Y, ARM_BAR_Z, bevel=0.003)            # 橫桿
        make(f'frame_arm_{tag}', bm, 'alu_dark', head)

        # 橫桿下方的 C 形夾槽（細節，開口朝內）：外側腹板＋下托條＋上壓條。
        #   轉接框（頂 0.980、底 0.953、外緣 |X| = 0.31）從正面沿 Y 滑進槽裡，
        #   上壓條離框頂 0.6 mm、下托條離框底 1.2 mm。如果動畫要讓轉接框垂直進出，把這個節點隱藏即可。
        bm = bmesh.new()
        box(bm, mirror_x(s, ARM_X + w - 0.014, ARM_X + w), ARM_BAR_Y,
            (0.944, ARM_BAR_Z[0] + 0.001), bevel=0.002)                                          # 外側腹板
        box(bm, mirror_x(s, 0.290, ARM_X + w), ARM_BAR_Y, (0.944, 0.9518), bevel=0.0015)         # 下托條
        box(bm, mirror_x(s, 0.287, ARM_X + w - 0.013), ARM_BAR_Y,
            (0.9806, ARM_BAR_Z[0] + 0.0005), bevel=0.001)                                        # 上壓條
        make(f'press_x_frame_channel_{tag}', bm, 'alu_dark', head)

        # 吊架外側的微調旋鈕（細節）
        bm = bmesh.new()
        lathe(bm, [(0, 0), (0.005, 0), (0.005, 0.008), (0.012, 0.010), (0.013, 0.022), (0.010, 0.025), (0, 0.025)],
              base=(s * (ARM_X + 0.021), (ARM_HANGER_Y0 + ARM_BAR_Y[1]) / 2, 1.075), axis='X' if s > 0 else '-X')
        make(f'press_x_arm_adjust_{tag}', bm, 'plastic_black', head)

        # 旋鈕底下的墊圈（細節，固定在夾臂上）
        bm = bmesh.new()
        for ky in CLAMP_KNOB_YS:
            cyl(bm, (s * ARM_X, ky, ARM_BAR_Z[1] - 0.0005), 0.015, 0.002, chamfer=0.0005)
        make(f'press_x_clamp_washers_{tag}', bm, 'steel_chrome', head)

        # 鎖緊旋鈕：六瓣旋鈕頭＋軸環＋朝下的螺桿（螺桿藏在上桿裡）；原點照規格
        for i, ky in enumerate(CLAMP_KNOB_YS, start=1):
            kx, kz = s * ARM_X, CLAMP_KNOB_Z
            bm = bmesh.new()
            n = 48
            star = [((0.0185 + 0.003 * math.cos(6 * 2 * math.pi * k / n)) * math.cos(2 * math.pi * k / n) + kx,
                     (0.0185 + 0.003 * math.cos(6 * 2 * math.pi * k / n)) * math.sin(2 * math.pi * k / n) + ky)
                    for k in range(n)]
            prism(bm, star, kz - 0.010, kz + 0.010, plane='XY')
            cyl(bm, (kx, ky, kz + 0.010), 0.011, 0.003, chamfer=0.001)                   # 頂蓋
            cyl(bm, (kx, ky, ARM_BAR_Z[1] + 0.0016), 0.010, kz - 0.010 - ARM_BAR_Z[1] - 0.0014)   # 軸環
            cyl(bm, (kx, ky, ARM_BAR_Z[0] + 0.002), 0.005, ARM_BAR_Z[1] - ARM_BAR_Z[0], seg=SEG_TINY)  # 螺桿
            make(f'clamp_knob_{tag}{i}', bm, 'plastic_black', head, origin=(kx, ky, kz))


# ══════════════════════════════════════════════════════════════════════════════
# 6. 轉接框（掛在 adapter_frame；規格用相對座標，這裡加上 ANCHOR 換成世界座標）
# ══════════════════════════════════════════════════════════════════════════════
def build_adapter(frame):
    ax, ay, az = ANCHOR

    # 鋁框
    bm = bmesh.new()
    frame4(bm, ax, ay, AD_OUT_W, AD_OUT_D, AD_PROFILE_W, (az + AD_PROFILE_Z[0], az + AD_PROFILE_Z[1]), bevel=0.002)
    make('adapter_profile', bm, 'alu_anodized', frame)

    # 轉接板：中央開窗的薄板
    bm = bmesh.new()
    z0, z1 = az + AD_PLATE_Z[0], az + AD_PLATE_Z[1]
    rect_loft(bm, [(AD_OUT_W / 2, AD_OUT_D / 2, z0), (AD_OUT_W / 2, AD_OUT_D / 2, z1),
                   (AD_WINDOW_W / 2, AD_WINDOW_D / 2, z1), (AD_WINDOW_W / 2, AD_WINDOW_D / 2, z0)],
              center=(ax, ay), loop=True)
    make('adapter_plate', bm, 'alu_dark', frame, flat=True)

    # 扣片：每邊兩片，一半壓在模板邊框頂面（相對 z = 0.004），一半鎖在轉接板上
    bm = bmesh.new()
    zt = (az + AD_PLATE_Z[1], az + AD_PLATE_Z[1] + 0.002)
    in_x = STENCIL_W / 2 - 0.008          # 扣片伸到模板邊框上多少（邊框寬 0.010，留 2 mm 不蓋到油墨區）
    in_y = STENCIL_D / 2 - 0.008
    for s in (-1, 1):
        for t in (-1, 1):
            box(bm, mirror_x(s, in_x, AD_WINDOW_W / 2 + 0.014), (ay + t * 0.07 - 0.015, ay + t * 0.07 + 0.015),
                zt, bevel=0.0006, bevel_seg=1)
            cyl(bm, (ax + s * (AD_WINDOW_W / 2 + 0.007), ay + t * 0.07, zt[1]), 0.003, 0.0012, seg=SEG_TINY)
            ylo, yhi = (in_y, AD_WINDOW_D / 2 + 0.014) if s > 0 else (-(AD_WINDOW_D / 2 + 0.014), -in_y)
            box(bm, (ax + t * 0.06 - 0.015, ax + t * 0.06 + 0.015), (ay + ylo, ay + yhi), zt, bevel=0.0006, bevel_seg=1)
            cyl(bm, (ax + t * 0.06, ay + s * (AD_WINDOW_D / 2 + 0.007), zt[1]), 0.003, 0.0012, seg=SEG_TINY)
    make('adapter_tabs', bm, 'stainless', frame)

    # 正面的拉把：裝版時握著它把轉接框沿 Y 滑進夾臂（細節）
    bm = bmesh.new()
    fy = ay - AD_OUT_D / 2                               # 鋁框正面
    hz = az + (AD_PROFILE_Z[0] + AD_PROFILE_Z[1]) / 2
    for s in (-1, 1):
        cyl(bm, (ax + s * 0.055, fy + 0.001, hz), 0.004, 0.024, axis='-Y', seg=SEG_TINY)
    cyl(bm, (ax - 0.068, fy - 0.022, hz), 0.0055, 0.136, axis='X', chamfer=0.001)
    make('press_x_adapter_handle', bm, 'plastic_black', frame)

    # 覆墨後的油墨薄層（網頁會套遮罩圖、換色）
    uv_plane('ink_film', STENCIL_W, STENCIL_D, (ax, ay, az + INK_FILM_Z), 'ink', frame)


# ══════════════════════════════════════════════════════════════════════════════
# 7. 刮刀座（掛在 carriage；網頁沿 X 移動 carriage，範圍 ±0.095）
# ══════════════════════════════════════════════════════════════════════════════
def build_carriage(carriage):
    # 套在導桿上的滑塊
    bm = bmesh.new()
    box(bm, BLOCK_X, BLOCK_Y, BLOCK_Z, bevel=0.004)
    make('carriage_block', bm, 'alu_dark', carriage)

    # 導桿襯套、正面蓋板、頂部閥座（細節）
    bm = bmesh.new()
    for s in (-1, 1):
        for z in ROD_ZS:
            lathe(bm, [(ROD_R + 0.0003, 0), (0.015, 0), (0.015, 0.007), (0.013, 0.009), (ROD_R + 0.0003, 0.009)],
                  base=(s * BLOCK_X[1], ROD_Y, z), axis='X' if s > 0 else '-X', loop=True)
    make('press_x_carriage_bushings', bm, 'alu_anodized', carriage)
    bm = bmesh.new()
    box(bm, (-0.058, 0.058), (BLOCK_Y[0] - 0.0035, BLOCK_Y[0] + 0.0005), (1.160, 1.268), bevel=0.0012)
    make('press_x_carriage_cover', bm, 'paint_grey', carriage)
    bm = bmesh.new()
    box(bm, (-0.042, 0.042), (0.008, 0.052), (BLOCK_Z[1] - 0.001, BLOCK_Z[1] + 0.026), bevel=0.003)
    make('press_x_valve_block', bm, 'plastic_black', carriage)
    bm = bmesh.new()
    box(bm, (-HOSE_MAST_HW, HOSE_MAST_HW), (0.020, 0.042), (BLOCK_Z[1] + 0.024, HOSE_MAST_TOP), bevel=0.002)
    make('press_x_hose_mast', bm, 'plastic_black', carriage)

    # 往前伸出的懸臂
    bm = bmesh.new()
    box(bm, CARM_X, CARM_Y, CARM_Z, bevel=0.003)
    make('carriage_arm', bm, 'alu_dark', carriage)

    # 氣壓缸本體 ×2（不含活塞桿）：方形端蓋＋缸筒＋懸臂下方的導套；頂端接頭＋氣管繞到管線立柱頂端
    hc = CYL_CAP / 2
    for name, (x, y), port_dx in (('cyl_squeegee', CYL_SQ_XY, -0.010), ('cyl_flood', CYL_FL_XY, 0.010)):
        bm = bmesh.new()
        z0, z1 = CYL_BODY_Z
        box(bm, (x - hc, x + hc), (y - hc, y + hc), (z0, z0 + 0.012), bevel=0.002)                # 下端蓋
        box(bm, (x - hc, x + hc), (y - hc, y + hc), (z1 - 0.012, z1), bevel=0.002)                # 上端蓋
        cyl(bm, (x, y, z0 + 0.011), CYL_R, z1 - z0 - 0.022)                               # 缸筒
        lathe(bm, [(0, -0.013), (0.0085, -0.013), (0.011, -0.010), (0.011, 0.001), (0, 0.001)],
              base=(x, y, CARM_Z[0]))                                                     # 導套
        make(name, bm, 'alu_anodized', carriage)

        px = x + port_dx
        bm = bmesh.new()
        cyl(bm, (px, y, z1 - 0.001), 0.0045, 0.010, seg=SEG_TINY, chamfer=0.001)
        make(f'press_x_{name}_port', bm, 'steel_chrome', carriage)
        top = HOSE_MAST_TOP
        tube(f'press_x_{name}_hose', [(px, y, z1 + 0.007), (px, y, z1 + 0.060), (px * 0.9, y + 0.012, top - 0.050),
                                      (px * 0.5, -0.006, top - 0.012), (px * 0.3, 0.026, top - 0.018)],
             0.003, 'rubber_black', carriage)

    build_squeegee(carriage)
    build_floodbar(carriage)

    # 刮刀和回墨刀之間的一條油墨：圓頭長條（沿 Y 的膠囊形，斷面壓成 0.012 × 0.008 的橢圓）
    bm = bmesh.new()
    half = BEAD_LEN / 2
    cap = BEAD_W / 2
    arc = [math.radians(a) for a in (22.5, 45.0, 67.5)]
    prof = ([(0.0, -half)]
            + [(math.sin(a), -half + cap * (1 - math.cos(a))) for a in arc]            # −Y 端的圓頭
            + [(1.0, -half + cap), (1.0, half - cap)]                                  # 中段
            + [(math.sin(a), half - cap * (1 - math.cos(a))) for a in reversed(arc)]   # +Y 端的圓頭
            + [(0.0, half)])
    S = Matrix.Translation(Vector(BEAD_ORIGIN)) @ Matrix.Diagonal((BEAD_W / 2, 1.0, BEAD_H / 2, 1.0))
    lathe(bm, prof, axis='Y', seg=16, M=S)
    make('ink_bead', bm, 'ink', carriage, origin=BEAD_ORIGIN)


def build_squeegee(carriage):
    """刮刀：空物件 squeegee 的原點在膠條刃口中心。
    膠條和夾座用「刃口為原點」的區域座標建模，再以刃口為軸傾斜 15°（上端倒向 +X）。
    區域座標：膠條斷面 x[−厚, 0]、z[0, 高]；傾斜後最低的那條稜線正好是原點，也就是刃口。"""
    sq = empty('squeegee', SQ_ORIGIN, carriage)
    T = Matrix.Translation(Vector(SQ_ORIGIN)) @ Matrix.Rotation(math.radians(SQ_TILT_DEG), 4, 'Y')
    half = SQ_LEN / 2

    # 膠條
    bm = bmesh.new()
    box(bm, (-SQ_T, 0.0), (-half, half), (0.0, SQ_EXPOSED + SQ_CLAMPED), bevel=0, M=T)
    make('squeegee_blade', bm, 'squeegee_pu', sq)

    # 鋁夾座（跟著傾斜）＋固定螺絲＋接活塞桿的直立接頭
    bm = bmesh.new()
    hx0, hx1 = -SQ_T - 0.0055, 0.0055
    hz0, hz1 = SQ_EXPOSED, SQ_EXPOSED + 0.029
    box(bm, (hx0, hx1), (-half, half), (hz0, hz1), bevel=0.0015, M=T)
    for i in range(5):
        y = -0.100 + 0.050 * i
        cyl(bm, (hx0 + 0.0005, y, hz0 + 0.011), 0.0035, 0.0025, axis='-X', seg=SEG_TINY, M=T)
    jx, jy = CYL_SQ_XY
    box(bm, (jx - 0.012, jx + 0.012), (jy - 0.014, jy + 0.014), (1.004, 1.032), bevel=0.002)
    make('squeegee_holder', bm, 'alu_anodized', sq)

    # 活塞桿：垂直往上伸進 cyl_squeegee（抬起 0.03 時頂端仍在缸體內）
    bm = bmesh.new()
    cyl(bm, (jx, jy, 1.030), PISTON_R, ROD_TOP_Z - 1.030)
    make('squeegee_rod', bm, 'steel_chrome', sq)


def build_floodbar(carriage):
    """回墨刀：空物件 floodbar 的原點在刀刃中心；刀片直立。"""
    fl = empty('floodbar', FL_ORIGIN, carriage)
    fx, fy, fz = FL_ORIGIN
    half = FL_LEN / 2

    # 刀片
    bm = bmesh.new()
    box(bm, (fx - FL_T / 2, fx + FL_T / 2), (fy - half, fy + half), (fz, fz + FL_H), bevel=0)
    make('floodbar_blade', bm, 'stainless', fl, flat=True)

    # 夾座（刀片上緣插在裡面）＋固定螺絲＋接活塞桿的接頭
    bm = bmesh.new()
    hx0, hx1 = fx - 0.002, fx + 0.016
    hz0, hz1 = fz + FL_H - 0.012, fz + FL_H + 0.011
    box(bm, (hx0, hx1), (fy - half, fy + half), (hz0, hz1), bevel=0.0015)
    for i in range(5):
        y = fy - 0.100 + 0.050 * i
        cyl(bm, (hx1 - 0.0005, y, hz0 + 0.010), 0.0035, 0.0025, axis='X', seg=SEG_TINY)
    jx, jy = CYL_FL_XY
    box(bm, (jx - 0.010, jx + 0.010), (jy - 0.014, jy + 0.014), (hz1 - 0.001, 1.030), bevel=0.002)
    make('floodbar_holder', bm, 'alu_anodized', fl)

    # 活塞桿：垂直往上伸進 cyl_flood
    bm = bmesh.new()
    cyl(bm, (jx, jy, 1.028), PISTON_R, ROD_TOP_Z - 1.028)
    make('floodbar_rod', bm, 'steel_chrome', fl)


# ══════════════════════════════════════════════════════════════════════════════
# 8. 被印物（掛在 substrate）
# ══════════════════════════════════════════════════════════════════════════════
def build_substrate(sub):
    sx, sy, sz = SUBSTRATE
    bm = bmesh.new()
    box(bm, (sx - PAPER_W / 2, sx + PAPER_W / 2), (sy - PAPER_D / 2, sy + PAPER_D / 2), (sz, sz + PAPER_T), bevel=0)
    make('paper', bm, 'paper', sub, flat=True)
    # 兩個印刷層（網頁會套上分色遮罩、換成紅／黑）；這裡先都用 ink 材質
    uv_plane('print_red', STENCIL_W, STENCIL_D, (sx, sy, sz + PRINT_RED_Z), 'ink', sub)
    uv_plane('print_black', STENCIL_W, STENCIL_D, (sx, sy, sz + PRINT_BLACK_Z), 'ink', sub)


# ══════════════════════════════════════════════════════════════════════════════
# 9. 自我檢查、匯出
# ══════════════════════════════════════════════════════════════════════════════
# 規格 3.1–3.5 的每一個名稱 → 父物件
EXPECTED_PARENT = {
    'press_root': None,
    # 3.1 固定零件
    **{n: 'press_root' for n in (
        'press_cabinet', 'press_feet', 'press_door', 'press_door_handle', 'press_panel', 'press_lcd',
        'press_btn_1', 'press_btn_2', 'press_btn_3', 'press_btn_4', 'press_btn_5', 'press_estop',
        'press_tray', 'table_pedestal', 'vac_table', 'vac_holes', 'reg_pin_1', 'reg_pin_2', 'reg_pin_3',
        'press_columns', 'press_column_cap', 'press_lift_knob', 'air_unit',
        'pedal_base', 'pedal_plate', 'pedal_cable', 'head', 'substrate')},
    # 3.2 印刷頭
    **{n: 'head' for n in (
        'head_slide', 'head_beam', 'head_rods', 'frame_arm_L', 'frame_arm_R',
        'clamp_knob_L1', 'clamp_knob_L2', 'clamp_knob_R1', 'clamp_knob_R2',
        'screen_anchor', 'adapter_frame', 'carriage')},
    # 3.3 轉接框
    **{n: 'adapter_frame' for n in ('adapter_profile', 'adapter_plate', 'adapter_tabs', 'ink_film')},
    # 3.4 刮刀座
    **{n: 'carriage' for n in (
        'carriage_block', 'carriage_arm', 'cyl_squeegee', 'cyl_flood', 'squeegee', 'floodbar', 'ink_bead')},
    **{n: 'squeegee' for n in ('squeegee_holder', 'squeegee_blade', 'squeegee_rod')},
    **{n: 'floodbar' for n in ('floodbar_blade', 'floodbar_holder', 'floodbar_rod')},
    # 3.5 被印物
    **{n: 'substrate' for n in ('paper', 'print_red', 'print_black')},
}
EMPTIES = {'press_root': (0, 0, 0), 'head': (0, 0, 0), 'carriage': (0, 0, 0), 'screen_anchor': ANCHOR,
           'adapter_frame': ANCHOR, 'squeegee': SQ_ORIGIN, 'floodbar': FL_ORIGIN, 'substrate': SUBSTRATE}


def design_check():
    """只用尺寸常數算的間隙檢查：改了第 1 節的數字之後，哪裡會撞到這裡先擋下來。"""
    tilt = math.radians(SQ_TILT_DEG)
    rim_in_x = STENCIL_W / 2 - STENCIL_RIM_W                 # 模板邊框內側 |X| = 0.12
    rim_in_y = (WORK_Y - STENCIL_D / 2 + STENCIL_RIM_W, WORK_Y + STENCIL_D / 2 - STENCIL_RIM_W)
    frame_top = ANCHOR[2] + AD_PROFILE_Z[1]                  # 轉接框頂面 0.980
    checks = [
        ('真空平台頂面 = 被印物底面', abs(TABLE_Z[1] - SUBSTRATE[2]) < 1e-9),
        ('定位點低於轉接板底面', REG_PIN_TOP < ANCHOR[2] + AD_PLATE_Z[0]),
        ('扣片底面 = 模板邊框頂面', abs(AD_PLATE_Z[1] - STENCIL_RIM_TOP) < 1e-9),
        ('轉接框頂面低於夾臂橫桿底', frame_top < ARM_BAR_Z[0]),
        ('刮刀走到最左仍在邊框內側', SQ_ORIGIN[0] - SQ_T * math.cos(tilt) - CARRIAGE_TRAVEL > -rim_in_x),
        ('回墨刀走到最右仍在邊框內側', FL_ORIGIN[0] + FL_T / 2 + CARRIAGE_TRAVEL < rim_in_x),
        ('刮刀、回墨刀的長度在邊框內側', rim_in_y[0] < WORK_Y - max(SQ_LEN, FL_LEN) / 2
                                        and WORK_Y + max(SQ_LEN, FL_LEN) / 2 < rim_in_y[1]),
        ('油墨條在刮刀和回墨刀之間', SQ_ORIGIN[0] + BEAD_H * math.tan(tilt) < BEAD_ORIGIN[0] - BEAD_W / 2
                                    and BEAD_ORIGIN[0] + BEAD_W / 2 < FL_ORIGIN[0] - FL_T / 2),
        ('刀具抬起後高過轉接框（裝版時轉接框從底下滑過）', min(SQ_ORIGIN[2], FL_ORIGIN[2]) + BLADE_LIFT > frame_top),
        ('活塞桿抬起後仍在缸體內', ROD_TOP_Z + BLADE_LIFT < CYL_BODY_Z[1] - 0.012),
        ('刮刀座走到底不會碰到夾臂', BLOCK_X[1] + CARRIAGE_TRAVEL < ARM_X - ARM_BAR_HALF_W),
        ('印刷頭升起後滑座不會頂到連接板', SLIDE_Z[1] + 0.008 + HEAD_LIFT < CAP_Z[0]),
        ('夾臂吊架讓開後旋鈕', CLAMP_KNOB_YS[1] + 0.022 < ARM_HANGER_Y0),
        ('印刷頭升起後管線立柱低於連接板', HOSE_MAST_TOP + HEAD_LIFT < CAP_Z[0]),
        ('踏板踩平時不會碰到底座', PEDAL_HINGE[2] - 0.012 > PEDAL_BASE_C[2] + PEDAL_BASE_SIZE[2] / 2),
    ]
    failed = [label for label, ok in checks if not ok]
    if failed:
        raise SystemExit('尺寸檢查失敗：\n  ' + '\n  '.join(failed))


def self_check():
    problems = []
    for name, parent in EXPECTED_PARENT.items():
        obj = OBJ.get(name)
        if obj is None:
            problems.append(f'缺少物件 {name}')
            continue
        got = obj.parent.name if obj.parent else None
        if got != parent:
            problems.append(f'{name} 的父物件是 {got}，應該是 {parent}')
    for name, pos in EMPTIES.items():
        obj = OBJ[name]
        if obj.type != 'EMPTY':
            problems.append(f'{name} 應該是空物件')
        if (world_of(obj) - Vector(pos)).length > 1e-6:
            problems.append(f'{name} 的世界位置 {tuple(world_of(obj))} ≠ {pos}')
        if any(abs(a) > 1e-9 for a in obj.rotation_euler) or any(abs(s - 1) > 1e-9 for s in obj.scale):
            problems.append(f'{name} 的旋轉／縮放不是 0／1')
    for obj in OBJ.values():
        if obj.name not in EXPECTED_PARENT and not obj.name.startswith('press_x_'):
            problems.append(f'細節零件 {obj.name} 沒有 press_x_ 前綴')
        if obj.name != bpy.data.objects[obj.name].name or '.' in obj.name:
            problems.append(f'名稱被 Blender 改掉：{obj.name}')
    if problems:
        raise SystemExit('自我檢查失敗：\n  ' + '\n  '.join(problems))


def main():
    design_check()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    OBJ.clear()
    MAT.clear()
    MAT.update(build_materials())

    # ── 空物件骨架（位置照規格；旋轉 0、縮放 1）
    root = empty('press_root', (0, 0, 0))
    head = empty('head', (0, 0, 0), root)
    empty('screen_anchor', ANCHOR, head)
    adapter = empty('adapter_frame', ANCHOR, head)
    carriage = empty('carriage', (0, 0, 0), head)
    substrate = empty('substrate', SUBSTRATE, root)

    # ── 各部位
    build_cabinet(root)
    build_panel(root)
    build_tray_and_table(root)
    build_columns(root)
    build_air_unit(root)
    build_pedal(root)
    build_head(head)
    build_adapter(adapter)
    build_carriage(carriage)
    build_substrate(substrate)

    self_check()
    bpy.context.view_layer.update()

    # ── 匯出 GLB（修改器在匯出時套用；不輸出貼圖、動畫、相機、燈光）
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_yup=True,
                              export_animations=False, export_cameras=False, export_lights=False)

    # ── 另存 .blend（不留 .blend1 備份檔）
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, check_existing=False)

    n_mesh = sum(1 for o in OBJ.values() if o.type == 'MESH')
    print(f'[build_press] 物件 {len(OBJ)} 個（網格 {n_mesh}、空物件 {len(OBJ) - n_mesh}）')
    print(f'[build_press] GLB  → {OUT_GLB}（{os.path.getsize(OUT_GLB) / 1024:.0f} KB）')
    print(f'[build_press] BLEND → {OUT_BLEND}')


if __name__ == '__main__':
    main()
