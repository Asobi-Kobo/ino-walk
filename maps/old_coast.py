"""今の海岸線を、明治期の地図をもとに江戸後期に近づける(make_maps.py が下絵を作るときに呼ぶ)。

1800年の正確な海岸線ではない。もとにするのは
  - 国土地理院 地理院タイル「明治期の低湿地」(関東は明治13〜19年の迅速測図):
      今は陸で、明治は海面・干潟・砂浜だった所を海に、湖だった所を湖に戻す
  - maps/old_coast.json の手で決めた所: 伊能大図(国立国会図書館)を見て起こした形、図の無い沖の埋め立て地、掘り込みの港など
資料の無い所は今の海岸線のまま。
old_coast.json の bounds の範囲(大図4枚ぶん)を大図の細かさで1回だけ計算し、大図も中図もそこから取る。だから図の境目で岸がずれない。
"""
import functools, io, json, math, os, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = json.load(open(os.path.join(HERE, "old_coast.json"), encoding="utf-8"))
Z = 13  # 低湿地のタイルのズーム(1画素は約16m)
DEM_Z, SCALE = 12, 2048 / (0.9 / 360 * 256 * 2 ** 12)  # 大図(proto/make_basemaps.py)と同じ標高タイルのズームと、その1画素あたりの出力画素
WATER = (147, 200, 254)  # 河川・湖沼・海面
SEA_COLORS = [WATER, (209, 234, 255), (200, 200, 228)]  # と、干潟・砂浜(地区で2色)
NOTE = ("明治期の地図をもとに、江戸後期に近づけたもの(1800年の正確な海岸線ではない)。"
        "国土地理院 地理院タイル(明治期の低湿地)を加工、一部は伊能大図 第93図(国立国会図書館)を見て手で直した")


def disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def meiji(xs, ys, z, fetch):
    """画素の中心(ズーム z の世界ピクセル)が、明治は(水面か干潟・砂浜か, 水面か, 田など水面でない低湿地か)"""
    f = 2 ** (Z - z)
    X, Y = np.floor(xs * f).astype(int), np.floor(ys * f).astype(int)
    keys = [(x, y) for x in range(X[0] // 256, X[-1] // 256 + 1) for y in range(Y[0] // 256, Y[-1] // 256 + 1)]
    with ThreadPoolExecutor(6) as pool:
        tiles = list(pool.map(lambda t: fetch(f"swale/{Z}/{t[0]}/{t[1]}.png"), keys))
    x0, y0 = X[0] // 256 * 256, Y[0] // 256 * 256
    shape = ((Y[-1] // 256 + 1) * 256 - y0, (X[-1] // 256 + 1) * 256 - x0)
    wet, water, field = (np.zeros(shape, bool) for _ in range(3))
    for (x, y), data in zip(keys, tiles):
        if data:
            a = np.asarray(Image.open(io.BytesIO(data)).convert("RGBA")).astype(int)
            at = np.s_[y * 256 - y0:y * 256 - y0 + 256, x * 256 - x0:x * 256 - x0 + 256]
            near, solid = [np.abs(a[..., :3] - c).max(-1) <= 12 for c in SEA_COLORS], a[..., 3] > 200
            wet[at], water[at] = np.any(near, axis=0) & solid, near[0] & solid
            field[at] = solid & ~wet[at]
    at = np.ix_(Y - y0, X - x0)
    return wet[at], water[at], field[at]


def reclaimed(land, wet, none, mpp):
    """今の陸(land)のうち、海に戻す所。wet = 明治の水面・干潟、none = 明治の図の外にある現代の埋め立て地(old_coast.json の nodata)"""
    px = lambda m: max(1, round(m / mpp))
    lab, _ = ndimage.label(~land)
    big = np.bincount(lab.ravel()) * mpp ** 2 > 20e6
    big[0] = False
    sea = big[lab]
    # 川を除く: 幅 400m より細い水面を消してから、今の海につながる所だけを取る
    # 資料の無い所も水とみなして幅を測る(資料の端で、海が細く切れて見える所を残さない)
    w = ndimage.binary_opening(ndimage.binary_closing(wet | sea | none, disk(1)), disk(px(200)))
    lab, _ = ndimage.label(w & ~none | sea)
    old = np.isin(lab, np.unique(lab[sea])) & (lab > 0)
    lost = old & land
    # 自然の砂浜の幅と、明治の地図の位置ずれは直さない: 幅 200m 以上のかたまりと、そのすぐ周りだけ
    core = ndimage.binary_opening(lost, disk(px(100)))
    lost &= ndimage.binary_dilation(core, disk(px(300)))
    # 島: ほとんどが明治の海だったものは丸ごと消し、ほかは丸ごと残す。0.1km2 未満は地図の位置ずれで見分けられないので残す
    # (現代の小さな人工島は old_coast.json の modern に書く)
    lab, n = ndimage.label(land)
    size = np.bincount(lab.ravel()) * mpp ** 2
    share = ndimage.mean(wet, lab, np.arange(n + 1))
    small, gone = size < 2e6, (size > 1e5) & (share > 0.6)
    small[0] = False
    lost = np.where(small[lab], gone[lab], lost)
    lost |= land & none
    # 埋め立て地の水路や細い突堤で残った切れはし(海に戻した陸の一部だった 0.05km2 未満)も消す
    lab, n = ndimage.label(land)
    cut = np.bincount(lab[lost], minlength=n + 1) > 0
    lab2, _ = ndimage.label(land & ~lost)
    bits = np.bincount(lab2.ravel()) * mpp ** 2 < 5e4
    bits[0] = False
    return lost | bits[lab2] & cut[lab]


def draw(shapes, x0, y0, step, size, z):
    """old_coast.json の形(shapes)の中 = True。x0, y0 は左上の画素の中心(ズーム z の世界ピクセル)、step は1画素の幅"""
    n = 256 * 2 ** z
    im = Image.new("1", size)
    for s in shapes:
        ImageDraw.Draw(im).polygon([((p[0] + 180) / 360 * n / step - x0 / step,
                                     ((1 - math.log(math.tan(math.pi / 4 + math.radians(p[1]) / 2)) / math.pi) / 2 * n - y0) / step)
                                    for p in s["points"]], fill=1)
    return np.asarray(im)


@functools.lru_cache(1)
def region():
    """範囲ぜんぶの (直した陸(湖も含む), 明治に湖だった所, 明治は田で今は水の所, 左上の世界ピクセル x, y)。1画素は大図の1画素"""
    sys.path.insert(0, os.path.join(HERE, "..", "proto"))
    import make_basemaps as mb
    b = SPEC["bounds"]
    x0, y0 = mb.lon2x(b["west"], DEM_Z), mb.lat2y(b["north"], DEM_Z)
    W, H = (round(v * SCALE) for v in (mb.lon2x(b["east"], DEM_Z) - x0, mb.lat2y(b["south"], DEM_Z) - y0))
    dem, ox, oy = mb.dem_mosaic(b, DEM_Z)
    xs, ys = (np.arange(W) + 0.5) / SCALE + x0, (np.arange(H) + 0.5) / SCALE + y0
    now = ~np.isnan(dem[np.ix_((ys - oy).astype(int), (xs - ox).astype(int))])
    mpp = 2 * math.pi * 6378137 / (256 * 2 ** DEM_Z) / SCALE * math.cos(math.radians((b["north"] + b["south"]) / 2))
    wet, water, field = meiji(xs, ys, DEM_Z, mb.fetch)
    area = lambda key: draw(SPEC[key], xs[0], ys[0], 1 / SCALE, (W, H), DEM_Z)
    dug = area("land") & ~wet                      # 掘り込みの港・放水路: 明治に水面でなければ陸に戻す
    land = (now | dug) & ~reclaimed(now, wet, area("nodata"), mpp)
    land |= now & area("keep")
    land &= ~area("sea")
    lab, _ = ndimage.label(land)
    for s in SPEC["modern"]:
        x, y = int((mb.lon2x(s["at"][0], DEM_Z) - x0) * SCALE), int((mb.lat2y(s["at"][1], DEM_Z) - y0) * SCALE)
        r = round(600 / mpp)
        for i in np.unique(lab[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1]):
            if i and (lab == i).sum() * mpp ** 2 < 1e6:  # 近くの小さな島だけ。陸つづきの所は触らない
                land[lab == i] = False
    # 干拓された湖: 明治の水面のうち、幅 300m 以上で 0.5km2 以上のかたまり(細い川と池は入れない)。図郭の継ぎ目の細いすき間は先にふさぐ
    lake = ndimage.binary_opening(ndimage.binary_closing(water, disk(1)) & land, disk(round(150 / mpp)))
    lab, _ = ndimage.label(lake)
    big = np.bincount(lab.ravel()) * mpp ** 2 > 5e5
    big[0] = False
    return land, big[lab], (field | dug) & land, x0, y0


def fix(ground, xs, ys, z):
    """今の陸 ground(湖も含む)を直して、(陸, 湖に足す所, 湖から外す所)で返す。xs, ys は画素の中心(ズーム z の世界ピクセル)。範囲の外はそのまま"""
    out, lake, dry = ground.copy(), np.zeros_like(ground), np.zeros_like(ground)
    land, old_lake, field, x0, y0 = region()
    f = 2 ** (DEM_Z - z)
    X, Y = (np.floor((v * f - o) * SCALE).astype(int) for v, o in ((xs, x0), (ys, y0)))
    i, j = (Y >= 0) & (Y < land.shape[0]), (X >= 0) & (X < land.shape[1])
    if i.any() and j.any():
        to, at = np.ix_(i, j), np.ix_(Y[i], X[j])
        out[to], lake[to], dry[to] = land[at], old_lake[at], field[at]
    return out, lake, dry


def touches(fr):
    b = SPEC["bounds"]
    return fr["west"] < b["east"] - 1e-6 and fr["east"] > b["west"] + 1e-6 and fr["south"] < b["north"] - 1e-6 and fr["north"] > b["south"] + 1e-6


def selfcheck():
    # 作りものの地形: 左が陸。中に、広い埋め立て、細い砂浜、本物の島、タイルの無い沖へ張り出す埋め立て
    land = np.zeros((400, 600), bool)
    land[:, :200] = True
    land[100:200, 200:320] = True    # 埋め立て(沖の 280 から先はタイルが無い)
    land[300:310, 400:412] = True    # 本物の島
    wet = np.zeros_like(land)
    wet[:, 197:] = True              # 明治の岸は 3画素(120m)内側 = 砂浜の幅
    wet[300:310, 400:412] = False
    none = np.zeros_like(land)
    none[:200, 280:] = True
    wet &= ~none
    out = land & ~reclaimed(land, wet, none, 40)
    assert not out[110:190, 205:].any(), "埋め立てが残っている"
    assert out[300:310, 400:412].all(), "島を消した"
    assert out[:90, :200].all() and out[250:, :200].all(), "砂浜を削った"
    print("old_coast self-check ok")


if __name__ == "__main__":
    selfcheck()
