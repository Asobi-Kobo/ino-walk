# 第2次測量編の下絵(大図14枚・中図2枚)

`maps/chapter1/` と同じ作り方・同じ大きさ・同じ中身(`<id>.png` 下絵、`<id>.json`、`<id>_landmask.png`、`<id>_guide.png`)の、白黒で文字のない下絵です。枠は `data/chapter2/largemaps.json`・`midmaps.json` のうち、`reused_from_chapter1` が付いていないものです。

| フォルダ | 枚数 | 大きさ | 1px | 枠 |
| --- | --- | --- | --- | --- |
| `large/` | 14枚 | 2048×1674 | 約38〜40m | large-027〜040(相模湾・伊豆・房総・常磐・陸前・三陸・下北) |
| `mid/` | 2枚 | 2048×1843 | 約135m | mid-006(伊豆・駿河湾の西)、mid-007(三浦半島・房総の南) |

```sh
node data/chapter2/frames.mjs                                  # 枠を決める
proto/.venv/Scripts/python -X utf8 maps/chapter2/make_maps.py  # 下絵を作る(枠のidを渡せば1枚だけ)
```

## 枠の決め方(第1次の枠は使い回す)
- **大図**: 第1次と同じ格子(試作の大図 `proto/basemaps/large.json` が基準)に、道(0.5kmごとの点)が通る枠を数えた。第1次に同じ枠があれば、その枠を使い回す(large-001〜013 の13枚。第1次でも本州の大図は下絵を作っていないので、ここでも作らない)。無い枠は新しく large-027〜040。
- **中図**: 第1次の中図 mid-001〜004(絵は塗り済み)が覆う道の点は 7,101 点のうち 5,785 点(81%)。覆わない点(伊豆半島・駿河湾の西側・三浦半島・房総半島の南)を、mid-001 と同じ画素の並びに 128px ずつ重ねた枠(`overlap_px`)で、覆う点がいちばん多い枠から順に選んだ。2枚(mid-006・007)で足りた。
- 枠が少ししか道に触れない所: large-033(道 約2km、北朝夷のはずれ)、large-036(約14km、綾里)。大図の格子を第1次と同じにしたための端数で、格子をずらせば減らせますが、そうすると第1次の枠と重ならなくなります。

## 江戸後期に近づけた海岸線と湖
`maps/old_coast.json` の `bounds`(大図 001・027・031・032 の4枚ぶん)にかかる枠は、下絵を作るときに `maps/old_coast.py` が現代の埋め立て・干拓・掘り込みを戻します(出典と残した所は `docs/detail-sources.md`)。4枚ぶんを1回で計算して大図にも中図にも使うので、境目で岸がずれません。作り直す手順:

```sh
python -X utf8 maps/old_coast.py                                                        # 自己点検
proto/.venv/Scripts/python -X utf8 maps/chapter1/make_maps.py large-001 --no-guide      # 下絵と陸地マスク
proto/.venv/Scripts/python -X utf8 maps/chapter1/make_maps.py mid-001
proto/.venv/Scripts/python -X utf8 maps/chapter2/make_maps.py large-027 large-031 large-032 mid-006 mid-007 mid-008
python -X utf8 data/chapter2/shore.py                                                   # 水に落ちる道を岸に寄せる
python -X utf8 maps/edo_style.py out/s <大図の全部の id> --detail                        # 絵・名前の検査・data/name_places.json
python -X utf8 maps/edo_style.py out/m mid-001 mid-006 mid-007 mid-008
```
最後に、描いた `*.webp` と `*.json` を `app/maps/` に写します。

## 塗りの費用の見積もり(`maps/chapter1/paint_flash.py`、1回 $0.101、1枠 1〜3回)
| 範囲 | 枠 | 最小(1回ずつ) | 最大(3回ずつ) |
| --- | --- | --- | --- |
| 新しい枠(大図14+中図2) | 16 | **$1.62** | **$4.85** |
| 参考: 第1次で未作成の大図 large-001〜013(本州。作るなら下絵からやり直し) | 13 | $1.31 | $3.94 |

- 費用の記録は `maps/chapter1/paint_log.json`。ほぼ海の枠(large-033・036 など)は、第1次の「ほぼ海の枠の誤判定を防ぐ判定」と「海の塗り直し」が効くので、陸の少ない枠は1回で済みやすい。
- 塗る前に、`maps/chapter1/provinces.json` に、この章の国(相模・伊豆・安房・上総・下総・常陸・磐城・岩代・陸前・陸中・陸奥の下北など)の色が足りているか確かめる。蝦夷地の国は第1次で足した。
- **塗りは、まだしていません。** 塗った絵が無い枠の所は、アプリは小図(か第1次の絵のある図)のまま動きます。
- 塗った絵を `maps/chapter2/{large,mid}/<id>_painted.png` に置いたら、`app/make_maps.py` が見る場所(`maps/chapter1/…`)に合わせる必要があります(今は第1次の `maps/chapter1/` だけを見ます)。

## 出典
国土地理院の標高タイル(dem_png)とベクトルタイル(experimental_bvmap の river・waterarea)を加工して作成しました。large-027・031・032 と中図の海岸線・湖は、地理院タイル(明治期の低湿地)を加工し、横浜は国立国会図書館の伊能大図 第93図を見て直しました。利用規約は `proto/README.md` を見てください。
