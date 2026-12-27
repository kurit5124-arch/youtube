# YouTube ショート動画 自動生成

毎日自動で **縦型ショート動画（1分以内）** を作って YouTube に投稿する仕組みです。
**すべて無料**で動きます（API の有料プランは使いません）。

```
ネタ集め ──▶ 台本 ──▶ 読み上げ音声 ──▶ スライド＋字幕 ──▶ mp4 ──▶ YouTube 投稿
Wikipedia      自動      Edge TTS         Pillow + ffmpeg              YouTube Data API
（今日は何の日）                                                  GitHub Actions で毎日実行
```

## 作れる動画

| ネタ (`source`) | 内容 |
|---|---|
| `today` | Wikipedia「○月○日」から出来事3つを選んで「何年？」3択クイズ動画（`config.yaml` の `today.format: list` で紹介形式に戻せます） |
| `topics` | `topics.yaml` に書いた雑学ネタを日替わりで動画化 |
| `auto`（既定） | まず `today`、失敗したら `topics` |

## 1. 自分の PC で試す

必要なもの: Python 3.10 以上、ffmpeg、日本語フォント

```bash
pip install -r requirements.txt
python main.py                     # 今日の「今日は何の日」
python main.py --source topics     # 雑学ネタ
python main.py --date 2026-12-25   # 日付を指定
```

`output/` に mp4（と、タイトル・説明文が入った json）ができます。

## 2. 毎日自動で動かす（GitHub Actions）

このリポジトリを GitHub に置くだけで、`.github/workflows/daily-short.yml` が
**毎朝7時ごろ「今日は何の日」クイズ**（記念日の説明＋何年？3択クイズ3問）を作って投稿します。

雑学（`topics.yaml`）は YouTube には投稿しません。`python scripts/print_trivia.py` でその日の2本を文章で出せます。
手動で動画にしたいときは Actions の Run workflow で source を `topics` にしてください。

時刻は `cron` の行で変えられます（UTC で書きます）。

- 手動実行: GitHub の **Actions → 毎日ショート動画を作って投稿 → Run workflow**
- できた動画は各実行ページの **Artifacts** からダウンロードできます
- YouTube の設定（次の手順）をしていなければ、動画を作るところまでで止まります

## 3. YouTube への自動投稿を設定する（1回だけ）

1. [Google Cloud Console](https://console.cloud.google.com/) でプロジェクトを作る
2. 「API とサービス → ライブラリ」で **YouTube Data API v3** を有効にする
3. 「OAuth 同意画面」を作成（ユーザーの種類: 外部）し、**テストユーザーに自分の Google アカウントを追加**
   - 公開ステータスを **「本番環境」** にしておくとトークンが 7 日で切れません（未審査の警告は出ますが自分用なら問題なし）
4. 「認証情報 → OAuth クライアント ID」で **デスクトップアプリ** を作り、JSON をダウンロード →
   `client_secret.json` としてこのフォルダに置く（Git には上がりません）
5. 自分の PC で実行:
   ```bash
   pip install google-auth-oauthlib
   python scripts/get_youtube_token.py
   ```
   ブラウザでチャンネルのアカウントを選んで許可すると 3 つの値が表示されます
6. GitHub のリポジトリ → **Settings → Secrets and variables → Actions** に登録
   - `YT_CLIENT_ID` / `YT_CLIENT_SECRET` / `YT_REFRESH_TOKEN`

### ⚠️ 公開設定について
Google の審査（API 監査）を通していないプロジェクトから API で投稿した動画は、
**自動的に「非公開」になります**。そのため最初は `config.yaml` の `upload.privacy: private` にしています。

- 投稿された動画を YouTube Studio で確認して、手動で公開する運用がおすすめ（内容チェックにもなります）
- 完全自動で公開したい場合は、Google の [YouTube API 監査フォーム](https://support.google.com/youtube/contact/yt_api_form) で申請し、
  通ったら `privacy: public` に変えてください

無料枠は 1 日 10,000 ユニットで、1 回の投稿は約 1,600 ユニット（1日数本まで OK）です。

## 4. 別チャンネルでアフィリエイト（任意）

メインのクイズチャンネルとは**別の YouTube チャンネル**で、雑学ショート＋商品紹介リンクで稼ぐ仕組みです。
メインチャンネルの動画には広告リンクは入りません。

```
channels/affiliate/topics.yaml ──▶ 雑学ショート ──▶ 別チャンネルに投稿（毎日 19時ごろ）
                                       │
channels/affiliate/affiliate.yaml ─────┴─▶ 動画のテーマに合う商品リンク＋【PR】表記を説明欄に自動挿入
                                       └─▶ まとめページ（GitHub Pages）に商品一覧を公開
```

ショート動画は**説明欄やコメントのリンクを押せない**ため、視聴者には
「プロフィールのリンクから」と案内し（締めのナレーションに自動で入ります）、まとめページへ誘導します。

### 設定の手順
1. **別チャンネルを作る**: YouTube で新しいチャンネル（ブランドアカウント）を作成
2. **アフィリエイトに登録**: [Amazonアソシエイト](https://affiliate.amazon.co.jp/) や [楽天アフィリエイト](https://affiliate.rakuten.co.jp/) に登録し、
   ID（Amazon は `xxxx-22` のトラッキングID、楽天はアフィリエイトID）を確認。
   申請時のサイト欄には、このチャンネルの URL やまとめページの URL を書きます
3. **ID を登録**: GitHub の **Settings → Secrets and variables → Actions → Variables** に
   `AMAZON_ASSOCIATE_TAG` / `RAKUTEN_AFFILIATE_ID` を追加（片方だけでも OK）
4. **別チャンネル用の投稿トークン**: 自分の PC で
   ```bash
   python scripts/get_youtube_token.py client_secret.json YT2
   ```
   ブラウザで**新しいチャンネル**を選んで許可 → 表示された `YT2_REFRESH_TOKEN` を **Secrets** に登録
   （Google Cloud のプロジェクトはメインと同じでよく、`YT2_CLIENT_ID` / `YT2_CLIENT_SECRET` は省略可）
5. **まとめページを公開**: **Settings → Pages → Source** を **GitHub Actions** にする。
   `channels/affiliate/` を main に push すると `https://<ユーザー名>.github.io/<リポジトリ名>/` に公開されます
6. 新しいチャンネルの **プロフィールのリンク** にまとめページの URL を設定

### おすすめ商品を自動で選ぶ（楽天の商品検索API・任意）
キーを登録すると、`affiliate.yaml` の `search:` の商品が「レビューが多く評価の高い具体的な商品」に
自動で置き換わり、リンクはあなたの楽天アフィリエイトリンクになります（まとめページは毎日更新）。

1. [楽天ウェブサービス](https://webservice.rakuten.co.jp/) にログインし、**アプリID発行** → 新規アプリを作成
   - 許可されたWebサイト: `kurit5124-arch.github.io`（まとめページのドメイン）
2. 表示された **アプリID**（UUID 形式）と **アクセスキー**（`pk_` で始まる）を、
   GitHub の Secrets に `RAKUTEN_APP_ID` / `RAKUTEN_ACCESS_KEY` として登録

キーが無いときや API が失敗したときは、今までどおり楽天の検索結果へのリンクになります。

### 試す
```bash
python main.py --channel affiliate                  # 日替わりのネタで1本作る
python main.py --channel affiliate --topic-index 1  # ネタを指定
python scripts/build_affiliate_site.py              # まとめページを site/ に作る
```

### 稼ぐためのコツ
- **ネタと商品をセットで増やす**: `topics.yaml` にネタを足し、`affiliate.yaml` の `themes` に合う商品を足す（`keywords` がタイトル・タグに入ると自動で選ばれます）
- `search:` は検索結果へのリンクで手軽ですが、**実際に良いと思う商品の個別リンクを `url:` で書く**ほうが売れやすいです
- 「睡眠」「コーヒー」「ペット」など**買い物につながりやすいテーマ**を多めに

### ⚠️ ルール
- 2023年10月からステマ規制があるので、説明欄とまとめページには **【PR】表記を自動で入れています。消さないでください**
- Amazon リンクを使うときは「Amazonのアソシエイトとして…」の文言も自動で入ります（規約で必須）
- 商品について事実でないこと（効果の断定など）は書かないでください

## カスタマイズ

- **`config.yaml`** … 声（女性/男性）、話す速さ、最大秒数、紹介する出来事の数、公開設定 など
- **`topics.yaml`** … 雑学ネタ帳。書き足すほどネタが増えます
- **画面いっぱいの3Dミニストーリー（`style: viral_story` + `model3d:` + `model3d_full: true`）**… 2026年12月に雑学ショート約820本・30チャンネルを調べ直したとき、
  一番伸びていた形（直近の再生数の中央値が約90万回のチャンネル）。箱庭のような部屋でちびキャラが動き、タイトル帯はなし、
  小さめの白い字幕（茶色のふち）と、オレンジの擬音（`sfx: [ゴシゴシ@0.1, ピカーン@0.6]` … 「@」のあとはシーンの何割の時点で出すか）。
  タイトルは「〜してはいけない、本当の理由」のように答えを書かずに止める。場面の切りかわりは「ドン」ではなくやわらかい「ポン」。
  例は `topics.yaml` 末尾の金魚（`model3d: goldfish` … `clean` 洗ってピカピカ / `sick` ぐったり / `bacteria` バクテリアが毒を食べる /
  `washed` 洗うとバクテリアが流される / `change` 3分の1だけ水替え / `happy` 元気にぷくぷく）
- **映像の入手先**… まず Wikimedia Commons（CC ライセンス）。混んでいて取れないときは Mixkit（無料・商用OK・クレジット任意、API キー不要）を使う:
  `python3 tools/mixkit.py search hippo` → `python3 tools/mixkit.py get 11006 11015 -o 作業フォルダ`。Pexels は新しい API キーの発行を止めているので使えない。
- **英語版（`lang: en`）**… YouTube を一番見ている国はインド、2位がアメリカなので、同じネタを英語でも出せるようにした。
- **海外向けの形（`style: viral_full`）**… 動画を大きく（後ろは同じ映像のぼかし）、字幕は1〜3語ずつ大文字で、読んでいる単語に色が付く（海外の伸びている Shorts の定番）。最初の一言で「えっ？」と思わせ、答えは最後まで引っぱる。英語の声は明るい大人の女性（en-US-EmmaNeural +15% +12Hz、TikTok の Jessie 系）。素材は縦に使うので 604x720 に切り抜いておく。
- **登録してもらう工夫（viral_full）**… `series:` で毎回同じシリーズ名を一番上に出す（「このチャンネル＝動物の秘密」と覚えてもらう）。登録の声かけは「毎日出すから」と登録する理由を添え、冒頭の「答えは最後」とセットで言う。日本語でも使える（`lang` なしで日本語の字幕・声）。
- **面白くする（`funny: true`）**… ツッコミの瞬間に、映像がグッと寄って揺れる＋「ボヨン」音（自前で合成）＋リアクション絵文字（`react:` / `hook_react:` / `outro_react:`）。ツッコミの字幕は大きめ。最後は `outro_quip:` で「コメントで教えてな」など、ツッコミたくなる余白を残す。
  声は英語（例: `en-US-AndrewNeural`）、字幕は2〜5語ずつ・スペースでだけ改行し、ツッコミとナレーションの字幕は混ぜない。説明欄は `description:` に英語で書く。
- **視聴維持率モード（`loop: true`）**… 約59秒のキリン回の視聴維持率が29.6%だったので、離脱しやすい所をつぶす設定。
  「チャンネル登録しといてな」は締めではなく最初のつかみの直後（`hook_quip`）で言い、最後のナレーションを「、」で終えて最初の一言にループさせる（例: 「こんな体やから、」→「キリンは、ほとんど寝ない。」）。
  映像は1.7秒ごとに切り替え、場面の間を詰め、進み具合バーと BGM のフェードアウトも消す（終わりが分からない）。
  台本は30秒台・秘密3つ・声は +20% 前後、1秒目にいちばん強い映像と結論、つかみで「3つ目が一番ヤバい」と予告して最後まで引っぱる。
- **上にタイトル固定・真ん中に実際の映像（`style: viral_clip`）**… 伸びている動物雑学チャンネル（直近15本の再生数の中央値が10万〜44万回のところ）に多い形。
  各 point の `clips:` に動画を `ファイル@開始-終了` で並べると、2.6秒ごとに切り替えて流す（フックは `hook_clips:`、最後は `outro_clips:`）。
  `quip:` に書いたツッコミはナレーションのあとに読み上げ、字幕は黄色で出す。動画は商用利用できるライセンスのものを `assets/clips/` に置き、
  作者は topic の `credits:`、BGMの作者は `bgm_credit:` に書く（説明欄に自動で入る。一覧は `assets/clips/*/CREDITS.txt`）。
  BGM は `assets/bgm_special/` の Kevin MacLeod の曲（CC BY 4.0。説明欄にクレジットが必要）。
- **上下が黒帯・真ん中に実写（`style: viral_band`）**… 伸びている雑学ショート約280本（2026年12月にYouTube検索で集めたもの）を調べ、上位に多かった形。
  上の帯に「〜すると…」で止めた「つかみ」の一文（各 point の `top:`、フックは `hook_top:`、最後は `outro_top:`）、真ん中に写真（`photo:`、ゆっくりズーム）、下の帯に声に合わせた字幕。
  写真は商用利用できるライセンス（CC0 / CC BY / CC BY-SA）のものを `assets/photos/` に置き、作者とライセンスを `credit:` に書く（画面の写真の下と説明欄に自動で出る。一覧は `assets/photos/CREDITS.json`）。
  調べてわかった傾向: タイトルに「怖い・ヤバい」系の言葉がある動画は再生数の中央値が約25倍、「知らない方がよかった・知りたくなかった」系は約8倍。タイトルを「？」で終わる疑問形にした動画は伸びにくかった。
- **伸びる雑学ショートの見た目（`style: viral` / `viral_noir`）**… 上にタイトルを出しっぱなし、中央に大きなイラスト、声に合わせて切り替わる字幕（「」の言葉は黄色）。
  `voice:`（声・高さ・加工）や `bgm:` もネタごとに変えられます。例は `topics.yaml` 末尾の「猫の自白」（犯人風の低い声）:
  `python main.py --source topics --topic-index 31`（不穏なBGMは `python scripts/make_suspense_bgm.py` で作り直せます）
- **3Dモデルのアニメーション（`model3d: cat`）**… three.js で作った3Dの黒猫が、声に合わせて口を動かしながら登場します。
  動きはネタごとに `anim:` で指定。
  - 黒猫 `model3d: cat` … `intro` 現れる / `talk` しゃべる / `purr` ゴロゴロ / `lick` 毛づくろい / `outro` 去っていく
  - ミツバチ `model3d: bee` … `intro` 飛んでくる / `talk` / `jar` ハチミツのびん / `spoon` スプーン / `warn` 首を振って× / `outro` 飛び去る
  - ペンギン `model3d: penguin` … `intro` よちよち現れる / `talk` / `sun` 太陽で暑がる / `xray` 体が透けて長い脚が見える / `swim` 高速で泳ぐ / `outro` 去っていく
  - 犬 `model3d: dog` … `intro` トコトコ現れる / `talk` / `nose` 虫めがねで鼻紋 / `pant` ハァハァ・肉球に汗 / `sniff` においをかぐ / `outro` 去っていく
  - キツネ `model3d: fox` + `model3d_full: true` … 雪の夜の森ごと画面いっぱいに描くリアル寄りの3D（毛皮シェル＋メタボール体）。`intro` 歩いて現れる / `talk` / `pounce` 北東へジャンプして雪に突っ込む / `violet` しっぽの付け根にスミレ / `climb` 木に登る / `outro` 去っていく。毛の描画が重いので 540x960 で描いて拡大します（1コマ約0.6秒）
  初回だけ `cd model3d && npm install && npx playwright install chromium` が必要です（無いときは絵文字イラストで代用）
- **`assets/bgm/`** … BGM。プログラムで作曲したオリジナル曲が3曲入っていて、日替わりで使われます。`python scripts/make_bgm.py` で作り直せます。好きな曲（著作権フリーのもの）の mp3 を置けば追加できます
- **`shorts/render.py`** … 色・レイアウト（`PALETTES` で配色を追加）
- **`shorts/illust.py`** … 背景イラスト（Noto Color Emoji）。言葉とイラストの対応表 `KEYWORDS` に追加できます

## 注意

- 文章は Wikipedia（CC BY-SA 4.0）をもとにしているので、説明文に出典を自動で入れています。消さないでください
- AI 音声を使っているので、投稿時に「合成コンテンツ」として申告しています
- 自動で選ばれた出来事の文章は Wikipedia の表現そのままなので、たまに不自然な読み上げになることがあります。
  気になる場合は公開前に YouTube Studio で確認してください

## ファイル構成

```
main.py                     実行の入口
config.yaml / topics.yaml   設定とネタ帳
shorts/sources.py           ネタ集め・台本作り
shorts/wikitext.py          Wikipedia の文章の整形
shorts/tts.py               音声合成（Edge TTS）
shorts/render.py            スライド描画と動画化（Pillow + ffmpeg）
shorts/pipeline.py          全体の流れ
shorts/upload.py            YouTube 投稿
scripts/get_youtube_token.py  投稿用トークン取得
shorts/affiliate.py         アフィリエイトリンク挿入・まとめページ作成
channels/affiliate/         アフィリエイト用チャンネルの設定・ネタ帳・商品リスト
scripts/build_affiliate_site.py   まとめページを作る
.github/workflows/affiliate-short.yml  アフィリエイト用チャンネルの毎日投稿
.github/workflows/affiliate-site.yml   まとめページの公開（GitHub Pages）
.github/workflows/daily-short.yml  毎日の自動実行
```
