# 地図に重ねる和紙の地紋(つなぎ目の出ない正方形)を作る。画像生成は使わない。
# 使い方: python3 -X utf8 maps/washi.py [出力.png]   (既定 app/washi.png)
# 値は「掛ける明るさ」を 128=1.0 として 0〜255 に入れた灰色。アプリは mix-blend-mode: soft-light などで重ねる想定。
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

N = 512


def texture(n=N, seed=7):
    rng = np.random.default_rng(seed)
    g = lambda s: gaussian_filter(rng.standard_normal((n, n)), s, mode='wrap')
    norm = lambda a: a / (a.std() + 1e-9)
    # 紙のむら: 大きい・中くらい・細かいむらを重ねる
    t = 0.030 * norm(g(40)) + 0.018 * norm(g(9)) + 0.010 * norm(g(1.2))
    # 繊維: 細く長い筋を、ゆるく曲げながら描く(端は反対側へつながる)
    acc = np.zeros((n, n))
    for k in range(260):
        x, y = rng.uniform(0, n, 2)
        ang = rng.uniform(0, np.pi)
        L = rng.uniform(20, 90)
        sign = 1 if rng.random() < 0.65 else -1  # 明るい筋が多め、暗い筋もまぜる
        amp = rng.uniform(0.4, 1.0) * sign
        for s in np.linspace(0, L, int(L * 2)):
            ang += rng.normal(0, 0.04)
            x, y = (x + np.cos(ang) * 0.5) % n, (y + np.sin(ang) * 0.5) % n
            acc[int(y), int(x)] += amp
    fib = gaussian_filter(acc, 0.6, mode='wrap')
    t += 0.05 * fib / (np.abs(fib).max() + 1e-9)
    return 1 + t  # 1 前後の、掛ける明るさ


if __name__ == '__main__':
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / 'app' / 'washi.png'
    t = texture()
    Image.fromarray(np.clip((t - 1) * 1280 + 128, 0, 255).astype(np.uint8)).save(out, optimize=True)
    print('作った', out, out.stat().st_size // 1024, 'KB')
