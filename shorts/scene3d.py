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
from PIL import Image, ImageDraw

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


def person(shirt=(80, 140, 220), pants=(60, 60, 80), hair=(50, 40, 35), h=1.7, walk=0.0) -> Mesh:
    """立っている人（足元が原点、+z 向き）。walk は歩きの位相（足を前後に振る）。"""
    s = h / 1.7
    sw = math.sin(walk) * 0.18 * s
    legs = [box(0.16 * s, 0.8 * s, 0.18 * s, pants, x=dx * s, z=dz)
            for dx, dz in ((-0.1, sw), (0.1, -sw))]
    torso = box(0.46 * s, 0.62 * s, 0.26 * s, shirt, y=0.8 * s)
    arms = [box(0.12 * s, 0.56 * s, 0.14 * s, shirt, x=dx * s, y=0.84 * s, z=-dz)
            for dx, dz in ((-0.3, sw), (0.3, -sw))]
    head = sphere(0.17 * s, SKIN, n=10, y=1.6 * s)
    cap = sphere(0.18 * s, hair, n=10, y=1.64 * s)
    cap = Mesh(cap.v, [f for f, vv in zip(cap.f, range(len(cap.f))) if vv < len(cap.f) // 2],
               cap.c[: len(cap.f) // 2])  # 上半分だけ（髪）
    return _merge(*legs, torso, *arms, head, cap)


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
    shadows: list[tuple[float, float, float]] = field(default_factory=list)  # (x, z, 半径)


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


def _sky(top=(150, 200, 240), bottom=(232, 242, 250)) -> Image.Image:
    g = np.linspace(0, 1, H * SS)[:, None]
    arr = (np.array(top) * (1 - g) + np.array(bottom) * g).astype(np.uint8)
    return Image.fromarray(np.repeat(arr[:, None, :], W * SS, axis=1), "RGB")


_SKY_CACHE: dict = {}
LIGHT = np.array([-0.45, 0.8, 0.4])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


def render(frame: Frame3D, cam: Camera, sky=((150, 200, 240), (232, 242, 250))) -> Image.Image:
    key = tuple(sky)
    if key not in _SKY_CACHE:
        _SKY_CACHE[key] = _sky(*sky)
    img = _SKY_CACHE[key].copy()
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
            k = 0.62 + 0.38 * max(0.0, float(np.dot(n, LIGHT)))
            fill = tuple(int(min(255, ch * k)) for ch in col)
            yield float(c[:, 2].mean()), [tuple(p) for p in to_screen(c)], fill

    def draw(pts, fill):
        d.polygon(pts, fill=fill, outline=tuple(int(ch * 0.72) for ch in fill), width=SS)

    for m in frame.floor:  # 地面・道路は先に（奥行きの並べ替えに入れると物を隠してしまう）
        for _, pts, fill in sorted(faces(m), key=lambda p: -p[0]):
            d.polygon(pts, fill=fill)
    # 影（地面に落ちる丸い影）
    for sx, sz, r in frame.shadows:
        ring = np.array([[sx + math.cos(a) * r, 0.02, sz + math.sin(a) * r * 0.8]
                         for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)])
        c = to_cam(ring)
        if (c[:, 2] > NEAR).all():
            d.polygon([tuple(p) for p in to_screen(c)], fill=(0, 0, 0, 60))
    polys = [p for m in frame.meshes for p in faces(m)]
    polys.sort(key=lambda p: -p[0])   # 遠い面から描く
    for _, pts, fill in polys:
        draw(pts, fill)
    return img.resize((W, H), Image.LANCZOS).convert("RGBA")


# ---------------------------------------------------------------- 再現シーン
def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def ground(size=60.0, col=(120, 180, 110)) -> Mesh:
    return box(size, 0.02, size, col, y=-0.02)


def road(length=60.0, width=7.0, z=0.0) -> Mesh:
    parts = [box(length, 0.03, width, (110, 112, 120), z=z)]
    for k in range(-int(length // 4), int(length // 4)):
        parts.append(box(1.6, 0.04, 0.15, (240, 240, 240), x=k * 4.0, z=z))
    return _merge(*parts)


def recon_ball_over_gate(t: float, dur: float):
    """校庭から蹴ったボールが門を越えて道路へ。走ってきたバイクがよけて転倒。"""
    fr = Frame3D()
    fr.floor += [ground(col=(214, 186, 140)), road(z=9.0)]
    fr.meshes += [building(10, 5, 4, (240, 236, 222), x=-9, z=-1, rows=2, cols=4)]
    for x in np.arange(-14, 15, 1.2):  # フェンス（門のところは空ける）
        if abs(x - 2.0) > 1.6:
            fr.meshes.append(box(0.08, 1.6, 0.08, (110, 120, 110), x=x, z=5.5))
    fr.meshes += [box(28, 0.08, 0.08, (110, 120, 110), y=1.55, z=5.5),
                  box(0.25, 1.4, 0.25, (90, 90, 95), x=0.4, z=5.5), box(0.25, 1.4, 0.25, (90, 90, 95), x=3.6, z=5.5),
                  box(3.0, 1.1, 0.06, (150, 150, 160), x=2.0, z=5.5)]  # 門扉
    goal_x = 2.0
    fr.meshes += [box(0.12, 2.2, 0.12, (250, 250, 250), x=goal_x - 3, z=6.0 - 0.3),
                  box(0.12, 2.2, 0.12, (250, 250, 250), x=goal_x + 3, z=6.0 - 0.3),
                  box(6.1, 0.12, 0.12, (250, 250, 250), x=goal_x, y=2.2, z=5.7)]
    kick = 0.6
    kid_z = -1.0 + _ease(t / kick) * 1.2
    fr.meshes.append(person((80, 160, 230), (40, 50, 80), h=1.35, walk=t * 9 if t < kick else 0)
                     .moved(rot(), np.array([2.0, 0, kid_z])))
    fr.shadows.append((2.0, kid_z, 0.35))
    # ボール: 蹴ってから門の上を越え、道路へ
    if t < kick:
        b = np.array([2.0, 0.12, kid_z + 0.45])
    else:
        q = min(1.0, (t - kick) / 1.5)
        b = np.array([2.0 + q * 0.6, 0.12 + 4.0 * q * (1 - q) * 2.2, kid_z + 0.45 + q * 9.0])
        if q >= 1.0:  # 道路を転がる
            r = t - kick - 1.5
            b = np.array([2.6 + r * 1.2, 0.12, kid_z + 9.45])
    # ボールは見やすいよう少し大きめに描く
    fr.meshes.append(sphere(0.28, (250, 250, 250), n=8, col2=(30, 30, 30)).moved(rot(y=t * 6), b))
    fr.shadows.append((b[0], b[2], 0.28))
    # バイク: 右から走ってきて、ボールをよけて転ぶ
    hit = kick + 1.6
    bx = 14 - (t / hit) * 11.0 if t < hit else 3.0 - min(1.0, (t - hit) / 0.6) * 1.5
    tilt = 0.0 if t < hit else _ease((t - hit) / 0.5) * 1.35
    bike = _merge(motorbike(), person((140, 120, 95), (60, 55, 50), (200, 200, 205), h=1.6).moved(rot(), np.array([0, 0.4, 0])))
    # 進行方向（-x）に向けてから、進行方向を軸に横へ倒す
    fr.meshes.append(bike.moved(rot(y=-math.pi / 2), np.zeros(3)).moved(rot(x=-tilt), np.array([bx, 0, 10.0])))
    fr.shadows.append((bx, 10.0, 0.9))
    cam = Camera(eye=(2.5 + t * 0.3, 13.0, -6.5), target=(2.5, 0.0, 5.0), fov=50, cy=0.6)
    return fr, cam


def recon_bike_collision(t: float, dur: float):
    """坂道を下ってきた自転車が、歩いていた人とぶつかる。"""
    fr = Frame3D()
    slope = 0.12
    fr.floor += [ground(col=(150, 190, 120)).moved(rot(z=-slope), np.array([0, -0.05, 0])),
                 box(60, 0.03, 8, (110, 112, 120)).moved(rot(z=-slope), np.zeros(3))]
    fr.meshes += [building(8, 6, 5, (245, 238, 225), (150, 70, 60), x=-10, z=-7),
                  building(7, 5, 5, (230, 235, 240), (70, 90, 120), x=-1, z=-7),
                  building(8, 6, 5, (245, 230, 230), (90, 110, 80), x=8, z=-7), tree(-14, 5), tree(13, 5)]
    hit = 2.4
    q = min(t, hit)
    bx = -16 + q * 6.0 if t < hit else -16 + hit * 6.0 + _ease((t - hit) / 0.5) * 0.8
    by = -bx * math.tan(slope)
    lean = 0.0 if t < hit else _ease((t - hit) / 0.5) * 1.2
    rider = _merge(bicycle(), person((80, 160, 230), (40, 50, 80), h=1.35).moved(rot(), np.array([0, 0.35, -0.1])))
    fr.meshes.append(rider.moved(rot(y=math.pi / 2), np.zeros(3))
                     .moved(rot(z=-slope) @ rot(x=lean), np.array([bx, by, 0.8])))
    fr.shadows.append((bx, 0.8, 0.8))
    wx = 0.6 - min(t, hit) * 0.5
    fall = 0.0 if t < hit + 0.1 else _ease((t - hit - 0.1) / 0.6) * 1.4
    walker = person((150, 120, 180), (70, 70, 80), (190, 190, 195), h=1.6, walk=t * 6 if t < hit else 0)
    fr.meshes.append(walker.moved(rot(y=-math.pi / 2), np.zeros(3))
                     .moved(rot(z=-fall), np.array([wx, -wx * math.tan(slope), 0.8])))  # ぶつかられて +x 側へ倒れる
    fr.shadows.append((wx, 0.8, 0.35))
    cam = Camera(eye=(-4 + t * 0.3, 3.6, 9.0), target=(-1.2, 0.9, 0.6), fov=50)
    return fr, cam


def recon_train_station(t: float, dur: float):
    """駅のホームに電車が入ってくる（人は描かない）。"""
    fr = Frame3D()
    fr.floor.append(ground(col=(150, 135, 115)))
    for x in range(-28, 30, 3):  # 枕木とレール
        fr.floor.append(box(0.35, 0.08, 2.6, (110, 80, 55), x=x, z=0.0))
    fr.floor += [box(60, 0.15, 0.12, (170, 170, 178), z=-0.8), box(60, 0.15, 0.12, (170, 170, 178), z=0.8)]
    fr.meshes += [box(60, 1.0, 4.0, (190, 190, 195), z=-4.0), box(60, 0.03, 0.4, (250, 210, 60), y=1.0, z=-2.3)]
    for x in range(-24, 26, 8):  # 屋根の柱
        fr.meshes.append(box(0.2, 3.5, 0.2, (120, 125, 135), x=x, y=1.0, z=-5.0))
    fr.meshes.append(box(60, 0.25, 3.6, (90, 95, 105), y=4.5, z=-4.0))
    tz = -34 + _ease(t / max(1.0, dur * 0.6)) * 32
    fr.meshes.append(train(14).moved(rot(y=math.pi / 2), np.array([tz, 0, 0])))
    fr.meshes.append(train(14).moved(rot(y=math.pi / 2), np.array([tz - 14.5, 0, 0])))
    cam = Camera(eye=(9.0, 2.6, -3.6 + t * 0.1), target=(-12.0, 1.6, 0.3), fov=46)
    return fr, cam


def recon_crowded_train(t: float, dur: float):
    """満員電車の車内。"""
    fr = Frame3D()
    fr.floor.append(box(16, 0.05, 3.0, (150, 140, 130)))
    fr.meshes += [box(16, 0.05, 3.2, (235, 235, 230), y=2.4),
                  box(16, 2.4, 0.1, (225, 228, 232), z=-1.55)]
    for k in range(-3, 4):
        fr.meshes.append(box(1.4, 0.7, 0.06, (150, 200, 235), x=k * 2.2, y=1.2, z=-1.48))
    rng = np.random.default_rng(3)
    cols = [(90, 110, 140), (60, 60, 70), (140, 160, 200), (200, 120, 130), (110, 150, 110), (80, 80, 90)]
    for i in range(14):
        x = -6 + (i % 7) * 1.9 + rng.uniform(-0.3, 0.3)
        z = -0.6 + (i // 7) * 1.0 + rng.uniform(-0.2, 0.2)
        sway = math.sin(t * 2.2 + i) * 0.05
        fr.meshes.append(person(cols[i % len(cols)], (50, 50, 60), h=rng.uniform(1.55, 1.8))
                         .moved(rot(y=rng.uniform(-0.6, 0.6)), np.array([x + sway, 0, z])))
    cam = Camera(eye=(-1 + t * 0.4, 2.0, 6.0), target=(0.0, 1.3, -0.4), fov=55)
    return fr, cam


def recon_vote_scale(t: float, dur: float):
    """一票の重さの天秤。1 人と 5 人がつり合う＝一票の重さが 5 倍違う。"""
    fr = Frame3D()
    fr.floor.append(ground(col=(200, 210, 230)))
    fr.meshes += [cyl(0.5, 0.3, (120, 100, 80), n=12), cyl(0.15, 3.0, (150, 120, 90), n=8, y=0.3)]
    ang = 0.25 * _ease(t / 1.2) * (1 - _ease((t - 1.6) / 1.2))  # 揺れてからつり合う
    beam_m = rot(z=ang)
    pivot = np.array([0, 3.3, 0])
    fr.meshes.append(box(6.0, 0.2, 0.3, (170, 140, 100)).moved(beam_m, pivot))
    for side, n_people, col in ((-1, 1, (230, 90, 90)), (1, 5, (90, 140, 230))):
        end = beam_m @ np.array([side * 2.8, 0, 0]) + pivot
        pan_y = end[1] - 1.6
        fr.meshes.append(cyl(1.3, 0.12, (200, 200, 205), n=16, x=end[0], y=pan_y, z=0))
        # 皿は左右のふちから吊る（真ん中に棒を通すと人に刺さって見えるため）
        fr.meshes.append(box(2.7, 0.06, 0.06, (90, 90, 95), x=end[0], y=end[1] - 0.05, z=0))
        for dx in (-1.3, 1.3):
            fr.meshes.append(box(0.05, 1.6, 0.05, (90, 90, 95), x=end[0] + dx, y=pan_y, z=0))
        for k in range(n_people):
            ox = (k % 3 - 1) * 0.55 if n_people > 1 else 0
            oz = (k // 3) * 0.55 - 0.25 if n_people > 1 else 0
            fr.meshes.append(person(col, (60, 60, 70), h=1.1).moved(rot(), np.array([end[0] + ox, pan_y + 0.12, oz])))
    cam = Camera(eye=(math.sin(t * 0.25) * 2.0, 4.6, 19.0), target=(0, 2.0, 0), fov=44, cy=0.66)
    return fr, cam


def recon_post_box(t: float, dur: float):
    """大事な郵便が、まちがった私書箱に入れられてしまう。"""
    fr = Frame3D()
    fr.floor += [ground(col=(210, 205, 195)), box(9, 4.0, 0.4, (235, 230, 220), z=-2.0)]  # 壁は背景として先に描く
    for r in range(4):
        for k in range(6):
            fr.meshes.append(box(1.1, 0.75, 0.1, (190, 160, 90), x=-3.1 + k * 1.24, y=0.6 + r * 0.85, z=-1.78))
    fr.meshes.append(cyl(0.45, 1.6, (220, 40, 40), n=14, x=4.0, z=1.0, top=(200, 30, 30)))
    walk = min(1.0, t / 1.4)
    wx = 3.0 - walk * 3.0
    fr.meshes.append(person((70, 110, 170), (40, 50, 80), h=1.7, walk=t * 8 if walk < 1 else 0)
                     .moved(rot(y=math.pi), np.array([wx, 0, 0.2])))
    fr.shadows.append((wx, 0.2, 0.4))
    # 手紙: 人の手元から、まちがった箱（左上）へ
    q = _ease((t - 1.5) / 0.9)
    start = np.array([wx + 0.3, 1.2, 0.5])
    goal = np.array([-1.86, 2.2, -1.5])
    p = start + (goal - start) * q
    fr.meshes.append(box(0.7, 0.45, 0.06, (120, 180, 255)).moved(rot(), p))
    if t > 2.4 and int(t * 4) % 2 == 0:  # まちがった箱が赤く光る
        fr.meshes.append(box(1.16, 0.8, 0.1, (240, 60, 60), x=-1.86, y=1.88, z=-1.62))
    cam = Camera(eye=(2.2 - t * 0.2, 2.6, 7.0), target=(-0.8, 1.5, -1.0), fov=52, cy=0.66)
    return fr, cam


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
