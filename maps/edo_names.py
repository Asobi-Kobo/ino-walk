# 大図の名前の置き方(edo_detail.py から使う)。名前・種類・位置は data/places_detail.json。
#
# 決まり:
#  - 名前は指すもの(町の点・鳥居・城・山の絵・川の水)のすぐ隣に置く。字の枠と、指すものの枠のすき間は LIMIT px まで
#  - 空きが無ければ字を小さくし、それでも無ければ、名前もしるしも描かない
#  - 海岸線に重ねない。まず陸の上を探し、無いときだけ、すぐ隣の海に置く
#  - 赤い札(第1次・第2次の両方)、ほかの名前、ほかのしるし、道の線に重ねない。ほかのしるしより自分のしるしに近いこと
import json
import math

import numpy as np
from PIL import Image

import edo_places as P
import edo_style as E
from recolor import MAPS

DATA = MAPS.parent / 'data'
BOXES = DATA / 'places_detail_boxes.json'
LIMIT = 6.0                    # 指すものの枠と字の枠のすき間の上限(幅 390 の画面の CSS px)
GAPS = (0.6, 2.0, 3.5, 5.0, 5.9)    # 試すすき間(近い順)


def places():
    return json.loads((DATA / 'places_detail.json').read_text(encoding='utf8'))['places']


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def gap(a, b):
    # 2つの枠 (左, 下, 右, 上) の間の距離
    return math.hypot(max(0, a[0] - b[2], b[0] - a[2]), max(0, a[1] - b[3], b[1] - a[3]))


class Index:
    # 枠を升目に分けて持つ(全国では数万になるので、総当たりしない)
    def __init__(self, cell):
        self.cell, self.cells = cell, {}

    def _keys(self, b):
        c = self.cell
        for i in range(int(b[0] // c), int(b[2] // c) + 1):
            for j in range(int(b[1] // c), int(b[3] // c) + 1):
                yield i, j

    def add(self, box, tag=None):
        item = (box, tag)
        for k in self._keys(box):
            self.cells.setdefault(k, []).append(item)

    def near(self, box):
        seen = {}
        for k in self._keys(box):
            for item in self.cells.get(k, ()):
                seen[id(item)] = item
        return seen.values()


def red_tags(mpc):
    # app.js が札を出すのは、道の地点のうち通過点でない所(第1次・第2次の両方)。
    # 大きさは style.css の .tag(縦書き 15px、足元の 7px 上)。幅 360 の画面では地図に対して札が大きくなるので、その分を見込む
    s = mpc * 390 / 360
    out = []
    for f in DATA.glob('chapter*/route.geojson'):
        for ft in json.loads(f.read_text(encoding='utf8'))['features']:
            p = ft['properties']
            if ft['geometry']['type'] == 'Point' and p.get('kind') != '通過点':
                X, Y = E.merc(*ft['geometry']['coordinates'])
                top = 7 + len(p['name']) * 15.75 + 14
                out.append((X - 14 * s, Y + 6 * s, X + 14 * s, Y + top * s))
                out.append((X - 4.2 * s, Y - 4.2 * s, X + 4.2 * s, Y + 4.2 * s))  # 地点の丸(半径 3.5px と墨のふち)
    return out


class Land:
    # 全部の大図の陸地マスク(幅 512 に縮めて持つ。1画素は約 160m)
    def __init__(self, mpc):
        from scipy.ndimage import distance_transform_edt
        self.mpc = mpc
        self.tiles = []  # (meta, painted)
        self.masks = []  # (x0, y0, mx, my, 陸か, 海岸まで(陸側), 海岸まで(海側))
        index = json.loads((MAPS.parent / 'app' / 'maps' / 'index.json').read_text(encoding='utf8'))
        for f in index['large']:
            painted = next(MAPS.glob(f'chapter*/large/{f[:-5]}_landmask.png'))
            meta = json.loads((painted.parent / f).read_text(encoding='utf8'))
            w, h = 512, round(512 * meta['height'] / meta['width'])
            m = np.asarray(Image.open(painted).convert('L').resize((w, h), Image.BILINEAR)) > 127
            x0, y0, mx, my = E.world(meta, w, h)
            self.tiles.append((painted, meta))
            self.masks.append((x0, y0, mx, my, m, distance_transform_edt(m).astype(np.float32),
                               distance_transform_edt(~m).astype(np.float32)))

    def at(self, X, Y):
        # (陸か, 海岸までの CSS px)。どの図にも入らない所は None
        for x0, y0, mx, my, m, din, dout in self.masks:
            i, j = int((X - x0) // mx), int((y0 - Y) // my)
            if 0 <= j < m.shape[0] and 0 <= i < m.shape[1]:
                return bool(m[j, i]), float((din if m[j, i] else dout)[j, i]) * mx / self.mpc

    def side(self, box):
        # 枠が陸だけなら True、海だけなら False、海岸線にかかる(図の外を含む)なら None
        nx = max(3, int((box[2] - box[0]) / (.6 * self.mpc)) + 2)
        ny = max(3, int((box[3] - box[1]) / (.6 * self.mpc)) + 2)
        first = None
        for x in np.linspace(box[0], box[2], nx):
            for y in np.linspace(box[1], box[3], ny):
                v = self.at(x, y)
                if v is None or (first is not None and v[0] != first):
                    return None
                first = v[0]
        return first


# しるしの枠(CSS px: 点からの 左, 下, 右, 上)
DOT = (-2, -2, 2, 2)
FUDA_MARK = (-2.4, -2.4, 2.4, 2.4)
CASTLE = (-7, -3, 7, 8.5)
SHRINE = (-6, -2.7, 6, 7.5)


def peak_rect(p):
    # 名のある山(edo_style.FAMOUS)はもう大きな山の記号がある。ほかは data の width の絵を足す
    for name, _, _, e in E.FAMOUS:
        if name == p['name']:
            w = 22 * 1.9 * (3.0 if name == '富士山' else 1.7 + .9 * float(E.smoothstep(800, 3200, e)))
            return (-.2 * w, -.22 * w, .2 * w, .28 * w)
    w = p['width']
    return (-.25 * w, -.2 * w, .25 * w, .25 * w)


class Namer:
    def __init__(self, land, route, mpc):
        self.land, self.route, self.mpc = land, route, mpc
        self.tags = red_tags(mpc)
        self.taken = Index(40 * mpc)   # 札・しるし・名前
        self.marks = Index(40 * mpc)   # しるしだけ(どれの名前か分かるかを見る)
        for t in self.tags:
            self.taken.add(t)
        self.placed = {}  # 名前 → dict(box, mark, sea, fs, kind)

    def world(self, X, Y, r):
        m = self.mpc
        return (X + r[0] * m, Y + r[1] * m, X + r[2] * m, Y + r[3] * m)

    def mark(self, X, Y, r):
        box = self.world(X, Y, r)
        self.taken.add(box, box)
        self.marks.add(box)
        return box

    def _spots(self, M, w, h):
        # しるしの枠 M のまわり。(すき間, ずれ, 向きの順, 字の枠)
        m = self.mpc
        cx, cy = (M[0] + M[2]) / 2, (M[1] + M[3]) / 2
        out = []
        for g in GAPS:
            d = g * m
            for o in (0, .25, -.25, .5, -.5):
                b = cy - h / 2 + o * h
                out.append((g, abs(o), 0, (M[2] + d, b, M[2] + d + w, b + h)))
                out.append((g, abs(o), 1, (M[0] - d - w, b, M[0] - d, b + h)))
            for o in (0, .5, -.5):
                l = cx - w / 2 + o * w
                out.append((g, abs(o), 2, (l, M[1] - d - h, l + w, M[1] - d)))
                out.append((g, abs(o), 3, (l, M[3] + d, l + w, M[3] + d + h)))
        out.sort(key=lambda s: s[:3])
        return out

    def place(self, name, kind, anchors, size, sizes, route_gap=2.5):
        # anchors: しるしの枠の候補。size(fs) は字の枠の (幅, 高さ)(CSS px)。置けたら (fs, 字の枠, しるしの枠)
        m = self.mpc
        # しるしの真ん中が赤い札の下になるものは出さない(何の名前か分からなくなる)
        anchors = [a for a in anchors if not any(t[0] < (a[0] + a[2]) / 2 < t[2] and t[1] < (a[1] + a[3]) / 2 < t[3] for t in self.tags)]
        for sea in (False, True):
            for fs in sizes:
                w, h = (v * m for v in size(fs))
                for M in anchors:
                    for _, _, _, box in self._spots(M, w, h):
                        if any(overlap(box, b) for b, _ in self.taken.near(box)):
                            continue
                        own = gap(box, M)
                        reach = own + 1.0 * m
                        wide = (box[0] - reach, box[1] - reach, box[2] + reach, box[3] + reach)
                        if any(not overlap(M, o) and gap(box, o) < own + .5 * m for o, _ in self.marks.near(wide)):
                            continue
                        probe = [(x, y) for x in np.linspace(box[0], box[2], 3) for y in np.linspace(box[1], box[3], 6)]
                        if self.route.query(probe)[0].min() < route_gap * m:
                            continue
                        if self.land.side(box) is not (not sea):
                            continue
                        self.taken.add(box)
                        self.placed[name] = dict(box=box, mark=M, sea=sea, fs=fs, kind=kind)
                        return fs, box, M
        return None

    def check(self):
        # 全部の名前を、置き方とは別に数え直す: すき間の超過・海岸線・赤い札・名前どうし
        m = self.mpc
        far = [n for n, p in self.placed.items() if gap(p['box'], p['mark']) > LIMIT * m]
        coast = [n for n, p in self.placed.items() if self.land.side(p['box']) is None]
        tag = [n for n, p in self.placed.items() if any(overlap(p['box'], t) for t in self.tags)]
        idx, pair = Index(40 * m), []
        for n, p in self.placed.items():
            pair += [(n, o) for b, o in idx.near(p['box']) if overlap(p['box'], b)]
            idx.add(p['box'], n)
        return dict(names=len(self.placed), far=far, coast=coast, tag=tag, pair=pair,
                    sea=[n for n, p in self.placed.items() if p['sea']],
                    max_gap=max((gap(p['box'], p['mark']) / m for p in self.placed.values()), default=0))

    def export(self):
        # 名前の字が各図で占める範囲。図の左上を (0, 0)、幅と高さを 1 とした割合 [x, y, w, h]
        rects = [(meta['name'], E.world(meta, meta['width'], meta['height']), meta['width'], meta['height'])
                 for _, meta in self.land.tiles]
        lines = []
        for p in places():
            got = self.placed.get(p['name'])
            if not got:
                continue
            box, out = got['box'], []
            for tile, (x0, y0, mx, my), W, H in rects:
                tw, th = mx * W, my * H
                x, y, w, h = (box[0] - x0) / tw, (y0 - box[3]) / th, (box[2] - box[0]) / tw, (box[3] - box[1]) / th
                if x < 1 and y < 1 and x + w > 0 and y + h > 0:
                    out.append({'tile': tile, 'box': [round(float(v), 5) for v in (x, y, w, h)]})
            lines.append(f'  {json.dumps(p["name"], ensure_ascii=False)}: {json.dumps(out)}')
        BOXES.write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf8', newline='\n')


def fuda_names():
    return {n for n, *_ in P.TOWNS}


def base_names():
    return {n for n, *_ in P.BRUSH_TOWNS}
