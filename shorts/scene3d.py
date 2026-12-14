"""出来事を 3D で再現する、小さな 3D レンダラー（numpy + Pillow だけで動く）。

ローポリ（角ばった簡単な立体）のジオラマ風。物体を時間で動かし、カメラも少し動かして
「何が起きたか」を目で見て分かるようにする。

使い方（stories.yaml の場面）:
  art:
    recon: ball_over_gate      # 下の RECONS にある再現の名前
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
SS = 2               # なめらかにするための拡大描画の倍率
NEAR = 0.15


# ---------------------------------------------------------------- 形
@dataclass
class Mesh:
    v: np.ndarray                     # 頂点 (N,3)
    f: list[tuple[int, ...]]          # 面（外から見て反時計回り）
    c: list[tuple[int, int, int]]     # 面の色

    def moved(self, m: np.ndarray, t: np.ndarray) -> "Mesh":
        return Mesh(self.v @ m.T + t, self.f, self.c)


def _merge(*ms: Mesh) -> Mesh:
    v, f, c, off = [], [], [], 0
    for m in ms:
        v.append(m.v)
        f += [tuple(i + off for i in face) for face in m.f]
        c += m.c
        off += len(m.v)
    return Mesh(np.vstack(v), f, c)


def rot(x=0.0, y=0.0, z=0.0) -> np.ndarray:
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return ry @ rx @ rz


def box(w, h, d, col, x=0.0, y=0.0, z=0.0) -> Mesh:
    """底面の中心が (x, y, z) の箱。"""
    a, b = w / 2, d / 2
    v = np.array([[-a, 0, -b], [a, 0, -b], [a, 0, b], [-a, 0, b],
                  [-a, h, -b], [a, h, -b], [a, h, b], [-a, h, b]], float) + [x, y, z]
    f = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    return Mesh(v, f, [col] * 6)


def cyl(r, h, col, n=14, x=0.0, y=0.0, z=0.0, top=None) -> Mesh:
    """縦向きの円柱（底面の中心が (x, y, z)）。"""
    v = []
    for k in range(n):
        a = 2 * math.pi * k / n
        v.append([math.cos(a) * r, 0, math.sin(a) * r])
    for k in range(n):
        a = 2 * math.pi * k / n
        v.append([math.cos(a) * r, h, math.sin(a) * r])
    f = [(k, n + k, n + (k + 1) % n, (k + 1) % n) for k in range(n)]
    f.append(tuple(range(n)))
    f.append(tuple(n + k for k in reversed(range(n))))
    return Mesh(np.array(v, float) + [x, y, z], f, [col] * n + [col, top or col])


def sphere(r, col, n=12, x=0.0, y=0.0, z=0.0, col2=None) -> Mesh:
    lat, lon = n // 2, n
    v = []
    for i in range(lat + 1):
        th = math.pi * i / lat
        for j in range(lon):
            ph = 2 * math.pi * j / lon
            v.append([r * math.sin(th) * math.cos(ph), r * math.cos(th), r * math.sin(th) * math.sin(ph)])
    f, c = [], []
    for i in range(lat):
        for j in range(lon):
            a, b = i * lon + j, i * lon + (j + 1) % lon
            f.append((a, b, b + lon, a + lon))
            c.append(col2 if col2 and (i + j) % 3 == 0 else col)
    return Mesh(np.array(v, float) + [x, y, z], f, c)


def prism_roof(w, h, d, col, x=0.0, y=0.0, z=0.0) -> Mesh:
    a, b = w / 2, d / 2
    v = np.array([[-a, 0, -b], [a, 0, -b], [a, 0, b], [-a, 0, b], [0, h, -b], [0, h, b]], float) + [x, y, z]
    f = [(0, 4, 1), (2, 5, 3), (0, 3, 5, 4), (1, 4, 5, 2), (0, 1, 2, 3)]
    return Mesh(v, f, [col] * 5)


# ---------------------------------------------------------------- 部品（人・乗り物・建物）
SKIN = (250, 214, 180)


def scaled(m: Mesh, sx=1.0, sy=1.0, sz=1.0) -> Mesh:
    return Mesh(m.v * np.array([sx, sy, sz]), m.f, m.c)


def _limb(w, length, d, col, pivot, ang, end_col=None, end_r=0.0) -> Mesh:
    """肩や腰から下にぶら下がる手足（pivot を中心に x 軸まわりに ang だけ振る）。"""
    parts = [box(w, length, d, col, y=-length)]
    if end_col:
        parts.append(sphere(end_r, end_col, n=8, y=-length - end_r * 0.3))
    return _merge(*parts).moved(rot(x=ang), np.array(pivot, float))


def person(shirt=(80, 140, 220), pants=(60, 60, 80), hair=(50, 40, 35), h=1.7, walk=0.0, arms_up=0.0) -> Mesh:
    """立っている人（足元が原点、+z 向き）。walk は歩きの位相、arms_up は両手を上げる量（0〜1）。"""
    s = h / 1.7
    sw = math.sin(walk) * 0.5 if walk else 0.0
    shoe = (40, 36, 40)
    legs = []
    for dx, a in ((-0.1, sw), (0.1, -sw)):
        leg = _merge(box(0.17 * s, 0.78 * s, 0.19 * s, pants, y=-0.78 * s),
                     box(0.19 * s, 0.1 * s, 0.3 * s, shoe, y=-0.86 * s, z=0.05 * s))
        legs.append(leg.moved(rot(x=a * 0.7), np.array([dx * s, 0.86 * s, 0])))
    torso = scaled(cyl(0.25, 0.64, shirt, n=10), 1.0 * s, s, 0.62 * s).moved(rot(), np.array([0, 0.8 * s, 0]))
    arms = []
    for dx, a in ((-0.31, -sw), (0.31, sw)):
        ang = a * 0.8 + arms_up * math.pi * 0.92
        arms.append(_limb(0.12 * s, 0.54 * s, 0.14 * s, shirt, (dx * s, 1.38 * s, 0), ang, SKIN, 0.07 * s))
    neck = cyl(0.07 * s, 0.12 * s, SKIN, n=8, y=1.42 * s)
    head = sphere(0.17 * s, SKIN, n=14, y=1.62 * s)
    capm = sphere(0.182 * s, hair, n=14, y=1.645 * s)
    half = len(capm.f) * 3 // 7
    cap = Mesh(capm.v, capm.f[:half], capm.c[:half])  # 上の方だけ（髪）
    eyes = [box(0.035 * s, 0.05 * s, 0.02 * s, (30, 30, 35), x=dx * s, y=1.62 * s, z=0.163 * s) for dx in (-0.06, 0.06)]
    return _merge(*legs, torso, *arms, neck, head, cap, *eyes)


def bicycle(col=(220, 60, 60)) -> Mesh:
    wheels = [cyl(0.34, 0.06, (40, 40, 45), n=16).moved(rot(z=math.pi / 2), np.array([0.03, 0.34, dz]))
              for dz in (-0.55, 0.55)]
    frame = [box(0.06, 0.06, 1.1, col, y=0.5), box(0.06, 0.45, 0.06, col, y=0.45, z=-0.2),
             box(0.5, 0.06, 0.06, (40, 40, 45), y=0.95, z=0.5)]
    return _merge(*wheels, *frame)


def motorbike(col=(40, 90, 200)) -> Mesh:
    wheels = [cyl(0.32, 0.12, (30, 30, 35), n=16).moved(rot(z=math.pi / 2), np.array([0.06, 0.32, dz]))
              for dz in (-0.7, 0.7)]
    body = [box(0.35, 0.35, 1.1, col, y=0.45), box(0.6, 0.06, 0.06, (40, 40, 45), y=1.0, z=0.6)]
    return _merge(*wheels, *body)


def building(w, h, d, wall, roof=None, x=0.0, z=0.0, rows=3, cols=4) -> Mesh:
    parts = [box(w, h, d, wall, x=x, z=z)]
    for r in range(rows):
        for k in range(cols):
            wx = x - w / 2 + (k + 0.5) * w / cols
            wy = (r + 0.35) * h / rows
            parts.append(box(w / cols * 0.5, h / rows * 0.45, 0.05, (150, 200, 235), x=wx, y=wy, z=z + d / 2))
    if roof:
        parts.append(prism_roof(w * 1.08, h * 0.35, d * 1.08, roof, x=x, y=h, z=z))
    return _merge(*parts)


def tree(x, z, s=1.0) -> Mesh:
    return _merge(cyl(0.12 * s, 1.0 * s, (120, 85, 55), n=8, x=x, z=z),
                  sphere(0.7 * s, (80, 160, 90), n=8, x=x, y=1.5 * s, z=z))


def train(length=12.0, col=(245, 245, 245), stripe=(240, 120, 40)) -> Mesh:
    parts = [box(2.8, 3.2, length, col, y=0.3), box(2.85, 0.35, length, stripe, y=1.2)]
    for k in range(int(length // 2.2)):
        parts.append(box(2.9, 0.9, 1.2, (60, 80, 110), y=1.9, z=-length / 2 + 1.4 + k * 2.2))
    parts.append(box(2.0, 1.0, 0.1, (60, 80, 110), y=2.0, z=length / 2))
    return _merge(*parts)


# ---------------------------------------------------------------- 描画
@dataclass
class Camera:
    eye: tuple[float, float, float]
    target: tuple[float, float, float]
    fov: float = 48.0
    cy: float = 0.64      # 注視点を画面のどの高さに置くか（下の方＝字幕と重ならない）


@dataclass
class Frame3D:
    floor: list[Mesh] = field(default_factory=list)    # 地面・道路など（いつも最初に描く）
    meshes: list[Mesh] = field(default_factory=list)
    shadows: list[tuple[float, float, float]] = field(default_factory=list)  # (x, z, 半径) 足元の濃い影
    ground_n: tuple[float, float, float] = (0.0, 1.0, 0.0)   # 影を落とす地面（法線と高さ）
    ground_d: float = 0.0
    fog: float = 0.012          # 遠くほど空の色に溶ける（奥行き感）
    flash: float = 0.0          # ぶつかった瞬間の白い光（0〜1）
    sky: tuple = ((120, 180, 236), (236, 244, 250))
    clouds: bool = True         # 屋内では False


def _clip_near(cam_pts: np.ndarray) -> np.ndarray:
    """カメラの手前（z < NEAR）にはみ出した多角形を切り取る。"""
    out = []
    n = len(cam_pts)
    for i in range(n):
        a, b = cam_pts[i], cam_pts[(i + 1) % n]
        ina, inb = a[2] >= NEAR, b[2] >= NEAR
        if ina:
            out.append(a)
        if ina != inb:
            k = (NEAR - a[2]) / (b[2] - a[2])
            out.append(a + (b - a) * k)
    return np.array(out)


def _sky(top, bottom, with_clouds: bool = True) -> Image.Image:
    """空のグラデーション＋太陽の光＋ふんわりした雲（毎回同じなのでキャッシュする）。"""
    w, h = W * SS // 4, H * SS // 4
    g = np.linspace(0, 1, h)[:, None]
    arr = np.array(top) * (1 - g) + np.array(bottom) * g
    arr = np.repeat(arr[:, None, :], w, axis=1)
    yy, xx = np.mgrid[0:h, 0:w]
    glow = np.exp(-(((xx - w * 0.18) ** 2 + (yy - h * 0.12) ** 2) / (2 * (w * 0.35) ** 2)))[..., None]
    arr = arr * (1 - glow * 0.5) + np.array([255, 250, 232]) * glow * 0.5
    img = Image.fromarray(arr.clip(0, 255).astype(np.uint8), "RGB")
    if not with_clouds:
        return img.resize((W * SS, H * SS), Image.BICUBIC)
    clouds = Image.new("L", (w, h), 0)
    cd = ImageDraw.Draw(clouds)
    rng = np.random.default_rng(7)
    for _ in range(7):
        cx, cy = rng.uniform(0, w), rng.uniform(h * 0.04, h * 0.32)
        for _k in range(5):
            r = rng.uniform(w * 0.04, w * 0.08)
            ox, oy = rng.uniform(-w * 0.09, w * 0.09), rng.uniform(-r * 0.3, r * 0.3)
            cd.ellipse([cx + ox - r * 1.6, cy + oy - r, cx + ox + r * 1.6, cy + oy + r], fill=150)
    clouds = clouds.filter(ImageFilter.GaussianBlur(w * 0.012))
    img = Image.composite(Image.new("RGB", (w, h), (255, 255, 255)), img, clouds)
    return img.resize((W * SS, H * SS), Image.BICUBIC)


_SKY_CACHE: dict = {}
_VIGNETTE: list = []
LIGHT = np.array([-0.45, 0.8, 0.4])
LIGHT = LIGHT / np.linalg.norm(LIGHT)
SUN = np.array([1.0, 0.97, 0.9])
SKYTINT = np.array([0.9, 0.95, 1.08])


def _vignette() -> Image.Image:
    if not _VIGNETTE:
        yy, xx = np.mgrid[0:H // 8, 0:W // 8]
        r = np.sqrt(((xx - W / 16) / (W / 16)) ** 2 + ((yy - H / 16) / (H / 16)) ** 2)
        m = (255 * (1 - 0.28 * np.clip(r - 0.55, 0, 1) ** 1.5)).astype(np.uint8)
        _VIGNETTE.append(Image.fromarray(m, "L").resize((W, H), Image.BICUBIC))
    return _VIGNETTE[0]


def render(frame: Frame3D, cam: Camera, sky=None) -> Image.Image:
    sky = tuple(sky or frame.sky)
    key = (sky, frame.clouds)
    if key not in _SKY_CACHE:
        _SKY_CACHE[key] = _sky(*sky, with_clouds=frame.clouds)
    img = _SKY_CACHE[key].copy()
    fogc = np.array(sky[1], float)
    d = ImageDraw.Draw(img, "RGBA")
    e, tg = np.array(cam.eye, float), np.array(cam.target, float)
    fw = tg - e
    fw /= np.linalg.norm(fw)
    rt = np.cross(fw, [0, 1, 0])
    rt /= np.linalg.norm(rt)
    up = np.cross(rt, fw)
    focal = (H * SS / 2) / math.tan(math.radians(cam.fov) / 2)
    cx, cy = W * SS / 2, H * SS * cam.cy

    def to_cam(p):
        q = p - e
        return np.stack([q @ rt, q @ up, q @ fw], 1)

    def to_screen(c):
        z = np.maximum(c[:, 2], NEAR)
        return np.stack([cx + c[:, 0] / z * focal, cy - c[:, 1] / z * focal], 1)

    def shade(col, n, depth):
        lam = max(0.0, float(np.dot(n, LIGHT)))
        hemi = 0.5 + 0.5 * n[1]                      # 上を向いた面は空の光を多く受ける
        c = np.array(col, float) * (0.5 * (0.75 + 0.25 * hemi) * SKYTINT + 0.62 * lam * SUN)
        f = 1 - math.exp(-max(0.0, depth) * frame.fog)
        c = c * (1 - f) + fogc * f
        return tuple(int(v) for v in np.clip(c, 0, 255))

    def faces(m: Mesh):
        cam_v = to_cam(m.v)
        for face, col in zip(m.f, m.c):
            idx = list(face)
            p3 = m.v[idx]
            n = np.cross(p3[1] - p3[0], p3[2] - p3[0])
            nn = np.linalg.norm(n)
            if nn < 1e-9:
                continue
            n /= nn
            if np.dot(n, e - p3.mean(0)) <= 0:   # 裏向きの面は描かない
                continue
            c = cam_v[idx]
            if (c[:, 2] < NEAR).all():
                continue
            if (c[:, 2] < NEAR).any():
                c = _clip_near(c)
                if len(c) < 3:
                    continue
            depth = float(c[:, 2].mean())
            yield depth, [tuple(p) for p in to_screen(c)], shade(col, n, depth)

    for m in frame.floor:  # 地面・道路は先に（奥行きの並べ替えに入れると物を隠してしまう）
        for _, pts, fill in sorted(faces(m), key=lambda p: -p[0]):
            d.polygon(pts, fill=fill)
    # 影：物の形を光の向きに地面へ投げる（やわらかくぼかす）
    gn, gd = np.array(frame.ground_n, float), frame.ground_d
    denom = float(gn @ LIGHT)
    mask = Image.new("L", (W * SS // 2, H * SS // 2), 0)
    md = ImageDraw.Draw(mask)
    for m in frame.meshes:
        hgt = m.v @ gn - gd
        if (hgt < -0.05).all():
            continue
        proj = m.v - LIGHT[None, :] * (hgt / denom)[:, None]
        cv = to_cam(proj)
        sp = to_screen(cv) / 2
        for face in m.f:
            idx = list(face)
            if (cv[idx, 2] < NEAR).any():
                continue
            md.polygon([tuple(p) for p in sp[idx]], fill=255)
    for sx, sz, r in frame.shadows:  # 足元の濃い影
        ring = np.array([[sx + math.cos(a) * r, 0.02, sz + math.sin(a) * r * 0.8]
                         for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)])
        c = to_cam(ring)
        if (c[:, 2] > NEAR).all():
            md.polygon([tuple(p) for p in to_screen(c) / 2], fill=255)
    small = mask.resize((mask.width // 4, mask.height // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(2))
    mask = small.resize((W * SS, H * SS), Image.BILINEAR).point(lambda v: int(v * 0.42))
    img = Image.composite(Image.new("RGB", img.size, (40, 46, 70)), img, mask)
    d = ImageDraw.Draw(img, "RGBA")
    polys = [p for m in frame.meshes for p in faces(m)]
    polys.sort(key=lambda p: -p[0])   # 遠い面から描く
    for _, pts, fill in polys:
        d.polygon(pts, fill=fill, outline=tuple(int(ch * 0.78) for ch in fill), width=SS)
    out = img.resize((W, H), Image.LANCZOS)
    out = Image.composite(out, Image.new("RGB", (W, H), (10, 14, 30)), _vignette())
    if frame.flash > 0:
        out = Image.blend(out, Image.new("RGB", (W, H), (255, 255, 255)), min(0.85, frame.flash))
    return out.convert("RGBA")


# ---------------------------------------------------------------- 再現シーン
def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def ground(size=60.0, col=(120, 180, 110), tile=3.0) -> Mesh:
    """少しずつ色の違うタイルを並べた地面（奥行きが分かりやすくなる）。"""
    rng = np.random.default_rng(int(sum(col)))
    v, f, c = [], [], []
    n = int(size // tile)
    for i in range(n):
        for j in range(n):
            x0, z0 = -size / 2 + i * tile, -size / 2 + j * tile
            k = len(v)
            v += [[x0, 0, z0], [x0, 0, z0 + tile], [x0 + tile, 0, z0 + tile], [x0 + tile, 0, z0]]
            f.append((k, k + 1, k + 2, k + 3))
            j_ = rng.uniform(0.94, 1.05)
            c.append(tuple(int(min(255, ch * j_)) for ch in col))
    return Mesh(np.array(v, float), f, c)


def dust(center, age: float, n: int = 9, col=(235, 228, 210)) -> Mesh:
    """ぶつかった所から広がる土ぼこり（age 秒たつと消える）。"""
    if age < 0 or age > 0.9:
        return Mesh(np.zeros((0, 3)), [], [])
    parts = []
    for k in range(n):
        a = 2 * math.pi * k / n
        r = 0.2 + age * 1.6
        size = 0.22 * (1 - age / 0.9) + 0.04
        parts.append(sphere(size, col, n=6, x=center[0] + math.cos(a) * r, y=center[1] + 0.15 + age * 0.5 * (k % 3),
                            z=center[2] + math.sin(a) * r))
    return _merge(*parts)


def _shake(t: float, at: float, amp: float = 0.25) -> np.ndarray:
    """ぶつかった瞬間のカメラの揺れ。"""
    if t < at or t > at + 0.5:
        return np.zeros(3)
    k = (1 - (t - at) / 0.5) * amp
    return np.array([math.sin(t * 71) * k, math.sin(t * 53 + 1) * k, 0.0])


def _path(t: float, keys: list) -> tuple[np.ndarray, np.ndarray]:
    """カメラの動き：(時刻, eye, target) のキーフレームをなめらかにつなぐ。"""
    if t <= keys[0][0]:
        return np.array(keys[0][1], float), np.array(keys[0][2], float)
    for (t0, e0, g0), (t1, e1, g1) in zip(keys, keys[1:]):
        if t <= t1:
            q = _ease((t - t0) / (t1 - t0))
            return (np.array(e0) * (1 - q) + np.array(e1) * q, np.array(g0) * (1 - q) + np.array(g1) * q)
    return np.array(keys[-1][1], float), np.array(keys[-1][2], float)


def road(length=60.0, width=7.0, z=0.0) -> Mesh:
    parts = [box(length, 0.03, width, (110, 112, 120), z=z)]
    for k in range(-int(length // 4), int(length // 4)):
        parts.append(box(1.6, 0.04, 0.15, (240, 240, 240), x=k * 4.0, z=z))
    return _merge(*parts)


def _fence_line(x0, x1, z, gap=None, col=(120, 130, 120)) -> list[Mesh]:
    out = []
    for x in np.arange(x0, x1, 1.2):
        if gap is None or not (gap[0] < x < gap[1]):
            out.append(box(0.08, 1.6, 0.08, col, x=x, z=z))
    out.append(box(x1 - x0, 0.08, 0.08, col, x=(x0 + x1) / 2, y=1.55, z=z))
    return out


def pole(x, z, h=7.0) -> Mesh:
    """電柱。"""
    return _merge(cyl(0.16, h, (170, 165, 155), n=8, x=x, z=z), box(1.4, 0.1, 0.1, (90, 90, 95), x=x, y=h - 0.6, z=z))


def recon_ball_over_gate(t: float, dur: float):
    """校庭から蹴ったボールが門を越えて道路へ。走ってきたバイクがよけて転倒。"""
    fr = Frame3D(fog=0.01)
    fr.floor += [ground(col=(214, 186, 140)), road(z=9.0), box(60, 0.05, 1.6, (190, 190, 195), z=6.6)]
    fr.meshes += [building(12, 6, 5, (245, 240, 226), (120, 130, 150), x=-10, z=-6, rows=2, cols=5),
                  tree(-14, 2), tree(9, -3, 1.2), tree(13, 1), pole(-6, 7.6), pole(10, 7.6)]
    fr.meshes += _fence_line(-14, 15, 5.5, gap=(0.3, 3.7))
    fr.meshes += [box(0.25, 1.4, 0.25, (90, 90, 95), x=0.4, z=5.5), box(0.25, 1.4, 0.25, (90, 90, 95), x=3.6, z=5.5),
                  box(3.0, 1.1, 0.06, (150, 150, 160), x=2.0, z=5.5)]  # 門扉
    goal_x = 2.0
    fr.meshes += [box(0.12, 2.2, 0.12, (250, 250, 250), x=goal_x - 3, z=5.7),
                  box(0.12, 2.2, 0.12, (250, 250, 250), x=goal_x + 3, z=5.7),
                  box(6.1, 0.12, 0.12, (250, 250, 250), x=goal_x, y=2.2, z=5.7)]
    kick = 0.7
    kid_z = -1.2 + _ease(t / kick) * 1.2
    fr.meshes.append(person((80, 160, 230), (40, 50, 80), h=1.35, walk=t * 10 if t < kick else 0)
                     .moved(rot(), np.array([2.0, 0, kid_z])))
    fr.shadows.append((2.0, kid_z, 0.3))
    fly = 1.4
    if t < kick:
        b = np.array([2.0, 0.14, kid_z + 0.45])
    else:
        q = min(1.0, (t - kick) / fly)
        b = np.array([2.0 + q * 0.6, 0.14 + 4.0 * q * (1 - q) * 2.4, kid_z + 0.45 + q * 9.0])
        if q >= 1.0:  # 道路を転がる
            r = t - kick - fly
            b = np.array([2.6 + r * 1.2, 0.14, kid_z + 9.45])
    fr.meshes.append(sphere(0.28, (250, 250, 250), n=10, col2=(30, 30, 30)).moved(rot(y=t * 6, x=t * 9), b))
    hit = kick + fly + 0.2
    bx = 16 - (t / hit) * 13.0 if t < hit else 3.0 - min(1.0, (t - hit) / 0.6) * 1.6
    tilt = 0.0 if t < hit else _ease((t - hit) / 0.45) * 1.35
    bike = _merge(motorbike(), person((140, 120, 95), (60, 55, 50), (200, 200, 205), h=1.6).moved(rot(), np.array([0, 0.4, 0])))
    fr.meshes.append(bike.moved(rot(y=-math.pi / 2), np.zeros(3)).moved(rot(x=-tilt), np.array([bx, 0, 10.0])))
    fr.meshes.append(dust((bx, 0, 10.0), t - hit - 0.3))
    fr.flash = max(0.0, 0.7 - (t - hit - 0.3) * 4) if t > hit + 0.3 else 0.0
    # カメラ：子どもの後ろから → ボールを追って上へ → 道路を見下ろす
    eye, tgt = _path(t, [(0.0, (4.8, 2.8, -6.0), (2.0, 0.7, 0.6)),
                         (kick + 0.3, (7.0, 3.5, -1.0), (2.2, 2.0, 4.5)),
                         (hit - 0.4, (10.0, 4.2, 15.5), (2.5, 1.2, 8.0)),
                         (dur, (8.5, 3.6, 15.0), (2.5, 0.6, 9.5))])
    return fr, Camera(eye=tuple(eye + _shake(t, hit + 0.3)), target=tuple(tgt), fov=50, cy=0.6)


def recon_bike_collision(t: float, dur: float):
    """坂道を下ってきた自転車が、歩いていた人とぶつかる。"""
    slope = 0.12
    gm = rot(z=-slope)
    fr = Frame3D(fog=0.01, ground_n=tuple(gm @ np.array([0, 1.0, 0])), ground_d=0.0)
    fr.floor += [ground(col=(150, 190, 120)).moved(gm, np.array([0, -0.05, 0])),
                 box(60, 0.03, 8, (110, 112, 120)).moved(gm, np.zeros(3)),
                 box(60, 0.04, 0.15, (240, 240, 240), z=3.6).moved(gm, np.zeros(3)),
                 box(60, 0.04, 0.15, (240, 240, 240), z=-3.6).moved(gm, np.zeros(3))]
    for x, w, wall, roof in ((-12, 8, (245, 238, 225), (150, 70, 60)), (-2, 7, (230, 235, 240), (70, 90, 120)),
                             (7, 8, (245, 230, 230), (90, 110, 80)), (16, 7, (236, 228, 210), (120, 80, 60))):
        fr.meshes.append(building(w, 6, 5, wall, roof, x=x, z=-8).moved(rot(), np.array([0, -x * math.tan(slope), 0])))
    for x in (-15, -5, 5, 14):
        fr.meshes.append(pole(x, -4.6).moved(rot(), np.array([0, -x * math.tan(slope), 0])))
    fr.meshes += [tree(-18, 6), tree(17, 6), tree(3, 7)]
    hit = 2.4
    bx = -16 + min(t, hit) * 6.0 if t < hit else -16 + hit * 6.0 + _ease((t - hit) / 0.5) * 0.8
    by = -bx * math.tan(slope)
    lean = 0.0 if t < hit else _ease((t - hit) / 0.5) * 1.2
    rider = _merge(bicycle(), person((80, 160, 230), (40, 50, 80), h=1.35).moved(rot(), np.array([0, 0.35, -0.1])))
    fr.meshes.append(rider.moved(rot(y=math.pi / 2), np.zeros(3)).moved(gm @ rot(x=lean), np.array([bx, by, 0.8])))
    wx = 0.6 - min(t, hit) * 0.5
    fall = 0.0 if t < hit + 0.1 else _ease((t - hit - 0.1) / 0.6) * 1.4
    walker = person((150, 120, 180), (70, 70, 80), (190, 190, 195), h=1.6, walk=t * 6 if t < hit else 0,
                    arms_up=0.6 * _ease((t - hit) / 0.2) if t > hit else 0)
    fr.meshes.append(walker.moved(rot(y=-math.pi / 2), np.zeros(3))
                     .moved(rot(z=-fall), np.array([wx, -wx * math.tan(slope), 0.8])))
    fr.meshes.append(dust((wx, -wx * math.tan(slope), 0.8), t - hit))
    fr.flash = max(0.0, 0.8 - (t - hit) * 4) if t > hit else 0.0
    # カメラ：坂の上から自転車を追う → ぶつかる瞬間に寄る
    eye, tgt = _path(t, [(0.0, (-20, 4.5, 7.5), (-14, 1.6, 0.8)),
                         (hit - 0.4, (-6, 3.2, 7.0), (-0.5, 1.0, 0.8)),
                         (hit + 0.6, (-2.5, 2.4, 5.2), (0.2, 0.6, 0.8)),
                         (dur, (-1.0, 2.6, 5.6), (0.5, 0.4, 0.8))])
    return fr, Camera(eye=tuple(eye + _shake(t, hit)), target=tuple(tgt), fov=50)


def recon_train_station(t: float, dur: float):
    """駅のホームに電車が入ってくる（人は描かない）。"""
    fr = Frame3D(fog=0.016, sky=((150, 175, 215), (236, 230, 222)))
    fr.floor.append(ground(col=(150, 135, 115)))
    for x in range(-40, 40, 2):  # 枕木とレール
        fr.floor.append(box(0.35, 0.08, 2.6, (110, 80, 55), x=x, z=0.0))
    fr.floor += [box(80, 0.15, 0.12, (185, 185, 192), z=-0.8), box(80, 0.15, 0.12, (185, 185, 192), z=0.8)]
    fr.meshes += [box(80, 1.0, 4.0, (195, 195, 200), z=-4.0), box(80, 0.03, 0.5, (250, 210, 60), y=1.0, z=-2.6)]
    for x in range(-32, 34, 8):  # 屋根の柱・ベンチ・駅名標
        fr.meshes += [box(0.25, 3.6, 0.25, (120, 125, 135), x=x, y=1.0, z=-5.0),
                      box(1.6, 0.45, 0.5, (90, 130, 190), x=x + 3, y=1.0, z=-4.8)]
    fr.meshes += [box(2.6, 0.9, 0.12, (255, 255, 255), x=-6, y=2.6, z=-3.2),
                  box(80, 0.25, 4.4, (90, 95, 105), y=4.6, z=-4.4),
                  box(80, 4.0, 0.4, (200, 190, 175), y=0, z=6.5)]  # 向こう側の壁
    arrive = max(1.0, dur * 0.6)
    tz = -40 + _ease(t / arrive) * 38
    fr.meshes.append(train(14).moved(rot(y=math.pi / 2), np.array([tz, 0, 0])))
    fr.meshes.append(train(14).moved(rot(y=math.pi / 2), np.array([tz - 14.5, 0, 0])))
    # ライトの光（電車の前）
    fr.meshes.append(box(0.3, 0.3, 0.05, (255, 250, 200), x=tz + 7.05, y=1.4, z=0.0).moved(rot(), np.zeros(3)))
    eye, tgt = _path(t, [(0.0, (11.0, 2.6, 3.4), (-12.0, 1.2, -1.8)),
                         (dur, (7.0, 2.8, 3.6), (-6.0, 1.2, -2.0))])
    return fr, Camera(eye=tuple(eye), target=tuple(tgt), fov=50)


def recon_crowded_train(t: float, dur: float):
    """満員電車の車内。"""
    fr = Frame3D(fog=0.02, sky=((200, 205, 210), (230, 232, 236)), clouds=False)
    sway = math.sin(t * 2.2) * 0.04
    fr.floor.append(box(20, 0.05, 4.0, (150, 140, 130)))
    fr.meshes += [box(20, 0.05, 4.2, (240, 240, 236), y=2.4), box(20, 2.4, 0.1, (225, 228, 232), z=-1.9)]
    for k in range(-4, 5):
        fr.meshes += [box(1.6, 0.8, 0.06, (150, 200, 235), x=k * 2.2, y=1.2, z=-1.84),
                      box(1.2, 0.06, 0.12, (255, 255, 240), x=k * 2.2, y=2.36, z=0.0)]  # 窓と天井の灯り
        fr.meshes += [box(0.05, 0.3, 0.05, (200, 200, 200), x=k * 2.2 + 0.6 + sway * 3, y=1.95, z=0.7),
                      cyl(0.09, 0.03, (240, 220, 80), n=10, x=k * 2.2 + 0.6 + sway * 3, y=1.88, z=0.7)]  # つり革
    fr.meshes.append(box(20, 0.04, 0.04, (190, 190, 195), y=2.15, z=0.7))
    fr.meshes += [box(20, 0.45, 0.6, (60, 90, 150), y=0.45, z=-1.55)]  # 座席
    rng = np.random.default_rng(3)
    cols = [(90, 110, 140), (60, 60, 70), (140, 160, 200), (200, 120, 130), (110, 150, 110), (80, 80, 90)]
    for i in range(18):
        x = -7 + (i % 9) * 1.65 + rng.uniform(-0.25, 0.25)
        z = -0.9 + (i // 9) * 0.9 + rng.uniform(-0.15, 0.15)
        sw = math.sin(t * 2.2 + i * 0.7) * 0.05
        fr.meshes.append(person(cols[i % len(cols)], (50, 50, 60), h=rng.uniform(1.55, 1.8))
                         .moved(rot(y=rng.uniform(-0.8, 0.8)), np.array([x + sw, 0, z])))
    eye, tgt = _path(t, [(0.0, (-3.0, 1.7, 3.4), (1.0, 1.3, -1.0)), (dur, (2.0, 1.75, 3.2), (-1.0, 1.3, -1.0))])
    return fr, Camera(eye=tuple(eye + np.array([0, sway, 0])), target=tuple(tgt), fov=60)


def recon_vote_scale(t: float, dur: float):
    """一票の重さの天秤。1 人と 5 人がつり合う＝一票の重さが 5 倍違う。"""
    fr = Frame3D(fog=0.006, sky=((30, 40, 92), (110, 122, 180)), clouds=False)
    fr.floor.append(ground(col=(70, 80, 130), tile=2.0))
    gold, dark = (235, 190, 70), (90, 75, 40)
    fr.meshes += [cyl(1.4, 0.5, (60, 66, 110), n=16), cyl(0.7, 0.3, gold, n=14, y=0.5),
                  cyl(0.16, 3.2, gold, n=10, y=0.8), sphere(0.3, gold, n=10, y=4.1)]
    ang = 0.25 * _ease(t / 1.2) * (1 - _ease((t - 1.6) / 1.2))  # 揺れてからつり合う
    beam_m = rot(z=ang)
    pivot = np.array([0, 3.9, 0])
    fr.meshes.append(box(6.4, 0.22, 0.3, gold).moved(beam_m, pivot))
    for side, n_people, col in ((-1, 1, (230, 90, 90)), (1, 5, (90, 140, 230))):
        end = beam_m @ np.array([side * 3.0, 0, 0]) + pivot
        pan_y = end[1] - 1.8
        fr.meshes.append(cyl(1.3, 0.12, gold, n=18, x=end[0], y=pan_y, z=0))
        # 皿は左右のふちから吊る（真ん中に棒を通すと人に刺さって見えるため）
        fr.meshes.append(box(2.7, 0.06, 0.06, dark, x=end[0], y=end[1] - 0.05, z=0))
        for dx in (-1.3, 1.3):
            fr.meshes.append(box(0.05, 1.8, 0.05, dark, x=end[0] + dx, y=pan_y, z=0))
        for k in range(n_people):
            ox = (k % 3 - 1) * 0.55 if n_people > 1 else 0
            oz = (k // 3) * 0.55 - 0.25 if n_people > 1 else 0
            fr.meshes.append(person(col, (60, 60, 70), h=1.2).moved(rot(), np.array([end[0] + ox, pan_y + 0.12, oz])))
    eye, tgt = _path(t, [(0.0, (-2.0, 5.0, 17.0), (0, 2.6, 0)), (dur, (2.0, 4.2, 16.0), (0, 2.4, 0))])
    return fr, Camera(eye=tuple(eye), target=tuple(tgt), fov=44, cy=0.62)


def recon_post_box(t: float, dur: float):
    """大事な郵便が、まちがった私書箱に入れられてしまう。"""
    fr = Frame3D(fog=0.02, sky=((215, 210, 200), (238, 234, 226)), clouds=False)
    fr.floor += [ground(col=(200, 195, 185), tile=1.5), box(12, 4.0, 0.4, (235, 230, 220), z=-2.0)]
    for r in range(4):
        for k in range(6):
            fr.meshes += [box(1.1, 0.75, 0.1, (195, 165, 95), x=-3.1 + k * 1.24, y=0.6 + r * 0.85, z=-1.78),
                          box(0.5, 0.06, 0.04, (90, 70, 40), x=-3.1 + k * 1.24, y=0.9 + r * 0.85, z=-1.72)]
    fr.meshes += [cyl(0.45, 1.6, (220, 40, 40), n=16, x=4.0, z=1.0, top=(200, 30, 30)),
                  box(3.0, 1.0, 0.8, (150, 120, 90), x=4.2, z=-1.2)]
    walk = min(1.0, t / 1.4)
    wx = 3.0 - walk * 3.0
    fr.meshes.append(person((70, 110, 170), (40, 50, 80), h=1.7, walk=t * 8 if walk < 1 else 0)
                     .moved(rot(y=math.pi), np.array([wx, 0, 0.2])))
    q = _ease((t - 1.5) / 0.9)
    start = np.array([wx + 0.3, 1.2, 0.5])
    goal = np.array([-1.86, 2.2, -1.5])
    p = start + (goal - start) * q + np.array([0, math.sin(q * math.pi) * 0.6, 0])
    fr.meshes.append(box(0.7, 0.45, 0.06, (120, 180, 255)).moved(rot(z=q * 6.3), p))
    if t > 2.4 and int(t * 4) % 2 == 0:  # まちがった箱が赤く光る
        fr.meshes.append(box(1.16, 0.8, 0.1, (240, 60, 60), x=-1.86, y=1.88, z=-1.62))
    eye, tgt = _path(t, [(0.0, (3.5, 2.2, 6.5), (1.0, 1.4, -0.5)),
                         (1.6, (2.0, 2.4, 5.5), (-0.5, 1.6, -1.0)),
                         (dur, (-0.6, 2.4, 3.6), (-1.6, 2.0, -1.6))])
    return fr, Camera(eye=tuple(eye), target=tuple(tgt), fov=52, cy=0.66)


RECONS = {
    "ball_over_gate": recon_ball_over_gate,
    "bike_collision": recon_bike_collision,
    "train_station": recon_train_station,
    "crowded_train": recon_crowded_train,
    "vote_scale": recon_vote_scale,
    "post_box": recon_post_box,
}


def frame(name: str, t: float, dur: float) -> Image.Image:
    fr, cam = RECONS[name](t, dur)
    return render(fr, cam)
