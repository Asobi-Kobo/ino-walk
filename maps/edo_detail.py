# 大図の描き込み。edo_style.py から --detail で呼ぶ。
#
#  - 飾り: 宿場の家並み、街道の松並木、舟と波、山の大きさと形の変化
#  - 資料で確かめたもの: 城・神社・山・町・川の名前(data/places_detail.json)、田の広がり(出典は docs/detail-sources.md)
#  場所はすべて世界の座標(メルカトルの m)で1回だけ決めて、各図に描く。図の境目で位置がずれない。
#  名前の字は絵に描かない。旅ごとの置き場所は edo_names.py が決めて data/name_places.json に書き出し、アプリが重ねる。
import io
import json
import math
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, maximum_filter
from scipy.spatial import cKDTree

import edo_names as N
import edo_places as P
import edo_style as E
import old_coast
from recolor import MAPS, blur

# 描き込みの濃さ(オーナーが「しっかり」に決めた)
PADDY, TICK, PINE_STEP, WAVE_STEP, WAVE_ALPHA, VARY = .55, .60, 8, 22, .55, .75
BOATS_PER_TILE = 2.5  # 海の多い図ほど多くなる(舟は 1 枚の海で数そう)

PAPER = (240, 230, 205)
SUMI = (38, 32, 26)
Z = 12  # 地理院タイルのズーム
HALF = math.pi * E.R_EARTH


# ---- 明治期の低湿地(地理院タイル): 田と川。資料のある地域だけ ----
def tile_of(X, Y):
    return int((X + HALF) / (2 * HALF) * 2 ** Z), int((HALF - Y) / (2 * HALF) * 2 ** Z)


def fetch(xy):
    x, y = xy
    f = MAPS / 'cache' / 'swale' / f'{Z}_{x}_{y}.png'
    if not f.exists():
        try:
            f.write_bytes(urllib.request.urlopen(f'https://cyberjapandata.gsi.go.jp/xyz/swale/{Z}/{x}/{y}.png', timeout=60).read())
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            f.write_bytes(b'')  # この場所のタイルは無い(調査していない)
    return f


def swale(bounds, mpc):
    # 世界の座標の範囲(左, 下, 右, 上)の、田と水面。まわりにタイル1枚ぶん余分に読むので、図の境目で同じ値になる。無ければ None
    (MAPS / 'cache' / 'swale').mkdir(parents=True, exist_ok=True)
    x0, y0 = tile_of(bounds[0], bounds[3])
    x1, y1 = tile_of(bounds[2], bounds[1])
    x0, y0, x1, y1 = x0 - 1, y0 - 1, x1 + 1, y1 + 1
    keys = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    with ThreadPoolExecutor(6) as pool:
        files = list(pool.map(fetch, keys))
    have = np.zeros((y1 - y0 + 1, x1 - x0 + 1), bool)
    for (x, y), f in zip(keys, files):
        have[y - y0, x - x0] = f.stat().st_size > 0
    if not have.any():
        return None
    paddy = np.zeros((have.shape[0] * 256, have.shape[1] * 256), bool)
    water = np.zeros_like(paddy)
    for (x, y), f in zip(keys, files):
        if not f.stat().st_size:
            continue
        a = np.asarray(Image.open(io.BytesIO(f.read_bytes())).convert('RGBA'), np.int16)
        at = slice((y - y0) * 256, (y - y0 + 1) * 256), slice((x - x0) * 256, (x - x0 + 1) * 256)
        for out, c in ((paddy, (251, 247, 176)), (water, (147, 200, 254))):
            out[at] = (np.abs(a[..., :3] - c).max(-1) < 8) & (a[..., 3] > 200)
    water &= ~old_coast.draw(old_coast.SPEC['dry'], x0 * 256 + .5, y0 * 256 + .5, 1, water.shape[::-1], Z)  # 江戸後期に無かった水路
    ppm = 256 * 2 ** Z / (2 * HALF)  # 1m あたりのタイル画素
    # 資料の範囲の端で田が四角く切れないように、タイルの無い所へ向けて薄くする(1枚の約半分の幅)
    edge = distance_transform_edt(np.pad(np.kron(have, np.ones((16, 16))), 1))[1:-1, 1:-1]
    fade = Image.fromarray((np.clip(edge / 9, 0, 1) * 255).astype(np.uint8)).resize((paddy.shape[1], paddy.shape[0]), Image.BILINEAR)
    # 調査の切れ目はタイルの中にもある(タイルの透明は「調査していない」と区別できない)。
    # 田の広がりそのものをぼかして、なだらかなふちにする。まわりに田の少ない所(資料の無い側)には描かない
    soft = gaussian_filter(paddy.astype(np.float32), 3 * mpc * ppm)
    soft = E.smoothstep(0.2, 0.75, soft) * (np.asarray(fade, np.float32) / 255)
    img = lambda m: Image.fromarray((m * 255).astype(np.uint8))
    return {'paddy': img(soft), 'water': img(water), 'ppm': ppm, 'origin': (x0 * 256, y0 * 256)}


def sample(sw, key, meta):
    # タイルの画素を、図の画素に写す(どちらもメルカトルなので、切り出して伸ばすだけ)
    W, H = meta['width'], meta['height']
    x0, y0, mx, my = E.world(meta, W, H)
    k, (ox, oy) = sw['ppm'], sw['origin']
    box = ((x0 + HALF) * k - ox, (HALF - y0) * k - oy, (x0 + mx * W + HALF) * k - ox, (HALF - y0 + my * H) * k - oy)
    # transform は、絵の外にはみ出す所を 0 にする(resize の box ははみ出せない)
    coef = ((box[2] - box[0]) / W, 0, box[0], 0, (box[3] - box[1]) / H, box[1])
    return np.asarray(sw[key].transform((W, H), Image.AFFINE, coef, Image.BILINEAR), np.float32) / 255


def water_points(sw):
    ys, xs = np.nonzero(np.asarray(sw['water']))
    ox, oy = sw['origin']
    return np.stack([(xs + ox) / sw['ppm'] - HALF, HALF - (ys + oy) / sw['ppm']], 1)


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


def fuda_mark(k):
    # 町の札の足もとのしるし(墨の輪に朱の点)
    def paint(d, u):
        d.ellipse([.4 * u, .4 * u, 5.2 * u, 5.2 * u], fill=(247, 240, 222, 255), outline=(40, 34, 28, 255), width=round(.8 * u))
        d.ellipse([1.7 * u, 1.7 * u, 3.9 * u, 3.9 * u], fill=E.SHU + (255,))
    return sprite(5.6, 5.6, paint, k=k)


def dot(k):
    def paint(d, u):
        d.ellipse([.4 * u, .4 * u, 3.6 * u, 3.6 * u], fill=PAPER + (255,), outline=SUMI + (255,), width=round(.7 * u))
    return sprite(4, 4, paint, k=k)


# ---- 置き場所を決める ----
# 岸の線にかかるしるしのうち、自動で離すと自分か隣の名前が置けなくなるもの。ずらす向き(右, 上)を CSS px で決めておく(0, 0 は岸にかかったまま)
ASHORE = {'箱根社': (0, 0), '大洗磯前社': (0, 0), '安房社': (2.3, -1), '那珂湊': (0, 4.5)}


class Plan:
    def __init__(self, rivs, mpc):
        self.mpc = mpc  # CSS 1px あたりの m
        self.land = N.Land(mpc)
        self.k = self.land.tiles[0][1]['width'] / (E.SCREEN_W * E.ZOOM['large'])  # CSS 1px あたりの図の画素
        self.sprites = []  # (Y, X, 絵, 足元の位置(絵の中の割合))
        self.swales = {}
        self.roads, self.chapters = [], []
        lines = []
        for f in sorted((N.DATA).glob('chapter*/route.geojson')):
            for ft in json.loads(f.read_text(encoding='utf8'))['features']:
                if ft['geometry']['type'] != 'LineString':
                    continue
                q = np.array([E.merc(*c) for c in ft['geometry']['coordinates']])
                s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))])
                t = np.arange(0, s[-1], mpc)
                self.roads.append(np.stack([np.interp(t, s, q[:, 0]), np.interp(t, s, q[:, 1])], 1))
                lines.append(q)
                self.chapters.append(f.parent.name)
        self.route = cKDTree(np.concatenate(self.roads + lines))  # 飾りがよける道(両方の旅)
        by_chapter = {c: np.concatenate([x for d, q, t in zip(self.chapters, self.roads, lines) if d == c for x in (q, t)])
                      for c in N.chapters()}
        self.rivers = cKDTree(np.concatenate([Q for _, Q, _ in rivs]))
        self.namers = {c: N.Namer(self.land, cKDTree(by_chapter[c]), mpc, N.red_tags(mpc, c)) for c in N.chapters()}
        self.solid = N.Index(20 * mpc)  # 飾りがよける物(しるし・名前・飾り)
        self._names(rivs)
        for ns in self.namers.values():
            for p in ns.placed.values():
                self.solid.add(p['box'])
                self.solid.add(p['mark'])
            for t in ns.tags:
                self.solid.add(t, 'tag')
        self._houses()
        self._pines()
        self._boats()
        self._waves()

    # ---- 名前(絵には描かない。しるしだけ描いて、字の置き場所は旅ごとに決める) ----
    def _names(self, rivs):
        k = self.k
        ps = N.places()
        fuda, base = N.fuda_names(), N.base_names()
        famous = {n for n, *_ in E.FAMOUS}
        notes = json.loads((N.DATA / 'place_notes.json').read_text(encoding='utf8'))['notes']
        # 場所を取る順: 札の町、名のある大きな山、城、神社、元の地図の町、ほかの山、ほかの町、川
        def rank(p):
            if p['kind'] == '町':
                return 0 if p['name'] in fuda else 4 if p['name'] in base else 6
            return {'山': 1 if p['name'] in famous else 5, '城': 2, '神社': 3, '川': 7}[p['kind']]
        items = sorted(ps, key=rank)  # 同じ順位の中は、データの順
        hand = {n: E.river_lines()[i][1] for i, (n, _, _) in enumerate(P.rivers())}
        rivers = {p['name']: self._river_anchors(p, hand.get(p['name'])) for p in items if p['kind'] == '川'}
        # 城と同じ名の町が近くにあるときは、名前を1つにする(札の町があれば札だけ、ほかは城の名だけ)
        stem = lambda n: {'相馬中村城': '中村', '磐城平城': '平', '鶴ヶ岡城': '鶴岡', '福山館': '福山'}.get(n, n.removesuffix('城').removesuffix('陣屋'))
        castles = {stem(p['name']): p['name'] for p in ps if p['kind'] == '城'}
        at = {p['name']: E.merc(p['lon'], p['lat']) for p in ps}
        for p in ps:  # 道の線の下になる町の点は、線の脇へ出す(かくれると、名前だけが残る)
            if p['kind'] == '町':
                at[p['name']] = self._off_road(*at[p['name']])
        rect = {p['name']: N.CASTLE if p['kind'] == '城' else N.SHRINE if p['kind'] == '神社' else N.peak_rect(p) if p['kind'] == '山'
                else N.FUDA_MARK if p['name'] in fuda else N.DOT for p in ps if p['kind'] != '川'}
        for p in ps:  # 岸の線にかかる城・鳥居・町の点は、陸の側へ出す
            n = p['name']
            if n in ASHORE:
                at[n] = at[n][0] + ASHORE[n][0] * self.mpc, at[n][1] + ASHORE[n][1] * self.mpc
            elif p['kind'] in ('城', '神社', '町'):
                at[n] = self._ashore(*at[n], rect[n], [self._box(*at[o], rect[o]) for o in rect if o != n and math.dist(at[o], at[n]) < 40 * self.mpc])
        twin = lambda a, b: math.hypot(at[a][0] - at[b][0], at[a][1] - at[b][1]) < 30 * self.mpc
        for chapter, ns in self.namers.items():
            tag_names = {n for n, _ in N.red_tags(self.mpc, chapter)}
            marks = {}
            merged = set()  # 同じ所の町と城は、しるしも名前も1つ(札の町があれば町、ほかは城)
            for town, c in castles.items():
                if town in at and town != c and twin(town, c):
                    merged.add(c if town in fuda else town)
            for p in items:  # しるしの場所は、字より先に全部取る(ほかのしるしの上に字を置かない)
                if p['kind'] == '川' or p['name'] in merged:
                    continue
                marks[p['name']] = ns.mark(p['name'], *at[p['name']], rect[p['name']])
            for r in N.fuji_foot():  # しるしの場所を取ったあと、富士山のすそにも名前を置かない
                ns.taken.add(ns.world(*at['富士山'], r), None)
            for p in items:
                name, kind = p['name'], p['kind']
                if name in ns.covered:
                    ns.why[name] = 'ほかの名前・しるし'
                    continue
                # 町は、文があっても赤い札に任せる(「勝浦」「塩釜と塩竈」が並ばないように。文は札のシートの「近くの名前」で読める)
                if (name in tag_names and name not in notes) or (kind == '町' and name.replace('竈', '釜') in tag_names):
                    ns.why[name] = '同じ名前の赤い札がある'
                    continue
                if name in merged:
                    ns.why[name] = '同じ名の町と城は名前を1つにする'
                    continue
                text = lambda fs: (0, fs, E.brush_box(name, fs))
                flat = lambda fs: (2, fs, E.brush_box(name, fs)[::-1])  # 縦では入らない所だけ、横書き
                if kind == '川':
                    styles = [text(9.5), text(8.5), flat(8.5)]
                elif kind == '町' and name in fuda:
                    styles = [(1, fs, E.town_box(name, fs)) for fs in (E.TOWN_CSS['large'], 11)] + [text(10.5), text(9), flat(9), flat(8)]
                else:
                    fs = {'城': 10.5, '神社': 9.5, '山': 10.5}.get(kind, E.BRUSH_CSS['large'] if name in base else 10.5)
                    low = 8.5 if fs < 10 else 9
                    styles = [text(fs), text(low), flat(low), flat(8)]
                # 押せる名前は朱の丸の分も空ける。空きが無ければ、名前を消さずに、丸がとなりにかかるのを許す
                any(ns.place(name, rivers[name] if kind == '川' else [marks[name]], styles, dot, major=kind == '町' and name in fuda)
                    for dot in ((N.DOT_ROOM, 0) if name in notes else (0,)))
        # しるしは図が旅で共通なので、どちらかの旅で名前が出る所に描く
        shown = set().union(*(ns.placed for ns in self.namers.values()))
        shown -= set().union(*(ns.covered for ns in self.namers.values()))  # 大きな町の名前の下には、しるしを描かない
        for p in items:
            name, kind = p['name'], p['kind']
            if name not in shown or kind == '川':
                continue
            X, Y = at[name]
            # ある旅で名前が出ず、赤い札の下にもならないしるしは、絵に描くとしるしだけが残る。
            # 絵には描かず、名前が出る旅でアプリが名前といっしょに重ねる(山の絵は景色として残す)
            icon = {'城': 'castle', '神社': 'shrine', '町': 'fuda' if name in fuda else 'dot'}.get(kind)
            if icon and any(name not in ns.placed and not ns._under(ns.world(X, Y, N.DOT)) for ns in self.namers.values()):
                for ns in self.namers.values():
                    if name in ns.placed:
                        ns.marks_in_app[name] = (icon, X, Y)
                continue
            if kind == '城':
                self.sprites.append((Y, X, castle(k), (.5, .7)))
            elif kind == '神社':
                self.sprites.append((Y, X, shrine(k), (.5, .7)))
            elif kind == '町':
                self.sprites.append((Y, X, fuda_mark(k) if name in fuda else dot(k), (.5, .5)))
            elif name not in famous:
                self._peak(p, X, Y)

    def _off_road(self, X, Y):
        m = self.mpc
        if self.route.query((X, Y))[0] >= 3 * m:
            return X, Y
        around = [(X + r * m * math.cos(t * math.pi / 8), Y + r * m * math.sin(t * math.pi / 8)) for r in (4.5, 6) for t in range(16)]
        clear = [c for c in around if self.route.query(c)[0] >= 4 * m and (ld := self.land.at(*c)) and ld[0]]
        clear.sort(key=lambda c: not self.land.side(self._box(*c, N.FUDA_MARK, .5)))  # 岸の線にかからない側を先に
        return clear[0] if clear else (X, Y)

    def _box(self, X, Y, r, pad=0):
        m = self.mpc
        return X + (r[0] - pad) * m, Y + (r[1] - pad) * m, X + (r[2] + pad) * m, Y + (r[3] + pad) * m

    def _ashore(self, X, Y, r, others):
        # 岸の線にかかるしるしを、LIMIT px までのいちばん近い陸へ。ほかのしるしに重ねず、道にも近づけず、赤い札の下にも入れない。空きが無ければ動かさない
        m = self.mpc
        if self.land.at(X, Y) is None or self.land.side(self._box(X, Y, r, .5)):
            return X, Y
        road = min(self.route.query((X, Y))[0], 4 * m)
        under = lambda box: any(ns._under(box) for ns in self.namers.values())
        hidden = under(self._box(X, Y, r))
        hit = [o for o in others if not N.overlap(self._box(X, Y, r), o)]  # もともと重なっているもの(同じ所の町と城など)は見ない
        for d in np.arange(.5, N.LIMIT + .1, .5) * m:
            for t in range(32):
                x, y = X + d * math.cos(t * math.pi / 16), Y + d * math.sin(t * math.pi / 16)
                box = self._box(x, y, r, .5)
                if self.land.side(box) and self.route.query((x, y))[0] >= road and not any(N.overlap(box, o) for o in hit) and (hidden or not under(box)):
                    return x, y
        return X, Y

    def _peak(self, p, X, Y):
        m, w = self.mpc, p['width']
        for n, (dx, dy, s) in enumerate(p['humps']):
            wp = w * s * self.k
            icon, (ax, ay) = E.mountain_icon(wp, wp * (.85 if p['name'] == '太白山' else .62), 1000 + n + len(p['name']), line_px=self.k * 1.1)
            self.sprites.append((Y - (w * .2 + dy) * m, X + dx * m, icon, (ax / icon.width, ay / icon.height)))

    def _river_anchors(self, p, line):
        # 緯度経度は名前を書く所の目安。描いてある川はその線の上、ほかは明治の水面のうち目安に近い所
        m = self.mpc
        X, Y = E.merc(p['lon'], p['lat'])
        if line is not None:
            step = max(1, int(8 * m / max(1.0, float(np.median(np.hypot(*np.diff(line, axis=0).T))))))
            pts = line[::step]
        else:
            sw = swale((X - 6000, Y - 6000, X + 6000, Y + 6000), m)
            pts = water_points(sw) if sw else np.empty((0, 2))
            pts = pts[np.hypot(pts[:, 0] - X, pts[:, 1] - Y) < 7000] if len(pts) else pts
            pts = pts[::max(1, len(pts) // 600)]
        order = np.argsort(np.hypot(pts[:, 0] - X, pts[:, 1] - Y))[:60]
        return [(x - m, y - m, x + m, y + m) for x, y in pts[order]]

    # ---- 飾り ----
    def put(self, X, Y, img, anchor=(.5, .9), reserve=True, under_tag=False):
        # 足元(X, Y)に絵を置く。札・名前・しるしと重なるなら置かない。under_tag は、赤い札の下にかくれてもよい飾り
        u = self.mpc / self.k
        box = (X - img.width * anchor[0] * u, Y - img.height * (1 - anchor[1]) * u,
               X + img.width * (1 - anchor[0]) * u, Y + img.height * anchor[1] * u)
        if any(N.overlap(box, b) and not (under_tag and t == 'tag') for b, t in self.solid.near(box)):
            return False
        self.sprites.append((Y, X, img, anchor))
        if reserve:
            self.solid.add(box)
        return True

    def _houses(self):
        # 道の地点(宿場・泊まった所)の周りに、ひとかたまりだけ。道からいちばん離れる向きの片側に寄せる
        m = self.mpc
        stops = []
        for f in sorted(N.DATA.glob('chapter*/route.geojson')):
            for ft in json.loads(f.read_text(encoding='utf8'))['features']:
                if ft['geometry']['type'] == 'Point':
                    stops.append((ft['properties'].get('kind') == '通過点', E.merc(*ft['geometry']['coordinates'])))
        used = N.Index(24 * m)
        for n, (_, (X, Y)) in enumerate(sorted(stops, key=lambda s: s[0])):
            here = (X - 12 * m, Y - 12 * m, X + 12 * m, Y + 12 * m)
            if any(N.overlap(here, b) for b, _ in used.near(here)):
                continue
            around = [(X + 11 * m * math.cos(t * math.pi / 4), Y + 11 * m * math.sin(t * math.pi / 4)) for t in range(8)]
            around = [c for c in around if (ld := self.land.at(*c)) and ld[0] and ld[1] > 3]
            if not around:
                continue
            cx, cy = max(around, key=lambda c: self.route.query(c)[0])
            done = 0
            for t, (dx, dy) in enumerate(((0, 0), (6.5, 0), (-6.5, 0), (3, 5.5), (-3, -5.5))):
                x, y = cx + dx * m, cy + dy * m
                ld = self.land.at(x, y)
                if ld and ld[0] and ld[1] > 3 and self.route.query((x, y))[0] > 5 * m:
                    done += self.put(x, y, house(self.k, n * 100 + t), under_tag=True)
            if done:
                used.add(here)

    def _chapter_of(self, X, Y):
        for painted, meta in self.land.tiles:
            x0, y0, mx, my = E.world(meta, meta['width'], meta['height'])
            if x0 <= X < x0 + mx * meta['width'] and y0 - my * meta['height'] < Y <= y0:
                return painted.parts[-3]

    def _pines(self):
        # 松並木は、その図の章の道にだけ(第1次の図に第2次の道の並木を描くと、道の無い所に木の列が出る)
        m = self.mpc
        used = N.Index(8 * m)
        for li, (chapter, q) in enumerate(zip(self.chapters, self.roads)):
            if len(q) < 2:
                continue
            tangent = np.gradient(q, axis=0)
            tangent /= np.linalg.norm(tangent, axis=1)[:, None] + 1e-9
            for i in range(0, len(q), PINE_STEP):
                n = np.array([-tangent[i, 1], tangent[i, 0]])
                for s in (1, -1):
                    x, y = q[i] + n * s * 5.2 * m
                    ld = self.land.at(x, y)
                    if not (ld and ld[0] and ld[1] > 2) or self.route.query((x, y))[0] < 4.4 * m or self._chapter_of(x, y) != chapter:
                        continue
                    near = (x - 1.8 * m, y - 1.8 * m, x + 1.8 * m, y + 1.8 * m)
                    if any(N.overlap(near, b) for b, _ in used.near(near)):
                        continue
                    if self.put(x, y, pine(self.k, li * 100000 + i * 2 + s), reserve=False, under_tag=True):
                        used.add(near)

    def _grid(self, step, k0):
        # 世界の座標の格子に、ずらして点を打つ(どの図にも共通)
        s = step * self.mpc
        keys = set()
        for _, meta in self.land.tiles:
            x0, y0, mx, my = E.world(meta, meta['width'], meta['height'])
            for j in range(math.floor((y0 - my * meta['height']) / s), math.ceil(y0 / s)):
                for i in range(math.floor(x0 / s), math.ceil((x0 + mx * meta['width']) / s)):
                    keys.add((i, j))
        for i, j in sorted(keys):
            yield i, j, (i + E.hash01(i, j, k0)) * s, (j + E.hash01(i, j, k0 + 1)) * s

    def _boats(self):
        cands = []
        for i, j, X, Y in self._grid(17, 40):
            ld = self.land.at(X, Y)
            if ld and not ld[0] and 4 < ld[1] < 45 and self.route.query((X, Y))[0] > 12 * self.mpc:
                cands.append((E.hash01(i, j, 42), X, Y, i * 1000 + j))
        limit = int(BOATS_PER_TILE * len(self.land.tiles))
        done, placed = 0, N.Index(40 * self.mpc)
        for _, X, Y, seed in sorted(cands):
            if done >= limit:
                break
            r = 30 * self.mpc
            if any(math.hypot(X - b[0], Y - b[1]) <= r for b, _ in placed.near((X - r, Y - r, X + r, Y + r))):
                continue
            if self.put(X, Y, boat(self.k, seed), (.5, .75)):
                placed.add((X, Y, X, Y))
                done += 1

    def _waves(self):
        img = wave(self.k, WAVE_ALPHA)
        for i, j, X, Y in self._grid(WAVE_STEP, 50):
            ld = self.land.at(X, Y)
            if ld and not ld[0] and ld[1] > 8:
                self.put(X, Y, img, (.5, .5), reserve=False)

    # ---- 図に描く ----
    def vary(self, X, Y, k, seed):
        # 山の大きさと高さを変える: (大きさ, 高さ/幅, 形の番号)
        return (k * (1 + VARY * (E.hash01(seed, 11) - .45)),
                .58 + VARY * .5 * (E.hash01(seed, 12) - .4),
                int(E.hash01(seed, 13) * 1e6))

    def ground(self, col, meta, land):
        # 田: うすい黄緑の地に、短い横線(稲の株)。川: 明治の水面を藍で
        W, H = meta['width'], meta['height']
        x0, y0, mx, my = E.world(meta, W, H)
        sw = swale((x0, y0 - my * H, x0 + mx * W, y0), self.mpc)
        if sw is None:
            return col
        k = self.k
        xs = x0 + (np.arange(W) + .5) * mx
        ys = y0 - (np.arange(H) + .5) * my
        paddy = blur(sample(sw, 'paddy', meta), 1.0 * k) * land
        a = (paddy * PADDY)[..., None]
        col = col * (1 - a) + np.array([208, 196, 112], np.float32) / 255 * a
        s = 3.6 * k * mx
        XX = xs[None, :] / s
        YY = ys[:, None] / s
        row = np.floor(YY)
        tick = (np.abs(YY % 1 - .5) < .09) & (np.abs((XX + .5 * (row % 2)) % 1 - .5) < .24)
        a = (tick * np.clip(paddy * 2 - .5, 0, 1) * TICK)[..., None]
        col = col * (1 - a) + np.array([92, 108, 52], np.float32) / 255 * a
        water = sample(sw, 'water', meta)
        water = np.clip(maximum_filter(water, size=max(3, int(.8 * k))) * 1.5, 0, 1)
        # もう描いてある川の近くは重ねない(二重の川にしない。手で置いた阿武隈川は本物と数 km ずれる)。海ぎわは今の海岸線にまかせる
        sparse = 16
        gx, gy = np.meshgrid(xs[::sparse], ys[::sparse])
        far = self.rivers.query(np.stack([gx.ravel(), gy.ravel()], 1))[0].reshape(gx.shape)
        far = np.asarray(Image.fromarray(far.astype(np.float32)).resize((W, H), Image.BILINEAR))
        near_sea = blur(1 - land, 1.0 * k)
        a = (blur(water, .3 * k) * (far > 5000) * np.clip(1 - near_sea * 4, 0, 1) * land * .8)[..., None]
        return col * (1 - a) + E.RIV_CORE * a

    def things(self, col, meta):
        W, H = meta['width'], meta['height']
        x0, y0, mx, my = E.world(meta, W, H)
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        for Y, X, img, anchor in sorted(self.sprites, key=lambda s: -s[0]):
            E.paste_clip(layer, img, (X - x0) / mx - img.width * anchor[0], (y0 - Y) / my - img.height * anchor[1])
        a = np.asarray(layer, np.float32) / 255
        return col * (1 - a[..., 3:4]) + a[..., :3] * a[..., 3:4]
