# 描き込みをした大図の確かめ(名前の決まりは edo_style.py --detail が描くときに全部数えて止まる)。
#   python -X utf8 maps/check_detail.py <直した図のフォルダ> <前の図のフォルダ>   … つなぎ目と容量
#   python -X utf8 maps/check_detail.py --compare   … out/shots/ の「今」と「直した後」を docs/samples/ に並べる
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).parent.parent


def compare():
    for a in sorted((ROOT / 'out' / 'shots').glob('*-now.png')):
        x, y = Image.open(a), Image.open(a.with_name(a.name.replace('-now', '-new')))
        c = Image.new('RGB', (x.width + y.width + 16, max(x.height, y.height)), 'white')
        c.paste(x, (0, 0))
        c.paste(y, (x.width + 16, 0))
        c.save(ROOT / 'docs' / 'samples' / f'large-detail-{a.name[:-8]}.webp', quality=85)


def seams(folder):
    # となり合う図の境目の、色の差の平均。比べる相手は、同じ図の中のとなりの列・行の差
    metas = {p.stem: json.loads(p.read_text(encoding='utf8')) for p in folder.glob('large-*.json')}
    img = {n: np.asarray(Image.open(folder / f'{n}.webp').convert('RGB'), np.float32) for n in metas}
    close = lambda p, q: abs(p - q) < .001
    out = []
    for a, m in metas.items():
        for b, n in metas.items():
            p, q = m['bounds'], n['bounds']
            if close(p['east'], q['west']) and close(p['north'], q['north']) and close(p['south'], q['south']):
                A, B = img[a], img[b]
            elif close(p['south'], q['north']) and close(p['west'], q['west']) and close(p['east'], q['east']):
                A, B = img[a].swapaxes(0, 1), img[b].swapaxes(0, 1)
            else:
                continue
            h = min(len(A), len(B))
            diff = np.abs(A[:h, -1] - B[:h, 0]).mean()
            inner = (np.abs(A[:, -1] - A[:, -2]).mean() + np.abs(B[:, 0] - B[:, 1]).mean()) / 2
            out.append((float(diff), float(inner), a, b))
    return out


def main():
    if '--compare' in sys.argv:
        return compare()
    new, old = Path(sys.argv[1]), Path(sys.argv[2])
    for label, folder in (('前', old), ('後', new)):
        s = seams(folder)
        d, i = np.array([x[0] for x in s]), np.array([x[1] for x in s])
        worst = max(s, key=lambda x: x[0] - x[1])
        size = sum(f.stat().st_size for f in folder.glob('large-*.webp'))
        print(f'{label}: 境目 {len(s)} か所、差の平均 {d.mean():.2f}(図の中 {i.mean():.2f})、'
              f'いちばん目立つ {worst[2]}|{worst[3]} {worst[0]:.2f}(中 {worst[1]:.2f})、大図の容量 {size // 1024} KB')


if __name__ == '__main__':
    main()
