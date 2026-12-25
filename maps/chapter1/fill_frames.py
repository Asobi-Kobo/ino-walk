"""画面のふちまで本物の絵にするための「埋め枠」を決め、data/chapter1/largemaps.json・midmaps.json に足す。画像は作らない。

アプリは今いる所を真ん中にして、大図は図1枚の幅×高さ、中図は約0.62枚×0.66枚の窓で見せる(app.js の ZOOM と地図の高さ)。
道の点(第1次・第2次)から窓の四隅までが、絵のある図に入っているかを調べ、入っていない所を覆う枠を足す。
  大図: 第1次と同じ格子。窓にかかる格子の枠のうち、まだ無いもの(道が通る large-001〜013 は元からある枠)。新しい番号は large-056〜
        そのあと、並べた大図の範囲の中に残った穴のうち、陸のある所もすべて足す(指で動かすと見える。穴には下の中図が
        3倍以上に伸びて出るので、名前の字と山だけが大きく見えていた)。
  中図: 覆われていない所を、となりの中図と同じ画素の並び(mid-005 の格子、本州は mid-003 の並び・128px 重ね)の枠で、
        覆う点がいちばん多い枠から順に選ぶ。新しい番号は mid-015〜
何度実行しても同じ結果(すでに足した枠は足し直さない)。
使い方: python3 -X utf8 maps/chapter1/fill_frames.py
"""
import glob
import json
import math
import os

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
DATA = os.path.join(ROOT, "data")

merc = lambda lat: math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
imerc = lambda m: math.degrees(2 * math.atan(math.exp(m)) - math.pi / 2)
WIN = {"large": (0.5, 0.5), "mid": (0.32, 0.34)}  # 窓の半分(図1枚の幅・高さに対する割合)


def route_points(ch, step=3):
    g = json.load(open(os.path.join(DATA, ch, "route.geojson"), encoding="utf-8"))
    out = []
    for f in g["features"]:
        geo = f["geometry"]
        if geo["type"] == "LineString":
            out += geo["coordinates"]
        elif geo["type"] == "MultiLineString":
            out += [p for c in geo["coordinates"] for p in c]
    return out[::step]


def all_frames(kind):
    # 枠の決め方の json に無く、アプリの図の一覧にだけある図(mid-013・014 など)も入れる
    seen = {}
    index = json.load(open(os.path.join(ROOT, "app", "maps", "index.json"), encoding="utf-8"))
    for name in index.get(kind, []):
        m = json.load(open(os.path.join(ROOT, "app", "maps", name), encoding="utf-8"))
        seen[m["name"]] = {"id": m["name"], **m["bounds"], **({"overlap_px": m["overlap_px"]} if "overlap_px" in m else {})}
    for ch in ("chapter1", "chapter2"):
        for f in json.load(open(os.path.join(DATA, ch, f"{kind}maps.json"), encoding="utf-8"))["frames"]:
            seen[f["id"]] = {**seen.get(f["id"], {}), **f}
    return list(seen.values())


def box(f):
    return (f["west"], f["east"], merc(f["south"]), merc(f["north"]))


def frame(fid, w, e, ms, mn, label):
    return {"id": fid, "region": label, "fill": True, "west": round(w, 6), "east": round(e, 6),
            "south": round(imerc(ms), 6), "north": round(imerc(mn), 6), "km_on_route": 0, "first_km": None, "stays": []}


def region(w, ms, mn):
    return "蝦夷地" if imerc((ms + mn) / 2) > 41.45 else "本州"


def window_points(kind, W, H):
    hx, hy = WIN[kind]
    for ch in ("chapter1", "chapter2"):
        for lon, lat, *_ in route_points(ch):
            y = merc(lat)
            for dx in (-hx, -hx / 2, 0, hx / 2, hx):
                for dy in (-hy, -hy / 2, 0, hy / 2, hy):
                    yield lon + dx * W, y + dy * H


def next_num(frames):
    return max(int(f["id"].split("-")[1]) for f in frames) + 1


def has_land(w, e, ms, mn):
    # 中図の陸地マスクで、この範囲に陸があるか
    for f in all_frames("mid"):
        a, b, c, d = box(f)
        for p in glob.glob(os.path.join(ROOT, "maps", "chapter*", "mid", f["id"] + "_landmask.png")):
            m = np.asarray(Image.open(p).convert("L")) > 127
            H, W = m.shape
            x = [round((min(max(v, a), b) - a) / (b - a) * W) for v in (w, e)]
            y = [round((d - min(max(v, c), d)) / (d - c) * H) for v in (mn, ms)]
            if m[y[0]:y[1], x[0]:x[1]].any():
                return True
    return False


def fill_large(doc):
    frames = all_frames("large")
    f0 = doc["frames"][0]
    W0, DX, Y0 = f0["west"], f0["east"] - f0["west"], merc(f0["south"])
    DY = merc(f0["north"]) - Y0
    have = {(round((f["west"] - W0) / DX), round((merc(f["south"]) - Y0) / DY)) for f in frames}
    cells = sorted({(math.floor((x - W0) / DX), math.floor((y - Y0) / DY)) for x, y in window_points("large", DX, DY)} - have)
    every = have | set(cells)
    (i0, i1), (j0, j1) = ((min(v), max(v)) for v in zip(*every))
    cells += [(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)
              if (i, j) not in every and has_land(W0 + i * DX, W0 + (i + 1) * DX, Y0 + j * DY, Y0 + (j + 1) * DY)]
    n, new = max(next_num(frames), 56), []
    for i, j in cells:
        w, ms = W0 + i * DX, Y0 + j * DY
        new.append(frame(f"large-{n:03d}", w, w + DX, ms, ms + DY, region(w, ms, ms + DY)))
        n += 1
    return new


def fill_mid(doc):
    frames = all_frames("mid")
    B = [box(f) for f in frames]
    m4 = next(f for f in frames if f["id"] == "mid-004")
    W, H = m4["east"] - m4["west"], merc(m4["north"]) - merc(m4["south"])
    hpx = 1843
    gap = [(x, y) for x, y in window_points("mid", W, H) if not any(a <= x <= b and c <= y <= d for a, b, c, d in B)]
    cand = []
    for f in frames:
        if f["id"] not in ("mid-003", "mid-005"):  # 本州の並び(128px 重ね)と、蝦夷地東の並び
            continue
        a, _, c, _ = box(f)
        ov = f.get("overlap_px", 0)
        sx, sy = W * (2048 - ov) / 2048, H * (hpx - ov) / hpx
        # 本州の並びは西へだけ(東・北は蝦夷地の並びと重なる)
        shifts = [(-1, 0), (-1, 1), (-1, -1)] if f["id"] == "mid-003" else [(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]
        cand += [(a + i * sx, c + j * sy, ov) for i, j in shifts]
    inside = lambda k, p: k[0] <= p[0] <= k[0] + W and k[1] <= p[1] <= k[1] + H
    n, new = max(next_num(frames), 15), []
    while gap:
        best = max(cand, key=lambda k: sum(inside(k, p) for p in gap))
        if not any(inside(best, p) for p in gap):
            break
        gap = [p for p in gap if not inside(best, p)]
        fr = frame(f"mid-{n:03d}", best[0], best[0] + W, best[1], best[1] + H, region(best[0], best[1], best[1] + H))
        if best[2]:
            fr["overlap_px"] = best[2]
        new.append(fr)
        n += 1
    return new


def main():
    for kind, fill in (("large", fill_large), ("mid", fill_mid)):
        path = os.path.join(DATA, "chapter1", f"{kind}maps.json")
        doc = json.load(open(path, encoding="utf-8"))
        new = fill(doc)
        if new:
            doc["frames"] += new
            doc["fill_frames"] = doc.get("fill_frames", []) + [f["id"] for f in new]
            doc["fill_note"] = ("道は通らないが、今いる所を真ん中にした画面の窓に入る所と、並べた大図の中の穴で陸のある所を、下の段の絵でなく本物の絵にするために足した枠(fill: true)。"
                                "maps/chapter1/fill_frames.py で決めた。frames.mjs で作り直すと消えるので、そのときは fill_frames.py をもう一度実行する")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False, indent=1)
        print(kind, "足した枠", [(f["id"], f["region"], f["west"], f["south"]) for f in new])


if __name__ == "__main__":
    main()
