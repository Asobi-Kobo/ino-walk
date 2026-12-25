# 江戸時代の道中図・国絵図ふうの絵地図を、プログラムだけで描く(画像生成は使わない)。
#
# 見本の古地図に合わせて:
#  - 陸: 生成りの紙の色。国の色はごく薄く。国境は墨の細い線
#  - 山: 本物の陰影ではなく、緑の山の絵(記号)を並べる。高い所ほど大きく、後ろの山から順に重ねる
#        山のある所は、下絵(<id>.png)の等高線から復元した高さと傾きで決める(contour_levels.py)
#  - 川: 下絵には大きな川(陸地マスクの水面)しか無いので、海・湖と同じ色で描く
#  - 海・湖: 淡い藍に、細かい波の線。岸ぞいは紙の色を少し残す
#  山の記号の場所と波の線は、経度・緯度から決める。となりの図と重なる所でも同じ所に描かれ、つなぎ目が出ない。
#
# 使い方: python3 -X utf8 maps/edo_style.py <出力フォルダ> [図のid ...]
#   出力は app/maps と同じ形。元の絵・app/maps は書きかえない。
#   --detail: 大図に描き込みを足す(edo_detail.py・edo_names.py。全部の大図を一度に指定して描く)
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter
from scipy.spatial import cKDTree

from contour_levels import levels as contour_levels, smooth_levels
from recolor import APP, MAPS, blur, hexrgb, lines, provinces, smoothstep, to_app

R_EARTH = 6378137.0
ZOOM = {'small': 3, 'mid': 1.6, 'large': 1}  # app.js の ZOOM と同じ(図1枚の幅 = 画面の幅 × ZOOM)
SCREEN_W = 390                                # スマホの画面の幅(CSS px)。記号の大きさは、ここで見たときの大きさで決める

PAPER = np.array([238, 226, 196], np.float32) / 255   # 生成りの紙
INK = np.array([46, 38, 30], np.float32) / 255
SEA = np.array([150, 184, 178], np.float32) / 255      # 淡い藍(青緑)
WAVE = np.array([98, 136, 138], np.float32) / 255
ICON_CSS = 22                                           # 山の記号の幅(画面の CSS px)の基準
TINT = 0.16                                             # 国の色の濃さ(紙の色に混ぜる割合)

# 山の記号の色(上から: 峰の濃い緑、中ほどの明るい緑、すその黄土)
G_TOP = np.array([70, 128, 108], np.float32)
G_MID = np.array([132, 180, 150], np.float32)
G_LOW = np.array([214, 184, 96], np.float32)


def icon_size(level):
    return ICON_CSS * (0.6 if level == 'small' else 1.0)  # 日本全体の図では山を小さめに


def hash01(i, j, k=0):
    # 格子の番号から決まる 0〜1 の値(図が変わっても同じ)
    with np.errstate(over='ignore'):
        return _hash01(i, j, k)


def _hash01(i, j, k):
    h = (np.int64(i) * 73856093) ^ (np.int64(j) * 19349663) ^ (np.int64(k) * 83492791)
    h = (h ^ (h >> 13)) * 1274126177
    return ((h ^ (h >> 16)) & 0xFFFFFF) / float(0xFFFFFF)


def terrain(painted, meta, size, s, level='mid'):
    # 下絵の等高線から、高さ(m)と「山らしさ」(0〜1)。下絵が無い・等高線の情報が無いときは None
    base = painted.parent / f"{meta['name']}.png"
    lv = meta.get('lines', {}).get('contour_levels_m')
    if not base.exists() or not lv:
        return None
    W, H = size
    L, _ = contour_levels(base, painted.parent / f"{meta['name']}_landmask.png")
    L = smooth_levels(L, top_level=len(lv))
    if L.shape != (H, W):
        L = np.asarray(Image.fromarray(L).resize((W, H), Image.BILINEAR))
    step = lv[1] - lv[0] if len(lv) > 1 else lv[0]
    mpp = meta['meters_per_pixel_at_center']
    E = blur(L * step, 1.5 * s)
    gy, gx = np.gradient(E)
    slope = blur(np.hypot(gx, gy) / mpp, 6 * s)
    # まわり(約8km)の高さの差が等高線2本分に満たない所は山にしない(平野で川の線を1段と数えた所)
    r = max(3, int(8000 / mpp / 2))
    Ls = L[::2, ::2]
    rel = np.asarray(Image.fromarray((maximum_filter(Ls, size=r) - minimum_filter(Ls, size=r)).astype(np.float32)).resize((W, H), Image.BILINEAR))
    real = smoothstep(1.5, 2.8, blur(rel, 4 * s))
    m = smoothstep(0.03, 0.14, slope * real)
    m = np.maximum(m, smoothstep(len(lv) - 0.5, len(lv) + 0.3, blur(L, 4 * s)))
    # 低い丘(等高線1〜2本): 小さめの山を、まばらに
    hills = smoothstep(0.7, 1.5, blur(L, 4 * s)) * smoothstep(0.8, 1.6, blur(rel, 4 * s))
    m = np.maximum(m, 0.55 * hills)
    if level == 'small':  # 日本全体の図は等高線が 500m・1000m・2000m だけ。500m より高い所を山にする
        m = np.maximum(m, 0.8 * smoothstep(0.6, 1.3, blur(L, 2 * s)))
    return {'m': m, 'elev': E}


def world(meta, W, H):
    # 図の画素 ↔ 世界のメルカトル座標(m)
    b = meta['bounds']
    x0, x1 = math.radians(b['west']) * R_EARTH, math.radians(b['east']) * R_EARTH
    y0 = math.log(math.tan(math.pi / 4 + math.radians(b['north']) / 2)) * R_EARTH
    y1 = math.log(math.tan(math.pi / 4 + math.radians(b['south']) / 2)) * R_EARTH
    return x0, y0, (x1 - x0) / W, (y0 - y1) / H  # 左上の X, Y と、1画素あたりの m(横・縦)


def mountain_icon(w, h, seed, ss=2, fuji=False, line_px=None):
    # 山の記号1つ(RGBA)を水墨画ふうに。w×h は画素。ss 倍で描いて縮め、ふちをなめらかに
    #  - 峰の近くほど墨が濃く、すそは淡く、霧にとけるように消える(にじみ・ぼかし)
    #  - 筆の毛のすじ(上から下へ流れる、かすれ)と、墨だまりのむら
    #  - 峰の線は、頂で太く肩で細い筆の線。陰の側に短い皴(しゅん)のすじ
    #  - ほんのり藍緑の淡彩
    mt = int(0.12 * h * ss) + 6                                  # 上の余白(筆の線が切れないように)
    W2, H2 = int(w * ss) + 4, int(h * ss * 1.05) + 4 + mt
    rng = np.random.default_rng(seed)
    peak = rng.uniform(-0.18, 0.18)       # 峰の位置(左右に少しずらす)
    p = rng.uniform(1.3, 2.0)             # 肩のまるさ
    xs = np.linspace(-1, 1, 61)
    u = np.where(xs < peak, (xs - peak) / (1 + peak), (xs - peak) / (1 - peak))  # 峰で -1..0..1
    top = (1 - np.abs(u) ** p) ** 1.1     # 0..1 の山の形
    top = top * (1 + 0.06 * np.sin(xs * rng.uniform(5, 9) + rng.uniform(0, 6)))  # 筆のゆれ
    if fuji:  # 富士山: すそをひいた、頂の平らな形
        peak, u = 0.0, xs
        top = np.minimum(1.0, 1.12 * (1 - np.abs(xs)) ** 1.8)
    cx, base_y = W2 / 2, h * ss + 2 + mt
    pts = [(cx + x * w * ss / 2, base_y - t * h * ss) for x, t in zip(xs, top)]
    shape = Image.new('L', (W2, H2), 0)
    ImageDraw.Draw(shape).polygon(pts + [(cx + w * ss / 2, base_y), (cx - w * ss / 2, base_y)], fill=255)
    shape = np.asarray(shape, np.float32) / 255
    yy, xx = np.mgrid[0:H2, 0:W2].astype(np.float32)
    xn = np.clip((xx - cx) / (w * ss / 2), -1, 1)
    ridge = base_y - np.interp(xn, xs, top) * h * ss          # その列の峰(稜線)の高さ
    f = np.clip((yy - ridge) / np.maximum(base_y - ridge, 1), 0, 1)  # 0=稜線 1=すそ
    sx = xn - peak
    # むら(大きな墨だまり)と、筆の毛のすじ(縦に長い)
    blob = rng.normal(size=(9, 14)).astype(np.float32)          # むらの大きさは、山の大きさに合わせる
    blob = np.asarray(Image.fromarray(blur(blob, 1.0)).resize((W2, H2), Image.BICUBIC), np.float32)
    blob = blob / (blob.std() + 1e-6)
    hs = max(1.0, W2 / 160)                                      # すじの細かさも、山の大きさに合わせる
    hair = rng.normal(size=(max(2, int(H2 / hs)), max(2, int(W2 / hs)))).astype(np.float32)
    hair = gaussian_filter(hair, (4.0, 0.9))
    hair = np.asarray(Image.fromarray(hair).resize((W2, H2), Image.BICUBIC), np.float32)
    hair = hair / (hair.std() + 1e-6)
    dens = 0.8 * (1 - f) ** 1.5 + 0.1                            # 稜線ほど濃い(にじんで下へ淡く)
    dens += 0.22 * smoothstep(0.15, -0.7, sx) * (1 - f) ** 1.0   # 陰の側(左)を少し濃く
    dens *= (0.85 + 0.15 * blob) * (0.94 + 0.06 * hair)
    fade = smoothstep(1.0, 0.4, f)                             # すそは霧にとける
    a = np.clip(dens, 0, 1) * fade * blur(shape, 0.6 * ss)
    wash = np.array([120, 138, 132], np.float32)                 # 淡墨(ほんのり藍緑)
    sumi = np.array([34, 36, 36], np.float32)
    k = smoothstep(0.25, 0.85, dens)[..., None]
    col = wash + (sumi - wash) * k
    tint = (0.18 * smoothstep(0.2, 0.8, f) * smoothstep(-0.2, 0.5, sx))[..., None]  # 日の当たる側に淡い藍緑
    col = col * (1 - tint) + np.array([96, 140, 128], np.float32) * tint
    # 下塗り: 山の中は紙の色で、下の線(国境・等高線)を隠す。すそは透かす
    under = shape * smoothstep(1.0, 0.65, f) * 0.9
    col = (col * a[..., None] + np.array([236, 225, 198], np.float32) * (under * (1 - a))[..., None]) / np.maximum(a + under * (1 - a), 1e-4)[..., None]
    a = a + under * (1 - a)
    if fuji:  # 頂の雪: 紙の白を残す。下のふちはぎざぎざに
        v = np.clip((base_y - yy) / (h * ss), 0, 1)
        snow_line = 0.55 + 0.05 * np.sin(xx / (w * ss) * 40)
        snow = smoothstep(snow_line - 0.03, snow_line + 0.03, v) * shape
        col = col * (1 - snow[..., None]) + np.array([250, 248, 240], np.float32) * snow[..., None]
        a = np.maximum(a * (1 - snow), 0.9 * snow)
    # 筆の線(墨): 稜線を、頂で太く肩で細く。かすれも入れる
    lw0 = ss * (line_px or min(2.2, max(1.0, w / 30)))
    stroke = Image.new('L', (W2, H2), 0)
    d = ImageDraw.Draw(stroke)
    keep = np.nonzero(top > (0.12 if not fuji else 0.05))[0]
    jit = 0.85 + 0.3 * np.interp(np.arange(len(xs)), np.linspace(0, len(xs) - 1, 7), rng.uniform(0, 1, 7))
    for i in keep[:-1]:
        t0 = top[i]
        wpx = lw0 * (0.3 + 0.8 * t0 ** 1.5) * jit[i]
        (x1, y1), (x2, y2) = pts[i], pts[i + 1]
        d.polygon([(x1, y1 - 0.15 * wpx), (x2, y2 - 0.15 * wpx), (x2, y2 + 0.85 * wpx), (x1, y1 + 0.85 * wpx)], fill=245)
    # 皴: 陰の側に、稜線から斜め下へ短く、先の細い筆のすじ
    for _ in range(0 if fuji else 2 + int(rng.integers(0, 3)) + int(w / 45)):
        fx = float(np.clip(rng.uniform(-0.75, 0.25) + peak, -0.85, 0.85))
        tx = float(np.interp(fx, xs, top))
        if tx < 0.2:
            continue
        x = cx + fx * w * ss / 2
        y = base_y - tx * h * ss
        ln = min(tx * h * ss * rng.uniform(0.15, 0.3), 9 * lw0)
        dx = -rng.uniform(0.3, 0.6) * ln
        wd = lw0 * rng.uniform(0.7, 1.1)
        d.polygon([(x - wd / 2, y + 0.3 * wd), (x + wd / 2, y + 0.3 * wd), (x + dx, y + ln)], fill=120)
    st = np.asarray(stroke, np.float32) / 255
    st = st * np.clip(0.85 + 0.25 * blob, 0, 1)                  # かすれ
    ink = np.array([30, 30, 30], np.float32)
    col = col * (1 - st[..., None]) + ink * st[..., None]
    a = a + st * (1 - a)
    rgba = np.dstack([col, a * 255])
    im = Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), 'RGBA')
    return im.resize((max(1, round(W2 / ss)), max(1, round(H2 / ss))), Image.LANCZOS), (W2 / ss / 2, base_y / ss)


def mountain_cells(meta, size, ter, land, px_per_css, icon_css=ICON_CSS):
    # 山の記号を置くます目と、そこに置く山(置かないなら None)を決める。
    # ます目は経度・緯度(メルカトルの m)で決まるので、となりの図と同じます目になる。
    # 図のふちに近います目は、となりの図の答えを使う(main で、いちばん内側の図の答えを選ぶ)
    W, H = size
    x0, y0, mx, my = world(meta, W, H)
    w_px = icon_css * px_per_css
    sx, sy = w_px * 0.66 * mx, w_px * 0.40 * my     # 縦をつめて、山が段々に重なるように
    i0, i1 = math.floor((x0 - 2 * w_px * mx) / sx), math.ceil((x0 + (W + 2 * w_px) * mx) / sx)
    j0, j1 = math.floor((y0 - (H + 2 * w_px) * my) / sy), math.ceil((y0 + 2 * w_px * my) / sy)
    E, M = ter['elev'], ter['m']
    cells = {}
    for j in range(j0, j1 + 1):
        row_shift = 0.5 * (j % 2)
        for i in range(i0, i1 + 1):
            cx_, cy_ = ((i + row_shift + 0.5) * sx - x0) / mx, (y0 - (j + 0.5) * sy) / my
            dist = min(cx_, W - cx_, cy_, H - cy_)
            # ます目の中の5か所のうち、いちばん高い所に置く(山は尾根にならび、山なみになる)
            best = None
            for q in range(5):
                X = (i + row_shift + hash01(i, j, 10 + q)) * sx
                Y = (j + hash01(i, j, 20 + q)) * sy
                px, py = (X - x0) / mx, (y0 - Y) / my
                if not (0 <= px < W and 0 <= py < H):
                    continue
                cx, cy = int(px), int(py)
                if land[cy, cx] < 0.6:
                    continue
                if best is None or E[cy, cx] > best[0]:
                    best = (float(E[cy, cx]), X, Y, cx, cy)
            val = None
            if best is not None:
                e, X, Y, cx, cy = best
                m = float(M[cy, cx])
                if m >= 0.3 + 0.55 * hash01(i, j, 4):   # 山らしい所ほど、多く置く
                    k = (0.6 + 1.0 * smoothstep(300, 2800, e)) * (0.85 + 0.3 * hash01(i, j, 3)) * (0.75 + 0.25 * m)
                    val = [X, Y, float(k), int(hash01(i, j, 5) * 1e6)]
            cells[f'{i},{j}'] = [float(dist), val]
    return cells


# 名のある山(古い絵図でも大きく描かれる山)。経度・緯度・高さ(m)。富士山だけは雪をかぶった形で描く
FAMOUS = [
    ('富士山', 138.7274, 35.3606, 3776), ('北岳', 138.2386, 35.6743, 3193), ('槍ヶ岳', 137.6476, 36.3420, 3180),
    ('御嶽山', 137.4803, 35.8928, 3067), ('立山', 137.6197, 36.5758, 3015), ('八ヶ岳', 138.3703, 35.9708, 2899),
    ('白山', 136.7714, 36.1553, 2702), ('浅間山', 138.5230, 36.4063, 2568), ('男体山', 139.4908, 36.7650, 2486),
    ('妙高山', 138.1136, 36.8914, 2454), ('大雪山', 142.8542, 43.6636, 2291), ('鳥海山', 140.0489, 39.0992, 2236),
    ('岩手山', 141.0011, 39.8525, 2038), ('月山', 140.0272, 38.5492, 1984), ('石鎚山', 133.1150, 33.7678, 1982),
    ('大峰山', 135.9075, 34.1747, 1915), ('羊蹄山', 140.8114, 42.8264, 1898), ('蔵王', 140.4400, 38.1436, 1841),
    ('赤城山', 139.1933, 36.5603, 1828), ('磐梯山', 140.0725, 37.6006, 1816), ('大山', 133.5461, 35.3711, 1729),
    ('霧島山', 130.8614, 31.9339, 1700), ('岩木山', 140.3031, 40.6556, 1625), ('阿蘇山', 131.1042, 32.8842, 1592),
    ('雲仙岳', 130.2942, 32.7572, 1483), ('榛名山', 138.8511, 36.4772, 1449), ('箱根山', 139.0214, 35.2331, 1438),
    ('伊吹山', 136.4064, 35.4180, 1377), ('駒ヶ岳', 140.6772, 42.0633, 1131), ('桜島', 130.6575, 31.5931, 1117),
    ('筑波山', 140.1067, 36.2253, 877), ('開聞岳', 130.5281, 31.1803, 924),
]


def famous_peaks():
    out = []
    for name, lon, lat, e in FAMOUS:
        X = math.radians(lon) * R_EARTH
        Y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R_EARTH
        out.append((X, Y, e, name == '富士山'))
    return out


# 山脈: 峰を北から南へつないで、尾根の連なりに描く。(大きさ, [(経度, 緯度), ...])。名前は地図に出さない
RANGES = [
    (1.0, [(137.759, 36.759), (137.747, 36.625), (137.617, 36.623), (137.620, 36.576), (137.545, 36.469), (137.648, 36.342), (137.648, 36.289), (137.554, 36.106)]),  # 飛騨: 白馬・鹿島槍・剱・立山・薬師・槍・穂高・乗鞍
    (1.0, [(137.878, 35.902), (137.810, 35.840), (137.804, 35.790), (137.818, 35.719), (137.791, 35.668), (137.750, 35.611)]),  # 木曽: 経ヶ岳・木曽駒・空木・越百・安平路
    (1.0, [(138.237, 35.758), (138.184, 35.720), (138.239, 35.674), (138.229, 35.646), (138.183, 35.574), (138.183, 35.501), (138.157, 35.461), (138.140, 35.423), (138.084, 35.338)]),  # 赤石: 甲斐駒・仙丈・北岳・間ノ岳・塩見・悪沢・赤石・聖・光
    (0.7, [(142.790, 42.870), (142.683, 42.719), (142.767, 42.625), (142.870, 42.500), (143.100, 42.270)]),  # 日高
    (0.7, [(139.285, 36.955), (139.170, 37.000), (139.118, 37.120), (138.930, 36.837), (138.690, 36.846)]),  # 越後(三国)
    (0.7, [(140.877, 40.659), (141.010, 40.460), (140.854, 39.958), (140.800, 39.760), (140.790, 38.960), (140.620, 38.455), (140.440, 38.144), (140.140, 37.735)]),  # 奥羽
]
RANGE_K = {'small': 1.28, 'mid': 1.9, 'large': 2.6}  # 山脈の峰の幅(ふつうの山の記号の何倍か)。名のある山より小さく、ふつうの山より大きく
RANGE_DARK = {'small': 0.88, 'mid': 0.76, 'large': 0.76}  # 山脈の墨の濃さ(色に掛ける)。小図は峰が重なって黒いかたまりに見えるので、うすく


def range_peaks(width):
    # 山脈の記号の場所: (X, Y, 大きさの倍率, 山脈の大きさ)。width=峰の幅(m)。峰のあいだは、低めの峰でうめて尾根をつなぐ
    out = []
    for size, pts in RANGES:
        P = [np.array(merc(*p)) for p in pts]
        for a, b in zip(P, P[1:]):
            n = max(1, math.ceil(np.linalg.norm(b - a) / (0.42 * width * size)))
            for i in range(n):
                X, Y = a + (b - a) * i / n
                if i:  # 定規で引いたように並ばないよう、左右に散らす
                    X += (hash01(int(Y), int(X)) - 0.5) * 0.4 * width * size
                out.append((float(X), float(Y), 1.0 if i == 0 else 0.72 + 0.16 * hash01(int(X), int(Y)), size))
        out.append((float(P[-1][0]), float(P[-1][1]), 1.0, size))
    return out


FUJI_RATIO = 0.719  # 富士山の高さ÷幅。すそが富士川にかからないよう、幅より高さで大きく見せる(高さは最初の約1.7倍)


def peak_scale(e, fuji):
    # 名のある山の幅(ふつうの山の記号の何倍か)。富士山は日本一の山なので、どの山よりはっきり大きく
    return 4.4 if fuji else 1.7 + 0.9 * float(smoothstep(800, 3200, e))


# 富士山の絵を (東, 南) へずらす量(CSS px)。中図は頂が富士五湖に、小図はすそが駿河湾にかからないように
FUJI_SHIFT = {'small': (0, -4), 'mid': (3, 8), 'large': (0, 0)}


def big_peaks(peaks, icon_css, mx, scale=1.0):
    # 名のある山を、大きな山の記号にする: (X, Y=すその位置, 大きさ, 種, 幅px, 高さpx, 富士)
    out = []
    for X, Y, e, fuji in peaks:
        k = peak_scale(e, fuji) * scale
        w = icon_css * k
        h = w * (FUJI_RATIO if fuji else 0.62)
        seed = int(abs(X * 7 + Y * 13)) % 1000003
        out.append((X, Y - h * 0.45 * mx, k, seed, w, h, fuji))  # 頂の少し下を、すその位置に
    return out


def clear_of_river(icon, left, top, x0, y0, mx, my, rtree, px_per_css):
    # 富士山のすそを、川の岸の手前でうすく消す(川の線が切れて見えないように)。川の向こう側に出る切れはしも消す
    from scipy.ndimage import label
    a = np.asarray(icon, np.float32).copy()
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    d = rtree.query(np.stack([x0 + (left + xx.ravel()) * mx, y0 - (top + yy.ravel()) * my], 1))[0].reshape(xx.shape) / (mx * px_per_css)
    lab, _ = label(d > 3)
    a[..., 3] *= smoothstep(3, 9, d) * (lab == lab[a.shape[0] // 2, a.shape[1] // 2])
    return Image.fromarray(a.astype(np.uint8), 'RGBA')


def draw_mountains(meta, size, cells, px_per_css, icon_css=ICON_CSS, peaks=(), big_scale=1.0, rtree=None, vary=None, range_k=0, level='large'):
    # 山の記号を描く。後ろ(北)の山から先に描き、手前の山が重なる
    W, H = size
    x0, y0, mx, my = world(meta, W, H)
    w_px = icon_css * px_per_css
    big = big_peaks(peaks, icon_css * px_per_css, mx, big_scale)
    cands = []
    for X, Y, k, seed, bw, bh, fuji in big:
        px, py = (X - x0) / mx, (y0 - Y) / my
        if -bw <= px < W + bw and -bh <= py < H + 2 * bh:
            cands.append((py, px, k, seed, (bh / bw, fuji, 1.0)))
    ridge = []  # 山脈の峰: (X, Y=すその位置, 幅m, 高さm)
    if range_k:
        ranges = range_peaks(w_px * range_k * mx)
        for X, Y, f, sz in ranges:
            k = range_k * sz * f
            seed = int(abs(X * 7 + Y * 13)) % 1000003
            # 川のすぐそばの峰は描かない(川が見えるように)。名のある大きな山の所は、その山にまかせる
            if rtree is not None and rtree.query((X, Y))[0] < 0.3 * w_px * k * mx:
                continue
            if any(math.hypot(X - bx, Y - (by + bh * 0.45 * mx)) < bw * 0.25 * mx for bx, by, _, _, bw, bh, _ in big):
                continue
            w = w_px * k * mx
            ridge.append((X, Y - w * 0.68 * 0.45, w, w * 0.68))
            px, py = (X - x0) / mx, (y0 - ridge[-1][1]) / my
            if -w / mx <= px < W + w / mx and -w / mx <= py < H + 2 * w / mx:
                cands.append((py, px, k, seed, (0.68, False, RANGE_DARK[level] if sz == 1 else 0.9)))  # ほかの山脈は少しだけ濃く
        # 山脈の上の名のある山(北岳・槍ヶ岳など)も同じ濃さにして、尾根とつなげる
        near = [(px_, py_) for px_, py_, _, _ in ridge]
        for i, c in enumerate(cands):
            py, px, k, seed, (ratio, fuji, dark) = c
            if not fuji and dark == 1.0 and any(math.hypot(x0 + px * mx - a, y0 - py * my - b) < w_px * k * mx * 0.6 for a, b in near):
                cands[i] = (py, px, k, seed, (ratio, fuji, RANGE_DARK[level]))
    for X, Y, k, seed in cells:
        # 山脈の峰にかかる小さな山は描かない(尾根の連なりが分かるように)
        if any(abs(X - bx) < bw * 0.45 and -bh * 0.8 < by - Y < bh * 0.5 for bx, by, bw, bh in ridge):
            continue
        # 名のある山の前と中にかかる小さな山は描かない(大きな山が隠れないように)
        if any(abs(X - bx) < bw * 0.7 * mx and -bh * 1.1 * my < (by - Y) < bh * 0.6 * my for bx, by, _, _, bw, bh, _ in big):
            continue
        px, py = (X - x0) / mx, (y0 - Y) / my
        if -2 * w_px <= px < W + 2 * w_px and -2 * w_px <= py < H + 2 * w_px:
            # 川のすぐそばの山は描かない(川が見えるように)
            if rtree is not None and rtree.query((X, Y))[0] < 0.4 * w_px * k * mx:
                continue
            cands.append((py, px, k, seed, None))
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    # 上(北)から順に。下の山ほど手前。富士山は、ほかの山に隠れないように最後に描く
    for py, px, k, seed, big_ in sorted(cands, key=lambda c: (bool(c[4] and c[4][1]), c[:4])):
        ratio = 0.52 + 0.25 * ((seed % 100) / 100)
        if vary and not big_:  # 描き込み: 大きさ・高さ・形を変える
            v = vary(x0 + px * mx, y0 - py * my, k, seed)
            if v:
                k, ratio, seed = v
        w = w_px * k
        h = w * (big_[0] if big_ else ratio)
        icon, (ax, ay) = mountain_icon(w, h, seed, fuji=bool(big_ and big_[1]), line_px=px_per_css * (1.4 if big_ else 0.8))
        if big_ and big_[2] < 1:
            a = np.asarray(icon, np.float32) * [big_[2], big_[2], big_[2], 1.2]
            icon = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')
        if big_ and big_[1]:
            px, py = px + FUJI_SHIFT[level][0] * px_per_css, py + FUJI_SHIFT[level][1] * px_per_css
            if rtree is not None:
                icon = clear_of_river(icon, px - ax, py - ay, x0, y0, mx, my, rtree, px_per_css)
        paste_clip(layer, icon, px - ax, py - ay)
    return np.asarray(layer, np.float32) / 255


def paste_clip(layer, icon, x, y):
    # 図の外にはみ出す記号は、はみ出した所を切って重ねる
    x, y = int(round(x)), int(round(y))
    l, t = max(0, -x), max(0, -y)
    r, b = min(icon.width, layer.width - x), min(icon.height, layer.height - y)
    if r > l and b > t:
        layer.alpha_composite(icon.crop((l, t, r, b)), (x + l, y + t))


def waves(meta, W, H, px_per_css):
    # 海の細かい波の線(0〜1)。世界の座標で決めるので、となりの図とそろう
    x0, y0, mx, my = world(meta, W, H)
    sp = 4.2 * px_per_css * my                      # 線の間隔(m)
    X = x0 + (np.arange(W, dtype=np.float64) + 0.5) * mx
    Y = y0 - (np.arange(H, dtype=np.float64) + 0.5) * my
    XX, YY = np.meshgrid(X / sp, Y / sp)
    ph = YY + 0.35 * np.sin(XX * 0.9) + 0.18 * np.sin(XX * 2.3 + YY * 0.7)
    f = np.abs((ph % 1.0) - 0.5) * 2                # 線の中心で 0
    lw = 0.16
    line = np.clip(1 - f / lw, 0, 1)
    # 線を途切れさせる(筆で描いた短い波のように)
    brk = np.sin(XX * 1.7 + np.floor(ph) * 2.1) * np.sin(XX * 0.43 + np.floor(ph) * 1.3)
    line *= smoothstep(-0.2, 0.3, brk)
    return line.astype(np.float32)


# ---- 川 ----
RIV_CORE = np.array([104, 150, 158], np.float32) / 255     # 川の水(藍)
RIV_EDGE = np.array([58, 86, 96], np.float32) / 255        # 川のふちの細い墨
RIV_W = {'small': (0.5, 1.2), 'mid': (0.8, 1.9), 'large': (0.9, 2.3)}  # 源流 → 河口の太さ(CSS px)


def merc(lon, lat):
    return (math.radians(lon) * R_EARTH, math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R_EARTH)


def _catmull(P, n=12):
    # 点の列をなめらかな曲線に(Catmull-Rom)
    P = np.asarray(P, np.float64)
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2][None])
    return np.vstack(out)


def river_lines():
    # 川を、世界のメルカトル座標(m)のなめらかな線にする: [(rank, 点の列 N×2, 源流からの割合 N)]
    from edo_places import RIVERS_HAND, rivers
    hand = {n for n, _, _ in RIVERS_HAND}
    out = []
    for name, rank, pts in rivers():
        P = np.array([merc(lo, la) for lo, la in pts])
        if name in hand:
            seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
            Q = _catmull(P, max(8, int(seg.mean() / 800)))
            # ゆるい蛇行(世界の座標で決まるので、どの図でも同じ)
            d = np.gradient(Q, axis=0)
            nrm = np.stack([-d[:, 1], d[:, 0]], 1) / (np.linalg.norm(d, axis=1)[:, None] + 1e-9)
            sacc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))])
            ph = (sum(map(ord, name)) % 97) / 97 * 6.28
            off = 350 * np.sin(sacc / 9000 * 6.28 + ph) + 120 * np.sin(sacc / 4300 * 6.28 + 2 * ph)
            off *= np.clip(sacc / 3000, 0, 1) * np.clip((sacc[-1] - sacc) / 3000, 0, 1)  # 両はしは動かさない
            Q = Q + nrm * off[:, None]
        else:
            Q = P
        # 河口を少しのばして、海にとどかせる
        v = Q[-1] - Q[-4 if len(Q) > 4 else 0]
        Q = np.vstack([Q, Q[-1] + v / (np.linalg.norm(v) + 1e-9) * 3000])
        sacc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))])
        out.append((rank, Q, sacc / sacc[-1]))
    return out


def river_tree(rivs, level):
    pts = [Q[i] for rank, Q, _ in rivs if rank <= (1 if level == 'small' else 9)
           for i in range(len(Q))]
    return cKDTree(np.asarray(pts)) if pts else None


def drop_river_water(mask, meta, rivs):
    # 川の線のそばの細長い水面(今の川幅の形)を陸にもどす。残すと、線と並んで川が二重に見える。湖と海はそのまま
    from scipy.ndimage import binary_dilation, distance_transform_edt as edt, find_objects, label
    H, W = mask.shape
    x0, y0, mx, my = world(meta, W, H)
    r, near = 1000 / mx, 2500 / mx  # 幅 約1.6km まで・線から 約2km まで(メルカトル m)
    if r < 2:
        return mask
    p = int(near) + 2  # となりの図を通る川も見る
    line = Image.new('L', (W + 2 * p, H + 2 * p), 0)
    d = ImageDraw.Draw(line)
    for _, Q, _ in rivs:
        d.line([((x - x0) / mx + p, (y0 - y) / my + p) for x, y in Q], fill=255, width=1)
    line = np.asarray(line) > 0
    if not line.any():
        return mask
    water = np.pad(mask < 0.5, p, mode='edge')
    deep = edt(water)
    wide = (edt(~(deep > r)) <= r + 1)[p:-p, p:-p]
    deep, thin, close = deep[p:-p, p:-p], (mask < 0.5) & ~wide, edt(~line)[p:-p, p:-p] < near
    lab, _ = label(thin)
    drop = np.zeros_like(thin)
    edge = np.ones_like(thin)
    edge[1:-1, 1:-1] = False
    for k, sl in enumerate(find_objects(lab), 1):
        one = lab[sl] == k
        w = deep[sl][one].max()
        lake = w > 650 / mx and one.sum() < 4 * math.pi * w * w  # 丸い水面は湖(山中湖など)
        rim = one & edge[sl]  # 図のふちにかかる水面は、ふちの画素で決める(となりの図と同じ答えになる)
        if not lake and close[sl][rim if rim.any() else one].mean() > 0.5:
            drop[sl] |= one
    return np.where(binary_dilation(drop, iterations=2) & ~wide, 1, mask).astype(np.float32)


def draw_rivers(meta, size, rivs, level, px_per_css, ss=2):
    # 川の水(core)と、ふちの墨(edge)の 0〜1 の面
    W, H = size
    x0, y0, mx, my = world(meta, W, H)
    core = Image.new('L', (W * ss, H * ss), 0)
    edge = Image.new('L', (W * ss, H * ss), 0)
    dc, de = ImageDraw.Draw(core), ImageDraw.Draw(edge)
    w0, w1 = RIV_W[level]
    for rank, Q, t in rivs:
        if level == 'small' and rank > 1:
            continue
        px = (Q[:, 0] - x0) / mx * ss
        py = (y0 - Q[:, 1]) / my * ss
        m = 8 * px_per_css * ss
        if px.max() < -m or px.min() > W * ss + m or py.max() < -m or py.min() > H * ss + m:
            continue
        # 細かく分けて、太さを少しずつ変える
        L = np.concatenate([[0], np.cumsum(np.hypot(np.diff(px), np.diff(py)))])
        n = max(2, int(L[-1] / (2.5 * ss)))
        ls = np.linspace(0, L[-1], n)
        X, Y, T = np.interp(ls, L, px), np.interp(ls, L, py), np.interp(ls, L, t)
        for i in range(n - 1):
            wc = (w0 + (w1 - w0) * T[i] ** 0.8) * px_per_css * ss
            we = wc + 0.9 * px_per_css * ss
            for d, ww, f in ((de, we, 255), (dc, wc, 255)):
                d.line([(X[i], Y[i]), (X[i + 1], Y[i + 1])], fill=f, width=max(1, int(round(ww))))
                r = ww / 2
                d.ellipse([X[i + 1] - r, Y[i + 1] - r, X[i + 1] + r, Y[i + 1] + r], fill=f)
    core = np.asarray(core.resize((W, H), Image.BOX), np.float32) / 255
    edge = np.asarray(edge.resize((W, H), Image.BOX), np.float32) / 255
    return core, edge


# ---- 町の名前(筆字) ----
FONT = Path(__file__).parent / 'fonts' / 'YujiSyuku-Regular.ttf'  # Google Fonts「Yuji Syuku」(OFL)。アプリの札と同じ字
TOWN_CSS = {'small': 10.5, 'mid': 12.5, 'large': 13.5}            # 字の大きさ(CSS px)
TOWN_RANK = {'small': 1, 'mid': 2, 'large': 3}
SHU = (190, 52, 34)


def route_names():
    names = set()
    for f in (MAPS.parent / 'data').glob('chapter*/candidates.json'):
        names |= {c['name'] for c in json.loads(f.read_text(encoding='utf8'))}
    return names | {'久寿里'}  # クスリ(釧路)と同じ所


def town_box(name, fs):
    # 札の大きさ(CSS px): 幅, 高さ
    pad = 0.3 * fs
    return fs + 2 * pad, len(name) * fs * 1.04 + 2 * pad


def place_towns(level, m_per_css, rects=(), margin=60):
    # 町の札の置き場所を、世界の座標で決める(重なる札は、rank の低いほうを出さない)。どの図でも同じ答え
    from edo_places import towns
    fs = TOWN_CSS[level]
    placed, boxes = [], []
    for name, lon, lat, rank in sorted(towns(route_names()), key=lambda t: t[3]):
        if rank > TOWN_RANK[level]:
            continue
        X, Y = merc(lon, lat)
        bw, bh = town_box(name, fs)
        for side in (1, -1):  # 右、だめなら左
            l = X + side * 4 * m_per_css - (bw * m_per_css if side < 0 else 0)
            box = (l, Y - 0.3 * bh * m_per_css, l + bw * m_per_css, Y + 0.7 * bh * m_per_css)  # (左, 下, 右, 上)
            g = 3 * m_per_css
            # 札とまわりの余白が、この段の図のどれかに入っていること(図の外や、下の段の絵とまざる縁には置かない)
            mg = margin * m_per_css
            pts_ = [(xx_, yy_) for xx_ in np.linspace(box[0] - mg, box[2] + mg, 4) for yy_ in np.linspace(box[1] - mg, box[3] + mg, 4)]
            if rects and not all(any(r[0] <= q[0] <= r[2] and r[1] <= q[1] <= r[3] for r in rects) for q in pts_):
                continue
            mark = (X - 3 * m_per_css, Y - 3 * m_per_css, X + 3 * m_per_css, Y + 3 * m_per_css)
            if not any(mark[0] < b[2] and b[0] < mark[2] and mark[1] < b[3] and b[1] < mark[3] for b in boxes) and not any(box[0] - g < b[2] and b[0] - g < box[2] and box[1] - g < b[3] and b[1] - g < box[3] for b in boxes):
                boxes += [box, mark]
                placed.append((name, X, Y, side))
                break
    return placed, boxes


BRUSH_CSS = {'mid': 10.5, 'large': 12}  # 筆で直接書く町の名前の大きさ(CSS px)。小さい図には書かない


def brush_box(name, fs):
    return fs * 1.1, len(name) * fs * 1.02


def place_brush(level, m_per_css, rects, boxes, margin=60):
    # 札のない町の名前の置き場所。札・ほかの名前と重なる町は書かない
    from edo_places import brush_towns
    if level not in BRUSH_CSS:
        return []
    fs = BRUSH_CSS[level]
    placed, boxes = [], list(boxes)
    for name, lon, lat in brush_towns(route_names()):
        X, Y = merc(lon, lat)
        bw, bh = brush_box(name, fs)
        mark = (X - 2.5 * m_per_css, Y - 2.5 * m_per_css, X + 2.5 * m_per_css, Y + 2.5 * m_per_css)
        if any(mark[0] < b[2] and b[0] < mark[2] and mark[1] < b[3] and b[1] < mark[3] for b in boxes):
            continue
        for side in (1, -1):
            l = X + side * 2.5 * m_per_css - (bw * m_per_css if side < 0 else 0)
            box = (l, Y - 0.35 * bh * m_per_css, l + bw * m_per_css, Y + 0.65 * bh * m_per_css)
            mg = margin * m_per_css
            pts_ = [(a_, b_) for a_ in np.linspace(box[0] - mg, box[2] + mg, 4) for b_ in np.linspace(box[1] - mg, box[3] + mg, 4)]
            if not all(any(r[0] <= q[0] <= r[2] and r[1] <= q[1] <= r[3] for r in rects) for q in pts_):
                continue
            g = 2 * m_per_css
            if not any(box[0] - g < b[2] and b[0] - g < box[2] and box[1] - g < b[3] and b[1] - g < box[3] for b in boxes):
                boxes += [box, mark]
                placed.append((name, X, Y, side))
                break
    return placed


def draw_brush(meta, size, items, level, px_per_css, ss=2):
    # 町の名前を、その場所に筆で直接書く(墨の字、まわりに紙の色をうすくにじませて読みやすく)
    from PIL import ImageFont
    W, H = size
    x0, y0, mx, my = world(meta, W, H)
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    if not items:
        return np.asarray(layer, np.float32) / 255
    k = px_per_css * ss
    for item in items:  # (名前, X, Y, 左右[, 字の大きさ, しるしを打つか, 字の色])
        name, X, Y, side, fs, mark, color = item if len(item) > 4 else (*item, BRUSH_CSS[level], True, (28, 24, 20))
        font = ImageFont.truetype(str(FONT), max(8, round(fs * k)))
        bw, bh = brush_box(name, fs)
        px, py = (X - x0) / mx, (y0 - Y) / my
        if not (-(bw + 8) * px_per_css < px < W + (bw + 8) * px_per_css and -bh * px_per_css < py < H + bh * px_per_css):
            continue
        PW, PH = int(2 * ((bw + 6) * k)) + 8, int(2 * (0.65 * bh + 3) * k) + 8
        ox, oy = PW / 2, PH / 2
        txt = Image.new('L', (PW, PH), 0)
        d = ImageDraw.Draw(txt)
        l = ox + side * 2.5 * k - (bw * k if side < 0 else 0)
        cy = oy - 0.65 * bh * k
        for ch in name:
            bb = font.getbbox(ch)
            cw, chh = bb[2] - bb[0], bb[3] - bb[1]
            d.text((l + bw * k / 2 - cw / 2 - bb[0], cy + (fs * k - chh) / 2 - bb[1]), ch, font=font, fill=255)
            cy += fs * k * 1.02
        t = np.asarray(txt, np.float32) / 255
        halo = np.clip(blur(maximum_filter(t, size=max(3, int(0.35 * fs * k))), 0.25 * fs * k) * 1.6, 0, 1)
        mk = Image.new('L', (PW, PH), 0)
        r = 1.6 * k
        ImageDraw.Draw(mk).ellipse([ox - r, oy - r, ox + r, oy + r], fill=255)
        ring = Image.new('L', (PW, PH), 0)
        ImageDraw.Draw(ring).ellipse([ox - r, oy - r, ox + r, oy + r], outline=255, width=max(1, round(0.7 * k)))
        mk, ring = np.asarray(mk, np.float32) / 255, np.asarray(ring, np.float32) / 255
        if not mark:
            mk, ring = mk * 0, ring * 0
        halo = np.maximum(halo * 0.72, mk)
        ink = np.clip(t + ring, 0, 1)
        paper = np.array([240, 230, 205], np.float32)
        sumi = np.array(color, np.float32)
        a = ink + halo * (1 - ink)
        col = (sumi * ink[..., None] + paper * (halo * (1 - ink))[..., None]) / np.maximum(a, 1e-4)[..., None]
        im = Image.fromarray(np.clip(np.dstack([col, a * 255]), 0, 255).astype(np.uint8), 'RGBA')
        im = im.resize((max(1, round(PW / ss)), max(1, round(PH / ss))), Image.LANCZOS)
        paste_clip(layer, im, px - PW / ss / 2, py - PH / ss / 2)
    return np.asarray(layer, np.float32) / 255


def draw_towns(meta, size, towns_, level, px_per_css, ss=2):
    from PIL import ImageFont
    W, H = size
    x0, y0, mx, my = world(meta, W, H)
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    fs = TOWN_CSS[level]
    font = ImageFont.truetype(str(FONT), max(8, round(fs * px_per_css * ss)))
    k = px_per_css * ss
    for name, X, Y, side, *at in towns_:  # at: 描き込みで決めた (字の枠(世界の座標), 字の大きさ)
        if at:
            box, fs = at
            font = ImageFont.truetype(str(FONT), max(8, round(fs * k)))
        bw, bh = town_box(name, fs)
        px, py = (X - x0) / mx, (y0 - Y) / my
        reach = bw + bh + 10  # 札はしるしの上下左右のどこにもなる
        if not (-reach * px_per_css < px < W + reach * px_per_css and -reach * px_per_css < py < H + reach * px_per_css):
            continue
        # しるし(墨の輪に朱の点)と札を、ss 倍の小さな画像に描いて重ねる
        r = 2.4 * k
        lw = max(1, round(0.8 * k))
        PW, PH = int(2 * ((bw + 5) * k + r)) + 8, int(2 * (0.7 * bh * k + r)) + 8  # しるしを真ん中に、札が入る大きさ
        if at:
            PW = PH = int(2 * (reach * k + r)) + 8
        im = Image.new('RGBA', (PW, PH), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        ox, oy = PW / 2, PH / 2  # しるしの位置(パッチの中心)
        d.ellipse([ox - r, oy - r, ox + r, oy + r], fill=(247, 240, 222, 255), outline=(40, 34, 28, 255), width=lw)
        d.ellipse([ox - 0.45 * r, oy - 0.45 * r, ox + 0.45 * r, oy + 0.45 * r], fill=SHU + (255,))
        l = ox + side * 4 * k - (bw * k if side < 0 else 0)
        t = oy - 0.7 * bh * k
        if at:
            l, t = ox + (box[0] - X) / mx / px_per_css * k, oy - (box[3] - Y) / my / px_per_css * k
        d.rectangle([l, t, l + bw * k, t + bh * k], fill=(248, 242, 226, 238), outline=(46, 38, 30, 230), width=max(1, round(0.7 * k)))
        pad = 0.3 * fs * k
        cy = t + pad
        for ch in name:
            bb = font.getbbox(ch)
            cw, chh = bb[2] - bb[0], bb[3] - bb[1]
            d.text((l + bw * k / 2 - cw / 2 - bb[0], cy + (fs * k - chh) / 2 - bb[1]), ch, font=font, fill=(32, 28, 24, 255))
            cy += fs * k * 1.04
        im = im.resize((max(1, round(PW / ss)), max(1, round(PH / ss))), Image.LANCZOS)
        paste_clip(layer, im, px - PW / ss / 2, py - PH / ss / 2)
    return np.asarray(layer, np.float32) / 255



def render(painted, meta, cfg, level, mcells=None, msmall=None, mpeaks=(), rivs=(), rtree=None, towns_=(), brush_=(), detail=None):
    W, H = meta['width'], meta['height']
    s = 2048 / W
    px_per_css = W / (SCREEN_W * ZOOM[level])
    mask = np.asarray(Image.open(painted.parent / f"{meta['name']}_landmask.png").convert('L').resize((W, H)), np.float32) / 255
    mask = drop_river_water(mask, meta, rivs)
    land = blur(mask, 0.8 * s)

    # 陸: 紙の色に、国の色をごく薄く
    ids, cols = provinces(meta, cfg, (W, H), mask)
    tint = np.zeros((H, W, 3), np.float32) + PAPER
    for k, c in enumerate(cols):
        tint[ids == k] = c
    tint = np.stack([blur(tint[..., i], 3 * s) for i in range(3)], -1)
    landc = PAPER * (1 - TINT) + tint * TINT
    # 海・湖: 岸ぞいは紙の色を少し残し、沖へ淡い藍、波の線
    rim_w = 2.2 * px_per_css
    near = np.clip(blur(mask, rim_w) * 2.2, 0, 1)
    seac = SEA + np.zeros_like(near)[..., None]  # 海の色は一色(図のつなぎ目で色が変わらないように)
    seac = seac * (1 - 0.55 * near[..., None]) + PAPER * (0.55 * near[..., None])
    wv = waves(meta, W, H, px_per_css) * (1 - near) * 0.55
    seac = seac * (1 - wv[..., None]) + WAVE * wv[..., None]

    if msmall is not None:  # 山のある所は、地面もうすい緑に(見本の山すその色)
        mm = np.asarray(Image.fromarray(msmall).resize((W, H), Image.BILINEAR))
        g = blur(mm, 6 * px_per_css)[..., None] * 0.22
        landc = landc * (1 - g) + np.array([200, 204, 186], np.float32) / 255 * g  # 淡墨のかすみ
    a = land[..., None]
    col = landc * a + seac * (1 - a)

    if detail:  # 田と小さな川(国境・海岸線より下)
        col = detail.ground(col, meta, land)

    # 国境: 墨の細い線
    if cfg.get('borders'):
        bd = lines(meta, (W, H), cfg['borders'], 1.0 * px_per_css)
        bd = blur(bd.astype(np.float32) / 255, 0.5 * s)[..., None] * 0.7 * a
        col = col * (1 - bd) + INK * bd

    # 海岸線: 墨
    cw = blur(mask, 0.6 * px_per_css)
    edge = np.clip(smoothstep(0.2, 0.5, cw) * smoothstep(0.8, 0.5, cw) * 1.6, 0, 1)[..., None] * 0.85
    col = col * (1 - edge) + INK * edge
    # 川: 陸の上だけ。ふちに細い墨、中は藍
    if rivs:
        rc, re_ = draw_rivers(meta, (W, H), rivs, level, px_per_css)
        re_ = (re_ * a[..., 0] * 0.85)[..., None]
        rc = (rc * a[..., 0])[..., None]
        col = col * (1 - re_) + RIV_EDGE * re_
        col = col * (1 - rc) + RIV_CORE * rc
    # 山の記号
    if mcells:
        icons = draw_mountains(meta, (W, H), mcells, px_per_css, icon_size(level), mpeaks, {'small': 0.8, 'mid': 1.1, 'large': 1.9}[level], rtree,
                               detail.vary if detail else None, RANGE_K[level], level)
        ia = icons[..., 3:4]
        col = col * (1 - ia) + icons[..., :3] * ia
    if detail:
        col = detail.things(col, meta)
        brush_, towns_ = [], []  # 名前の字はアプリが重ねる
    plain = np.clip(col * 255 + 0.5, 0, 255).astype(np.uint8)  # 札なし(ぼかした下敷き用)
    # 町の名前(筆で直接書く、札なし)
    if brush_:
        bl = draw_brush(meta, (W, H), brush_, level, px_per_css)
        ba = bl[..., 3:4]
        col = col * (1 - ba) + bl[..., :3] * ba
    # 町の名前(筆字の札)
    if towns_:
        tl = draw_towns(meta, (W, H), towns_, level, px_per_css)
        ta = tl[..., 3:4]
        col = col * (1 - ta) + tl[..., :3] * ta

    return np.clip(col * 255 + 0.5, 0, 255).astype(np.uint8), plain


def main():
    out = Path(sys.argv[1])
    only = set(a for a in sys.argv[2:] if not a.startswith('--'))
    detailed = '--detail' in sys.argv[2:]
    out.mkdir(parents=True, exist_ok=True)
    cache = out / '.cells'
    cache.mkdir(exist_ok=True)
    cfg = json.loads((MAPS / 'chapter1' / 'provinces_real.json').read_text(encoding='utf8'))
    cfg['polygons_from_municipalities'] = True
    cfg_small = json.loads((MAPS / 'chapter1' / 'provinces_small.json').read_text(encoding='utf8'))
    index = json.loads((APP / 'index.json').read_text(encoding='utf8'))
    rivs = river_lines()
    for level, files in index.items():
        names = [f.removesuffix('.json') for f in files]
        todo = [n for n in names if not only or n in only]
        for name in names:
            if name not in todo and not (out / f'{name}.json').exists():
                shutil.copy(APP / f'{name}.json', out / f'{name}.json')  # 描かない図は今の絵のまま
                for x in APP.glob(f'{name}.*webp'):
                    shutil.copy(x, out / x.name)
        info = {}
        for name in todo:  # 1回目: 高さを復元し、山を置くます目を決める
            # 絵の場所の目印。塗った絵(*_painted.png)の色は使わないので、塗っていない枠(本州の大図・埋め枠)は陸地マスクで探す
            painted = next(p for p in MAPS.glob(f'chapter*/{level}/{name}_landmask.png'))
            meta = json.loads((painted.parent / f'{name}.json').read_text(encoding='utf8'))
            W, H = meta['width'], meta['height']
            ter = terrain(painted, meta, (W, H), 2048 / W, level)
            if ter is not None:
                mask = np.asarray(Image.open(painted.parent / f'{name}_landmask.png').convert('L').resize((W, H)), np.float32) / 255
                cells = mountain_cells(meta, (W, H), ter, blur(mask, 0.8 * 2048 / W), W / (SCREEN_W * ZOOM[level]), icon_size(level))
                (cache / f'{name}.json').write_text(json.dumps(cells))
                np.save(cache / f'{name}.m.npy', np.asarray(Image.fromarray(ter['m']).resize((W // 4, H // 4), Image.BILINEAR)))
            info[name] = (painted, meta)
            print('高さ', name, flush=True)
        # となりの図と同じます目は、いちばん内側にある図の答えにそろえる(重なる所で山がずれない)
        win = {}
        for name in names:
            f = cache / f'{name}.json'
            if f.exists():
                for key, (dist, val) in json.loads(f.read_text()).items():
                    if key not in win or dist > win[key][0]:
                        win[key] = (dist, val)
        mcells = [v for _, v in win.values() if v]
        mpeaks = famous_peaks()
        rtree = river_tree(rivs, level)
        # 町の札の置き場所は、この段の図のふつうの縮尺(CSS 1px あたりの m)で1回だけ決める
        spans, rects = [], []
        for name in names:
            mt = json.loads(next(MAPS.glob(f'chapter*/{level}/{name}.json')).read_text(encoding='utf8'))
            x0, y0, mx, my = world(mt, mt['width'], mt['height'])
            spans.append(mx * mt['width'] / (SCREEN_W * ZOOM[level]))
            rects.append((x0, y0 - my * mt['height'], x0 + mx * mt['width'], y0))
        mpc = float(np.median(spans))
        towns_, tboxes = place_towns(level, mpc, rects, 4 if level == 'small' else 60)
        brush_ = place_brush(level, mpc, rects, tboxes)
        print(level, '札', len(towns_), '筆', len(brush_), flush=True)
        detail = None
        if detailed and level == 'large' and todo:
            from edo_detail import Plan
            detail = Plan(rivs, mpc)
            bad = {}
            for chapter, ns in detail.namers.items():
                r = ns.check()
                counts = (('すき間の超過', 'far'), ('海岸線', 'coast'), ('赤い札', 'tag'), ('名前どうし', 'pair'), ('道の線', 'road'),
                          ('しるしに重なる', 'mark'), ('ほかのしるしが近い', 'near'), ('陸が空いているのに海', 'land'))
                print('%s: 名前 %d、%s、海に置いた %d、札の脇 %d、すき間の最大 %.1fpx'
                      % (chapter, r['names'], '、'.join(f'{a} {len(r[k])}' for a, k in counts), len(r['sea']), len(r['under_tag']), r['max_gap']), flush=True)
                print(chapter, '出せない:', json.dumps(ns.why, ensure_ascii=False), flush=True)
                bad.update({(chapter, k): r[k] for _, k in counts if r[k]})
            assert not bad, bad
            import edo_names
            edo_names.export(detail.namers)
            import edo_detail as D
            for icon, paint in (('castle', D.castle), ('shrine', D.shrine), ('dot', D.dot), ('fuda', D.fuda_mark)):
                paint(5.25).save(APP / f'mark-{icon}.png')  # アプリが重ねるしるし
        for name in todo:  # 2回目: 描く
            painted, meta = info[name]
            mf = cache / f'{name}.m.npy'
            arr, plain = render(painted, meta, cfg_small if level == 'small' else cfg, level,
                         mcells if mf.exists() else None, np.load(mf) if mf.exists() else None, mpeaks, rivs, rtree, towns_, brush_, detail)
            to_app(arr, meta, out, {'mid': 700, 'small': 1400}.get(level), plain)
            print('描いた', name, flush=True)
    (out / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding='utf8')


if __name__ == '__main__':
    main()
