"""歌詞を画面の下にテロップで出す（ふわっと出て、ふわっと消える）。"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .scene import SUB_FONT_CANDIDATES, _font

JP_FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf",
    "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
]


class LyricOverlay:
    def __init__(self, W, H, lines, fps):
        """lines: [(開始秒, 終了秒, 文字)]"""
        self.W, self.H, self.fps = W, H, fps
        self.lines = sorted(lines)
        self.size = int(min(W, H) * 0.05)
        self.font = _font(SUB_FONT_CANDIDATES, self.size)
        # 日本語の歌詞なら日本語の字が入ったフォントを使う
        if any(ord(ch) > 0x3000 for _, _, t in self.lines for ch in t):
            self.font = _font(JP_FONT_CANDIDATES, int(self.size * 1.05))
        self.cache = {}

    def _img(self, text):
        if text not in self.cache:
            w = int(self.font.getlength(text)) + 80
            h = self.size * 2
            mask = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mask).text((40, self.size // 3), text, font=self.font, fill=255)
            shadow = mask.filter(ImageFilter.GaussianBlur(self.size / 5))
            m = np.asarray(mask, np.float32) / 255
            sh = np.asarray(shadow, np.float32) / 255
            self.cache[text] = (m, sh)
        return self.cache[text]

    def apply(self, img, i):
        t = i / self.fps
        for st, en, text in self.lines:
            if st - 0.3 <= t <= en + 0.4:
                a = min(1.0, (t - st + 0.3) / 0.3, (en + 0.4 - t) / 0.4)
                m, sh = self._img(text)
                h, w = m.shape
                x0 = max(0, (self.W - w) // 2)
                y0 = int(self.H * 0.86) - h // 2
                reg = img[y0:y0 + h, x0:x0 + min(w, self.W - x0)]
                mm = m[:, : reg.shape[1], None] * a
                ss = sh[:, : reg.shape[1], None] * a * 0.75
                reg[:] = reg * (1 - ss) + 0.0 * ss  # うしろに柔らかい影
                reg[:] = reg * (1 - mm) + np.array([1.0, 0.97, 0.94], np.float32) * mm
        return img
