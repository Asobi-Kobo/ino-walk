"""蝦夷地編の大図・中図の下絵を作る(試作 proto/make_basemaps.py と同じ作り方・同じ大きさ)。

枠は data/chapter1/largemaps.json・midmaps.json の region=蝦夷地。1枚ごとに次の4つを作る:
  <id>.png           白黒・文字なしの下絵(海岸線 > 川 > 等高線、外枠つき)
  <id>.json          大きさ・範囲・座標⇔緯度経度の式
  <id>_landmask.png  本当の陸地(白=陸、黒=海・湖)。ずれの検査の正解
  <id>_guide.png     塗る担当への入力(陸=#f4eace、海・湖=#b0cee0 で仮塗り、外枠なし。proto/guides と同じ形)
試作からの変更:
  - 枠の外に余白をとって計算してから切り抜く。ぼかし・等高線が枠ごとに変わらず、隣の枠と境目がそろう
  - 湖(洞爺湖・支笏湖・大沼など)を水にする。国土地理院ベクトルタイルの水域のうち、標高のある所(=海でない)を湖とみなす。
    細い川の水域は、幅およそ300m未満なら消す(川は線で描く)
使い方: proto/.venv/Scripts/python -X utf8 maps/chapter1/make_maps.py [枠のid ...]
"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "proto"))
import make_basemaps as mb  # fetch(タイルは proto/cache)、dem_mosaic、rivers、lon2x/lat2y、MAPS(線の太さ・等高線)、SS
sys.path.insert(0, os.path.join(HERE, ".."))
import old_coast
import contourpy
import mapbox_vector_tile

PAD = 32  # 枠の外の余白(出力 px)
LAND_RGB, SEA_RGB = (0xf4, 0xea, 0xce), (0xb0, 0xce, 0xe0)
KINDS = {"large": dict(frames="largemaps.json", lake_min_m=300), "mid": dict(frames="midmaps.json", lake_min_m=300)}


def x2lon(wx, z):
    return wx / (256 * 2 ** z) * 360 - 180


def y2lat(wy, z):
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * wy / (256 * 2 ** z)))))


def water_polys(m, z):
    """水域(海・湖・広い川)の多角形を世界ピクセル座標(ズーム z)で。[(外周, [穴...]), ...]"""
    x0, x1 = int(mb.lon2x(m["west"], z) // 256), int(mb.lon2x(m["east"], z) // 256)
    y0, y1 = int(mb.lat2y(m["north"], z) // 256), int(mb.lat2y(m["south"], z) // 256)
    out = []
    for ty in range(y0, y1 + 1):
        for tx in range(x0, x1 + 1):
            data = mb.fetch(f"experimental_bvmap/{z}/{tx}/{ty}.pbf")
            if not data:
                continue
            layer = mapbox_vector_tile.decode(data, default_options={"y_coord_down": True}).get("waterarea")
            if not layer:
                continue
            ext = layer.get("extent", 4096)
            conv = lambda ring: [(tx * 256 + px / ext * 256, ty * 256 + py / ext * 256) for px, py in ring]
            for f in layer["features"]:
                g = f["geometry"]
                polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"] if g["type"] == "MultiPolygon" else []
                out += [(conv(p[0]), [conv(h) for h in p[1:]]) for p in polys]
    return out


def build(kind, fr, out_dir, guide=True):
    base = mb.MAPS[kind]
    z, rz = base["dem_z"], base["river_z"]
    wx0, wx1 = mb.lon2x(fr["west"], z), mb.lon2x(fr["east"], z)
    wy0, wy1 = mb.lat2y(fr["north"], z), mb.lat2y(fr["south"], z)
    k = base["long_edge"] / max(wx1 - wx0, wy1 - wy0)
    W, H = round((wx1 - wx0) * k), round((wy1 - wy0) * k)
    PW, PH = W + 2 * PAD, H + 2 * PAD
    px0, py0 = wx0 - PAD / k, wy0 - PAD / k  # 余白こみの左上(世界ピクセル)
    padded = dict(base, west=x2lon(px0, z), east=x2lon(wx1 + PAD / k, z), north=y2lat(py0, z), south=y2lat(wy1 + PAD / k, z))

    dem, ox, oy = mb.dem_mosaic(padded, z)
    ys = ((np.arange(PH) + 0.5) / k + py0 - oy).astype(int)
    xs = ((np.arange(PW) + 0.5) / k + px0 - ox).astype(int)
    dem = dem[np.ix_(ys, xs)]
    ground = ~np.isnan(dem)  # 標高がある = 海でない(湖も含む)
    mpp = 2 * math.pi * 6378137 / (256 * 2 ** z) / k * math.cos(math.radians((fr["north"] + fr["south"]) / 2))
    # 現代の埋め立て・干拓・掘り込みを戻す(maps/old_coast.json の範囲にかかる枠だけ)
    old_lake = dry = np.zeros_like(ground)
    if old_coast.touches(fr):
        ground, old_lake, dry = old_coast.fix(ground, (np.arange(PW) + 0.5) / k + px0, (np.arange(PH) + 0.5) / k + py0, z)

    # 湖: 水域の多角形 ∩ 標高のある所。細い川は開く処理(opening)で消す
    wimg = Image.new("L", (PW, PH), 0)
    wd = ImageDraw.Draw(wimg)
    wk = k * 2 ** (z - rz)
    wpx0, wpy0 = px0 / 2 ** (z - rz), py0 / 2 ** (z - rz)
    for outer, holes in water_polys(padded, rz):
        wd.polygon([((x - wpx0) * wk, (y - wpy0) * wk) for x, y in outer], fill=1)
        for h in holes:
            wd.polygon([((x - wpx0) * wk, (y - wpy0) * wk) for x, y in h], fill=0)
    r = max(1, round(KINDS[kind]["lake_min_m"] / 2 / mpp))
    lake = ndimage.binary_opening((np.asarray(wimg) > 0) & ground & ~dry | old_lake & ground, structure=np.ones((2 * r + 1, 2 * r + 1), bool))
    land = ground & ~lake

    landf = ndimage.gaussian_filter(land.astype(np.float32), base["smooth"])
    landmask = landf >= 0.5
    # 等高線は海だけを 0 にした標高で引く(湖は湖面の高さのままなので、湖岸に等高線が重ならない)
    elev = ndimage.gaussian_filter(np.where(ground, np.nan_to_num(dem), 0.0), base["smooth"])

    img = Image.new("L", (PW * mb.SS, PH * mb.SS), 255)
    d = ImageDraw.Draw(img)

    def draw_lines(lines, width):
        w = max(1, round(width * mb.SS))
        for ln in lines:
            if len(ln) >= 2:
                d.line([(x * mb.SS, y * mb.SS) for x, y in ln], fill=0, width=w, joint="curve")

    def contour(field, level):
        gen = contourpy.contour_generator(z=field, line_type="Separate")
        return [[(x + 0.5, y + 0.5) for x, y in seg] for seg in gen.lines(level)]

    for lv in base["levels"]:
        draw_lines(contour(np.where(ground, elev, 0), lv), base["contour_w"] * (1.8 if lv % base["index_every"] == 0 else 1))
    kr = k * 2 ** (z - rz)
    rx0, ry0 = px0 / 2 ** (z - rz), py0 / 2 ** (z - rz)
    rl = [[((x - rx0) * kr, (y - ry0) * kr) for x, y in ln] for ln in mb.rivers(padded, rz)]
    rl = [[p for p in ln if 0 <= p[0] < PW and 0 <= p[1] < PH and landmask[int(p[1]), int(p[0])]] for ln in rl]
    draw_lines(rl, base["river_w"])
    draw_lines(contour(landf, 0.5), base["coast_w"])

    lines = img.resize((PW, PH), Image.LANCZOS).crop((PAD, PAD, PAD + W, PAD + H))
    mask = landmask[PAD:PAD + H, PAD:PAD + W]
    name = fr["id"]
    framed = lines.copy()
    ImageDraw.Draw(framed).rectangle([0, 0, W - 1, H - 1], outline=0, width=2)  # 外枠(試作と同じ太さ)
    framed.save(os.path.join(out_dir, f"{name}.png"), optimize=True)
    Image.fromarray(np.where(mask, 255, 0).astype(np.uint8)).save(os.path.join(out_dir, f"{name}_landmask.png"), optimize=True)
    if guide:
        color = np.where(mask[..., None], np.array(LAND_RGB, np.float32), np.array(SEA_RGB, np.float32))
        g = (color * (np.asarray(lines, np.float32)[..., None] / 255)).round().astype(np.uint8)
        Image.fromarray(g, "RGB").save(os.path.join(out_dir, f"{name}_guide.png"), optimize=True)

    meta = {
        "name": name, "title": f"{'大図' if kind == 'large' else '中図'} {name}({fr.get('chapter_label', fr['region'] + ('・埋め枠' if fr.get('fill') else ''))})", "image": f"{name}.png",
        "landmask": f"{name}_landmask.png", **({"guide": f"{name}_guide.png"} if guide else {}), "width": W, "height": H,
        "projection": "EPSG:3857 Web Mercator(緯線・経線はまっすぐ。経度は横に比例、緯度はメルカトル)",
        "bounds": {b: fr[b] for b in ("west", "east", "south", "north")},
        "to_pixel": "x = (lon - west) / (east - west) * width;  y = (merc(north) - merc(lat)) / (merc(north) - merc(south)) * height;  merc(lat) = ln(tan(pi/4 + lat_rad/2))",
        "to_lonlat": "lon = west + x / width * (east - west);  lat = degrees(2*atan(exp(m)) - pi/2),  m = merc(north) - y / height * (merc(north) - merc(south))",
        "meters_per_pixel_at_center": round(mpp, 1),
        "lines": {"coast_px": base["coast_w"], "river_px": base["river_w"], "contour_px": base["contour_w"],
                  "contour_levels_m": base["levels"], "index_contour_every_m": base["index_every"]},
        "water": "海 = 標高タイルのデータなし。湖 = ベクトルタイルの水域のうち標高のある所(幅約300m未満の川の水域は除く)。海岸線の線は湖岸も描く",
        **({"coast": old_coast.NOTE} if old_coast.touches(fr) else {}),
        "stays": fr["stays"],
        **({"overlap_px": fr["overlap_px"]} if "overlap_px" in fr else {}),
        "sources": {"dem": f"国土地理院 標高タイル dem_png z{z}", "river": f"国土地理院 ベクトルタイル experimental_bvmap river z{rz}",
                    "water": f"国土地理院 ベクトルタイル experimental_bvmap waterarea z{rz}"},
    }
    with open(os.path.join(out_dir, f"{name}.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(name, W, H, f"{mpp:.0f} m/px", "lake px", int(lake[PAD:PAD + H, PAD:PAD + W].sum()), flush=True)


def at(meta_path, lon, lat):
    meta = json.load(open(meta_path, encoding="utf-8"))
    x, y = mb.to_pixel(meta, lon, lat)
    return int(np.asarray(Image.open(meta_path.replace(".json", "_landmask.png")))[int(y), int(x)])


def selfcheck():
    L, M = os.path.join(HERE, "large"), os.path.join(HERE, "mid")
    p = lambda d, n: os.path.join(d, f"{n}.json")
    checks = [(p(L, "large-014"), 140.704, 41.759, 255),  # 函館山 = 陸
              (p(L, "large-014"), 140.45, 41.45, 0),      # 津軽海峡 = 海
              (p(L, "large-016"), 140.80, 42.58, 0),      # 洞爺湖 = 水
              (p(L, "large-017"), 141.33, 42.75, 0),      # 支笏湖 = 水
              (p(L, "large-015"), 140.66, 41.98, 0),      # 大沼 = 水
              (p(L, "large-016"), 140.70, 42.70, 255),    # 洞爺湖の北の陸
              (p(M, "mid-004"), 140.82, 42.60, 0),        # 中図でも洞爺湖 = 水
              (p(M, "mid-005"), 144.5, 43.2, 255),        # 釧路の内陸 = 陸
              (p(M, "mid-001"), 139.90, 35.50, 0),        # 東京湾 = 海
              (p(M, "mid-001"), 139.80, 35.75, 255),      # 千住 = 陸
              (p(M, "mid-002"), 140.08, 37.48, 0),        # 猪苗代湖 = 水
              (p(M, "mid-002"), 140.87, 38.27, 255),      # 仙台 = 陸
              (p(M, "mid-003"), 140.88, 40.46, 0),        # 十和田湖 = 水
              (p(M, "mid-003"), 140.43, 41.18, 255)]      # 三厩 = 陸
    for path, lon, lat, want in checks:
        if os.path.exists(path):
            got = at(path, lon, lat)
            assert got == want, (os.path.basename(path), lon, lat, got)
    # 境目: 東西に並ぶ枠の、接する列どうしの陸海がほぼ同じ
    for a, b in [("large-016", "large-017"), ("large-015", "large-018")]:
        if all(os.path.exists(p(L, n)) for n in (a, b)):
            ma = np.asarray(Image.open(os.path.join(L, f"{a}_landmask.png")))[:, -1]
            mbk = np.asarray(Image.open(os.path.join(L, f"{b}_landmask.png")))[:, 0]
            diff = (ma != mbk).mean()
            assert diff < 0.01, (a, b, diff)
    # 本州の中図は上下の枠と画素の並びをそろえて重ねている: 重なりの帯の陸海がほぼ同じ
    for a, b in [("mid-001", "mid-002"), ("mid-002", "mid-003")]:
        if all(os.path.exists(p(M, n)) for n in (a, b)):
            ov = json.load(open(p(M, a), encoding="utf-8"))["overlap_px"]
            south = np.asarray(Image.open(os.path.join(M, f"{a}_landmask.png")))[:ov]
            north = np.asarray(Image.open(os.path.join(M, f"{b}_landmask.png")))[-ov:]
            diff = (south != north).mean()
            assert diff < 0.01, (a, b, diff)
    print("self-check ok")


if __name__ == "__main__":
    # 引数なし: 蝦夷地の大図と中図(はじめに作ったもの)。枠の id を渡せば、その枠だけ(本州・埋め枠も)。
    # --missing: 第1次・第2次の枠の json にあって、まだ下絵(陸地マスク)が無い枠を全部(本州の大図 large-001〜013、埋め枠など)。
    #            塗り(Gemini)はしないので、塗る担当への guide は作らない。仕上げは maps/edo_style.py がプログラムで描く。
    # --no-guide: id を渡した枠でも guide を作らない(--missing で作った枠を作り直すとき)。
    args = sys.argv[1:]
    missing = "--missing" in args
    want = set(a for a in args if not a.startswith("--"))
    guide = "--no-guide" not in args
    done = lambda kind, fid: any(os.path.exists(os.path.join(ROOT, "maps", ch, kind, f"{fid}_landmask.png")) for ch in ("chapter1", "chapter2"))
    for kind, kd in KINDS.items():
        out_dir = os.path.join(HERE, kind)
        os.makedirs(out_dir, exist_ok=True)
        frames = json.load(open(os.path.join(ROOT, "data", "chapter1", kd["frames"]), encoding="utf-8"))["frames"]
        for fr in frames:
            if missing:
                if not done(kind, fr["id"]):
                    build(kind, fr, out_dir, guide=False)
            elif want:
                if fr["id"] in want:
                    build(kind, fr, out_dir, guide)
            elif fr["region"] == "蝦夷地" and not fr.get("fill") or kind == "mid" and not fr.get("fill"):  # 本州は中図だけ
                build(kind, fr, out_dir)
    selfcheck()
