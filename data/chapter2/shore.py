"""江戸後期に近づけた海岸線(maps/old_coast.py)で海に落ちる道を、岸づたいに寄せる。build.py のあとに実行する。

  python -X utf8 data/chapter2/shore.py            # 直して route.geojson・candidates.json・stats.json に書く
  python -X utf8 data/chapter2/shore.py --dry      # 数えるだけ

直した4枚の大図の陸地マスクを1枚につなぎ、水の上を通る区間だけを、前後の陸の点を結ぶ「陸の上の最短の道」に置き換える。
陸の道でつなげない所や、もとの2倍より遠回りになる所(川や湖の口を渡る橋・渡し)はそのまま。第1次の道は、水に落ちていないことだけを確かめる。
線の長さが変わるので、地点と候補地の km も同じだけずらす。もう一度実行しても変わらない。
"""
import heapq, json, math, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
MAPS = os.path.join(HERE, "..", "..", "maps")
FRAMES = [["chapter1/large/large-001", "chapter2/large/large-031"],  # 海岸線を直した大図(maps/old_coast.json の bounds)。上が北
          ["chapter2/large/large-027", "chapter2/large/large-032"]]
MARGIN = 150            # 探す範囲の余白(px、1px は約 40m)


def merc(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def dist(a, b):
    """km。build.py・app/lib.js と同じ式"""
    la, lb = math.radians(a[1]), math.radians(b[1])
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin(math.radians(b[0] - a[0]) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def cumulate(line):
    cum = [0.0]
    for a, b in zip(line, line[1:]):
        cum.append(cum[-1] + dist(a, b))
    return cum


def between(p, q):
    """p から q までの直線の上の画素 (x, y)"""
    n = int(max(abs(q[0] - p[0]), abs(q[1] - p[1])) * 2) + 1
    return [(math.floor(p[0] + (q[0] - p[0]) * i / n), math.floor(p[1] + (q[1] - p[1]) * i / n)) for i in range(n + 1)]


def clear(ok, p, q):
    return all(0 <= x < ok.shape[1] and 0 <= y < ok.shape[0] and ok[y, x] for x, y in between(p, q))


def land_path(land, p, q):
    """陸の上だけを通る p → q の折れ線(画素の座標)。つながらなければ None"""
    x0, y0 = (max(0, math.floor(min(p[i], q[i])) - MARGIN) for i in (0, 1))
    x1, y1 = (math.floor(max(p[i], q[i])) + MARGIN for i in (0, 1))
    box = land[y0:y1, x0:x1]
    p, q = (p[0] - x0, p[1] - y0), (q[0] - x0, q[1] - y0)
    s, t = (math.floor(p[1]), math.floor(p[0])), (math.floor(q[1]), math.floor(q[0]))
    # 線が岸に重ならないよう、岸から1px は避ける(両端のまわりを除く)
    ok = ndimage.binary_erosion(box, np.ones((3, 3), bool), border_value=1)
    for y, x in (s, t):
        near = np.s_[max(0, y - 4):y + 5, max(0, x - 4):x + 5]
        ok[near] = box[near]
    best, prev, heap = {s: 0.0}, {}, [(0.0, s)]
    while heap:
        d, c = heapq.heappop(heap)
        if c == t:
            break
        if d > best[c]:
            continue
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            m = (c[0] + dy, c[1] + dx)
            if 0 <= m[0] < ok.shape[0] and 0 <= m[1] < ok.shape[1] and ok[m]:
                e = d + math.hypot(dy, dx)
                if e < best.get(m, math.inf):
                    best[m], prev[m] = e, c
                    heapq.heappush(heap, (e, m))
    if t not in best:
        return None
    cells = [t]
    while cells[-1] != s:
        cells.append(prev[cells[-1]])
    pts = [p] + [(x + .5, y + .5) for y, x in cells[::-1][1:-1]] + [q]
    # まっすぐ見通せる所まで飛ばして、画素のぎざぎざを取る
    out, i = [pts[0]], 0
    while i < len(pts) - 1:
        j = next((j for j in range(len(pts) - 1, i + 1, -1) if clear(ok, pts[i], pts[j])), i + 1)
        out.append(pts[j])
        i = j
    return [(x + x0, y + y0) for x, y in out]


def shift(line, land, to_px, to_ll):
    """(直した線, もとの km → 新しい km の対応 [(もと, 新)], 直した区間 [(前の点の番号, 次の点の番号, もと km, 新 km)], 残した区間)"""
    P = [to_px(p) for p in line]
    inside = lambda x, y: 0 <= x < land.shape[1] and 0 <= y < land.shape[0]
    dry = lambda x, y: not inside(x, y) or land[y, x]
    wet = [not all(dry(x, y) for x, y in between(a, b)) if inside(*map(math.floor, a)) or inside(*map(math.floor, b)) else False
           for a, b in zip(P, P[1:])]
    cum = cumulate(line)
    out, km, knots, moved, left = [line[0]], 0.0, [(0.0, 0.0)], [], []
    i = 0
    while i < len(line) - 1:
        j = i + 1
        if wet[i]:
            while j < len(line) - 1 and (wet[j] or not dry(*map(math.floor, P[j]))):
                j += 1
            path = land_path(land, P[i], P[j]) if inside(*map(math.floor, P[i])) and inside(*map(math.floor, P[j])) else None
            new = [line[i]] + [to_ll(p) for p in path[1:-1]] + [line[j]] if path else line[i:j + 1]
            if cumulate(new)[-1] > 2 * (cum[j] - cum[i]) + 0.5:
                path, new = None, line[i:j + 1]
            (moved if path else left).append((i, j, cum[j] - cum[i], cumulate(new)[-1]))
        else:
            new = line[i:j + 1]
        km += cumulate(new)[-1]
        out += new[1:]
        knots.append((cum[j], km))
        i = j
    return out, knots, moved, left


def coast():
    """(4枚をつないだ陸地マスク, 経度緯度 → 画素, 画素 → 経度緯度)"""
    mask = lambda f: np.asarray(Image.open(os.path.join(MAPS, f + "_landmask.png")).convert("L")) > 127
    land = np.vstack([np.hstack([mask(f) for f in row]) for row in FRAMES])
    corner = lambda f: json.load(open(os.path.join(MAPS, f + ".json"), encoding="utf-8"))["bounds"]
    nw, se = corner(FRAMES[0][0]), corner(FRAMES[-1][-1])
    h, w = land.shape
    top, tall, wide = merc(nw["north"]), merc(nw["north"]) - merc(se["south"]), se["east"] - nw["west"]
    return (land, lambda p: ((p[0] - nw["west"]) / wide * w, (top - merc(p[1])) / tall * h),
            lambda p: [round(nw["west"] + p[0] / w * wide, 6), round(math.degrees(2 * math.atan(math.exp(top - p[1] / h * tall)) - math.pi / 2), 6)])


def main(dry):
    path = lambda f: os.path.join(HERE, f)
    land, to_px, to_ll = coast()
    first = json.load(open(path("../chapter1/route.geojson"), encoding="utf-8"))
    for f in first["features"]:
        if f["geometry"]["type"] == "LineString":
            _, _, moved, left = shift(f["geometry"]["coordinates"], land, to_px, to_ll)
            print(f"第1次: 岸に寄せたい区間 {len(moved)}、水の上のまま {len(left)}", [[round(v, 2) for v in m] for m in moved + left])
    geo, cands, stats = (json.load(open(path(f), encoding="utf-8")) for f in ("route.geojson", "candidates.json", "stats.json"))
    line = next(f for f in geo["features"] if f["geometry"]["type"] == "LineString")
    old = line["geometry"]["coordinates"]
    before = cumulate(old)[-1]
    new, knots, moved, left = shift(old, land, to_px, to_ll)
    at = lambda km: float(np.interp(km, *zip(*knots)))
    for m in moved + left:
        print("直した" if m in moved else "そのまま", f"点 {m[0]}〜{m[1]} {old[m[0]]}: {m[2]:.2f} → {m[3]:.2f} km")
    line["geometry"]["coordinates"] = new
    shifts = []
    for f in geo["features"]:
        if f["geometry"]["type"] == "Point":
            v = f["properties"]["km"]
            f["properties"]["km"] = round(at(v), 3)
            shifts.append(abs(at(v) - v))
    for c in cands:
        c["km"] = round(at(c["km"]), 1)
    print(f"第2次: 直した区間 {len(moved)}、水の上のまま {len(left)}({sum(m[2] for m in left):.2f} km)、点 {len(old)} → {len(new)}、地点の km のずれ 最大 {max(shifts):.2f}")
    total = cumulate(line["geometry"]["coordinates"])[-1]
    print(f"線の長さ {before:.2f} → {total:.2f} km")
    if dry or not moved:
        return
    line["properties"]["total_km"] = round(total, 2)
    stats["total_km"], stats["line_vertices"] = round(total, 1), len(line["geometry"]["coordinates"])
    stats["walk_km"] = round(total - stats["boat_km"], 1)
    with open(path("route.geojson"), "w", encoding="utf-8") as f:
        json.dump(geo, f, ensure_ascii=False, separators=(",", ":"))
    for name, data in (("candidates.json", cands), ("stats.json", stats)):
        with open(path(name), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)


def selfcheck():
    # 入海を横切る道 → 奥を回る。もう一度かけても変わらない。向こうに渡れない川はそのまま
    land = np.ones((100, 100), bool)
    land[:40, 40:60] = False
    ident = lambda p: tuple(p)
    line = [(10, 30), (30, 30), (50, 30), (70, 30), (90, 30)]
    new, knots, moved, left = shift(line, land, ident, ident)
    assert len(moved) == 1 and not left and knots[-1][1] > knots[-1][0]
    assert all(clear(land, a, b) for a, b in zip(new, new[1:])), "まだ海の上"
    assert shift(new, land, ident, ident)[0] == new
    land[:, 40:60] = False
    assert shift(line, land, ident, ident)[0] == line
    print("shore self-check ok")


if __name__ == "__main__":
    selfcheck()
    main("--dry" in sys.argv)
