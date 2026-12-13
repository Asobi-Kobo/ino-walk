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
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import maximum_filter, minimum_filter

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
    # 山の記号1つ(RGBA)。w×h は画素。ss 倍で描いて縮め、ふちをなめらかに
    W2, H2 = int(w * ss) + 4, int(h * ss * 1.25) + 4
    rng = np.random.default_rng(seed)
    peak = rng.uniform(-0.18, 0.18)       # 峰の位置(左右に少しずらす)
    p = rng.uniform(1.3, 2.0)             # 肩のまるさ
    xs = np.linspace(-1, 1, 41)
    u = np.where(xs < peak, (xs - peak) / (1 + peak), (xs - peak) / (1 - peak))  # 峰で -1..0..1
    top = (1 - np.abs(u) ** p) ** 1.1     # 0..1 の山の形
    top = top * (1 + 0.05 * np.sin(xs * rng.uniform(5, 9) + rng.uniform(0, 6)))  # 筆のゆれ
    if fuji:  # 富士山: すそをひいた、頂の平らな形
        peak, u = 0.0, xs
        top = np.minimum(1.0, 1.12 * (1 - np.abs(xs)) ** 1.8)
    cx, base_y = W2 / 2, h * ss + 2
    pts = [(cx + x * w * ss / 2, base_y - t * h * ss) for x, t in zip(xs, top)]
    shape = Image.new('L', (W2, H2), 0)
    ImageDraw.Draw(shape).polygon(pts + [(cx + w * ss / 2, base_y), (cx - w * ss / 2, base_y)], fill=255)
    # 塗り: 上ほど濃い緑、すそは黄土。左の面を少し暗く(見本の山の陰の側)
    yy, xx = np.mgrid[0:H2, 0:W2].astype(np.float32)
    v = np.clip((base_y - yy) / (h * ss), 0, 1)              # 0=すそ 1=峰
    sx = (xx - cx) / (w * ss / 2) - peak
    green = G_MID + (G_TOP - G_MID) * smoothstep(0.35, 1.0, v)[..., None]
    col = G_LOW + (green - G_LOW) * smoothstep(0.02, 0.22, v)[..., None]
    col = col * (1 - 0.12 * smoothstep(0.1, -0.6, sx))[..., None]
    if fuji:  # 頂の雪。下のふちはぎざぎざに
        snow_line = 0.52 + 0.05 * np.sin(xx / (w * ss) * 40)
        snow = smoothstep(snow_line - 0.02, snow_line + 0.02, v)[..., None]
        col = col * (1 - snow) + np.array([250, 248, 240], np.float32) * snow
    a = np.asarray(shape, np.float32) / 255
    a = a * (0.55 + 0.45 * smoothstep(0.0, 0.25, v))         # すそは紙にとける
    rgba = np.dstack([col, a * 255])
    im = Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), 'RGBA')
    # 墨の線: 峰から両の肩へ(すそまでは引かない)
    d = ImageDraw.Draw(im)
    lw = max(1, round(ss * (line_px or min(2.2, max(1.0, w / 30)))))
    keep = top > 0.22
    seg = [pt for pt, k in zip(pts, keep) if k]
    d.line(seg, fill=(46, 38, 30, 235), width=lw, joint='curve')
    # 峰の左の面に、短い墨のすじ(見本の山のひだ)
    for _ in range(0 if fuji else rng.integers(0, 3) + int(w / 40)):
        fx = float(np.clip(rng.uniform(-0.6, 0.35) + peak, -0.8, 0.8))
        tx = float(np.interp(fx, xs, top))
        x = cx + fx * w * ss / 2
        y = base_y - tx * h * ss
        x2 = x + rng.uniform(-0.04, 0.08) * w * ss
        d.line([(x, y + lw), (x2, y + tx * h * ss * rng.uniform(0.25, 0.45))],
               fill=(44, 78, 66, 130), width=max(1, lw // 2))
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


def big_peaks(peaks, icon_css, mx, scale=1.0):
    # 名のある山を、大きな山の記号にする: (X, Y=すその位置, 大きさ, 種, 幅px, 高さpx, 富士)
    out = []
    for X, Y, e, fuji in peaks:
        k = (3.0 if fuji else 1.7 + 0.9 * smoothstep(800, 3200, e)) * scale
        w = icon_css * k
        h = w * 0.62
        seed = int(abs(X * 7 + Y * 13)) % 1000003
        out.append((X, Y - h * 0.45 * mx, k, seed, w, h, fuji))  # 頂の少し下を、すその位置に
    return out


def draw_mountains(meta, size, cells, px_per_css, icon_css=ICON_CSS, peaks=(), big_scale=1.0):
    # 山の記号を描く。後ろ(北)の山から先に描き、手前の山が重なる
    W, H = size
    x0, y0, mx, my = world(meta, W, H)
    w_px = icon_css * px_per_css
    big = big_peaks(peaks, icon_css * px_per_css, mx, big_scale)
    cands = []
    for X, Y, k, seed, bw, bh, fuji in big:
        px, py = (X - x0) / mx, (y0 - Y) / my
        if -bw <= px < W + bw and -bh <= py < H + 2 * bh:
            cands.append((py, px, k, seed, (bh / bw, fuji)))
    for X, Y, k, seed in cells:
        # 名のある山の前と中にかかる小さな山は描かない(大きな山が隠れないように)
        if any(abs(X - bx) < bw * 0.7 * mx and -bh * 1.1 * my < (by - Y) < bh * 0.6 * my for bx, by, _, _, bw, bh, _ in big):
            continue
        px, py = (X - x0) / mx, (y0 - Y) / my
        if -2 * w_px <= px < W + 2 * w_px and -2 * w_px <= py < H + 2 * w_px:
            cands.append((py, px, k, seed, None))
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    for py, px, k, seed, big_ in sorted(cands, key=lambda c: c[:4]):  # 上(北)から順に。下の山ほど手前
        w = w_px * k
        h = w * (big_[0] if big_ else (0.52 + 0.25 * ((seed % 100) / 100)))
        icon, (ax, ay) = mountain_icon(w, h, seed, fuji=bool(big_ and big_[1]), line_px=px_per_css * (1.4 if big_ else 0.8))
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


def render(painted, meta, cfg, level, mcells=None, msmall=None, mpeaks=()):
    W, H = meta['width'], meta['height']
    s = 2048 / W
    px_per_css = W / (SCREEN_W * ZOOM[level])
    mask = np.asarray(Image.open(painted.parent / f"{meta['name']}_landmask.png").convert('L').resize((W, H)), np.float32) / 255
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
        g = blur(mm, 6 * px_per_css)[..., None] * 0.3
        landc = landc * (1 - g) + np.array([190, 200, 160], np.float32) / 255 * g
    a = land[..., None]
    col = landc * a + seac * (1 - a)

    # 国境: 墨の細い線
    if cfg.get('borders'):
        bd = lines(meta, (W, H), cfg['borders'], 1.0 * px_per_css)
        bd = blur(bd.astype(np.float32) / 255, 0.5 * s)[..., None] * 0.7 * a
        col = col * (1 - bd) + INK * bd

    # 海岸線: 墨
    cw = blur(mask, 0.6 * px_per_css)
    edge = np.clip(smoothstep(0.2, 0.5, cw) * smoothstep(0.8, 0.5, cw) * 1.6, 0, 1)[..., None] * 0.85
    col = col * (1 - edge) + INK * edge
    # 山の記号
    if mcells:
        icons = draw_mountains(meta, (W, H), mcells, px_per_css, icon_size(level), mpeaks, {'small': 1.0, 'mid': 1.1, 'large': 1.9}[level])
        ia = icons[..., 3:4]
        col = col * (1 - ia) + icons[..., :3] * ia

    return np.clip(col * 255 + 0.5, 0, 255).astype(np.uint8)


def main():
    out = Path(sys.argv[1])
    only = set(a for a in sys.argv[2:] if not a.startswith('--'))
    out.mkdir(parents=True, exist_ok=True)
    cache = out / '.cells'
    cache.mkdir(exist_ok=True)
    cfg = json.loads((MAPS / 'chapter1' / 'provinces_real.json').read_text(encoding='utf8'))
    cfg['polygons_from_municipalities'] = True
    cfg_small = json.loads((MAPS / 'chapter1' / 'provinces_small.json').read_text(encoding='utf8'))
    index = json.loads((APP / 'index.json').read_text(encoding='utf8'))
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
            painted = next(p for p in MAPS.glob(f'chapter*/{level}/{name}_painted.png'))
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
        for name in todo:  # 2回目: 描く
            painted, meta = info[name]
            mf = cache / f'{name}.m.npy'
            arr = render(painted, meta, cfg_small if level == 'small' else cfg, level,
                         mcells if mf.exists() else None, np.load(mf) if mf.exists() else None, mpeaks)
            to_app(arr, meta, out, {'mid': 700, 'small': 1400}.get(level))
            print('描いた', name, flush=True)
    (out / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding='utf8')


if __name__ == '__main__':
    main()
