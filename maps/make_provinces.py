# 国(旧国)の色分けの形を、本当の市区町村の境から作る(maps/chapter1/provinces.json の大まかな多角形の代わり)。
# 市区町村を、江戸時代の国(だいたいの所属)に割り当てて、国ごとに一つにまとめる。
#   入力: 国土地理院「地球地図日本」(第2.2版)の行政界 polbnda_jpn.shp
#         https://www.gsi.go.jp/kankyochiri/gm_japan_j.html からダウンロード(gm-jpn-all_u_2_2 の中)
#   出力: maps/chapter1/provinces_real.json(色は provinces.json のものを使う)
# 使い方: python3 -X utf8 maps/make_provinces.py <polbnda_jpn.shp>
#
# 今の市区町村は江戸時代の国の境をまたぐことがあるので、境は「だいたい」(横浜市は全部武蔵、島田市は全部駿河、など)。
# 色の層をぼかして塗るので、数km のずれは目立たない。
import json
import sys
from pathlib import Path

import shapefile
from shapely.geometry import mapping, shape
from shapely.ops import linemerge, unary_union

HERE = Path(__file__).resolve().parent / 'chapter1'

# 都道府県コードまるごと
BY_PREF = {
    '02': '陸奥', '03': '陸奥', '04': '陸奥', '07': '陸奥',
    '05': '出羽', '06': '出羽',
    '08': '常陸', '09': '下野', '10': '上野', '11': '武蔵', '12': '下総', '13': '武蔵', '14': '相模',
    '15': '越後', '16': '越中・加賀', '17': '越中・加賀', '19': '甲斐', '20': '信濃', '21': '美濃・飛騨',
    '22': '駿河', '23': '尾張', '24': '伊勢・志摩',
}
# 市区町村コードごとの例外(None は色を付けない)
BY_CODE = {
    # 茨城のうち下総(古河・結城・猿島・岡田・豊田・相馬の郡のあたり)
    **{c: '下総' for c in ['08204', '08207', '08211', '08217', '08224', '08228', '08521', '08542', '08546', '08564']},
    # 千葉のうち上総・安房
    **{c: '上総・安房' for c in ['12205', '12206', '12210', '12213', '12218', '12219', '12223', '12225', '12226', '12229',
                                 '12234', '12237', '12238', '12402', '12403', '12409', '12410', '12421', '12422', '12423',
                                 '12424', '12426', '12427', '12441', '12443', '12463']},
    # 東京の伊豆諸島は伊豆、小笠原は塗らない
    **{c: '伊豆' for c in ['13361', '13362', '13363', '13364', '13381', '13382', '13401', '13402']},
    '13421': None,
    # 神奈川のうち武蔵(横浜・川崎)
    '14100': '武蔵', '14130': '武蔵',
    # 静岡のうち伊豆・遠江
    **{c: '伊豆' for c in ['22205', '22206', '22208', '22219', '22222', '22225', '22301', '22302', '22304', '22305', '22306', '22325']},
    **{c: '遠江' for c in ['22130', '22211', '22213', '22216', '22221', '22223', '22224', '22226', '22424', '22429', '22461']},
    # 愛知のうち三河
    **{c: '三河' for c in ['23201', '23202', '23207', '23209', '23210', '23211', '23212', '23213', '23214', '23221',
                           '23225', '23227', '23231', '23236', '23501', '23561', '23562', '23563']},
    # 佐渡は越後に入れない
    '15224': None,
    # 北海道の渡島(和人地のあたり)
    **{c: '渡島' for c in ['01202', '01236', '01331', '01332', '01333', '01334', '01337', '01343', '01345', '01346',
                           '01347', '01361', '01362', '01363', '01364']},
}


def main():
    shp = sys.argv[1]
    cfg = json.loads((HERE / 'provinces.json').read_text(encoding='utf8'))
    colors = {p['name']: p['color'] for p in cfg['provinces']}
    parts = {}
    r = shapefile.Reader(shp, encoding='latin1')
    for sr in r.iterShapeRecords():
        code = sr.record['adm_code']
        name = BY_CODE[code] if code in BY_CODE else BY_PREF.get(code[:2])
        if not name:
            continue
        parts.setdefault(name, []).append(shape(sr.shape.__geo_interface__).buffer(0))
    whole = {n: unary_union(v) for n, v in parts.items()}
    # 国境の線(となりあう国の境目)。墨の破線で描くのに使う
    borders = []
    names = list(whole)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if not whole[a].intersects(whole[b]):
                continue
            ln = whole[a].boundary.intersection(whole[b].boundary)
            ln = [g for g in getattr(ln, 'geoms', [ln]) if g.geom_type in ('LineString', 'MultiLineString')]
            if not ln:
                continue
            m = linemerge(unary_union(ln)).simplify(0.002)
            for g in getattr(m, 'geoms', [m]):
                if g.length > 0.01:
                    borders.append([[round(x, 4), round(y, 4)] for x, y in g.coords])
    print('国境の線', len(borders), '本')
    out = []
    for name, color in colors.items():
        if name not in parts:
            print('市区町村が無い国:', name)
            continue
        g = whole[name].simplify(0.002, preserve_topology=True)
        polys = [g] if g.geom_type == 'Polygon' else list(g.geoms)
        polys = [p for p in polys if p.area > 1e-5]  # ごく小さい島は省く(陸地マスクの近い国で埋まる)
        rings = [[[[round(x, 4), round(y, 4)] for x, y in p.exterior.coords]] +
                 [[[round(x, 4), round(y, 4)] for x, y in h.coords] for h in p.interiors] for p in polys]
        out.append({'name': name, 'color': color, 'polygons': rings})
        print(name, len(rings), '個の多角形')
    memo = ('国の色分けの形。国土地理院「地球地図日本」(第2.2版、2016年)の市区町村界を加工し、市区町村を江戸時代の国に'
            'だいたい割り当てて一つにまとめた(maps/make_provinces.py)。polygons は [外周, 穴...] の並び、点は [経度, 緯度]。'
            '色は provinces.json と同じ。')
    (HERE / 'provinces_real.json').write_text(json.dumps({'_memo': memo, 'source': '地球地図日本(国土地理院)', 'blur_px': cfg['blur_px'],
                                                           'provinces': out, 'borders': borders}, ensure_ascii=False, separators=(',', ':')), encoding='utf8')


if __name__ == '__main__':
    main()
