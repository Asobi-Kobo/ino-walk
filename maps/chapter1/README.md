# 蝦夷地編の下絵(大図13枚・中図2枚)

`proto/basemaps` と同じ作り方・同じ大きさで作った、白黒で文字のない下絵です。枠は `data/chapter1/largemaps.json`・`midmaps.json` のうち、region が「蝦夷地」のものです。

| フォルダ | 枚数 | 大きさ | 1px |
| --- | --- | --- | --- |
| `large/` | 13枚(large-014〜026) | 2048×1674 | 約36m |
| `mid/` | 2枚(mid-004 道南〜日高、mid-005 日高〜根室) | 2048×1843 | 約120m |
| `mid/`(本州) | 3枚(mid-001 関東〜白河、mid-002 南東北、mid-003 北東北〜三厩)。塗る手順は [`mid/HONSHU_PAINT.md`](mid/HONSHU_PAINT.md) | 2048×1843 | 約125m |

1枚ごとに、次の4つのファイルがあります。
- `<id>.png`: 下絵です(海岸線 > 川 > 等高線、外枠つき)。
- `<id>.json`: 範囲(`bounds`)、座標と緯度経度の変換式、その枠の宿泊地です。変換式は試作と同じです(Web メルカトル)。
- `<id>_landmask.png`: 本当の陸地です(白=陸、黒=海・湖)。`proto/check_offset.py` で、ずれを調べるときの正解に使います。
- `<id>_guide.png`: 塗る担当に渡す画像です。陸を `#f4eace`、海・湖を `#b0cee0` で仮塗りし、外枠を外しています(`proto/guides` と同じ形)。

```sh
proto/.venv/Scripts/python -X utf8 maps/chapter1/make_maps.py            # 全部(タイルは proto/cache に保存)
proto/.venv/Scripts/python -X utf8 maps/chapter1/make_maps.py large-016  # 1枚だけ
proto/.venv/Scripts/python -X utf8 proto/check_offset.py maps/chapter1/large/large-016.json 塗った絵.png
```

- 本州の中図は格子でなく、同じ画素の並びのまま西へ100pxずらし、南北に3枚を128pxずつ重ねて置いた(いちばん北の mid-003 は蝦夷地の mid-004 とも128px重なる)。`data/chapter1/frames.mjs` の `HONSHU_MID`。

## 塗り方(2026-12-12〜: Gemini API の gemini-3.1-flash-image)
```sh
python -X utf8 maps/chapter1/paint_flash.py <枠id> [--style 見本の塗った絵.png] [--force] [--prep-only]
python -X utf8 maps/chapter1/paint_flash.py --selftest     # API を呼ばない自己確認
```
- 手順: `<id>_guide.png` に国ごとの淡い色(`provinces.json`)を付ける → 海の色(#b0cee0)の余白で正方形にする → 1枚目=下絵、2枚目=塗った見本(`--style`。既定は mid-004_painted.png)、指示(`paint_prompt.txt`)を渡す(1:1・2K)→ 正方形のまま元の一辺に拡大し、余白を切り落とす → `proto/check_offset.py` で検査。
- 合格: 岸の線のずれ(9割の点。`edge.coast_to_nearest_edge.p90`)0.3km 以内、かつ 陸と海の色の食い違い 2% 以内。不合格なら描き直し(1枠3回まで)。3回とも不合格ならいちばんよい絵を残す。
- 費用の記録は `paint_log.json`(枠ごとの API 呼び出し回数と概算ドル。1回 約$0.101)。途中の絵・検査画像は `proto/out/paint/`(git に入れない)。
- 塗り済みの `*_painted.png` は `--force` なしでは上書きしない。蝦夷地の塗り済みの絵は置き換えない。
- 蝦夷地の国(渡島・胆振など)は `provinces.json` にまだ無い。大図 large-021〜026 を塗るときは、先にそこへ足す。
- API キー: 環境変数 `GEMINI_API_KEY`。google-genai の入ったグローバルの `python` で動かす。
- **小図(日本全体。`maps/chapter1/small/`)**: 下絵・陸地マスク・guide は `proto/basemaps/small*`・`proto/guides/small.png` の写し(122.5〜149E・24〜46N。北海道の東端から九州の南まで全章が入る)。国でなく地方ごとの色は `provinces_small.json`。`paint_flash.py small` で塗る(見本は mid-004)。1px が約1.2km なので、岸の線の合格は「0.3km」でなく中図と同じ **2.5px(約3km)** 以内(完璧な絵でも 1.4px = 1.7km 出るため。`paint_flash.py` の `PASS_EDGE_PX`)。色の食い違いは 2% 以内のまま。2026-12-12 に 2回(約$0.20)で合格: 岸の線 1.21km(1.0px)・食い違い 0.71%。`app/make_maps.py` が `app/maps/small.webp` にする。
- 本州の中図の細かい手順は [`mid/HONSHU_PAINT.md`](mid/HONSHU_PAINT.md)。

## 試作から直したこと
- **枠を格子にそろえた**: 大図は、試作の大図(large-014 と同じ)を起点にした格子に並べています。隣り合う枠は、境目の経度・緯度がぴったり同じです。また、枠の外に32pxの余白をとって計算してから切り抜いているので、ぼかしや等高線が枠ごとに変わらず、境目で線がつながります(自己確認: 隣どうしの境目の列で陸と海の食い違いは1%未満)。large-014 の陸地マスクは、試作の大図との違いが0.004%です。
- **中図を5枚から2枚に減らした**: 格子を東へ300px(0.44°)ずらし、東の列だけ北へ455pxずらしました。どちらも画素の整数倍なので、隣の枠と画素の並びがそろいます。そのため、mid-004 の範囲は試作の中図と少し違います(139.64〜142.64E。奥尻島は入りません)。
- **湖を水にした**: 国土地理院のベクトルタイルの水域のうち、標高がある所(=海ではない所)を湖としました。洞爺湖(中島は陸)、支笏湖、倶多楽湖、大沼、ウトナイ湖、厚岸湖、風蓮湖、塘路湖などが入ります。幅が約300mより細い川の水域は除き、川は線で描いています。湖岸には、海岸線と同じ太い線を引いています。

## 塗る担当への注意
- 試作の注意(`proto/README.md` の「塗る担当への注意」)はそのまま守ってください。海岸線を動かさない、陸と海ははっきり違う色で塗る、大きさ・縦横比を変えない、文字・額縁・道を描かない、の4つです。
- **湖も水の色で塗ってください。** 陸地マスクでは、湖は海と同じ「水」として扱っています。湖を陸の色で塗ると、ずれの検査で取り違えとして数えられます。洞爺湖の中島は陸です。
- **隣の枠と色をそろえてください。** アプリは枠を並べてつなぎます。国ごとの色分けや海のぼかしの濃さが枠ごとに変わると、境目が目立ちます。同じ国(渡島・胆振・日高・十勝・釧路・根室)は、どの枠でも同じ色にしてください。可能なら、隣り合う枠を続けて描いてください。
- 細くて崩れやすい所: 函館山の首、室蘭の絵鞆半島、苫小牧の港の突堤、えりも岬の先、厚岸湖の入口、風蓮湖の砂州(根室の東)。
- 海しか写っていない部分が多い枠もあります(mid-005 の下半分、large-021・025 の海側など)。海は、和紙色まで薄めずに青系のまま塗ってください。
- 塗った絵は `maps/chapter1/{large,mid}/<id>_painted.png` などの名前で置き、`proto/check_offset.py` で検査してください。

## 出典
国土地理院の標高タイル(dem_png)とベクトルタイル(experimental_bvmap の river・waterarea)を加工して作成しました。利用規約は `proto/README.md` を見てください。

## 本州の大図と埋め枠(2026-12-20〜)
- 本州の大図 large-001〜013(第1次・第2次で同じ枠)と、画面のふちまで本物の絵にする埋め枠(大図 large-056〜083、中図 mid-015〜019。`fill: true`)は、Gemini で塗らない。下絵・陸地マスクだけ作り、仕上げは `maps/edo_style.py` がプログラムで描く(今の水墨の絵もすべてこの描き方。塗った絵の色は使っていない)。費用はかからない。
- 埋め枠の決め方: `python3 -X utf8 maps/chapter1/fill_frames.py`(道の点から、アプリの画面の窓の四隅までを調べる。並べた大図の中の穴も、陸が少しでもあれば足す)。
- 大図の下には中図・小図を敷かない(引きのばした字と山が大きく出て、名前も二重になるため)。陸の無い穴には、船の無い海だけの大図 large-043 を並べて出す(`app/style.css` の `.sea`)。大図の枠を足すときも、陸のある穴を残さない(テストで確かめる)。
- 川の線のそばの細長い水面(今の川幅の形)は、描くときに陸にもどす(`edo_style.py` の `drop_river_water`)。残すと川が二重に見える。
- 下絵を作る(国土地理院のタイルを読むので、ネットにつながる所で):
```sh
proto/.venv/Scripts/python -X utf8 maps/chapter1/make_maps.py --missing   # まだ陸地マスクが無い枠を全部。guide は作らない
```
- 仕上げ: `python3 -X utf8 maps/edo_style.py <出力フォルダ>` を全部の図で実行し(町の名前の置き場所が、同じ段の全部の図で決まるため)、出力を `app/maps` に写す。筆字は `maps/fonts/YujiSyuku-Regular.ttf`(Google Fonts、OFL。git に入れない)。
