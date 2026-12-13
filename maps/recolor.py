# 塗った絵地図の色を、プログラムで決めた色に塗り直す(画像生成は使わない)。
#
# AI の塗りは、同じ国でも図ごと・図の中の場所ごとに色を変える(武蔵が桃色の図と黄緑の図がある、など)。
# そこで塗った絵からは「濃淡」と「筆・墨の質感」だけを取り出し、色はここで決める:
#  - 陸: 国ごとの色(provinces.json の多角形と色。古地図らしく、和紙の色に寄せてくすませる)
#        山: 塗った絵の暗さ(国ごとの明るい所を基準にした比)から、決めた山の色をかける
#  - 海・湖: 岸からの近さだけで決める藍のぼかし(どの図でも同じ式なので、図の境目で色が変わらない)
#  - 墨の線・筆のむら: 塗った絵の細かい明暗(近くの平均との比)をそのまま掛ける。濃い線は墨の色へ寄せる
#
# 使い方: python3 -X utf8 maps/recolor.py <出力フォルダ> [図のid ...]
#   出力フォルダに、app/maps と同じ形(<id>.webp・<id>.json・index.json、小図は soft も)を書く。
#   元の *_painted.png と app/maps は書きかえない。
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parent.parent
MAPS = ROOT / 'maps'
APP = ROOT / 'app' / 'maps'
MAX_PX = 1600  # app/make_maps.py と同じ

PAPER = np.array([236, 226, 200], np.float32) / 255   # 和紙(色を寄せる先)
INK = np.array([52, 42, 32], np.float32) / 255         # 墨
MOUNTAIN = np.array([128, 140, 104], np.float32) / 255  # 山並みの緑(くすんだ緑青)
SEA_FAR = np.array([170, 186, 182], np.float32) / 255   # 沖の藍(薄い)
SEA_NEAR = np.array([118, 148, 158], np.float32) / 255  # 岸ぞいの藍
SEA_EDGE = np.array([84, 112, 126], np.float32) / 255   # 岸のすぐきわ
OUTSIDE = np.array([230, 216, 186], np.float32) / 255   # どの国の多角形にも入らない陸
MUTE = 0.3      # 国の色を和紙の色に寄せる割合(0=元の色のまま)
DESAT = 0.25     # 国の色のあざやかさを落とす割合

merc = lambda lat: math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def hexrgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255


def oldcolor(c):
    # 古地図らしく: あざやかさを落とし、和紙の色に寄せる
    g = c.mean()
    c = c * (1 - DESAT) + g * DESAT
    return c * (1 - MUTE) + PAPER * MUTE


def blur(a, r):
    # 端は外へ伸ばしてからぼかす(図の縁で値が落ちないように)
    return gaussian_filter(a.astype(np.float32), max(0.5, float(r)), mode='nearest', truncate=3.0)


def mblur(v, w, r):
    # w で重みをつけたぼかし(陸だけ・海だけの平均。岸をまたいで混ざらないように)
    return blur(v * w, r) / np.maximum(blur(w, r), 1e-4)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def provinces(meta, cfg, size):
    # 国の多角形を、色の層と国の番号の層に描く(後のものが上書き)
    b, (W, H) = meta['bounds'], size
    X = lambda lon: (lon - b['west']) / (b['east'] - b['west']) * W
    Y = lambda lat: (merc(b['north']) - merc(lat)) / (merc(b['north']) - merc(b['south'])) * H
    ids = Image.new('I', size, -1)
    d = ImageDraw.Draw(ids)
    cols = []
    for k, p in enumerate(cfg['provinces']):
        d.polygon([(X(lo), Y(la)) for lo, la in p['polygon']], fill=k)
        cols.append(oldcolor(hexrgb(p['color'])))
    return np.asarray(ids, np.int32), cols


def recolor(painted, meta, cfg):
    W, H = meta['width'], meta['height']
    im = Image.open(painted).convert('RGB')
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    rgb = np.array(im, np.float32) / 255
    e = 3  # 塗った絵の最外周は色が飛んでいる(app/make_maps.py と同じ)。内側の色で埋める
    rgb[:e], rgb[-e:], rgb[:, :e], rgb[:, -e:] = rgb[e], rgb[-e - 1], rgb[:, e:e + 1], rgb[:, -e - 1:-e]
    s = 2048 / W  # 図の大きさが違っても、ぼかしの幅は画素数で同じに
    Y = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
    mask = np.asarray(Image.open(painted.parent / f"{meta['name']}_landmask.png").convert('L').resize((W, H)), np.float32) / 255
    land = blur(mask, 1.2 * s)
    sea = 1 - land
    mpp = meta['meters_per_pixel_at_center']

    # 細かい明暗(墨の線・筆のむら): 近くの同じ種類(陸/海)の平均との比
    r_fine = 10 * s
    near = mblur(Y, land, r_fine) * land + mblur(Y, sea, r_fine) * sea
    fine = np.clip(Y / np.maximum(near, 1e-3), 0.25, 1.15)

    # 陸: 国の色
    ids, cols = provinces(meta, cfg, (W, H))
    base = np.zeros((H, W, 3), np.float32) + OUTSIDE
    for k, c in enumerate(cols):
        base[ids == k] = c
    bp = cfg.get('blur_px', 8) * s
    base = np.stack([blur(base[..., i], bp) for i in range(3)], -1)  # 国境を水彩のにじみ程度にぼかす

    # 山: 塗った絵の大きな明暗を、国ごとの明るい所(85%点)を1として比にする(国の色の違いで明るさが違うのを消す)
    r_coarse = 14 * s
    coarse = mblur(Y, land, r_coarse)
    solid = mask > 0.5
    tile_ref = np.percentile(coarse[solid], 85) if solid.any() else 1
    ref = np.full((H, W), tile_ref, np.float32)
    for k in range(len(cols)):
        sel = solid & (ids == k)
        if sel.sum() > 2000:
            ref[ids == k] = np.percentile(coarse[sel], 85)
    ref = blur(ref, r_coarse)
    shade = np.clip(coarse / ref, 0.3, 1.1)
    t = smoothstep(0.96, 0.62, shade)[..., None]  # 0=平地、1=山の濃い所
    landc = base * (1 - 0.8 * t) + MOUNTAIN * (0.8 * t)
    landc = landc * (0.88 + 0.12 * np.clip(shade, 0, 1))[..., None]

    # 海・湖: 岸からの近さ(km で決める)だけで藍をぼかす
    px = lambda km: km * 1000 / mpp
    g_far = np.clip(blur(mask, px(9)) * 2.4, 0, 1) ** 0.8
    g_edge = np.clip(blur(mask, max(1.5 * s, px(0.6))) * 2.5, 0, 1)
    seac = SEA_FAR * (1 - g_far[..., None]) + SEA_NEAR * g_far[..., None]
    seac = seac * (1 - 0.6 * g_edge[..., None]) + SEA_EDGE * (0.6 * g_edge[..., None])
    sea_fine = fine ** 0.6  # 海は塗りのむらを弱めに

    a = land[..., None]
    col = landc * a * fine[..., None] + seac * (1 - a) * sea_fine[..., None]
    # 濃い線は、色のついた黒でなく墨の色へ
    k = smoothstep(0.82, 0.45, fine)[..., None] * 0.7
    col = col * (1 - k) + INK * k * (0.6 + 0.4 * fine[..., None])
    return np.clip(col * 255 + 0.5, 0, 255).astype(np.uint8)


def to_app(arr, meta, out, soft_px=None):
    im = Image.fromarray(arr)
    s = MAX_PX / max(im.size)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    name = meta['name']
    im.save(out / f'{name}.webp', quality=80, method=6)
    keep = {k: meta[k] for k in ('name', 'title', 'width', 'height', 'bounds', 'meters_per_pixel_at_center')}
    info = {**keep, 'image': f'{name}.webp'}
    if soft_px:
        sim = im.resize((soft_px, round(soft_px * im.height / im.width)), Image.LANCZOS).filter(ImageFilter.GaussianBlur(2))
        sim.save(out / f'{name}.soft.webp', quality=70, method=6)
        info['soft'] = f'{name}.soft.webp'
    (out / f'{name}.json').write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf8')


def main():
    out = Path(sys.argv[1])
    only = set(sys.argv[2:])
    out.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((MAPS / 'chapter1' / 'provinces.json').read_text(encoding='utf8'))
    cfg_small = json.loads((MAPS / 'chapter1' / 'provinces_small.json').read_text(encoding='utf8'))
    index = json.loads((APP / 'index.json').read_text(encoding='utf8'))
    for level, files in index.items():
        for f in files:
            name = f.removesuffix('.json')
            if only and name not in only:
                shutil.copy(APP / f, out / f)  # 塗り直さない図は今の絵のまま
                for x in APP.glob(f'{name}.*webp'):
                    shutil.copy(x, out / x.name)
                continue
            painted = next(p for p in MAPS.glob(f'chapter*/{level}/{name}_painted.png'))
            meta = json.loads((painted.parent / f'{name}.json').read_text(encoding='utf8'))
            arr = recolor(painted, meta, cfg_small if level == 'small' else cfg)
            to_app(arr, meta, out, {'mid': 700, 'small': 1400}.get(level))
            print('塗り直した', name)
    (out / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding='utf8')


if __name__ == '__main__':
    main()
