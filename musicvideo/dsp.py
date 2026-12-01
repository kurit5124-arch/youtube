"""1サンプルずつ計算する音作りの部品（numba で高速化）。今どきの EDM の「動く音」を作るため。

- svf: うねるフィルター（カットオフを1サンプルごとに変えられる、共振つき）
- unison_saw: 何本ものノコギリ波を少しずつずらして重ねる（太く広がる音）。音程の変化（しゃくり・急降下）も
- drive: 歪み（倍音を足して太く・前に）
- ott: 3つの音域ごとに、小さい音を持ち上げ大きい音を抑える（今の EDM の「密度の高い」音の秘密）
- master: まとめのコンプ → クリッパー → リミッター で、音割れさせずに音圧を上げる
"""
from __future__ import annotations

import numpy as np
from numba import njit

SR = 44100


@njit(cache=True)
def _svf(x, cutoff, q, mode):
    """Cytomic の ZDF ステートバリアブル・フィルター。mode 0=ローパス 1=バンドパス 2=ハイパス"""
    n = len(x)
    y = np.zeros(n)
    ic1 = 0.0
    ic2 = 0.0
    k = 1.0 / q
    for i in range(n):
        fc = min(max(cutoff[i], 20.0), SR * 0.45)
        g = np.tan(np.pi * fc / SR)
        a1 = 1.0 / (1.0 + g * (g + k))
        a2 = g * a1
        a3 = g * a2
        v3 = x[i] - ic2
        v1 = a1 * ic1 + a2 * v3
        v2 = ic2 + a2 * ic1 + a3 * v3
        ic1 = 2.0 * v1 - ic1
        ic2 = 2.0 * v2 - ic2
        if mode == 0:
            y[i] = v2
        elif mode == 1:
            y[i] = v1
        else:
            y[i] = x[i] - k * v1 - v2
    return y


def svf(x, cutoff, q=0.707, mode="lp"):
    c = np.broadcast_to(np.asarray(cutoff, dtype=np.float64), x.shape).copy()
    m = {"lp": 0, "bp": 1, "hp": 2}[mode]
    if x.ndim == 2:
        return np.stack([_svf(x[:, ch].astype(np.float64), c[:, ch], q, m) for ch in range(x.shape[1])], 1)
    return _svf(x.astype(np.float64), c, q, m)


def lp24(x, cutoff, q=0.9):
    return svf(svf(x, cutoff, 0.54, "lp"), cutoff, q, "lp")


@njit(cache=True)
def _saw_blep(freq, phase0):
    n = len(freq)
    y = np.zeros(n)
    ph = phase0
    for i in range(n):
        dt = freq[i] / SR
        ph += dt
        if ph >= 1.0:
            ph -= 1.0
        v = 2.0 * ph - 1.0
        if ph < dt:
            t = ph / dt
            v -= t + t - t * t - 1.0
        elif ph > 1.0 - dt:
            t = (ph - 1.0) / dt
            v -= t * t + t + t + 1.0
        y[i] = v
    return y


def unison_saw(freq, voices=7, detune=0.25, spread=0.8, rng=None):
    """freq: 1サンプルごとの周波数（配列）。detune は半音単位の広がり。ステレオで返す"""
    rng = rng or np.random.default_rng(0)
    n = len(freq)
    out = np.zeros((n, 2))
    for v in range(voices):
        pos = (v - (voices - 1) / 2) / max(1, (voices - 1) / 2)  # -1〜1
        cents = pos * detune * (1 if v % 2 else 0.85)
        s = _saw_blep(freq * 2 ** (cents / 12), rng.random())
        pan = pos * spread
        out[:, 0] += s * np.sqrt(0.5 * (1 - pan))
        out[:, 1] += s * np.sqrt(0.5 * (1 + pan))
    return out / np.sqrt(voices)


def pitch_curve(n, midi, glide_from=None, glide_t=0.03, dive_at=None, dive_semis=-12, dive_t=0.25):
    """音程の動き（半音）：前の音からすべる、最後に急降下する（フューチャーレイブの定番）"""
    t = np.arange(n) / SR
    m = np.full(n, float(midi))
    if glide_from is not None:
        m += (glide_from - midi) * np.exp(-t / glide_t)
    if dive_at is not None:
        k = t > dive_at
        x = np.clip((t[k] - dive_at) / dive_t, 0, 1)
        m[k] += dive_semis * x ** 2
    return 440.0 * 2 ** ((m - 69) / 12)


def env_adsr(n, a=0.005, d=0.1, s=0.7, r=0.05, hold=None):
    """hold 秒おさえて離す ADSR（n は離したあとの余韻を含む長さ）"""
    hold = n / SR - r if hold is None else hold
    t = np.arange(n) / SR
    e = np.where(t < a, t / max(a, 1e-6), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-6)))
    rel = t > hold
    if rel.any():
        level = e[np.argmax(rel) - 1] if np.argmax(rel) > 0 else s
        e[rel] = level * np.exp(-(t[rel] - hold) / max(r, 1e-6) * 3)
    return e


def drive(x, amount=2.0, mix=1.0):
    """歪み：倍音を足して太く。大きい音ほど丸まる"""
    y = np.tanh(x * amount) / np.tanh(amount)
    return x * (1 - mix) + y * mix


def widen(x, amount=0.3):
    """左右の広がりを増やす（真ん中はそのまま）"""
    mid = (x[:, 0] + x[:, 1]) / 2
    side = (x[:, 0] - x[:, 1]) / 2 * (1 + amount)
    return np.stack([mid + side, mid - side], 1)


def mono_low(x, f=120):
    """低音は真ん中にまとめる（クラブで鳴らしても崩れない）"""
    low = svf(x, f, 0.707, "lp")
    high = x - low
    lm = low.mean(axis=1, keepdims=True)
    return high + lm


@njit(cache=True)
def _follow(e, att, rel):
    out = np.zeros(len(e))
    v = 0.0
    for i in range(len(e)):
        c = att if e[i] > v else rel
        v += (e[i] - v) * c
        out[i] = v
    return out


def _env(x, att_ms=5, rel_ms=80):
    m = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    return _follow(m, 1 - np.exp(-1 / (att_ms * SR / 1000)), 1 - np.exp(-1 / (rel_ms * SR / 1000))) + 1e-7


def compress(x, thr_db=-18, ratio=4, att_ms=5, rel_ms=120, makeup_db=0.0, upward=0.0, up_thr_db=-40):
    """コンプレッサー（upward>0 なら小さい音を持ち上げる、OTT 的）"""
    e = _env(x, att_ms, rel_ms)
    db = 20 * np.log10(e)
    gain = np.where(db > thr_db, (thr_db - db) * (1 - 1 / ratio), 0.0)
    if upward:
        gain += np.where((db < thr_db) & (db > up_thr_db - 30), np.minimum((thr_db - db) * upward, 12), 0.0)
    g = 10 ** ((gain + makeup_db) / 20)
    return x * (g[:, None] if x.ndim == 2 else g)


def ott(x, depth=0.5):
    """3つの音域（低・中・高）それぞれで、小さい音を持ち上げ・大きい音を抑えて、密度を上げる"""
    low = svf(x, 150, 0.707, "lp")
    high = svf(x, 2500, 0.707, "hp")
    mid = x - low - high
    bands = []
    for b, thr in ((low, -20), (mid, -22), (high, -26)):
        c = compress(b, thr_db=thr, ratio=6, att_ms=3, rel_ms=90, upward=0.35, up_thr_db=thr - 20)
        bands.append(c)
    y = bands[0] + bands[1] + bands[2]
    return x * (1 - depth) + y * depth


@njit(cache=True)
def _limiter(x, ceil, look, rel):
    """先読みリミッター：look サンプル先までの一番大きい音に間に合うように、なめらかに下げる"""
    n = x.shape[0]
    need = np.ones(n)
    for i in range(n):
        p = max(abs(x[i, 0]), abs(x[i, 1]))
        if p > ceil:
            need[i] = ceil / p
    g = np.ones(n)
    v = 1.0
    for i in range(n):
        target = 1.0
        for j in range(i, min(n, i + look)):  # これから look サンプルの間で一番小さい必要量
            if need[j] < target:
                target = need[j]
        if target < v:
            v = target
        else:
            v += (target - v) * rel
        g[i] = v
    # 下げ始めをなめらかに（先読みの長さで平均）→ 急な音量の段差を作らない
    gs = np.empty(n)
    acc = 0.0
    for i in range(n):
        acc += g[min(n - 1, i + look)]
        if i >= look:
            acc -= g[min(n - 1, i)]
        gs[i] = min(g[i], acc / min(i + 1, look))
    y = np.empty_like(x)
    for i in range(n):
        y[i, 0] = x[i, 0] * gs[i]
        y[i, 1] = x[i, 1] * gs[i]
    return y


def true_peak(x):
    """再生するときの本当の山の高さ（4倍に細かくして測る）"""
    tp = 0.0
    blk = 1 << 15
    for i in range(0, len(x), blk):
        seg = x[i:i + blk]
        n = len(seg)
        if n < 16:
            continue
        for ch in range(seg.shape[1]):
            X = np.fft.rfft(seg[:, ch])
            up = np.fft.irfft(X, n * 4) * 4
            tp = max(tp, float(np.abs(up).max()))
    return tp


def master(x, target_lufs=-8.5):
    """仕上げ：まとめのコンプ → 柔らかいクリップ → 先読みリミッター。目標の音圧まで上げる"""
    x = x - x.mean(axis=0)
    # 音の傾き：とても低い所は少し下げ、3kHz から上を少し明るく（今どきの EDM の音色）
    x = x - 0.45 * svf(x, 55, 0.707, "lp") + 0.4 * svf(x, 3500, 0.707, "hp")
    x = compress(x, thr_db=-14, ratio=2, att_ms=20, rel_ms=200)  # 全体をまとめる（ゆっくり・浅く）
    # 音圧（おおよその LUFS）を目標に合わせる
    for _ in range(3):
        rms = np.sqrt(np.mean(x[int(len(x) * 0.2):] ** 2))  # 静かなイントロに引っぱられないように
        lufs = 20 * np.log10(rms + 1e-9) - 0.7
        x = x * 10 ** ((target_lufs - lufs) / 20)
        # とがりすぎた所だけ柔らかく丸める（ソフトクリップ）
        over = np.abs(x) > 0.9
        x[over] = np.sign(x[over]) * (0.9 + 0.3 * np.tanh((np.abs(x[over]) - 0.9) / 0.3))
    x = lp24(x, 17000, 0.7)  # 聞こえにくい超高音を切る（再生時の音割れの原因になる）
    x = _limiter(x, 0.84, int(0.0015 * SR), 1 - np.exp(-1 / (0.08 * SR)))
    tp = true_peak(x)
    if tp > 0.89:  # 再生時の山が -1dB を超えないように
        x *= 0.89 / tp
    return x
