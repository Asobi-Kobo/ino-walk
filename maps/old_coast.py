"""今の海岸線を、明治期の地図をもとに江戸後期に近づける(make_maps.py が下絵を作るときに呼ぶ)。

1800年の正確な海岸線ではない。もとにするのは
  - 国土地理院 地理院タイル「明治期の低湿地」(関東は明治13〜19年の迅速測図): 今は陸で、明治は海面・干潟・砂浜だった所を海に戻す
  - maps/old_coast.json の手で直した所: 伊能大図(国立国会図書館)を見て起こした形
資料の無い所は今の海岸線のまま。直すのは old_coast.json に id のある枠だけ。
"""
import io, json, math, os
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = json.load(open(os.path.join(HERE, "old_coast.json"), encoding="utf-8"))["frames"]
Z = 13  # 低湿地のタイルのズーム(1画素は約16m)
SEA_COLORS = [(147, 200, 254), (209, 234, 255), (200, 200, 228)]  # 河川・湖沼・海面、干潟・砂浜(地区で2色)
NOTE = ("明治期の地図をもとに、江戸後期に近づけたもの(1800年の正確な海岸線ではない)。"
        "国土地理院 地理院タイル(明治期の低湿地)を加工、一部は伊能大図 第93図(国立国会図書館)を見て手で直した")


def disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def meiji(xs, ys, z, fetch):
    """画素の中心(ズーム z の世界ピクセル)が、明治は水面か干潟・砂浜か"""
    f = 2 ** (Z - z)
    X, Y = np.floor(xs * f).astype(int), np.floor(ys * f).astype(int)
    keys = [(x, y) for x in range(X[0] // 256, X[-1] // 256 + 1) for y in range(Y[0] // 256, Y[-1] // 256 + 1)]
    with ThreadPoolExecutor(6) as pool:
        tiles = list(pool.map(lambda t: fetch(f"swale/{Z}/{t[0]}/{t[1]}.png"), keys))
    x0, y0 = X[0] // 256 * 256, Y[0] // 256 * 256
    shape = ((Y[-1] // 256 + 1) * 256 - y0, (X[-1] // 256 + 1) * 256 - x0)
    wet = np.zeros(shape, bool)
    for (x, y), data in zip(keys, tiles):
        if data:
            a = np.asarray(Image.open(io.BytesIO(data)).convert("RGBA")).astype(int)
            at = np.s_[y * 256 - y0:y * 256 - y0 + 256, x * 256 - x0:x * 256 - x0 + 256]
            wet[at] = np.any([np.abs(a[..., :3] - c).max(-1) <= 12 for c in SEA_COLORS], axis=0) & (a[..., 3] > 200)
    return wet[np.ix_(Y - y0, X - x0)]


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
    for i in np.nonzero(size[1:] < 2e6)[0] + 1:
        lost[lab == i] = size[i] > 1e5 and share[i] > 0.6
    lost |= land & none
    # 埋め立て地の水路や細い突堤で残った切れはし(海に戻した陸の一部だった 0.05km2 未満)も消す
    lab, n = ndimage.label(land)
    cut = np.bincount(lab[lost], minlength=n + 1) > 0
    lab2, _ = ndimage.label(land & ~lost)
    bits = np.bincount(lab2.ravel()) * mpp ** 2 < 5e4
    bits[0] = False
    return lost | bits[lab2] & cut[lab]


def fix(fid, land, xs, ys, z, mpp, fetch):
    """枠 fid の今の陸(True)を、明治より前に近づけた陸にして返す。xs, ys は画素の中心(ズーム z の世界ピクセル)"""
    if fid not in SPEC:
        return land
    spec = SPEC[fid]
    step = xs[1] - xs[0]
    n = 256 * 2 ** z

    def pix(p):
        x = (p[0] + 180) / 360 * n
        y = (1 - math.log(math.tan(math.pi / 4 + math.radians(p[1]) / 2)) / math.pi) / 2 * n
        return (x - xs[0]) / step, (y - ys[0]) / step

    def area(s):
        im = Image.new("1", (len(xs), len(ys)))
        ImageDraw.Draw(im).polygon([pix(p) for p in s["points"]], fill=1)
        return np.asarray(im)
    none = np.any([area(s) for s in spec["nodata"]], axis=0)
    out = land & ~reclaimed(land, meiji(xs, ys, z, fetch), none, mpp)
    for s in spec["keep"]:
        out |= land & area(s)
    for s in spec["sea"]:
        out &= ~area(s)
    lab, _ = ndimage.label(out)
    for s in spec["modern"]:
        x, y = (int(round(v)) for v in pix(s["at"]))
        r = round(600 / mpp)
        for i in np.unique(lab[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1]):
            if i and (lab == i).sum() * mpp ** 2 < 1e6:  # 近くの小さな島だけ。陸つづきの所は触らない
                out[lab == i] = False
    return out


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
