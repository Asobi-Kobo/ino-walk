# 調べもの: Google Health API をブラウザのアプリから使えるか

調べた日: 2026-12-11(Claude Code)

## 結論: 条件付きで使える

サーバーなしの PWA(GitHub Pages など)から、オーナー本人の歩数を日ごとに読める見込み。条件は次のとおり。

1. **取り込みには毎回ボタンを1回押す**。ブラウザだけの認証(Google Identity Services のトークンモデル)はリフレッシュトークンが無く、アクセストークンは約1時間で切れる。アプリを開いて「歩数を取り込む」を押すと Google の小さな画面が出て、1回タップで取り込む流れになる(開いただけで全自動、はできない)。
2. **Google Cloud はテストモードのまま、オーナーだけをテストユーザーにする**。歩数の scope は Google の審査(検証)が要る種類だが、未検証でもテストユーザー(最大100人)は使える。初回に「Google はこのアプリを確認していません」という警告が出るので「続行」を押す。
3. **スマホの Google Health アプリ(旧 Fitbit アプリ)で、アカウントの連携が済んでいること**。済んでいないと API が `ACCOUNT_NOT_LINKED` を返す。

まだ実際の歩数での確認はしていない。オーナーに下の「やってもらう手順」をしてもらい、クライアント ID をもらえたら、小さな試験ページで本当に読めるか確かめる。

## 分かったこと

### 旧 API の状況
- 旧 Fitbit Web API と Fitbit の OAuth は **2026-11-02 に停止**。後継が Google Health API(v4)。前の許可は引き継げず、許可をもらい直す。
- Google Fit REST API も **2026年末で終わり**(2024-05-01 から新規登録不可)。使わない。

### 日ごとの歩数を取るエンドポイント
- `POST https://health.googleapis.com/v4/users/me/dataTypes/steps/dataPoints:dailyRollUp`
- 送るもの: `range`(開始〜終了の日時。終了は含まない)、`windowSizeDays`(省略で1日ごと)、`pageSize`(最大90)、`pageToken`。
- 返るもの: `rollupDataPoints[]` の各日に `civilStartTime` と `steps.countSum`(その日の歩数)。
- **1回で取れるのは最大90日分**(心拍数などは14日だが、歩数は90日)。それより長い期間は分けて取る。
- 過去は「記録がある所までさかのぼれる」と説明されている(はっきりした上限は見つからず)。アプリは「まだ取り込んでいない日」だけ取るので問題ない。
- `range` の日時の書き方(CivilDateTime の JSON の形)はドキュメントで確かめきれていない。試験ページで確かめる。

### 許可の範囲(scope)
- 歩数を読む: `https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly`(これ1つだけ)。
- Google Health API の scope は「ほとんどが制限付き(restricted)」で、一般公開するには審査と第三者のセキュリティ評価が要る。**オーナーだけ使う今回は不要**(テストモードのテストユーザーは未検証のまま使える。上限100人)。
- テストモードでは、リフレッシュトークンが**7日で失効**する。ただしブラウザのトークンモデルはそもそもリフレッシュトークンを使わないので、影響は小さい。
- 気をつけること: テストモードでは、7日ごとくらいに許可の画面がもう一度出る可能性がある(未確認。試験で確かめる)。

### ブラウザだけの認証の流れ
- **採用: Google Identity Services のトークンモデル**(`google.accounts.oauth2.initTokenClient` → ボタンで `requestAccessToken()`)。
  - クライアントの秘密の鍵(client secret)が要らず、クライアント ID だけで済む。クライアント ID は公開されても問題ない。
  - アクセストークンの寿命は約1時間(例の値は `expires_in: 3600`。Google が決め、変わることがある)。
  - リフレッシュトークンは無い。切れたらボタンでもらい直す。2回目以降は、Google にログインしたままなら同意の画面は出ず、すぐ終わる。
  - ボタンを押したとき(ユーザーの操作)に呼ぶ必要がある(ポップアップのため)。
- **使わない: コードモデル + PKCE をブラウザだけで行う方法**。Google の「ウェブ アプリケーション」のクライアントは、コードをトークンに変えるときに client secret を使う作りで、それを公開の JS に置くことになる。さらにテストモードではリフレッシュトークンが7日で切れるので、得が少ない。
- トークンは端末のメモリ(または sessionStorage)にだけ置き、歩数は端末の中だけに保存する(設計の「健康データを外に出さない」を守る)。

### ブラウザからの呼び出し(CORS)
- **許されている(実際に確かめた)**。2026-12-11 に、ためしのオリジン `https://example.github.io` から `health.googleapis.com` の dailyRollUp へ事前確認(OPTIONS)を送ると、次が返った:
  - `Access-Control-Allow-Origin: https://example.github.io`
  - `Access-Control-Allow-Methods: DELETE,GET,HEAD,OPTIONS,PATCH,POST,PUT`
  - `Access-Control-Allow-Headers: authorization,content-type`
- 認証なしの POST は `401 UNAUTHENTICATED` で、そこにも `Access-Control-Allow-Origin` が付いていた。つまりブラウザの JS から呼べて、エラーも読める。
- 公式ドキュメントには CORS の記述は無かった(根拠は上の実測)。

## オーナーにやってもらう手順(お金はかからない)

Google Cloud の操作はオーナーのアカウントで行う。所要15分くらい。

1. スマホの **Google Health アプリ(旧 Fitbit アプリ)** を開き、Pixel Watch の歩数が見えていることと、Google アカウントで使えていることを確かめる。
2. https://console.cloud.google.com/ を開き、新しいプロジェクトを作る(名前の例: `ino-walk`)。請求先アカウント(クレジットカード)は**登録しない**。
3. 「API とサービス」→「ライブラリ」で **Google Health API** を探して「有効にする」。
4. 「Google Auth Platform」(OAuth 同意画面)を開く:
   - ブランディング: アプリ名(例: 伊能歩紀)とサポートのメールを入れる。
   - 対象(Audience): ユーザーの種類は「外部」、公開ステータスは「**テスト**」のまま。**テストユーザーにオーナー本人の Google アカウントを追加**。「アプリを公開」は押さない。
   - データアクセス: 「スコープを追加または削除」→「Google Health API」で探して `.../auth/googlehealth.activity_and_fitness.readonly` だけにチェック → 更新 → 保存。
5. 「クライアント」→「クライアントを作成」:
   - アプリケーションの種類: **ウェブ アプリケーション**(Google Health のドキュメントは「Web Server」を勧めているが、あれはサーバーがある場合。今回はブラウザだけなのでこちら)。
   - 承認済みの JavaScript 生成元: `http://localhost:8000`(試験用)。GitHub Pages で公開するときに `https://<ユーザー名>.github.io` を足す。
   - 承認済みのリダイレクト URI: 空でよい(トークンモデルはポップアップを使うため)。
6. できた **クライアント ID**(`….apps.googleusercontent.com`)を窓口ちゃんに渡す。**クライアント シークレットは渡さなくてよい(使わない)**。

その後 Claude が、localhost で動く小さな試験ページで「ログイン → 直近7日の歩数を表示」を確かめる。確かめること: 歩数が Google Health アプリと合うか、`range` の書き方、2回目以降の画面の出かた、7日後にもう一度同意が要るか。

## 使えなかった場合の代わりの案

1. **手で入れる**: 毎日の歩数を入力。いちばん簡単だが、忙しい日に抜ける(設計で避けた理由)。数日分をまとめて入れる画面にすれば負担は減る。
2. **Google Takeout で書き出して読み込む**: Google Health(Fitbit)のデータを Takeout で書き出し、そのファイルをアプリで読む。月に1回などまとめて反映。自動ではない。
3. **Google Apps Script を中継にする**: オーナーの Google アカウントで動く無料の小さなスクリプトがリフレッシュトークンを持ち、PWA に歩数を渡す。ログインし直しは減るが、「サーバーを置かない」方針から少し外れ、データが Apps Script を通る。テストモードの7日失効は残る。
4. **Android のアプリにする(Health Connect を直接読む)**: いちばん確実に自動化できるが、PWA ではなくなり作るものが大きい。

おすすめ: 試験で本当に読めたら本命(ボタン1回)。だめなら 1(まとめて手入力)を基本に、2 を補助にする。

## 根拠の URL

- dailyRollUp(エンドポイント、90日の上限、pageSize): https://developers.google.com/health/reference/rest/v4/users.dataTypes.dataPoints/dailyRollUp
- 歩数のデータ型(dailyRollUp を使う、`countSum`): https://developers.google.com/health/data-types/steps
- データ型の一覧(さかのぼれる範囲): https://developers.google.com/health/data-types
- scope の一覧: https://developers.google.com/health/scopes
- 設定の手順(テストユーザー、100人の上限、7日で失効、`ACCOUNT_NOT_LINKED`): https://developers.google.com/health/setup
- 審査(restricted scope): https://developers.google.com/health/app-verification
- リリースノート(Fitbit Web API の停止): https://developers.google.com/health/release-notes
- Google Fit の終わり: https://developer.android.com/health-and-fitness/health-connect/migration/fit/faq
- トークンモデル: https://developers.google.com/identity/oauth2/web/guides/use-token-model
- 認可のしくみ(トークンの寿命): https://developers.google.com/identity/oauth2/web/guides/how-user-authz-works
