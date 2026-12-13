# 下絵(<id>.png。海岸線・川・等高線の白黒の線画)から、おおよその標高の段を復元する。
# 標高タイルを取りに行かずに、山の陰影(墨の山)を描くために使う。
# 線で区切られた領域を数え、海から何本の線をこえて行けるか(いちばん少ない本数)を段とする。
# 川の線も1本と数えるので、川をはさんで1段ずれる所がある(ぼかして使えば目立たない)。
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import shortest_path

def levels(base_png, land_png):
    b = np.asarray(Image.open(base_png).convert('L'), np.float32)
    land = np.asarray(Image.open(land_png).convert('L')) > 127
    line = b < 252
    lab, n = ndimage.label(~line)  # 4連結
    pairs = []
    for d in range(1, 6):
        for A, B in ((lab[:, :-d], lab[:, d:]), (lab[:-d, :], lab[d:, :])):
            # 間が全部線の所だけ(=線をはさんで隣どうし)
            m = (A > 0) & (B > 0) & (A != B)
            pairs.append(np.stack([A[m], B[m]], 1))
    p = np.unique(np.concatenate(pairs), axis=0)
    # 海の成分 = その成分の大半が海
    cnt = ndimage.sum(np.ones_like(land), lab, np.arange(n + 1))
    sea = ndimage.sum(~land, lab, np.arange(n + 1)) / np.maximum(cnt, 1)
    src = np.where(sea > 0.5)[0]
    src = src[src > 0]
    lv = np.full(n + 1, np.nan)
    if len(src):
        S = n + 1  # 海をまとめた仮の点
        p2 = np.concatenate([p, np.stack([np.full(len(src), S), src], 1)])
        g = coo_matrix((np.ones(len(p2)), (p2[:, 0], p2[:, 1])), shape=(n + 2, n + 2)).tocsr()
        dist = shortest_path(g, directed=False, unweighted=True, indices=S)
        lv = dist[:n + 1] - 1
    lv[0] = np.nan
    L = lv[lab]
    # 線の画素は近くの値で埋める
    bad = ~np.isfinite(L)
    if bad.any():
        idx = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True)
        L = L[tuple(idx)]
    L[~np.isfinite(L)] = 0
    return L.astype(np.float32), land


def smooth_levels(L, cap_px=15, top_level=None):
    """段(整数)の間を、上下の等高線までの距離の比でなめらかにつなぐ(段々畑のような縞を消す)。
    計算を軽くするため半分の大きさで求めて戻す。頂上は cap_px ごとに段を足して丸くする。"""
    H, W = L.shape
    small = L[::2, ::2].astype(np.int32)
    out = small.astype(np.float32) - 0.5
    top = int(small.max())
    up_prev = None
    for k in range(1, top + 1):
        sel = small == k
        if not sel.any():
            continue
        d_down = ndimage.distance_transform_edt(small >= k)  # k 段の中から、下の段までの距離
        higher = small >= k + 1
        dd = d_down[sel]
        du = ndimage.distance_transform_edt(~higher)[sel] if higher.any() else np.full_like(dd, np.inf)
        f = dd / np.maximum(dd + np.minimum(du, 1e6), 1e-3)
        # 頂上(近くに上の段が無い所。下絵の等高線の上限より高い山も): 下の線から離れるほど、ゆるく高くする
        # 平野で川をこえただけの所も「上の段が無い」になるので、高くし続けるのは下絵のいちばん上の等高線より上だけ
        summit = du > 3 * cap_px
        f[summit] = 0.5 * np.minimum(dd[summit], 2 * cap_px) / (2 * cap_px)
        if top_level is not None and k >= min(top_level, 5):  # 等高線が詰まって数え落とす高い山(富士山など)も
            f[summit] += np.maximum(dd[summit] - 2 * cap_px, 0) / (cap_px / 2)
        out[sel] = k - 0.5 + f
    out = np.maximum(out, 0)
    return np.asarray(Image.fromarray(out).resize((W, H), Image.BILINEAR))
