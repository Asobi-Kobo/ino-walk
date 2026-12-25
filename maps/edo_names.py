# 大図の名前の置き方(edo_detail.py から使う)。名前・種類・位置は data/places_detail.json。
# 名前は絵に描かず、ここで旅ごとに置き場所を決めて data/name_places.json に書き、アプリが地図に重ねる。
#
# 決まり(旅ごと。その旅の赤い札と道だけをよける):
#  - 名前は指すもの(町の点・鳥居・城・山の絵・川の水)のすぐ隣に置く。字の枠と、指すものの枠のすき間は LIMIT px まで
#  - 空きが無ければ字を小さくし、それでも無ければ出さない
#  - 海岸線に重ねない。まず陸の上を探し、無いときだけ、すぐ隣の海に置く
#  - 赤い札、ほかの名前、ほかのしるし、道の線に重ねない。ほかのしるしより自分のしるしに近いこと
#  - しるしが札の下になるものは、ほかに置ける所が無いときだけ、札のすぐ脇に出す
import json
import math

import numpy as np
from PIL import Image

import edo_places as P
import edo_style as E
from recolor import MAPS

DATA = MAPS.parent / 'data'
PLACES = DATA / 'name_places.json'
DOT_ROOM = 5.0                 # 押せる名前(文がある)の字の下の、朱の丸の分
LIMIT = 6.0                   # 指すものの枠と字の枠のすき間の上限(幅 390 の画面の CSS px)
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


def chapters():
    return sorted(p.parent.name for p in DATA.glob('chapter*/route.geojson'))


def red_tags(mpc, chapter):
    # app.js が札を出すのは、その旅の道の地点のうち通過点でない所。画面で重なる札は出ない(lib.js の pickLabels と同じ選び方)
    # ので、幅 390 の画面で出る札だけをよける。旅人のまわりや別の幅で出方が変わる分は、app.js が名前の方を隠す。[(名前, 枠)]
    # 大きさは style.css の .tag(縦書き 15px、足元の 7px 上)。幅 360 の画面では地図に対して札が大きくなるので、その分を見込む
    s = mpc * 390 / 360
    stops = []
    for ft in json.loads((DATA / chapter / 'route.geojson').read_text(encoding='utf8'))['features']:
        p = ft['properties']
        if ft['geometry']['type'] == 'Point' and p.get('kind') != '通過点':
            prio = (p.get('nights') or 1) if p.get('kind') == '宿泊地' else 1000
            stops.append((prio, p['name'], *E.merc(*ft['geometry']['coordinates'])))
    kept, out = [], []
    for _, name, X, Y in sorted(stops, key=lambda t: -t[0]):
        sx, sy, h = X / mpc, -Y / mpc, len(name) * 16 + 12
        if any(abs(a - sx) < 40 and sy - h < b and b - g < sy for a, b, g in kept):
            continue
        kept.append((sx, sy, h))
        top = 7 + len(name) * 15.75 + 14
        out.append((name, (X - 14 * s, Y + 6 * s, X + 14 * s, Y + top * s)))
        out.append((name, (X - 4.2 * s, Y - 4.2 * s, X + 4.2 * s, Y + 4.2 * s)))  # 地点の丸(半径 3.5px と墨のふち)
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
    def __init__(self, land, route, mpc, tags):
        self.land, self.route, self.mpc = land, route, mpc
        self.tags = [box for _, box in tags]
        self.owners = {}  # しるしの枠 → 名前
        self.taken = Index(40 * mpc)   # 札・しるし・名前
        self.marks = Index(40 * mpc)   # しるしだけ(どれの名前か分かるかを見る)
        for t in self.tags:
            self.taken.add(t, 'tag')
        self.placed = {}  # 名前 → dict(box, text, mark, sea, fs, card, under_tag)
        self.why = {}     # 置けなかった名前 → 理由
        self.covered = set()  # 大きな町の名前の下になったしるしの持ち主(名前もしるしも出さない)

    def world(self, X, Y, r):
        m = self.mpc
        return (X + r[0] * m, Y + r[1] * m, X + r[2] * m, Y + r[3] * m)

    def mark(self, name, X, Y, r):
        box = self.world(X, Y, r)
        self.taken.add(box, name)
        self.owners[box] = name
        self.marks.add(box)
        return box

    def _spots(self, M, w, h):
        # しるしの枠 M のまわり。(すき間, ずれ, 向きの順, 字の枠)
        m = self.mpc
        cx, cy = (M[0] + M[2]) / 2, (M[1] + M[3]) / 2
        out = []
        for g in GAPS:
            d = g * m
            for o in (0, .25, -.25, .5, -.5, .75, -.75, 1, -1):  # 大きくずらした所は、すき間の上限で落ちる
                b = cy - h / 2 + o * h
                out.append((g, abs(o), 0, (M[2] + d, b, M[2] + d + w, b + h)))
                out.append((g, abs(o), 1, (M[0] - d - w, b, M[0] - d, b + h)))
            for o in (0, .25, -.25, .5, -.5, .75, -.75, 1, -1):
                l = cx - w / 2 + o * w
                out.append((g, abs(o), 2, (l, M[1] - d - h, l + w, M[1] - d)))
                out.append((g, abs(o), 3, (l, M[3] + d, l + w, M[3] + d + h)))
            c = d * .7  # 斜め
            for x in (M[2] + c, M[0] - c - w):
                for b in (M[3] + c, M[1] - c - h):
                    out.append((g, 1, 4, (x, b, x + w, b + h)))
        out.sort(key=lambda s: s[:3])
        return out

    def _blocked(self, box, text, M, sea, route_gap, skip):
        # この置き場所がだめな理由(よければ None)。skip に入れた決まりは見ない(理由を調べるとき)
        m = self.mpc
        for b, t in self.taken.near(box):
            if overlap(box, b):
                why = '赤い札' if t == 'tag' else '名前' if t is None else 'しるし'
                if why not in skip or b == M:
                    return why
        own = gap(text, M)
        if own > LIMIT * m:
            return 'しるしから離れる'
        reach = own + 1.0 * m
        wide = (box[0] - reach, box[1] - reach, box[2] + reach, box[3] + reach)
        if 'しるし' not in skip and any(not overlap(M, o) and gap(box, o) < own + .5 * m for o, _ in self.marks.near(wide)):
            return 'ほかの名前・しるし'
        if '道の線' not in skip:
            probe = [(x, y) for x in np.linspace(box[0], box[2], 3) for y in np.linspace(box[1], box[3], 6)]
            if self.route.query(probe)[0].min() < route_gap * m:
                return '道の線'
        if '海岸線' not in skip and self.land.side(box) is not (not sea):
            return '海岸線'
        return None

    def _search(self, anchors, styles, dot, route_gap, skip=()):
        for sea in (False, True):
            for card, fs, (w, h) in styles:  # card: 0 縦書き、1 町の札の形、2 横書き
                w, h = w * self.mpc, h * self.mpc
                for M in anchors:
                    for _, _, _, box in self._spots(M, w, h + dot):
                        text = (box[0], box[1] + dot, box[2], box[3])
                        if not self._blocked(box, text, M, sea, route_gap, skip):
                            return dict(box=box, text=text, mark=M, sea=sea, fs=fs, card=card)

    def place(self, name, anchors, styles, dot=0, route_gap=2.5, major=False):
        # anchors: しるしの枠の候補。styles: [(札の形か, 字の大きさ, (幅, 高さ)(CSS px))] を大きい順に。置けたら True
        under = lambda a: any(t[0] < (a[0] + a[2]) / 2 < t[2] and t[1] < (a[1] + a[3]) / 2 < t[3] for t in self.tags)
        dot *= self.mpc
        # まず、しるしが見える所。だめなら、札の下になるしるしも使い、札のすぐ脇に出す
        # 大きな町(札の町)は、それでもだめなら、ほかの小さなしるしの上にも置く
        # 道の線とのあきは、だめなら詰める(線の太さの半分 1.6px より外なので、線には重ならない)
        tries = [((), route_gap), ((), 1.8)] + ([(('しるし',), 1.8)] if major else [])
        for skip, near_road in tries:
            for hidden, group in ((False, [a for a in anchors if not under(a)]), (True, [a for a in anchors if under(a)])):
                got = group and self._search(group, styles, dot, near_road, skip)
                if got:
                    got['under_tag'] = hidden
                    self.covered |= {n for b, n in self.owners.items() if overlap(got['box'], b) and b != got['mark']}
                    self.taken.add(got['box'])
                    self.placed[name] = got
                    return True
        self.why[name] = self._reason(anchors, styles, dot, route_gap)
        return False

    def _reason(self, anchors, styles, dot, route_gap):
        if not anchors:
            return '近くに川の水が無い'
        if all(self.land.at((a[0] + a[2]) / 2, (a[1] + a[3]) / 2) is None for a in anchors):
            return '大図の絵の外'
        small = styles[-1:]
        for why, skip in (('赤い札', ('赤い札',)), ('ほかの名前・しるし', ('名前', 'しるし')), ('道の線', ('道の線',)), ('海岸線', ('海岸線',))):
            if self._search(anchors, small, dot, route_gap, skip):
                return why
        return '2つ以上が重なる'

    def check(self):
        # 全部の名前を、置き方とは別に数え直す: すき間の超過・海岸線・赤い札・名前どうし
        m = self.mpc
        far = [n for n, p in self.placed.items() if gap(p['text'], p['mark']) > LIMIT * m]
        coast = [n for n, p in self.placed.items() if self.land.side(p['box']) is None]
        tag = [n for n, p in self.placed.items() if any(overlap(p['box'], t) for t in self.tags)]
        idx, pair = Index(40 * m), []
        for n, p in self.placed.items():
            pair += [(n, o) for b, o in idx.near(p['box']) if overlap(p['box'], b)]
            idx.add(p['box'], n)
        return dict(names=len(self.placed), far=far, coast=coast, tag=tag, pair=pair,
                    sea=[n for n, p in self.placed.items() if p['sea']],
                    under_tag=[n for n, p in self.placed.items() if p['under_tag']],
                    max_gap=max((gap(p['text'], p['mark']) / m for p in self.placed.values()), default=0))


def export(namers):
    # 字の中心(経度・緯度)、字の大きさ(幅 390 の画面の CSS px)、形(0 縦書き、1 町の札、2 横書き)
    def lonlat(box):
        X, Y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return (round(math.degrees(X / E.R_EARTH), 5),
                round(math.degrees(2 * math.atan(math.exp(Y / E.R_EARTH)) - math.pi / 2), 5))
    parts = []
    for chapter, ns in namers.items():
        rows = [f'  {json.dumps(n, ensure_ascii=False)}: {json.dumps([*lonlat(p["text"]), p["fs"], int(p["card"])])}'
                for n, p in ns.placed.items()]
        parts.append(f' "{chapter}": {{\n' + ',\n'.join(rows) + '\n }')
    PLACES.write_text('{\n' + ',\n'.join(parts) + '\n}\n', encoding='utf8', newline='\n')


def fuda_names():
    return {n for n, *_ in P.TOWNS}


def base_names():
    return {n for n, *_ in P.BRUSH_TOWNS}
