# 大図の描き込みの見本(仙台のあたりだけ)。edo_style.py から --detail=light|full で呼ぶ。
#
#  - 飾り: 宿場の家並み、街道の松並木、舟と波、山の大きさと形の変化
#  - 資料で確かめたもの: 城・神社・山・町・川の名前、田の広がり(出典は docs/detail-sources.md)
#  場所はすべて世界の座標(メルカトルの m)で1回だけ決めて、各図に描く。図の境目で位置がずれない。
import io
import json
import math
import urllib.error
import urllib.request

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, maximum_filter
from scipy.spatial import cKDTree

import edo_style as E
from recolor import MAPS, blur

BBOX = (140.50, 37.95, 141.45, 38.60)  # 描き込む範囲(西, 南, 東, 北)。全国に広げるときはここを外す

# (名前, 経度, 緯度)
CASTLES = [('仙台城', 140.85616, 38.25248), ('白石城', 140.6171, 38.0026)]
SHRINES = [('鹽竈社', 141.0133, 38.3186), ('竹駒社', 140.86233, 38.10500)]  # 「神社」ではなく当時ふうの「社」
TOWNS = [('亘理', 140.86792, 38.04426), ('村田', 140.72070, 38.11875), ('増田', 140.88779, 38.16594),
         ('富谷', 140.89000, 38.40000), ('利府', 140.97168, 38.32655), ('高城', 141.06035, 38.38828),
         ('小野', 141.16219, 38.40425)]
# (名前, 経度, 緯度, 絵の幅(CSS px), こぶの並び[(ずれ x, ずれ y, 大きさ)])
PEAKS = [('船形山', 140.61997, 38.45548, 42, [(0, 0, 1)]),
         ('泉ヶ岳', 140.70881, 38.41219, 34, [(0, 0, 1)]),
         ('七ツ森', 140.83000, 38.41000, 12, [(-9, 2, .9), (0, -3, 1.15), (8, 3, .85), (1, 5, .75)]),
         ('太白山', 140.80222, 38.23500, 15, [(0, 0, 1)])]
# 川の名前を書く所の目安(いちばん近い川の水に寄せる。近くに水が無ければ書かない)
RIVER_LABELS = [('阿武隈川', 140.84, 38.04), ('白石川', 140.74, 38.05), ('名取川', 140.78, 38.20),
                ('広瀬川', 140.80, 38.27), ('七北田川', 140.91, 38.32), ('吉田川', 141.00, 38.45),
                ('鳴瀬川', 141.13, 38.44)]
# 宿場の家並みを描く所(奥州街道の宿場と、浜の町)
HOUSES = [(140.622787, 38.001869), (140.730865, 38.049351), (140.786255, 38.075478), (140.796066, 38.092003),
          (140.870193, 38.104275), (140.88779, 38.16594), (140.887634, 38.234409), (140.873123, 38.256832),
          (140.88327, 38.340435), (140.89, 38.40), (140.888458, 38.44323), (141.02197, 38.31436),
          (141.053864, 38.366158)]

P = {  # ひかえめ / しっかり
    'light': dict(paddy=.30, tick=.35, pine_step=15, pine_both=False, houses=3, boats=4, wave=(34, .35),
                  vary=.45, rivers={'阿武隈川', '名取川', '鳴瀬川'}, towns={'亘理', '利府', '富谷', '村田'},
                  peaks={'船形山', '泉ヶ岳', '七ツ森'}),
    'full': dict(paddy=.55, tick=.60, pine_step=8, pine_both=True, houses=7, boats=11, wave=(22, .55),
                 vary=.75, rivers={n for n, *_ in RIVER_LABELS}, towns={n for n, *_ in TOWNS},
                 peaks={n for n, *_ in PEAKS}),
}

PAPER = (240, 230, 205)
SUMI = (38, 32, 26)
Z = 12  # 地理院タイルのズーム
HALF = math.pi * E.R_EARTH


def inside(X, Y):
    x0, y0 = E.merc(BBOX[0], BBOX[1])
    x1, y1 = E.merc(BBOX[2], BBOX[3])
    return x0 <= X <= x1 and y0 <= Y <= y1


# ---- 明治期の低湿地(地理院タイル): 田と川 ----
def swale():
    cache = MAPS / 'cache' / 'swale'
    cache.mkdir(parents=True, exist_ok=True)
    xy = lambda X, Y: (int((X + HALF) / (2 * HALF) * 2 ** Z), int((HALF - Y) / (2 * HALF) * 2 ** Z))
    x0, y0 = xy(*E.merc(BBOX[0], BBOX[3]))
    x1, y1 = xy(*E.merc(BBOX[2], BBOX[1]))
    im = Image.new('RGBA', ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256))
    have = np.zeros(((y1 - y0 + 1), (x1 - x0 + 1)), bool)
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            f = cache / f'{Z}_{x}_{y}.png'
            if not f.exists():
                try:
                    f.write_bytes(urllib.request.urlopen(f'https://cyberjapandata.gsi.go.jp/xyz/swale/{Z}/{x}/{y}.png', timeout=60).read())
                except urllib.error.HTTPError as e:
                    if e.code != 404:
                        raise
                    f.write_bytes(b'')  # この場所のタイルは無い
            if f.stat().st_size:
                have[y - y0, x - x0] = True
                im.paste(Image.open(io.BytesIO(f.read_bytes())).convert('RGBA'), ((x - x0) * 256, (y - y0) * 256))
    a = np.asarray(im, np.int16)
    is_ = lambda c: Image.fromarray(((np.abs(a[..., :3] - c).max(-1) < 8) & (a[..., 3] > 200)).astype(np.uint8) * 255)
    ppm = 256 * 2 ** Z / (2 * HALF)  # 1m あたりのタイル画素
    origin = (x0 * 256, y0 * 256)
    # 資料の範囲の端で田が四角く切れないように、タイルの無い所へ向けて薄くする(1枚の約半分の幅)
    edge = distance_transform_edt(np.pad(np.kron(have, np.ones((16, 16))), 1))[1:-1, 1:-1]
    fade = Image.fromarray((np.clip(edge / 9, 0, 1) * 255).astype(np.uint8)).resize(im.size, Image.BILINEAR)
    paddy = is_((251, 247, 176))
    paddy = Image.fromarray((np.asarray(paddy, np.uint16) * np.asarray(fade, np.uint16) // 255).astype(np.uint8))
    return {'paddy': paddy, 'water': is_((147, 200, 254)), 'ppm': ppm, 'origin': origin}


def sample(sw, key, meta):
    # タイルの画素を、図の画素に写す(どちらもメルカトルなので、切り出して伸ばすだけ)
    W, H = meta['width'], meta['height']
    x0, y0, mx, my = E.world(meta, W, H)
    k, (ox, oy) = sw['ppm'], sw['origin']
    box = ((x0 + HALF) * k - ox, (HALF - y0) * k - oy, (x0 + mx * W + HALF) * k - ox, (HALF - y0 + my * H) * k - oy)
    # transform は、絵の外にはみ出す所を 0 にする(resize の box ははみ出せない)
    coef = ((box[2] - box[0]) / W, 0, box[0], 0, (box[3] - box[1]) / H, box[1])
    return np.asarray(sw[key].transform((W, H), Image.AFFINE, coef, Image.BILINEAR), np.float32) / 255


# ---- 小さな絵 ----
def sprite(w, h, paint, ss=4, k=5.25):
    # w×h は CSS px。paint(d, u) の u は CSS 1px にあたる画素
    u = k * ss
    im = Image.new('RGBA', (round(w * u), round(h * u)), (0, 0, 0, 0))
    paint(ImageDraw.Draw(im), u)
    return im.resize((round(w * k), round(h * k)), Image.LANCZOS)


def pine(k, seed):
    j = E.hash01(seed, 3)

    def paint(d, u):
        d.line([(2.6 * u, 5.8 * u), (2.6 * u + (j - .5) * u, 2.6 * u)], fill=(92, 62, 40, 235), width=round(.7 * u))
        for cx, cy, rx, ry in ((2.5, 1.7, 1.6, 1.1), (1.7, 2.9, 1.5, .8), (3.5, 3.2, 1.5, .8)):
            d.ellipse([(cx - rx) * u, (cy - ry) * u, (cx + rx) * u, (cy + ry) * u], fill=(50, 92, 68, 225), outline=SUMI + (200,), width=round(.25 * u))
    return sprite(5.4, 6.4, paint, k=k * (.85 + .3 * E.hash01(seed, 4)))


def house(k, seed):
    roof = [(150, 122, 84), (128, 112, 90), (168, 138, 90)][int(E.hash01(seed, 1) * 2.999)]

    def paint(d, u):
        d.rectangle([1 * u, 2.6 * u, 5.4 * u, 4.8 * u], fill=PAPER + (255,), outline=SUMI + (255,), width=round(.4 * u))
        d.polygon([(.3 * u, 2.8 * u), (1.6 * u, .7 * u), (4.8 * u, .7 * u), (6.1 * u, 2.8 * u)], fill=roof + (255,), outline=SUMI + (255,), width=round(.4 * u))
        d.line([(3.2 * u, 3.4 * u), (3.2 * u, 4.8 * u)], fill=SUMI + (230,), width=round(.5 * u))
    return sprite(6.4, 5.2, paint, k=k)


def castle(k):
    def paint(d, u):
        line = dict(outline=SUMI + (255,), width=round(.45 * u))
        d.polygon([(1 * u, 13 * u), (3 * u, 9.6 * u), (13 * u, 9.6 * u), (15 * u, 13 * u)], fill=(150, 142, 126, 255), **line)  # 石垣
        for top, half in ((6.6, 4.4), (3.6, 3.0)):
            d.rectangle([(8 - half + .9) * u, (top + 1) * u, (8 + half - .9) * u, (top + 3) * u], fill=(246, 240, 226, 255), **line)
            d.polygon([((8 - half - .8) * u, (top + 1.4) * u), ((8 - half + 1.2) * u, (top - .6) * u), ((8 + half - 1.2) * u, (top - .6) * u), ((8 + half + .8) * u, (top + 1.4) * u)], fill=(70, 84, 92, 255), **line)
        d.line([(8 * u, 3 * u), (8 * u, 1.2 * u)], fill=SUMI + (255,), width=round(.5 * u))
    return sprite(16, 14, paint, k=k)


def shrine(k):
    def paint(d, u):
        for cx, cy, r in ((2.6, 4.6, 2.4), (10.4, 4.4, 2.4), (6.5, 2.8, 2.6)):  # 社の森
            d.ellipse([(cx - r) * u, (cy - r) * u, (cx + r) * u, (cy + r) * u], fill=(74, 112, 90, 220), outline=SUMI + (170,), width=round(.25 * u))
        red = (168, 62, 40, 255)
        for x in (4.6, 8.4):
            d.line([(x * u, 4.6 * u), (x * u, 10.4 * u)], fill=red, width=round(.9 * u))
        d.line([(2.8 * u, 4.6 * u), (10.2 * u, 4.6 * u)], fill=red, width=round(1.1 * u))
        d.line([(3.8 * u, 6.4 * u), (9.2 * u, 6.4 * u)], fill=red, width=round(.7 * u))
    return sprite(13, 11, paint, k=k)


def boat(k, seed):
    def paint(d, u):
        line = dict(outline=SUMI + (240,), width=round(.4 * u))
        d.line([(6 * u, 1 * u), (6 * u, 8 * u)], fill=SUMI + (255,), width=round(.45 * u))
        d.polygon([(3.4 * u, 1.8 * u), (8.8 * u, 1.8 * u), (9.2 * u, 6.4 * u), (3 * u, 6.4 * u)], fill=(246, 238, 216, 250), **line)  # 帆
        for x in (5.2, 7.2):
            d.line([(x * u, 2 * u), (x * u, 6.3 * u)], fill=SUMI + (110,), width=round(.25 * u))
        d.polygon([(.8 * u, 7.4 * u), (11.6 * u, 7.4 * u), (9.6 * u, 9.6 * u), (2.8 * u, 9.6 * u)], fill=(130, 90, 56, 255), **line)
        d.arc([0, 8.4 * u, 4 * u, 11 * u], 200, 340, fill=(66, 104, 108, 230), width=round(.45 * u))
        d.arc([7.6 * u, 8.4 * u, 12 * u, 11 * u], 200, 340, fill=(66, 104, 108, 230), width=round(.45 * u))
    s = sprite(12.4, 11, paint, k=k * (.8 + .35 * E.hash01(seed, 2)))
    return s.transpose(Image.FLIP_LEFT_RIGHT) if E.hash01(seed, 5) < .5 else s


def wave(k, alpha):
    def paint(d, u):
        for x, y in ((0, 1.6), (4.2, 1.6), (2.1, 3.6)):
            d.arc([x * u, y * u, (x + 4.6) * u, (y + 3.4) * u], 195, 345, fill=(60, 100, 106, int(255 * alpha)), width=round(.55 * u))
    return sprite(9, 7, paint, k=k)


def dot(k):
    def paint(d, u):
        d.ellipse([.4 * u, .4 * u, 3.6 * u, 3.6 * u], fill=PAPER + (255,), outline=SUMI + (255,), width=round(.7 * u))
    return sprite(4, 4, paint, k=k)


# ---- 置き場所を決める ----
def overlap(a, boxes):
    return any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for b in boxes)


class Plan:
    def __init__(self, variant, metas, rivs, reserved_towns, reserved_brush, mpc):
        self.v = v = P[variant]
        self.mpc = mpc  # CSS 1px あたりの m
        self.k = next(iter(metas.values()))[1]['width'] / (E.SCREEN_W * E.ZOOM['large'])  # CSS 1px あたりの図の画素
        self.sw = swale()
        self.masks = []
        for painted, meta in metas.values():
            W, H = meta['width'], meta['height']
            m = np.asarray(Image.open(painted.parent / f"{meta['name']}_landmask.png").convert('L').resize((W, H))) > 127
            self.masks.append((E.world(meta, W, H), m, distance_transform_edt(m), distance_transform_edt(~m)))
        self.sprites = []  # (Y, X, 絵, 足元の位置(絵の中の割合))
        self.labels = []   # edo_style.draw_brush に渡す
        self.boxes = []    # 置いた物の範囲(世界の座標)
        route = json.loads((MAPS.parent / 'data' / 'chapter1' / 'route.geojson').read_text(encoding='utf8'))
        lines = [f['geometry'] for f in route['features'] if f['geometry']['type'] == 'LineString']
        pts = []
        for g in lines:
            q = np.array([E.merc(*c) for c in g['coordinates']])
            s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))])
            t = np.arange(0, s[-1], mpc)
            pts.append(np.stack([np.interp(t, s, q[:, 0]), np.interp(t, s, q[:, 1])], 1))
        self.road = pts
        allroute = np.concatenate(pts)
        for f in (MAPS.parent / 'data').glob('chapter*/route.geojson'):
            for ft in json.loads(f.read_text(encoding='utf8'))['features']:
                if ft['geometry']['type'] == 'LineString':
                    allroute = np.concatenate([allroute, [E.merc(*c) for c in ft['geometry']['coordinates']]])
        self.route = cKDTree(allroute)
        self.rivers = cKDTree(np.concatenate([Q for _, Q, _ in rivs]))
        # 赤い札の範囲(app.js の札: 縦書き 15px、足元の 7px 上)。どちらの章の札もよける
        tags = []
        for f in (MAPS.parent / 'data').glob('chapter*/candidates.json'):
            for c in json.loads(f.read_text(encoding='utf8')):
                X, Y = E.merc(c['lon'], c['lat'])
                if c['kind'] != '通過点' and inside(X, Y):
                    h = len(c['name']) * 16 + 12
                    tags.append((X - 13 * mpc, Y + 5 * mpc, X + 13 * mpc, Y + (h + 9) * mpc))
                    tags.append((X - 6 * mpc, Y - 6 * mpc, X + 6 * mpc, Y + 6 * mpc))
        self.tags = tags
        # 旅人が地点にいるときに右に出る地名(app.js の .here: 右へ 22px、足元の 46px 上から縦書き)。名前だけがよける
        self.here = []
        for f in (MAPS.parent / 'data').glob('chapter*/candidates.json'):
            for c in json.loads(f.read_text(encoding='utf8')):
                X, Y = E.merc(c['lon'], c['lat'])
                if inside(X, Y):
                    self.here.append((X + 14 * mpc, Y + (46 - len(c['name']) * 15 - 6) * mpc, X + 30 * mpc, Y + 46 * mpc))
        self.boxes += tags + list(reserved_towns)
        for name, X, Y, side in reserved_brush:
            bw, bh = E.brush_box(name, E.BRUSH_CSS['large'])
            l = X + side * 2.5 * mpc - (bw * mpc if side < 0 else 0)
            self.boxes.append((l, Y - .35 * bh * mpc, l + bw * mpc, Y + .65 * bh * mpc))
            self.boxes.append((X - 2.5 * mpc, Y - 2.5 * mpc, X + 2.5 * mpc, Y + 2.5 * mpc))
        self._castles_shrines()
        self._peaks(v)
        self._town_labels(v)
        self._river_labels(v)
        self._houses(v)
        self._pines(v)
        self._boats(v)
        self._waves(v)

    def land(self, X, Y):
        # (陸か, 海岸までの CSS px)。どの図にも入らない所は None
        for (x0, y0, mx, my), m, din, dout in self.masks:
            i, j = int((X - x0) / mx), int((y0 - Y) / my)
            if 0 <= j < m.shape[0] and 0 <= i < m.shape[1]:
                return bool(m[j, i]), float((din if m[j, i] else dout)[j, i]) * mx / self.mpc

    def put(self, X, Y, img, anchor=(.5, .9), reserve=True, free=False, under_tag=False):
        # 足元(X, Y)に絵を置く。札・ほかの物と重なるなら置かない。under_tag は、赤い札の下にかくれてもよい飾り
        u = self.mpc / self.k
        box = (X - img.width * anchor[0] * u, Y - img.height * (1 - anchor[1]) * u,
               X + img.width * (1 - anchor[0]) * u, Y + img.height * anchor[1] * u)
        if not free and overlap(box, [b for b in self.boxes if b not in self.tags] if under_tag else self.boxes):
            return False
        self.sprites.append((Y, X, img, anchor))
        if reserve:
            self.boxes.append(box)
        return True

    def label(self, name, X, Y, fs, mark=False, color=SUMI, gap=2.5, route_gap=4):
        m = self.mpc
        bw, bh = E.brush_box(name, fs)
        # 近い所から順に、左右・上下にずらして空いた所を探す
        # ずらすのは 15px まで(それより離れると、どこの名前か分からない)
        spots = sorted(((g, side, dy) for g in (0, 4, 8) for side in (1, -1) for dy in (0, -6, 6, -12, 12, -15, 15)
                        if g + abs(dy) <= 15), key=lambda s: s[0] + abs(s[2]))
        # 旅人の地名はそこにいる間だけ出るので、禁止はせず、重なる面積がいちばん小さい所を選ぶ
        area = lambda a, b: max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
        best = None
        for extra, side, dy in spots:
            g, yy = gap + extra, Y + dy * m
            l = X + side * g * m - (bw * m if side < 0 else 0)
            box = (l, yy - .35 * bh * m, l + bw * m, yy + .65 * bh * m)
            probe = [(a, b) for a in np.linspace(box[0], box[2], 3) for b in np.linspace(box[1], box[3], 6)]
            if overlap(box, self.boxes) or self.route.query(probe)[0].min() < route_gap * m:
                continue
            cover = sum(area(box, h) for h in self.here)
            if best is None or cover < best[0]:
                best = (cover, X + side * (g - 2.5) * m, yy, side, box)
        if best is None or best[0] > .25 * area(best[4], best[4]):
            print('  名前が置けない(空きが無いので書かない):', name)
            return False
        _, lx, ly, side, box = best
        self.labels.append((name, lx, ly, side, fs, False, color))
        self.boxes.append(box)
        if mark:  # 町のしるしは、字をずらしても本当の場所に打つ
            self.put(X, Y, dot(self.k), (.5, .5), free=True)
        return True

    def _castles_shrines(self):
        # 名前の字は町や川より先に場所を取る
        for name, lon, lat in CASTLES:
            X, Y = E.merc(lon, lat)
            self.put(X, Y, castle(self.k), (.5, .7), free=True)
            self.label(name, X, Y, 10.5, gap=9)
        for name, lon, lat in SHRINES:
            X, Y = E.merc(lon, lat)
            self.put(X, Y, shrine(self.k), (.5, .7), free=True)
            self.label(name, X, Y, 9.5, gap=7.5)

    def _peaks(self, v):
        m = self.mpc
        for name, lon, lat, w, humps in PEAKS:
            if name not in v['peaks']:
                continue
            X, Y = E.merc(lon, lat)
            for n, (dx, dy, s) in enumerate(humps):
                wp = w * s * self.k
                icon, (ax, ay) = E.mountain_icon(wp, wp * (.85 if name == '太白山' else .62), 1000 + n + len(name), line_px=self.k * 1.1)
                self.put(X + dx * m, Y - (w * .2 + dy) * m, icon, (ax / icon.width, ay / icon.height), free=True)
            self.label(name, X, Y, 10.5, gap=w * (1.0 if len(humps) > 1 else .5))

    def _town_labels(self, v):
        for name, lon, lat in TOWNS:
            if name in v['towns']:
                self.label(name, *E.merc(lon, lat), 10.5, mark=True, route_gap=2)

    def _river_labels(self, v):
        x0, y0 = E.merc(BBOX[0], BBOX[3])
        ys, xs = np.nonzero(np.asarray(self.sw['water']))
        ox, oy = self.sw['origin']
        water = np.stack([(xs + ox) / self.sw['ppm'] - HALF, HALF - (ys + oy) / self.sw['ppm']], 1)
        pts = np.concatenate([water, self.rivers.data])
        tree = cKDTree(pts)
        for name, lon, lat in RIVER_LABELS:
            if name not in v['rivers']:
                continue
            X, Y = E.merc(lon, lat)
            d, i = tree.query((X, Y))
            if d > 3000:
                print('  川の水が近くに無いので書かない:', name)
                continue
            self.label(name, *pts[i], 9.5, color=(30, 70, 92), gap=3, route_gap=3)

    def _houses(self, v):
        m = self.mpc
        for n, (lon, lat) in enumerate(HOUSES):
            X, Y = E.merc(lon, lat)
            done = 0
            for t in range(60):  # 町のまわりに、近い所から詰めて置く
                if done >= v['houses']:
                    break
                r = 8 + 13 * t / 60
                a = E.hash01(n, t, 7) * 2 * math.pi
                x, y = X + r * m * math.cos(a), Y + r * .7 * m * math.sin(a)
                ld = self.land(x, y)
                if ld and ld[0] and ld[1] > 3 and self.route.query((x, y))[0] > 3.5 * m:
                    done += self.put(x, y, house(self.k, n * 100 + t), under_tag=True)

    def _pines(self, v):
        m, step = self.mpc, v['pine_step']
        used = []
        for li, q in enumerate(self.road):
            tangent = np.gradient(q, axis=0)
            tangent /= np.linalg.norm(tangent, axis=1)[:, None] + 1e-9
            for i in range(0, len(q), step):
                X, Y = q[i]
                if not inside(X, Y):
                    continue
                n = np.array([-tangent[i, 1], tangent[i, 0]])
                sides = (1, -1) if v['pine_both'] else ((1,) if (i // step) % 2 else (-1,))
                for s in sides:
                    x, y = q[i] + n * s * 5.2 * m
                    ld = self.land(x, y)
                    if not (ld and ld[0] and ld[1] > 2) or self.route.query((x, y))[0] < 4.4 * m:
                        continue
                    if any(math.hypot(x - a, y - b) < 3.6 * m for a, b in used):
                        continue
                    if self.put(x, y, pine(self.k, li * 100000 + i * 2 + s), reserve=False, under_tag=True):
                        used.append((x, y))

    def _grid(self, step, k0):
        # 世界の座標の格子に、ずらして点を打つ
        x0, y0 = E.merc(BBOX[0], BBOX[1])
        x1, y1 = E.merc(BBOX[2], BBOX[3])
        s = step * self.mpc
        for j in range(math.floor(y0 / s), math.ceil(y1 / s)):
            for i in range(math.floor(x0 / s), math.ceil(x1 / s)):
                yield i, j, (i + E.hash01(i, j, k0)) * s, (j + E.hash01(i, j, k0 + 1)) * s

    def _boats(self, v):
        cands = []
        for i, j, X, Y in self._grid(17, 40):
            ld = self.land(X, Y)
            if ld and not ld[0] and 4 < ld[1] < 45 and inside(X, Y) and self.route.query((X, Y))[0] > 12 * self.mpc:
                cands.append((E.hash01(i, j, 42), X, Y, i * 1000 + j))
        done, placed = 0, []
        for _, X, Y, seed in sorted(cands):
            if done >= v['boats']:
                break
            if all(math.hypot(X - a, Y - b) > 30 * self.mpc for a, b in placed) and self.put(X, Y, boat(self.k, seed), (.5, .75)):
                placed.append((X, Y))
                done += 1

    def _waves(self, v):
        step, alpha = v['wave']
        img = wave(self.k, alpha)
        for i, j, X, Y in self._grid(step, 50):
            ld = self.land(X, Y)
            if ld and not ld[0] and ld[1] > 8:
                self.put(X, Y, img, (.5, .5), reserve=False)

    # ---- 図に描く ----
    def vary(self, X, Y, k, seed):
        # 山の大きさと高さを変える: (大きさ, 高さ/幅, 形の番号)。範囲の外はそのまま
        if not inside(X, Y):
            return None
        a = self.v['vary']
        return (k * (1 + a * (E.hash01(seed, 11) - .45)),
                .58 + a * .5 * (E.hash01(seed, 12) - .4),
                int(E.hash01(seed, 13) * 1e6))

    def ground(self, col, meta, land):
        # 田: うすい黄緑の地に、短い横線(稲の株)。川: 明治の水面を藍で
        W, H = meta['width'], meta['height']
        x0, y0, mx, my = E.world(meta, W, H)
        k = self.k
        xs = x0 + (np.arange(W) + .5) * mx
        ys = y0 - (np.arange(H) + .5) * my
        bx0, by0 = E.merc(BBOX[0], BBOX[1])
        bx1, by1 = E.merc(BBOX[2], BBOX[3])
        fade = 10 * self.mpc  # 範囲のふちは、なだらかに消す
        area = (np.clip(np.minimum(xs - bx0, bx1 - xs) / fade, 0, 1)[None, :] *
                np.clip(np.minimum(ys - by0, by1 - ys) / fade, 0, 1)[:, None])
        paddy = blur(sample(self.sw, 'paddy', meta), .5 * k) * land * area
        a = (paddy * self.v['paddy'])[..., None]
        col = col * (1 - a) + np.array([208, 196, 112], np.float32) / 255 * a
        s = 3.6 * k * mx
        XX = xs[None, :] / s
        YY = ys[:, None] / s
        row = np.floor(YY)
        tick = (np.abs(YY % 1 - .5) < .09) & (np.abs((XX + .5 * (row % 2)) % 1 - .5) < .24)
        a = (tick * np.clip(paddy * 2 - .5, 0, 1) * self.v['tick'])[..., None]
        col = col * (1 - a) + np.array([92, 108, 52], np.float32) / 255 * a
        water = sample(self.sw, 'water', meta)
        water = np.clip(maximum_filter(water, size=max(3, int(.8 * k))) * 1.5, 0, 1)
        # もう描いてある川の近くは重ねない(二重の川にしない。手で置いた阿武隈川は本物と数 km ずれる)。海ぎわは今の海岸線にまかせる
        sparse = 16
        gx, gy = np.meshgrid(xs[::sparse], ys[::sparse])
        far = self.rivers.query(np.stack([gx.ravel(), gy.ravel()], 1))[0].reshape(gx.shape)
        far = np.asarray(Image.fromarray(far.astype(np.float32)).resize((W, H), Image.BILINEAR))
        near_sea = blur(1 - land, 1.0 * k)
        a = (blur(water, .3 * k) * (far > 5000) * np.clip(1 - near_sea * 4, 0, 1) * land * area * .8)[..., None]
        return col * (1 - a) + E.RIV_CORE * a

    def things(self, col, meta):
        W, H = meta['width'], meta['height']
        x0, y0, mx, my = E.world(meta, W, H)
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        for Y, X, img, anchor in sorted(self.sprites, key=lambda s: -s[0]):
            E.paste_clip(layer, img, (X - x0) / mx - img.width * anchor[0], (y0 - Y) / my - img.height * anchor[1])
        a = np.asarray(layer, np.float32) / 255
        return col * (1 - a[..., 3:4]) + a[..., :3] * a[..., 3:4]

    def check(self):
        # 名前どうし・名前と赤い札の重なりの数
        boxes = []
        for name, X, Y, side, fs, *_ in self.labels:
            bw, bh = E.brush_box(name, fs)
            l = X + side * 2.5 * self.mpc - (bw * self.mpc if side < 0 else 0)
            boxes.append((l, Y - .35 * bh * self.mpc, l + bw * self.mpc, Y + .65 * bh * self.mpc))
        pair = sum(overlap(a, boxes[i + 1:]) for i, a in enumerate(boxes))
        tag = sum(overlap(a, self.tags) for a in boxes)
        assert not pair and not tag, f'名前の重なり: 名前どうし {pair}、赤い札 {tag}'
        return len(boxes), pair, tag
