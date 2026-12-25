# 大図の描き込みの出典

確認日は 2026-12-25。名前・種類・緯度経度・出典は `data/places_detail.json`(描画もこのファイルから描く)。確かめた内容の一文は各項目の `note`。

## 名前のデータの形
`data/places_detail.json` は `{"places": [...]}`。1件の項目:

| 項目 | 意味 |
| --- | --- |
| `name` | 図に書く字(重複なし) |
| `kind` | `城`・`神社`・`山`・`町`・`川` |
| `lat`, `lon` | 緯度・経度。川は名前を書く所の目安(描くときは近くの水辺に寄せる) |
| `note` | 出典で確かめた内容 |
| `sources` | 出典の URL の配列 |
| `width`, `humps` | 山だけ。絵の幅(CSS px)と、こぶの並び `[ずれx, ずれy, 大きさ]` |

名前の字は絵に描かず、アプリが地図に重ねる。置き場所は描くたびに `data/name_places.json` に書き出す(手で直さない)。`{"chapter1": {"名前": [経度, 緯度, 字の大きさ, 形]}}` で、経度・緯度は字の中心、大きさは幅390の画面の CSS px、形は 0 縦書き・1 町の札・2 横書き。出せない名前は入らない。

## 確かめ方
- 名前ごとに Wikipedia 日本語版の記事を読み、江戸時代にその名であったことを示す文(藩・宿場・城下町・寄進・舟運など)と座標があるものだけを入れた。座標が記事に無いものは Wikidata。城・神社は当時の呼び方に直した(六所宮・山王社・福山館など)。
- 町の座標は記事の座標で、今の市町の記事では役所のあたりになる(宿場の中心から数 km ずれることがある)。元の地図にあった町は `maps/edo_places.py` の座標。
- 仙台の見本の分(30件)の出典は、前に確かめたもの。
- 座標の確認の一部は記事の文を機械で拾い、目で読んで外した。1件ずつ原典に当たったわけではない。

## 名前の置き方(`maps/edo_names.py`)
旅(第1次・第2次)ごとに、その旅の赤い札と道だけをよけて置く。
- 指すもの(町の点・札のしるし・鳥居・城・山の絵・川の水)の枠と、字の枠のすき間は **6px まで**(幅390の画面)。空きが無ければ字を小さくし、縦で入らなければ横書き(8px まで)。それでも無ければ出さない。
- 海岸線に重ねない。陸の名前を海に置くのは、海岸のすぐ隣でほかに場所が無いときだけ。
- 赤い札(画面で実際に出るもの。`lib.js` の `pickLabels` と同じ選び方)、ほかの名前、ほかのしるし、道の線に重ねない。札の町は、ほかに場所が無ければ小さなしるしの上に置き、そのしるしと名前は出さない。
- しるしが札の下になるものは、ほかに置ける所が無いときだけ、札の脇に置く。
- しるし(城・鳥居・町の点・山の絵)は絵が旅で共通なので、どちらかの旅で名前が出る所に描く。ただし、ある旅で名前が出ず札の下にもならない城・鳥居・町の点は絵に描かず、名前が出る旅でアプリが重ねる(`app/maps/mark-*.png`)。道の線の下になる町の点は、線の脇へ少し(6px まで)出して描く。
- 海に置くのは、陸のどの置き方もだめなときだけ。しるしが札の下の名前は、すき間 2px 以内の海にだけ置く。沼田は、大図のふちで下の中図の字と重なるので出さない。
- 赤い札は、どの画面の幅でも幅 390 の座標で選ぶ(`app/lib.js` の `routeTags`)。`data/red_tags.json` と同じになることをテストで確かめる。旅人のまわりでは札を隠すだけで、別の札を代わりに出さない(出すと、その下の名前が隠れるため)。
- その旅の地図に出せない名前で文があるものは、いちばん近い赤い札(30km まで)のシートに「近くの名前」として出す文のある名前を押したシートにも、10km までの出せない名前を出す(近くに赤い札が無い所があるため)。
- 文のある名前は、字の下に朱の丸の分(5px)も空ける。空きが無ければ名前を残し、丸がとなりにかかるのを許す。
- 城・鳥居・町の点が岸の線にかかるときは、陸の側へ 6px まで動かす。動かすと名前が置けなくなるものは `maps/edo_detail.py` の `ASHORE` で決める。小さな島や岬(江島弁天・箱根社・洲崎社・大洗磯前社・酒列磯前社・善知鳥社・十三・勝浦)は、岸にかかったまま。
- 描くとき(`edo_style.py … --detail`)に、すき間・海岸線・赤い札・名前どうしを旅ごとに数え直し、1つでもあれば止まる。

## 図に出ていない名前
データには入れてあるが、その旅の大図に名前を出していないもの(2026-12-25 の置き方。`edo_style.py … --detail` の出力と同じ)。

### 第1次(114)
- 大図の絵の外(66): 善光寺、高田、長岡、高崎、酒田、鶴岡、榛名山、浅間山、大雪山、安中城、小幡陣屋、松代城、上田城、小諸城、新発田城、村上城、椎谷陣屋、黒川陣屋、三日市陣屋、貫前社、妙義社、榛名社、生島足島社、弥彦社、居多社、度津社、鳥海山大物忌社、草津、追分、軽井沢、余市、オタルナイ、石狩、三条、寺泊、出雲崎、柏崎、小千谷、六日町、妙義山、谷川岳、苗場山、弥彦山、金北山、下仁田、渋川、望月、須坂、飯山、野沢、新井、十日町、塩沢、見附、燕、巻、中条、象潟、加茂湊、古平、増毛、厚田、浜益、信濃川、犀川、石狩川
- 同じ名の町と城は名前を1つにする(38): 江戸城、川越城、水戸城、土浦城、高崎城、甲府城、沼津城、駿府城、高田城、長岡城、若松城、八戸城、弘前城、米沢城、山形城、鶴ヶ岡城、久保田城、福山、忍、岩槻、関宿、佐倉、大多喜、笠間、結城、館林、上田、小諸、中村、平、棚倉、三春、本荘、新庄、上山、村上、新発田、下館
- ほかの名前・しるし(7): 二荒山社、山王社、姥神大神宮、府中、内藤新宿、鹿島、清水湊
- 赤い札(2): 宇都宮明神、村田
- 下の中図の字と重なる(1): 沼田

### 第2次(127)
- 大図の絵の外(66): 善光寺、高田、長岡、高崎、酒田、鶴岡、榛名山、浅間山、大雪山、安中城、小幡陣屋、松代城、上田城、小諸城、新発田城、村上城、椎谷陣屋、黒川陣屋、三日市陣屋、貫前社、妙義社、榛名社、生島足島社、弥彦社、居多社、度津社、鳥海山大物忌社、草津、追分、軽井沢、余市、オタルナイ、石狩、三条、寺泊、出雲崎、柏崎、小千谷、六日町、妙義山、谷川岳、苗場山、弥彦山、金北山、下仁田、渋川、望月、須坂、飯山、野沢、新井、十日町、塩沢、見附、燕、巻、中条、象潟、加茂湊、古平、増毛、厚田、浜益、信濃川、犀川、石狩川
- 同じ名の町と城は名前を1つにする(38): 江戸城、川越城、水戸城、土浦城、高崎城、甲府城、沼津城、駿府城、高田城、長岡城、若松城、八戸城、弘前城、米沢城、山形城、鶴ヶ岡城、久保田城、福山、忍、岩槻、関宿、佐倉、大多喜、笠間、結城、館林、上田、小諸、中村、平、棚倉、三春、本荘、新庄、上山、村上、新発田、下館
- 赤い札(11): 館山、磐城平城、鹽竈社、宇都宮明神、藤沢、伊東、亘理、村田、小野、富岡町、大船渡
- ほかの名前・しるし(8): 二荒山社、山王社、箱根社、姥神大神宮、府中、内藤新宿、鎌倉、清水湊
- 海岸線(2): 鹿島神宮、鹿島
- 下の中図の字と重なる(1): 沼田
- しるしが札の下で、海にしか空きが無い(1): 鋸山

## 調べたが入れなかった候補
- 城 荻野山中陣屋: 座標が無い
- 城 六浦陣屋: 座標が無い
- 城 岡部陣屋: 座標が無い
- 城 鶴牧陣屋: 座標が無い
- 城 一宮陣屋: 座標が無い
- 城 生実陣屋: 座標が無い
- 城 高岡陣屋: 座標が無い
- 城 多古陣屋: 座標が無い
- 城 小見川陣屋: 座標が無い
- 城 下妻陣屋: 座標が無い
- 城 牛久陣屋: 座標が無い
- 城 麻生陣屋: 座標が無い
- 城 谷田部陣屋: 座標が無い
- 城 佐野陣屋: 座標が無い
- 城 足利陣屋: 座標が無い
- 城 吹上陣屋: 座標が無い
- 城 喜連川陣屋: 座標が無い
- 城 前橋城: 1767年から廃城
- 城 沼田城: 1680年代に破却
- 城 伊勢崎陣屋: 座標が無い
- 城 吉井陣屋: 座標が無い
- 城 七日市陣屋: 座標が無い
- 城 相良城: 1788年に取り壊し
- 城 岩村田陣屋: 座標が無い
- 城 与板陣屋: 座標が無い
- 城 村松城: 座標が無い
- 城 三根山陣屋: 藩になるのは幕末
- 城 下手渡陣屋: 座標が無い
- 城 泉陣屋: 座標が無い
- 城 湯長谷陣屋: 座標が無い
- 城 角田要害: 裏づけの文が無い
- 城 一関陣屋: 座標が無い
- 城 黒石陣屋: 座標が無い
- 城 松嶺城: 松嶺の名は明治から
- 城 天童陣屋: 座標が無い
- 城 亀田陣屋: 座標が無い
- 城 矢島陣屋: 座標が無い
- 神社 秩父社: 当時は妙見宮
- 神社 身曾岐社: 裏づけの文が無い
- 神社 武田社: 大正の創建
- 神社 玉﨑社: 記事が無い
- 神社 筑波山社: 当時は中禅寺
- 神社 大宝八幡宮: 裏づけの文が無い
- 神社 赤城社: 座標が無い
- 神社 都都古別社: 座標が無い
- 神社 櫻山社: 記事が無い
- 神社 蕪嶋社: 裏づけの文が無い
- 神社 恐山菩提寺: 裏づけの文が無い
- 神社 早池峰社: 記事が無い
- 神社 出羽社: 裏づけの文が無い
- 神社 上杉社: 明治の創建
- 神社 北海道東照宮: 裏づけの文が無い
- 神社 有珠善光寺: 寺
- 神社 太田山社: 裏づけの文が無い
- 神社 船魂社: 記事が無い
- 神社 住吉社: 裏づけの文が無い
- 山 丹沢山: 裏づけの文が無い
- 山 至仏山: 裏づけの文が無い
- 山 米山: 記事が無い
- 山 朝日岳: 裏づけの文が無い
- 山 姫神山: 曖昧さ回避
- 山 太平山: 曖昧さ回避
- 山 昆布岳: 裏づけの文が無い
- 山 狩場山: 裏づけの文が無い
- 山 大千軒岳: 裏づけの文が無い
- 山 恵山: 曖昧さ回避
- 山 雄阿寒岳: 裏づけの文が無い
- 山 斜里岳: 裏づけの文が無い
- 山 羅臼岳: 裏づけの文が無い
- 町 三崎: 裏づけの文が無い
- 町 行田: 忍と同じ町
- 町 小川: 記事が無い
- 町 行徳: 座標が無い
- 町 多古: 裏づけが弱い
- 町 八日市場: 裏づけの文が無い
- 町 龍ケ崎: 裏づけが弱い
- 町 磯原: 裏づけの文が無い
- 町 鹿沼: 記事が無い
- 町 中之条: 裏づけの文が無い
- 町 坂本: 記事が無い
- 町 岩淵: 裏づけの文が無い
- 町 相良: 裏づけの文が無い
- 町 勝沼: 記事が無い
- 町 直江津: 裏づけの文が無い
- 町 能生: 裏づけの文が無い
- 町 浦佐: 記事が無い
- 町 相川: 記事が無い
- 町 小木: 曖昧さ回避
- 町 小名浜: 裏づけの文が無い
- 町 石川: 裏づけの文が無い
- 町 柳津: 記事が無い
- 町 佐沼: 裏づけの文が無い
- 町 志津川: 裏づけの文が無い
- 町 渡波: 座標が無い
- 町 高田町: 裏づけが弱い
- 町 二戸: 裏づけの文が無い
- 町 岩谷堂: 裏づけの文が無い
- 町 木造: 裏づけの文が無い
- 町 浪岡: 裏づけの文が無い
- 町 十文字: 裏づけの文が無い
- 町 毛馬内: 裏づけの文が無い
- 町 阿仁: 裏づけの文が無い
- 町 船川: 裏づけの文が無い
- 町 楯岡: 裏づけが弱い
- 町 清川: 裏づけの文が無い
- 町 温海: 裏づけが弱い
- 町 赤湯: 裏づけの文が無い
- 町 福島村: 記事が無い
- 町 瀬棚: 裏づけの文が無い
- 町 美国: 裏づけが弱い
- 町 太田: 裏づけが弱い
- 町 田島: 裏づけの文が無い
- 町 登米: 記事が無い
- 町 鰺ヶ沢: 裏づけが弱い
- 町 岩内: 裏づけの文が無い

## 田の広がり・川の形
- 国土地理院 地理院タイル「明治期の低湿地」(`https://cyberjapandata.gsi.go.jp/xyz/swale/{z}/{x}/{y}.png`)。色分けの「田」を田に、水面を小さな川と沼に使った。
- 注意: 明治前期(1880年代ごろ)の地図がもと。1800年より後に開いた田や、変わった流れがまじりうる。調査の範囲が限られ、全国には無い。
- 公開するときは、地図の近くに「地理院タイル(明治期の低湿地)を加工」と出典を出すこと。
- 調査した地域(タイルのある所)だけに描く。ふちはぼかしてある。

## 海岸線と湖(大図 001・027・031・032 の範囲。中図 001・006・007・008 も同じ形)
明治期の地図をもとに、江戸後期に近づけたもの。1800年の正確な海岸線ではない。作り方は `maps/old_coast.py`、手で決めた所は `maps/old_coast.json`。小図(日本全体)は今の海岸線のまま。
- 国土地理院 地理院タイル「明治期の低湿地」(上と同じ)。関東は明治13〜19年の測量。明治に海面・干潟・砂浜だった今の埋め立て地を海に、湖だった干拓地(印旛沼・手賀沼・牛久沼・霞ヶ浦の南・与田浦・神之池・古河の沼など)を湖に戻し、明治に田だった今の水面(彩湖、利根川の付け替えた流れなど)を陸に戻した。
- 国立国会図書館デジタルコレクション 伊能大図 第93図 https://dl.ndl.go.jp/pid/1286639 (著作権の保護期間満了)。横浜村の砂州の内側の入海と、神奈川〜戸部の入海(袖ヶ浦)の形を見て、手で起こした。位置の誤差は 200〜300m ほど。明治の図にあって伊能図に無い横浜の水路(堀割川・堀川・吉田新田の中)は描かない。
- 範囲を手で決めた所: 明治の図の図郭の外にある埋め立て地(羽田の東の端、中央防波堤、舞浜、幕張の沖など)は海に、掘り込みの鹿島港と、荒川放水路・江戸川放水路の河口は陸に戻した。
- 残した所: 横浜村の砂州の外側の岸(明治の開港後の形)、平潟湾・六浦の奥、幅 200m に満たない浜や港、山あいのダム湖(津久井湖など。明治の図の調査の外)、範囲の外の港(仙台・清水・苫小牧など)。

## 飾り(出典の対象外)
家並み・松並木・舟・波・山の大きさと形の変化は飾り。家並みは道の地点(宿場・泊まった所)の周りにひとかたまりずつ。松は道の両わきで、第2次の道の松は第2次だけの図に描く。

## 名前ごとの出典

### 城(60件、図に出るのは 22件)

| 名前 | 図 | 出典 |
| --- | --- | --- |
| 仙台城 | ○ | https://ja.wikipedia.org/wiki/仙台城 |
| 白石城 | ― | https://ja.wikipedia.org/wiki/白石城 |
| 江戸城 | ― | https://ja.wikipedia.org/wiki/江戸城 |
| 小田原城 | ― | https://ja.wikipedia.org/wiki/小田原城 |
| 川越城 | ― | https://ja.wikipedia.org/wiki/川越城 |
| 忍城 | ○ | https://ja.wikipedia.org/wiki/忍城 |
| 岩槻城 | ○ | https://ja.wikipedia.org/wiki/岩槻城 |
| 佐倉城 | ○ | https://ja.wikipedia.org/wiki/佐倉城 |
| 関宿城 | ○ | https://ja.wikipedia.org/wiki/関宿城 |
| 古河城 | ― | https://ja.wikipedia.org/wiki/古河城 |
| 久留里城 | ○ | https://ja.wikipedia.org/wiki/久留里城 |
| 大多喜城 | ○ | https://ja.wikipedia.org/wiki/大多喜城 |
| 佐貫城 | ― | https://ja.wikipedia.org/wiki/佐貫城 |
| 水戸城 | ― | https://ja.wikipedia.org/wiki/水戸城 |
| 土浦城 | ― | https://ja.wikipedia.org/wiki/土浦城 |
| 笠間城 | ○ | https://ja.wikipedia.org/wiki/笠間城 |
| 下館城 | ○ | https://ja.wikipedia.org/wiki/下館城 |
| 結城城 | ○ | https://ja.wikipedia.org/wiki/結城城 |
| 宇都宮城 | ― | https://ja.wikipedia.org/wiki/宇都宮城 |
| 壬生城 | ○ | https://ja.wikipedia.org/wiki/壬生城 |
| 烏山城 | ○ | https://ja.wikipedia.org/wiki/烏山城 |
| 黒羽城 | ○ | https://ja.wikipedia.org/wiki/黒羽城 |
| 大田原城 | ― | https://ja.wikipedia.org/wiki/大田原城 |
| 高崎城 | ― | https://ja.wikipedia.org/wiki/高崎城 |
| 館林城 | ○ | https://ja.wikipedia.org/wiki/館林城 |
| 安中城 | ― | https://ja.wikipedia.org/wiki/安中城 |
| 小幡陣屋 | ― | https://ja.wikipedia.org/wiki/小幡藩 |
| 甲府城 | ― | https://ja.wikipedia.org/wiki/甲府城 |
| 沼津城 | ― | https://ja.wikipedia.org/wiki/沼津城 |
| 駿府城 | ― | https://ja.wikipedia.org/wiki/駿府城 |
| 田中城 | ○ | https://ja.wikipedia.org/wiki/田中城 |
| 松代城 | ― | https://ja.wikipedia.org/wiki/松代城 |
| 上田城 | ― | https://ja.wikipedia.org/wiki/上田城 |
| 小諸城 | ― | https://ja.wikipedia.org/wiki/小諸城 |
| 高田城 | ― | https://ja.wikipedia.org/wiki/高田城 |
| 長岡城 | ― | https://ja.wikipedia.org/wiki/長岡城 |
| 新発田城 | ― | https://ja.wikipedia.org/wiki/新発田城 |
| 村上城 | ― | https://ja.wikipedia.org/wiki/村上城 |
| 椎谷陣屋 | ― | https://ja.wikipedia.org/wiki/椎谷藩 |
| 黒川陣屋 | ― | https://ja.wikipedia.org/wiki/黒川藩 |
| 三日市陣屋 | ― | https://ja.wikipedia.org/wiki/三日市藩 |
| 若松城 | ― | https://ja.wikipedia.org/wiki/若松城 |
| 白河小峰城 | ○ | https://ja.wikipedia.org/wiki/白河小峰城 |
| 二本松城 | ― | https://ja.wikipedia.org/wiki/二本松城 |
| 福島城 | ― | https://ja.wikipedia.org/wiki/福島城 |
| 三春城 | ○ | https://ja.wikipedia.org/wiki/三春城 |
| 棚倉城 | ○ | https://ja.wikipedia.org/wiki/棚倉城 |
| 磐城平城 | ― | https://ja.wikipedia.org/wiki/磐城平城 |
| 相馬中村城 | ○ | https://ja.wikipedia.org/wiki/相馬中村城 |
| 盛岡城 | ― | https://ja.wikipedia.org/wiki/盛岡城 |
| 八戸城 | ― | https://ja.wikipedia.org/wiki/八戸城 |
| 弘前城 | ― | https://ja.wikipedia.org/wiki/弘前城 |
| 米沢城 | ― | https://ja.wikipedia.org/wiki/米沢城 |
| 山形城 | ― | https://ja.wikipedia.org/wiki/山形城 |
| 上山城 | ○ | https://ja.wikipedia.org/wiki/上山城 |
| 新庄城 | ○ | https://ja.wikipedia.org/wiki/新庄城 |
| 鶴ヶ岡城 | ― | https://ja.wikipedia.org/wiki/鶴ヶ岡城 |
| 久保田城 | ― | https://ja.wikipedia.org/wiki/久保田城 |
| 本荘城 | ○ | https://ja.wikipedia.org/wiki/本荘城 |
| 福山館 | ― | https://ja.wikipedia.org/wiki/松前城 |

### 神社(55件、図に出るのは 29件)

| 名前 | 図 | 出典 |
| --- | --- | --- |
| 鹽竈社 | ― | https://ja.wikipedia.org/wiki/鹽竈神社 |
| 竹駒社 | ― | https://ja.wikipedia.org/wiki/竹駒神社 |
| 鹿島神宮 | ― | https://ja.wikipedia.org/wiki/鹿島神宮 |
| 香取神宮 | ○ | https://ja.wikipedia.org/wiki/香取神宮 |
| 息栖社 | ― | https://ja.wikipedia.org/wiki/息栖神社 |
| 日光東照宮 | ○ | https://ja.wikipedia.org/wiki/日光東照宮 |
| 二荒山社 | ○ | https://ja.wikipedia.org/wiki/日光二荒山神社 |
| 宇都宮明神 | ― | https://ja.wikipedia.org/wiki/宇都宮二荒山神社 |
| 鷲宮社 | ○ | https://ja.wikipedia.org/wiki/鷲宮神社 |
| 氷川社 | ○ | https://ja.wikipedia.org/wiki/氷川神社 |
| 三峯社 | ○ | https://ja.wikipedia.org/wiki/三峯神社 |
| 武蔵御嶽社 | ○ | https://ja.wikipedia.org/wiki/武蔵御嶽神社 |
| 六所宮 | ○ | https://ja.wikipedia.org/wiki/大國魂神社 |
| 山王社 | ― | https://ja.wikipedia.org/wiki/日枝神社_(千代田区) |
| 神田明神 | ― | https://ja.wikipedia.org/wiki/神田明神 |
| 富岡八幡宮 | ― | https://ja.wikipedia.org/wiki/富岡八幡宮 |
| 寒川社 | ― | https://ja.wikipedia.org/wiki/寒川神社 |
| 鶴岡八幡宮 | ― | https://ja.wikipedia.org/wiki/鶴岡八幡宮 |
| 江島弁天 | ― | https://ja.wikipedia.org/wiki/江島神社 |
| 大山阿夫利社 | ○ | https://ja.wikipedia.org/wiki/大山阿夫利神社 |
| 箱根社 | ― | https://ja.wikipedia.org/wiki/箱根神社 |
| 三嶋社 | ― | https://ja.wikipedia.org/wiki/三嶋大社 |
| 伊豆山社 | ― | https://ja.wikipedia.org/wiki/伊豆山神社 |
| 富士浅間社 | ○ | https://ja.wikipedia.org/wiki/富士山本宮浅間大社 |
| 静岡浅間社 | ○ | https://ja.wikipedia.org/wiki/静岡浅間神社 |
| 久能山東照宮 | ○ | https://ja.wikipedia.org/wiki/久能山東照宮 |
| 吉田浅間社 | ○ | https://ja.wikipedia.org/wiki/北口本宮冨士浅間神社 |
| 浅間社 | ○ | https://ja.wikipedia.org/wiki/浅間神社_(笛吹市) |
| 玉前社 | ― | https://ja.wikipedia.org/wiki/玉前神社 |
| 安房社 | ― | https://ja.wikipedia.org/wiki/安房神社 |
| 洲崎社 | ― | https://ja.wikipedia.org/wiki/洲崎神社 |
| 大洗磯前社 | ○ | https://ja.wikipedia.org/wiki/大洗磯前神社 |
| 酒列磯前社 | ○ | https://ja.wikipedia.org/wiki/酒列磯前神社 |
| 静社 | ○ | https://ja.wikipedia.org/wiki/静神社 |
| 吉田社 | ○ | https://ja.wikipedia.org/wiki/吉田神社_(水戸市) |
| 笠間稲荷社 | ○ | https://ja.wikipedia.org/wiki/笠間稲荷神社 |
| 貫前社 | ― | https://ja.wikipedia.org/wiki/一之宮貫前神社 |
| 妙義社 | ― | https://ja.wikipedia.org/wiki/妙義神社 |
| 榛名社 | ― | https://ja.wikipedia.org/wiki/榛名神社 |
| 世良田東照宮 | ○ | https://ja.wikipedia.org/wiki/世良田東照宮 |
| 生島足島社 | ― | https://ja.wikipedia.org/wiki/生島足島神社 |
| 弥彦社 | ― | https://ja.wikipedia.org/wiki/彌彦神社 |
| 居多社 | ― | https://ja.wikipedia.org/wiki/居多神社 |
| 度津社 | ― | https://ja.wikipedia.org/wiki/度津神社 |
| 伊佐須美社 | ○ | https://ja.wikipedia.org/wiki/伊佐須美神社 |
| 駒形社 | ○ | https://ja.wikipedia.org/wiki/駒形神社 |
| 志和稲荷社 | ○ | https://ja.wikipedia.org/wiki/志和稲荷神社 |
| 岩木山社 | ○ | https://ja.wikipedia.org/wiki/岩木山神社 |
| 高照社 | ○ | https://ja.wikipedia.org/wiki/高照神社 |
| 善知鳥社 | ― | https://ja.wikipedia.org/wiki/善知鳥神社 |
| 櫛引八幡宮 | ○ | https://ja.wikipedia.org/wiki/櫛引八幡宮 |
| 鳥海山大物忌社 | ― | https://ja.wikipedia.org/wiki/鳥海山大物忌神社 |
| 古四王社 | ○ | https://ja.wikipedia.org/wiki/古四王神社 |
| 太平山三吉社 | ○ | https://ja.wikipedia.org/wiki/太平山三吉神社 |
| 姥神大神宮 | ○ | https://ja.wikipedia.org/wiki/姥神大神宮 |

### 山(56件、図に出るのは 45件)

| 名前 | 図 | 出典 |
| --- | --- | --- |
| 船形山 | ○ | https://ja.wikipedia.org/wiki/船形山 |
| 泉ヶ岳 | ○ | https://ja.wikipedia.org/wiki/泉ヶ岳 |
| 七ツ森 | ○ | https://ja.wikipedia.org/wiki/七ツ森 |
| 太白山 | ○ | https://ja.wikipedia.org/wiki/太白山 |
| 富士山 | ○ | https://ja.wikipedia.org/wiki/富士山 |
| 筑波山 | ○ | https://ja.wikipedia.org/wiki/筑波山 |
| 男体山 | ○ | https://ja.wikipedia.org/wiki/男体山 |
| 赤城山 | ○ | https://ja.wikipedia.org/wiki/赤城山 |
| 榛名山 | ― | https://ja.wikipedia.org/wiki/榛名山 |
| 浅間山 | ― | https://ja.wikipedia.org/wiki/浅間山 |
| 箱根山 | ― | https://ja.wikipedia.org/wiki/箱根山 |
| 岩手山 | ○ | https://ja.wikipedia.org/wiki/岩手山 |
| 鳥海山 | ○ | https://ja.wikipedia.org/wiki/鳥海山 |
| 月山 | ○ | https://ja.wikipedia.org/wiki/月山 |
| 磐梯山 | ○ | https://ja.wikipedia.org/wiki/磐梯山 |
| 蔵王 | ○ | https://ja.wikipedia.org/wiki/蔵王連峰 |
| 八ヶ岳 | ○ | https://ja.wikipedia.org/wiki/八ヶ岳 |
| 北岳 | ○ | https://ja.wikipedia.org/wiki/北岳 |
| 岩木山 | ○ | https://ja.wikipedia.org/wiki/岩木山 |
| 羊蹄山 | ○ | https://ja.wikipedia.org/wiki/羊蹄山 |
| 駒ヶ岳 | ○ | https://ja.wikipedia.org/wiki/北海道駒ヶ岳 |
| 妙義山 | ― | https://ja.wikipedia.org/wiki/妙義山 |
| 武甲山 | ○ | https://ja.wikipedia.org/wiki/武甲山 |
| 両神山 | ○ | https://ja.wikipedia.org/wiki/両神山 |
| 雲取山 | ○ | https://ja.wikipedia.org/wiki/雲取山 |
| 天城山 | ― | https://ja.wikipedia.org/wiki/天城山 |
| 愛鷹山 | ○ | https://ja.wikipedia.org/wiki/愛鷹山 |
| 身延山 | ○ | https://ja.wikipedia.org/wiki/身延山 |
| 金峰山 | ○ | https://ja.wikipedia.org/wiki/金峰山_(山梨県・長野県) |
| 甲斐駒ヶ岳 | ○ | https://ja.wikipedia.org/wiki/甲斐駒ヶ岳 |
| 鋸山 | ― | https://ja.wikipedia.org/wiki/鋸山_(千葉県) |
| 加波山 | ○ | https://ja.wikipedia.org/wiki/加波山 |
| 八溝山 | ○ | https://ja.wikipedia.org/wiki/八溝山 |
| 日光白根山 | ○ | https://ja.wikipedia.org/wiki/日光白根山 |
| 谷川岳 | ― | https://ja.wikipedia.org/wiki/谷川岳 |
| 苗場山 | ― | https://ja.wikipedia.org/wiki/苗場山 |
| 弥彦山 | ― | https://ja.wikipedia.org/wiki/弥彦山 |
| 金北山 | ― | https://ja.wikipedia.org/wiki/金北山 |
| 八海山 | ○ | https://ja.wikipedia.org/wiki/八海山 |
| 安達太良山 | ○ | https://ja.wikipedia.org/wiki/安達太良山 |
| 吾妻山 | ○ | https://ja.wikipedia.org/wiki/吾妻山 |
| 飯豊山 | ○ | https://ja.wikipedia.org/wiki/飯豊山 |
| 栗駒山 | ○ | https://ja.wikipedia.org/wiki/栗駒山 |
| 金華山 | ○ | https://ja.wikipedia.org/wiki/金華山_(宮城県) |
| 室根山 | ○ | https://ja.wikipedia.org/wiki/室根山 |
| 早池峰山 | ○ | https://ja.wikipedia.org/wiki/早池峰山 |
| 八甲田山 | ○ | https://ja.wikipedia.org/wiki/八甲田山 |
| 恐山 | ○ | https://ja.wikipedia.org/wiki/恐山 |
| 森吉山 | ○ | https://ja.wikipedia.org/wiki/森吉山 |
| 神室山 | ○ | https://ja.wikipedia.org/wiki/神室山 |
| 有珠山 | ○ | https://ja.wikipedia.org/wiki/有珠山 |
| 樽前山 | ○ | https://ja.wikipedia.org/wiki/樽前山 |
| 雌阿寒岳 | ○ | https://ja.wikipedia.org/wiki/雌阿寒岳 |
| アポイ岳 | ○ | https://ja.wikipedia.org/wiki/アポイ岳 |
| 十勝岳 | ○ | https://ja.wikipedia.org/wiki/十勝岳 |
| 大雪山 | ― | https://ja.wikipedia.org/wiki/大雪山 |

### 町(206件、図に出るのは 113件)

| 名前 | 図 | 出典 |
| --- | --- | --- |
| 亘理 | ― | https://ja.wikipedia.org/wiki/亘理城 |
| 村田 | ― | https://ja.wikipedia.org/wiki/村田町村田 |
| 増田 | ○ | https://ja.wikipedia.org/wiki/名取市 |
| 富谷 | ○ | https://ja.wikipedia.org/wiki/富谷宿 |
| 利府 | ― | https://ja.wikipedia.org/wiki/原町_(仙台市) |
| 高城 | ― | https://ja.wikipedia.org/wiki/原町_(仙台市) |
| 小野 | ― | https://ja.wikipedia.org/wiki/原町_(仙台市) |
| 角田 | ○ | https://ja.wikipedia.org/wiki/角田城 |
| 塩竈 | ― | https://ja.wikipedia.org/wiki/塩竈市 |
| 涌谷 | ○ | https://ja.wikipedia.org/wiki/涌谷城 |
| 石巻 | ― | https://ja.wikipedia.org/wiki/石巻市 |
| 伊勢原 | ― | https://ja.wikipedia.org/wiki/伊勢原市 |
| 浦賀 | ― | https://ja.wikipedia.org/wiki/浦賀 |
| 越谷 | ― | https://ja.wikipedia.org/wiki/越ヶ谷宿 |
| 蕨 | ○ | https://ja.wikipedia.org/wiki/蕨宿 |
| 桶川 | ○ | https://ja.wikipedia.org/wiki/桶川宿 |
| 深谷 | ○ | https://ja.wikipedia.org/wiki/深谷宿 |
| 本庄 | ○ | https://ja.wikipedia.org/wiki/本庄宿 |
| 所沢 | ○ | https://ja.wikipedia.org/wiki/所沢市 |
| 飯能 | ○ | https://ja.wikipedia.org/wiki/飯能市 |
| 寄居 | ○ | https://ja.wikipedia.org/wiki/寄居町 |
| 加須 | ○ | https://ja.wikipedia.org/wiki/加須市 |
| 流山 | ○ | https://ja.wikipedia.org/wiki/流山市 |
| 小見川 | ― | https://ja.wikipedia.org/wiki/小見川町 |
| 勝浦 | ○ | https://ja.wikipedia.org/wiki/勝浦市 |
| 茂原 | ○ | https://ja.wikipedia.org/wiki/茂原市 |
| 佐原 | ○ | https://ja.wikipedia.org/wiki/佐原市 |
| 取手 | ○ | https://ja.wikipedia.org/wiki/取手宿 |
| 石岡 | ○ | https://ja.wikipedia.org/wiki/石岡市 |
| 大子 | ○ | https://ja.wikipedia.org/wiki/大子町 |
| 真壁 | ○ | https://ja.wikipedia.org/wiki/真壁町 |
| 水海道 | ○ | https://ja.wikipedia.org/wiki/常総市 |
| 佐野 | ○ | https://ja.wikipedia.org/wiki/佐野市 |
| 真岡 | ○ | https://ja.wikipedia.org/wiki/真岡市 |
| 益子 | ○ | https://ja.wikipedia.org/wiki/益子町 |
| 足尾 | ○ | https://ja.wikipedia.org/wiki/足尾町 |
| 藤岡 | ○ | https://ja.wikipedia.org/wiki/藤岡市 |
| 下仁田 | ― | https://ja.wikipedia.org/wiki/下仁田町 |
| 草津 | ― | https://ja.wikipedia.org/wiki/草津温泉 |
| 渋川 | ― | https://ja.wikipedia.org/wiki/渋川市 |
| 倉賀野 | ○ | https://ja.wikipedia.org/wiki/倉賀野宿 |
| 松崎 | ― | https://ja.wikipedia.org/wiki/松崎町 |
| 清水湊 | ― | https://ja.wikipedia.org/wiki/清水港 |
| 焼津 | ○ | https://ja.wikipedia.org/wiki/焼津市 |
| 藤枝 | ○ | https://ja.wikipedia.org/wiki/藤枝宿 |
| 石和 | ○ | https://ja.wikipedia.org/wiki/石和町 |
| 鰍沢 | ○ | https://ja.wikipedia.org/wiki/鰍沢町 |
| 大月 | ○ | https://ja.wikipedia.org/wiki/大月市 |
| 吉田村 | ○ | https://ja.wikipedia.org/wiki/富士吉田市 |
| 望月 | ― | https://ja.wikipedia.org/wiki/望月宿 |
| 須坂 | ― | https://ja.wikipedia.org/wiki/須坂市 |
| 飯山 | ― | https://ja.wikipedia.org/wiki/飯山市 |
| 野沢 | ― | https://ja.wikipedia.org/wiki/野沢温泉村 |
| 新井 | ― | https://ja.wikipedia.org/wiki/妙高市 |
| 十日町 | ― | https://ja.wikipedia.org/wiki/十日町市 |
| 塩沢 | ― | https://ja.wikipedia.org/wiki/塩沢町 |
| 見附 | ― | https://ja.wikipedia.org/wiki/見附市 |
| 加茂 | ○ | https://ja.wikipedia.org/wiki/加茂市 |
| 燕 | ― | https://ja.wikipedia.org/wiki/燕市 |
| 巻 | ― | https://ja.wikipedia.org/wiki/巻町 |
| 水原 | ○ | https://ja.wikipedia.org/wiki/水原町 |
| 中条 | ― | https://ja.wikipedia.org/wiki/中条町 |
| 保原 | ○ | https://ja.wikipedia.org/wiki/保原町 |
| 川俣 | ○ | https://ja.wikipedia.org/wiki/川俣町 |
| 浪江 | ― | https://ja.wikipedia.org/wiki/浪江町 |
| 富岡町 | ― | https://ja.wikipedia.org/wiki/富岡町 |
| 湯本 | ○ | https://ja.wikipedia.org/wiki/いわき湯本温泉 |
| 坂下 | ○ | https://ja.wikipedia.org/wiki/会津坂下町 |
| 岩出山 | ― | https://ja.wikipedia.org/wiki/岩出山町 |
| 大船渡 | ― | https://ja.wikipedia.org/wiki/大船渡市 |
| 五所川原 | ○ | https://ja.wikipedia.org/wiki/五所川原市 |
| 脇野沢 | ○ | https://ja.wikipedia.org/wiki/脇野沢村 |
| 土崎湊 | ○ | https://ja.wikipedia.org/wiki/土崎港 |
| 大曲 | ○ | https://ja.wikipedia.org/wiki/大曲市 |
| 鷹巣 | ○ | https://ja.wikipedia.org/wiki/鷹巣町 |
| 象潟 | ― | https://ja.wikipedia.org/wiki/象潟町 |
| 大石田 | ○ | https://ja.wikipedia.org/wiki/大石田町 |
| 寒河江 | ○ | https://ja.wikipedia.org/wiki/寒河江市 |
| 谷地 | ○ | https://ja.wikipedia.org/wiki/河北町 |
| 左沢 | ○ | https://ja.wikipedia.org/wiki/左沢町 |
| 加茂湊 | ― | https://ja.wikipedia.org/wiki/加茂町_(山形県) |
| 高畠 | ○ | https://ja.wikipedia.org/wiki/高畠町 |
| 福山 | ― | https://ja.wikipedia.org/wiki/松前町_(北海道) |
| 江良 | ― | https://ja.wikipedia.org/wiki/松前郡 (位置は国土地理院の地名検索) |
| 乙部 | ○ | https://ja.wikipedia.org/wiki/乙部町 |
| 島牧 | ○ | https://ja.wikipedia.org/wiki/島牧村 |
| 古平 | ― | https://ja.wikipedia.org/wiki/古平町 |
| 増毛 | ― | https://ja.wikipedia.org/wiki/増毛町 |
| 厚田 | ― | https://ja.wikipedia.org/wiki/厚田村 |
| 浜益 | ― | https://ja.wikipedia.org/wiki/浜益村 |
| 江戸 | ― | https://ja.wikipedia.org/wiki/江戸 |
| 江差 | ○ | https://ja.wikipedia.org/wiki/江差町 |
| 水戸 | ○ | https://ja.wikipedia.org/wiki/水戸市 |
| 日光 | ○ | https://ja.wikipedia.org/wiki/日光市 |
| 銚子 | ― | https://ja.wikipedia.org/wiki/銚子市 |
| 神奈川 | ― | https://ja.wikipedia.org/wiki/神奈川宿 |
| 沼津 | ― | https://ja.wikipedia.org/wiki/沼津宿 |
| 駿府 | ○ | https://ja.wikipedia.org/wiki/駿府 |
| 甲府 | ○ | https://ja.wikipedia.org/wiki/甲府市 |
| 善光寺 | ― | https://ja.wikipedia.org/wiki/善光寺 |
| 高田 | ― | https://ja.wikipedia.org/wiki/高田城 |
| 新潟 | ― | https://ja.wikipedia.org/wiki/新潟市 |
| 長岡 | ― | https://ja.wikipedia.org/wiki/長岡市 |
| 若松 | ○ | https://ja.wikipedia.org/wiki/会津若松市 |
| 米沢 | ○ | https://ja.wikipedia.org/wiki/米沢市 |
| 山形 | ○ | https://ja.wikipedia.org/wiki/山形市 |
| 久保田 | ○ | https://ja.wikipedia.org/wiki/秋田市 |
| 弘前 | ○ | https://ja.wikipedia.org/wiki/弘前市 |
| 八戸 | ○ | https://ja.wikipedia.org/wiki/八戸市 |
| 熊谷 | ○ | https://ja.wikipedia.org/wiki/熊谷市 |
| 高崎 | ― | https://ja.wikipedia.org/wiki/高崎市 |
| 前橋 | ○ | https://ja.wikipedia.org/wiki/前橋市 |
| 川越 | ○ | https://ja.wikipedia.org/wiki/川越 |
| 木更津 | ― | https://ja.wikipedia.org/wiki/木更津市 |
| 土浦 | ○ | https://ja.wikipedia.org/wiki/土浦市 |
| 館山 | ― | https://ja.wikipedia.org/wiki/館山市 |
| 酒田 | ― | https://ja.wikipedia.org/wiki/酒田市 |
| 鶴岡 | ― | https://ja.wikipedia.org/wiki/鶴岡市 |
| 森 | ○ | https://ja.wikipedia.org/wiki/森町_(北海道) |
| 八王子 | ○ | https://ja.wikipedia.org/wiki/八王子市 |
| 府中 | ○ | https://ja.wikipedia.org/wiki/府中市_(東京都) |
| 日野 | ○ | https://ja.wikipedia.org/wiki/日野宿 |
| 青梅 | ○ | https://ja.wikipedia.org/wiki/青梅市 |
| 浦和 | ○ | https://ja.wikipedia.org/wiki/浦和宿 |
| 大宮 | ○ | https://ja.wikipedia.org/wiki/大宮宿 |
| 上尾 | ○ | https://ja.wikipedia.org/wiki/上尾市 |
| 鴻巣 | ○ | https://ja.wikipedia.org/wiki/鴻巣宿 |
| 忍 | ― | https://ja.wikipedia.org/wiki/行田市 |
| 岩槻 | ― | https://ja.wikipedia.org/wiki/岩槻区 |
| 板橋 | ○ | https://ja.wikipedia.org/wiki/板橋宿 |
| 内藤新宿 | ○ | https://ja.wikipedia.org/wiki/内藤新宿 |
| 厚木 | ― | https://ja.wikipedia.org/wiki/厚木市 |
| 藤沢 | ― | https://ja.wikipedia.org/wiki/藤沢宿 |
| 鎌倉 | ― | https://ja.wikipedia.org/wiki/鎌倉 |
| 大磯 | ○ | https://ja.wikipedia.org/wiki/大磯町 |
| 関宿 | ― | https://ja.wikipedia.org/wiki/関宿藩 |
| 松戸 | ― | https://ja.wikipedia.org/wiki/松戸市 |
| 佐倉 | ― | https://ja.wikipedia.org/wiki/佐倉市 |
| 東金 | ○ | https://ja.wikipedia.org/wiki/東金市 |
| 大多喜 | ― | https://ja.wikipedia.org/wiki/大多喜町 |
| 鹿島 | ○ | https://ja.wikipedia.org/wiki/鹿嶋市 |
| 潮来 | ○ | https://ja.wikipedia.org/wiki/潮来市 |
| 笠間 | ― | https://ja.wikipedia.org/wiki/笠間市 |
| 那珂湊 | ― | https://ja.wikipedia.org/wiki/那珂湊市 |
| 結城 | ― | https://ja.wikipedia.org/wiki/結城市 |
| 栃木 | ― | https://ja.wikipedia.org/wiki/栃木市 |
| 足利 | ○ | https://ja.wikipedia.org/wiki/足利藩 |
| 桐生 | ○ | https://ja.wikipedia.org/wiki/桐生市 |
| 館林 | ― | https://ja.wikipedia.org/wiki/館林市 |
| 伊勢崎 | ○ | https://ja.wikipedia.org/wiki/伊勢崎市 |
| 沼田 | ○ | https://ja.wikipedia.org/wiki/沼田市 |
| 今市 | ○ | https://ja.wikipedia.org/wiki/今市市 |
| 韮山 | ○ | https://ja.wikipedia.org/wiki/韮山町 |
| 修善寺 | ○ | https://ja.wikipedia.org/wiki/修善寺町 |
| 伊東 | ― | https://ja.wikipedia.org/wiki/伊東市 |
| 吉原 | ○ | https://ja.wikipedia.org/wiki/吉原宿 |
| 蒲原 | ○ | https://ja.wikipedia.org/wiki/蒲原宿 |
| 由比 | ○ | https://ja.wikipedia.org/wiki/由比宿 |
| 江尻 | ― | https://ja.wikipedia.org/wiki/江尻宿 |
| 島田 | ○ | https://ja.wikipedia.org/wiki/島田宿 |
| 韮崎 | ○ | https://ja.wikipedia.org/wiki/韮崎市 |
| 身延 | ○ | https://ja.wikipedia.org/wiki/身延町 |
| 谷村 | ○ | https://ja.wikipedia.org/wiki/都留市 |
| 上田 | ― | https://ja.wikipedia.org/wiki/上田市 |
| 小諸 | ― | https://ja.wikipedia.org/wiki/小諸市 |
| 追分 | ― | https://ja.wikipedia.org/wiki/追分 |
| 軽井沢 | ― | https://ja.wikipedia.org/wiki/軽井沢 |
| 中村 | ― | https://ja.wikipedia.org/wiki/相馬市 |
| 平 | ― | https://ja.wikipedia.org/wiki/平市 |
| 棚倉 | ― | https://ja.wikipedia.org/wiki/棚倉町 |
| 三春 | ― | https://ja.wikipedia.org/wiki/三春町 |
| 猪苗代 | ― | https://ja.wikipedia.org/wiki/猪苗代町 |
| 遠野 | ○ | https://ja.wikipedia.org/wiki/遠野市 |
| 花輪 | ○ | https://ja.wikipedia.org/wiki/鹿角市 |
| 黒石 | ○ | https://ja.wikipedia.org/wiki/黒石市 |
| 十三 | ○ | https://ja.wikipedia.org/wiki/十三湊 |
| 大館 | ○ | https://ja.wikipedia.org/wiki/大館市 |
| 能代 | ○ | https://ja.wikipedia.org/wiki/能代市 |
| 角館 | ○ | https://ja.wikipedia.org/wiki/角館 |
| 横手 | ○ | https://ja.wikipedia.org/wiki/横手市 |
| 湯沢 | ○ | https://ja.wikipedia.org/wiki/湯沢市 |
| 本荘 | ― | https://ja.wikipedia.org/wiki/本荘藩 |
| 新庄 | ― | https://ja.wikipedia.org/wiki/新庄市 |
| 尾花沢 | ○ | https://ja.wikipedia.org/wiki/尾花沢市 |
| 天童 | ○ | https://ja.wikipedia.org/wiki/天童市 |
| 上山 | ― | https://ja.wikipedia.org/wiki/上山市 |
| 上ノ国 | ○ | https://ja.wikipedia.org/wiki/上ノ国町 |
| 熊石 | ○ | https://ja.wikipedia.org/wiki/熊石町 |
| 余市 | ― | https://ja.wikipedia.org/wiki/余市町 |
| オタルナイ | ― | https://ja.wikipedia.org/wiki/小樽市 |
| 石狩 | ― | https://ja.wikipedia.org/wiki/石狩市 |
| 千歳 | ○ | https://ja.wikipedia.org/wiki/千歳市 |
| 浦河 | ○ | https://ja.wikipedia.org/wiki/浦河町 |
| ネモロ | ○ | https://ja.wikipedia.org/wiki/根室市 |
| シベツ | ○ | https://ja.wikipedia.org/wiki/標津町 |
| シャリ | ○ | https://ja.wikipedia.org/wiki/斜里町 |
| 村上 | ― | https://ja.wikipedia.org/wiki/村上市 |
| 新発田 | ― | https://ja.wikipedia.org/wiki/新発田市 |
| 三条 | ― | https://ja.wikipedia.org/wiki/三条市 |
| 寺泊 | ― | https://ja.wikipedia.org/wiki/寺泊町 |
| 出雲崎 | ― | https://ja.wikipedia.org/wiki/出雲崎町 |
| 柏崎 | ― | https://ja.wikipedia.org/wiki/柏崎市 |
| 小千谷 | ― | https://ja.wikipedia.org/wiki/小千谷市 |
| 六日町 | ― | https://ja.wikipedia.org/wiki/六日町 |
| 下館 | ― | https://ja.wikipedia.org/wiki/下館市 |
| 千葉 | ― | https://ja.wikipedia.org/wiki/千葉市 |

### 川(26件、図に出るのは 22件)

| 名前 | 図 | 出典 |
| --- | --- | --- |
| 阿武隈川 | ○ | https://ja.wikipedia.org/wiki/阿武隈川 |
| 白石川 | ○ | https://ja.wikipedia.org/wiki/白石川 |
| 名取川 | ○ | https://ja.wikipedia.org/wiki/名取川 |
| 広瀬川 | ○ | https://ja.wikipedia.org/wiki/広瀬川_(宮城県) |
| 七北田川 | ○ | https://ja.wikipedia.org/wiki/七北田川 |
| 吉田川 | ○ | https://ja.wikipedia.org/wiki/吉田川_(宮城県) |
| 鳴瀬川 | ― | https://ja.wikipedia.org/wiki/鳴瀬川 |
| 利根川 | ○ | https://ja.wikipedia.org/wiki/利根川 |
| 荒川 | ○ | https://ja.wikipedia.org/wiki/荒川_(関東) |
| 江戸川 | ○ | https://ja.wikipedia.org/wiki/江戸川 |
| 多摩川 | ○ | https://ja.wikipedia.org/wiki/多摩川 |
| 相模川 | ○ | https://ja.wikipedia.org/wiki/相模川 |
| 富士川 | ○ | https://ja.wikipedia.org/wiki/富士川 |
| 大井川 | ○ | https://ja.wikipedia.org/wiki/大井川 |
| 信濃川 | ― | https://ja.wikipedia.org/wiki/信濃川 |
| 犀川 | ― | https://ja.wikipedia.org/wiki/犀川_(長野県) |
| 阿賀野川 | ○ | https://ja.wikipedia.org/wiki/阿賀野川 |
| 北上川 | ○ | https://ja.wikipedia.org/wiki/北上川 |
| 最上川 | ○ | https://ja.wikipedia.org/wiki/最上川 |
| 雄物川 | ○ | https://ja.wikipedia.org/wiki/雄物川 |
| 米代川 | ○ | https://ja.wikipedia.org/wiki/米代川 |
| 岩木川 | ○ | https://ja.wikipedia.org/wiki/岩木川 |
| 那珂川 | ○ | https://ja.wikipedia.org/wiki/那珂川 |
| 鬼怒川 | ○ | https://ja.wikipedia.org/wiki/鬼怒川 |
| 十勝川 | ○ | https://ja.wikipedia.org/wiki/十勝川 |
| 石狩川 | ― | https://ja.wikipedia.org/wiki/石狩川 |
