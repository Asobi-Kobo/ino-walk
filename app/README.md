# 伊能歩紀 アプリ本体(PWA)

サーバーなしの静的ファイルだけで動く。依存・ビルドなし。パスはすべて相対なので、GitHub Pages(リポジトリ直下を公開)でもそのまま動く想定。**公開はまだしない。**

## 動かし方

```sh
# リポジトリ直下で
python -m http.server 8000
```

- 本番の流れ: http://localhost:8000/app/ (Google Cloud で承認した生成元が `http://localhost:8000` なので、このポートで)。開くと Google のログインをボタン無しで試し、通ればまだ取り込んでいない日の歩数を取り込む。止められたら「歩数を取り込む」を押す。
- 開発用: http://localhost:8000/app/?dev=1 。ログインせず、「歩数を取り込む」で日付から決まる仮の歩数を入れる。紫の「開発用」の欄で、旅の始まりを10日前にする・記録を消す、ができる。
- テスト: `node --test app/test/lib.test.mjs`(距離・取り込んでいない日・90日ごとの分け方・倍速の記録・期間のまとめ・書き出し→読み込みの往復・旅日記の道のりと漢数字)
- スクリーンショット: `app/test/shots.mjs` の先頭の手順(サーバーと headless Chrome)のあと `node app/test/shots.mjs` → `docs/screens/`

## ファイル

| ファイル | 中身 |
| --- | --- |
| `index.html` `style.css` `app.js` | 画面(見本Aの並び: 今日の歩数と今いる所、地図、倍速、今週、章の進み、次の宿場、旅日記、名産とエピソードのカード、期間の進み、設定と記録) |
| `lib.js` | 計算だけ(距離、道の上の位置、取り込んでいない日、倍速、期間のまとめ、書き出し・読み込み) |
| `health.js` | Google Identity Services(トークンモデル)と dailyRollUp。トークンはメモリだけ |
| `store.js` | IndexedDB(`ino-walk` / `kv` / `state`)。記録は端末の中だけ |
| `sw.js` `manifest.webmanifest` `icon.svg` | PWA(ホーム画面に置ける、オフラインでも前に開いた物は出る) |
| `chapters.json` | 章の一覧と、各章のデータの場所 |
| `maps/` | 小図・中図・大図の絵(**仮置き**: `proto/painted/` を 1400px の JPEG にしたもの)と、座標の式の JSON(`proto/basemaps/` の写し) |

## 出典の表示

地図の下に「地図の絵: 国土地理院の標高タイル・ベクトルタイルを加工」「道の線: © OpenStreetMap contributors(ODbL)」を出している。道の線(data/chapter1/route.geojson)は OSM 由来なので、公開するときはこのデータ自体も ODbL で提供する(data/chapter1/README.md)。

## 決まりごと

- **章の距離**は `distance_km`(蝦夷地編は 3,225km。船の区間を含む道の長さ)。画面に出す章の長さ・残り・次の宿場までは、船の区間(蝦夷地編は 53.55km)をのぞいた**歩く距離**。区間ごとの記録の距離は分からないので、線の長さ 3,853.9km を全体で 3,225/3,853.9 倍に縮めている。候補地・宿場の位置、次の宿場までの距離もこの距離。
- **距離** = 歩数 × 歩幅(初期値 70cm)× その日の倍率。歩幅を変えると過去の日も新しい歩幅で計算し直す(歩幅は歩く人の値なので)。
- **倍速**: `settings.speedLog` に「この日からこの倍率」を記録する。変えた日(今日)から効き、前の日は変わらない。同じ日に何度変えても記録は1つ。週の棒と期間のまとめに「倍速を使った日」を出す。
- **取り込んでいない日**: 旅の始まりの日〜今日のうち、「その日が終わって12時間たってから取った値」が無い日。今日・昨日は取るたびに取り直す(時計の同期が遅れて、夜の分があとから足されるため)。続いている日ごとにまとめ、**90日ずつ**に分けて dailyRollUp を呼ぶ。記録の無い日は 0 歩。
- **書き出し・読み込み**: 設定と記録の JSON(`{"app":"ino-walk","version":1,"settings":{…},"days":{"YYYY-MM-DD":{"steps","fetchedAt","src"}},"diary":{"YYYY-MM-DD":{"text","at"}}}`)。読み込みは形を確かめてから、確認のうえ今の記録と置きかえる。`diary` の無い前のファイルも読める(日記は空になる)。
- **旅日記**: 日ごとの自分の文を `state.diary`(歩数の記録と同じ IndexedDB の1値。端末の中だけ)に置く。1日 4,000 字まで。書くたびに少し待ってしまう。
  - 欄(次の宿場の下): 日送り(旅の始まりの日〜今日)、その日の道のり(`lib.js` の `dayTrip`。その日の始まりと終わりの距離から、朝いた所・夕方いた所・通った地点・着いた宿場)、見出し(`tripTitle`: 「大沢より古河へ」、地点を通らなかった日は「古河より栗橋へ向かう」、歩かなかった日は「古河にとどまる」)、歩数と距離(里・町でも)、忠敬の一行(`tadatakaLine`: その日に着いた宿場か通った地点の `wareki` と `note`。推定の日付は「ごろ」。どこも通らなかった日は、この先の地点とそこまでの距離)。
  - 巻物(「巻物で読む」): 縦書きで右の古い日から左の新しい日へ。歩いた日と書いた日を並べ(`diaryDays`)、章が変わる所に章名、宿場に着いた日は朱の印。数字は漢数字(`kanjiNum` `kanjiDigits`)、日付は和暦(`warekiOf`)。日を押すとその日を書き直せる。
  - 章をまたいだ日は、終わりの章の出発から数える。前の章の日を見るときは、その章の道を読む(`app.js` の `getRoute`)。
- 章の終わりまで歩くと、`chapters.json` の次の章に進む(第1章の蝦夷地編 → 第2章の第2次測量編)。最後の章の終わりで止まる。章が変わると、道・候補地・名産と話を読み直す(図は同じ `maps/index.json` なら読み直さない)。

## データの形(data/chapter1/ を作る担当へ)

`chapters.json` の1項目が1章。今は `data/chapter1/` の本番の道を指している。

```jsonc
{
  "id": "chapter1",
  "title": "第1次測量・蝦夷地編",
  "route": "../data/chapter1/route.geojson",
  "boat_km": 53.55,  // 船で渡る区間の合計。省略できる(船が無い章)。distance_km と同じ縮尺で、道の線の boat_legs の合計 × (distance_km ÷ 線の長さ)。章の切り替え(chapterAt)が、歩く長さ = distance_km − boat_km で使う
  "distance_km": 3225,  // 省略できる。進む距離の合計。線の形はそのままで、全体を同じ割合で縮める(伊能忠敬の測量全歩程 3,224.89km に合わせる。データの線は今の道で 3,853.9km)
  "candidates": "../data/chapter1/candidates.json",  // カードを出す場所
  "story_batches": ["../data/chapter1/stories/batch01.json"],  // 名産・エピソードの下書き。第2弾ができたら足す
  "maps": "maps/index.json"  // 図の一覧。app/make_maps.py が作る
}
```

札(朱色の地名)は、出発・終点・宿泊地(泊数の多い順)から、画面の上で重ならないものだけを自動で出す。重なる札は拡大した図でだけ出る。人形のまわりには札を出さない。

**今いる所の出し方**: 図は、今いる所が入っているいちばん細かい図を自動で選ぶ(大図 → 中図 → 小図。絵の無い本州では小図)。小図は3倍、中図は1.6倍に拡大し、今いる所を真ん中にして出す(指で動かせる)。人形に「いまここ ○○」の吹き出しを付ける。図のボタンを自分で押したときはその図のままにし、今いる所が、その段の図を並べた1枚の地図の外なら「この図の外です」と「今いる所の図へ」のボタンを出す。絵のある図の枠の間(大図が無い本州など)は並べた地図の中なので、下に敷いた中図・小図の上に人形を出す。

### 船の区間(歩数を使わず自動で渡る)

- 印は、道の線(LineString)の `properties.boat_legs`。船で渡る区間ごとに1項目、**元の km(線の上の道のり。distance_km で縮める前の値)**で書く:
  `[{ "from_": "三厩", "to": "吉岡", "from_km": 951.498, "to_km": 981.235 }, …]`。`from_km` と `to_km` は必須。`from_`・`to`(出口の札・「○○から船で渡った」に使う地名)は省略できる。区間の道のりが船の長さ。線は直線でつなぐ。
- 区間の両端に、同じ km の地点(`kind` は宿泊地など、`arrive_by: "船"` を出口に付ける)を置く。区間の中に地点を置かない。
- アプリ(`lib.js`): 歩いた距離(`kmThrough`)は船の区間を数えない。旅が入口(`from_km`)に着いたら、歩数を使わず出口(`to_km`)まで進み、余った歩数は出口から先へ使う。`buildRoute` が `route.boats`(`fromAt` `toAt` `len` は縮めたあとの km)・`boatKm`・`walkTotal`(歩く長さ = 道の長さ − 船)を作り、`walkToPos`(歩いた距離 → 道の上の位置)、`walkBetween`(道の上の a〜b の歩く距離)、`whereAmI`(`walked` `pos` `toNext`=次の宿場までの歩く距離 `remaining`=章の残り `ferry`=船の出口に着いたとき)、`periodSummary`(`ferries`=その期間に渡った船)が使う。
- 画面: 章の進み・残りは歩く長さ(`全 ○○km(船 ○km は歩かず渡る)`)、地図は船の区間を青い点線と「船 ○km」の札で出し、出口に着いたら「○○から船で渡った」を章名のところに出す。
- 章の切り替え: 前の章の歩く長さ(`distance_km − boat_km`)を歩き終えたら次の章。`boat_km` は `chapters.json` に持たせる(データを全部読まなくても章を切り替えられるように)。値は route.geojson の `boat_legs` から計算して合わせる(テスト `本番の蝦夷地編は…boat_km と合う` が食い違いを見つける)。

### route.geojson(`proto/route/ino1800_hakodate_matsumae.geojson` と同じ形)

- `LineString` を**1本**: 歩く順に並べた道 `[経度, 緯度]`。章の距離はこの線の長さ(大圏距離の合計)。
- `Point` を地点の数だけ。アプリが使う `properties`:

| 項目 | 必須 | 意味 |
| --- | --- | --- |
| `name` | ○ | 札・画面に出す名前(今の表記でも昔の表記でも、画面に出したい方) |
| `kind` | ○ | `出発` / `宿泊地` / `通過点` / `終点`。「次の宿場」は `宿泊地` と `終点` だけを数える。札は `通過点` 以外 |
| `km` | ○ | 起点からの道のり(km)。地点の位置はこの値をそのまま使う(往路と帰路で同じ地名が出るため、線への投影はしない。km の無い古いデータだけ投影する) |
| `nights` | | 宿泊地の泊数。多いほど札を優先して出す |
| `old_name` `certainty` `note` `outbound_stay_date` ほか | | アプリは使わない(確かめ用にそのまま持っておいてよい) |

- 線を通る順(往路と帰路など)は線の並びで決める。同じ所を2回通る道なら、地点も2つ置く(`km` が違う)。

### candidates.json(カードを出す場所)と名産・エピソード

- candidates.json の形は `data/chapter1/README.md` のとおり(`name`, `km`, `visit` を使う)。いちばん最近通った候補地(`km` <= 今の位置)のカードを出す。
- 名産・エピソードは `data/chapter1/stories/batchNN.json`(`items[]` に `index`(candidates の何番目か、1から)、`place`、`specialty`・`episode` の `title` `sub` `body` `sources`)。アプリが読むときに、1つの話を1枚のカードにする(`lib.js` の `storiesFromBatch`)。
- 地名が候補地と合えば、その候補地の `visit`(何回目に通ったか)のときだけ出す。`title` か `body` が空の話は出さない。
- カードを開くと本文と出典(URL はリンク)が出る。
- **札のシート(昔と今の2面)**: 地図の赤札を押すと、その土地を「忠敬の時代(江戸後期)」と「現在」の2面で出す。中身は batch の各 item に `then` と `now` を足す(形は名産と同じ。`body` は必須、`title` と `sources` は省略できる):

```json
{ "index": 12, "place": "三厩", "specialty": {…}, "episode": {…},
  "then": { "title": "風待ちの湊", "body": "江戸後期の三厩は…", "sources": ["…"] },
  "now":  { "title": "竜飛岬への入口", "body": "今の外ヶ浜町三厩は…", "sources": ["…"] } }
```

  - 同じ地名が何回か出るときは、最初に見つかった `then` / `now` を使う。無いときは「準備中です」と出す。
  - シートの下に、その地名の名産・エピソードを(何回目に通ったときの分も)すべて出す。
- 中身の無い候補地は、地名だけのカード(「名産とエピソードは準備中です」)を出す。

### 地図(`maps/`)

- 蝦夷地の大図・中図は `maps/chapter1/{large,mid}/<id>_painted.png`(塗った絵)があるものだけを使う。塗った絵が増えたら `python -X utf8 app/make_maps.py` を実行して commit する。長い辺 1600px の WebP(1枚 130〜310KB)と座標の JSON を `app/maps/` に作り、一覧 `app/maps/index.json`(`{"small": [...], "mid": [...], "large": [...]}`)を書き直す。
- make_maps.py は、枠ごとの塗りの色あいの違いもそろえる(画像生成は使わない、元の `*_painted.png` は書きかえない)。陸と海(陸地マスクで分ける)それぞれ、色の平均と標準偏差を基準の図(大図は large-015、中図は mid-004)に合わせ、隣に絵のある図がある辺は境目の色を両側の中間に寄せて、内側 48px でなじませる。新しく塗られた図にも、実行すればかかる。前後の見比べ: `docs/screens/11-seam-before-after.png`(上が前、下が後)。
- 小図はまだ試作の `proto/painted/small`(`maps/small.jpg`)。試作の道南の中図・大図は、新しい mid-004・large-014 に置きかえた。
- 図の JSON は `proto/basemaps/*.json` と同じ形(`width`, `height`, `bounds`、Web メルカトル)に `image`(同じフォルダの絵)を足したもの。
- 同じ段の絵のある図は、緯度経度どおりに並べて1枚の地図にして出す(`lib.js` の `mosaic`)。指でずらすと隣の図に続き、道も境目でつながる。絵は、見えている所とそのまわり(図1枚ぶん)に来たときに読みこむ。絵の無い枠は和紙の地のまま。
- 今いる所の図は、絵のある図のうち今いる所が入るいちばん細かいもの(大図 → 中図 → 小図)。図の段を自分で選んだときは、その段で今いる所が入る図、無ければ中心がいちばん近い図を出す(枠の外ならそう知らせる)。

## 歩数が Google Health アプリと数%ずれる件

原因は**確かめきれていない**。調べて分かったこと:

- **日の区切り(タイムゾーン)が原因の見込みは低い**。dailyRollUp には時間帯の項目が無く、日の区切りは「歩数の記録ごとに残っている UTC からのずれ」を使った、その人の時計の上の日(civil time)で決まる、と説明されている。アプリは端末の日付(`YYYY-MM-DD`)をそのまま送っている。
- **データの出どころが疑わしい**。`dataSourceFamily` を省くと `all-sources`(スマホが推定した歩数や手入力も含めて、重なりをまとめた値)になる。`google-wearables` は時計などの機器だけ(スマホの推定と手入力を除く)。どちらが Google Health アプリの数と同じかは、ドキュメントに書かれていない。また、着けていない時間に機器が数えた分は除かれる。
- **その日のうちの値・同期の遅れ**: 今日や昨日の分は、時計の同期の前だと少なく出る。アプリはこれらを確定させず、次に開いたとき取り直す。
- 対応: 設定の「**出どころを比べる(直近14日)**」で、3つの出どころの歩数を並べて見られる(保存はしない)。Google Health アプリの数にいちばん近い列を「歩数の出どころ」に選び、「全部の日を取り込み直す」を押す。オーナーに一度試してもらいたい。
- 根拠: https://developers.google.com/health/reference/rest/v4/users.dataTypes.dataPoints/dailyRollUp 、https://developers.google.com/health/aggregate-data 、https://developers.google.com/health/filters

## 残っていること

- オーナーの実機での確かめ: 自動ログイン、取り込み、出どころの比べ(上の件)、スマホ(Android Chrome)でのボタン無しログインが止められるか。
- 絵は今も道南の試作の3枚だけ。本州の道を歩いている間は小図に出る。全行程に要る枚数は `data/chapter1/largemaps.json` `midmaps.json`(`node data/chapter1/frames.mjs` で作る)。1章に何枚もの大図を切りかえる作り(chapters.json の maps を枠の一覧にする)はまだ無い。
- 船の区間(三厩〜吉岡、松前〜三厩 計64km)も歩数で進む。
- 公開するとき: GitHub Pages の生成元(`https://<ユーザー名>.github.io`)を Google Cloud に足す。公開リポジトリはオーナーの OK を取ってから。
- 第3章以降は、`data/chapter2/` と同じ作り方で足す(`chapters.json` に1項目足す)。

## 公開(GitHub Pages)

- リポジトリ: https://github.com/Asobi-Claude/ino-walk (公開。main ブランチ直下を Pages で出している。push すると数分で反映)
- アプリ: https://asobi-claude.github.io/ino-walk/app/ (直下の `index.html` は app/ へ移るだけ)
- オーナーがすること: Google Cloud の OAuth クライアントの「承認済みの JavaScript 生成元」に `https://asobi-claude.github.io` を足す(足すまで公開版ではログインできない)。
- コミットの作者・コミッターのメールは、全履歴で GitHub の noreply(リポジトリ内の設定も同じ)。
- 確かめたこと: トークン・歩数・メールアドレス・client secret はファイルに入っていない(クライアント ID は公開してよい値)。`.venv` `cache` などは `.gitignore`。
- 公開版の画面写真: `BASE=https://asobi-claude.github.io/ino-walk/app/?dev=1 node app/test/shots.mjs`
