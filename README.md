<p align="center">
  <img src="docs/brand/hero.png" alt="ai-keihi — 領収書を撮って AI で読み取り、インボイス番号・勘定科目つきで経費精算して CSV で出せる、セルフホストの小さな経費精算ツール" width="100%">
</p>

<p align="center"><b>領収書を撮って AI で読み取り、インボイス番号・勘定科目つきで経費精算して CSV で出せる、セルフホストの小さな経費精算ツール</b></p>

<p align="center">
  <a href="https://github.com/Jclaw-AI/ai-keihi/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/Jclaw-AI/ai-keihi/ci.yml?branch=main&style=for-the-badge&label=CI&labelColor=0A0D14&color=00D2FF"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/License-MIT-2E5BFF?style=for-the-badge&labelColor=0A0D14"></a>
  <a href="https://apirouter.jp/register?utm_source=github&utm_medium=readme&utm_campaign=ai-keihi"><img alt="Powered by APIRouter" src="https://img.shields.io/badge/Powered_by-APIRouter-2E5BFF?style=for-the-badge&labelColor=0A0D14"></a>
  <a href="https://jclawai.net"><img alt="JClawAI" src="https://img.shields.io/badge/JClawAI-open_source-00D2FF?style=for-the-badge&labelColor=0A0D14"></a>
</p>

<p align="center"><b>日本語</b> · <a href="README.en.md">English</a> · <a href="#クイックスタート">クイックスタート</a> · <a href="https://jclawai.net">jclawai.net</a></p>


## 特長

- **領収書を撮るだけ**：画像をドロップすると、AI（画像を読めるモデル）が日付・金額・支払先・登録番号（T + 13 桁）・消費税額（10% / 8%）・勘定科目の候補を読み取り、フォームに入れます。AI が入れた欄は黄色になり、確認してから保存します。
- **日本の経費精算に合わせた項目**：円が既定で、外貨はレートを入れて円換算（レートの自動取得も可）。インボイス制度の登録番号、税率ごとの消費税額、勘定科目、支払方法を持ち、精算書ごとに下書き → 申請中 → 承認済み / 差し戻しを管理します。
- **会計ソフトに渡せる CSV**：UTF-8（BOM 付き）と Shift_JIS の汎用 CSV を出力します。特定の会計ソフト専用の形式ではないので、取り込み時に列を割り当ててください。
- **API キーがなくても使える**：キーを設定しなければ手入力モードで、ほかの機能はすべてそのまま動きます。API は OpenAI 互換の `base_url` で切り替えられ、既定は APIRouter です。
- **自分のマシンで完結**：FastAPI + SQLite の小さなアプリで、データも領収書画像も手元の `data/` に保存します。アップロードした画像は向きを補正し、位置情報などのメタデータを消してから保存します。

<p align="center"><img src="docs/screenshot-ai.jpg" alt="領収書を AI が読み取り、黄色の欄に入力した画面" width="80%"></p>

## クイックスタート

```bash
git clone https://github.com/Jclaw-AI/ai-keihi.git
cd ai-keihi
cp .env.example .env   # AI 読み取りを使うなら API キーを設定（任意）
```

一番かんたんなのは [uv](https://docs.astral.sh/uv/) です（Python 3.10 以上）。

```bash
uv run ai-keihi          # http://127.0.0.1:8000 を開く
```

Docker の場合：

```bash
docker compose up -d --build   # http://127.0.0.1:8000
```

pip の場合：

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
ai-keihi --port 8000
```

`OPENAI_API_KEY` を設定しなければ AI 読み取りはオフになり、手入力で使えます。データは `./data/`（Docker では同じく `./data/` をマウント）に保存されます。

### 使い方

1. 「新しい精算書」で対象月と申請者を入れる
2. 「明細を追加」で領収書の画像（JPEG / PNG / WebP。PDF は添付のみ）をドロップ
3. 黄色の欄を確認・修正して保存。登録番号は形式（T + 13 桁）をチェックします。実際に登録されているかは[国税庁 適格請求書発行事業者公表サイト](https://www.invoice-kohyo.nta.go.jp/)で確認できます
4. 申請 → 承認。承認済みの精算書は編集できません
5. 「CSV（UTF-8）」または「CSV（Shift_JIS）」で書き出し、会計ソフトに取り込む

### CSV の列

日付、精算書、申請者、部署、状態、勘定科目、支払先、内容、金額（税込・円）、消費税額（10%）、消費税額（8%）、登録番号、適格請求書、通貨、原通貨金額、為替レート、支払方法、領収書ファイル、備考

全期間の明細は `/api/export.csv?period=2026-12&status=approved&encoding=sjis` のように絞り込んで出力できます。API の一覧は `/api/docs` にあります。

### 設定

| 変数 | 既定値 | 説明 |
|---|---|---|
| `OPENAI_BASE_URL` | `https://apirouter.jp/v1` | OpenAI 互換 API の接続先 |
| `OPENAI_API_KEY` | （空） | 空なら AI 読み取りはオフ（手入力） |
| `KEIHI_VISION_MODEL` | `gpt-4.1-mini` | 画像を読めるモデル名 |
| `KEIHI_PASSWORD` | （空） | 設定すると Basic 認証がかかります（ユーザー名は任意）。自分以外がアクセスできる場所で動かすときは必ず設定してください |
| `KEIHI_DATA_DIR` | `./data` | SQLite と領収書画像の保存先 |
| `KEIHI_MAX_UPLOAD_MB` | `10` | アップロード上限 |
| `KEIHI_RATE_LOOKUP` | `1` | `0` で為替レートの自動取得（cdn.jsdelivr.net の公開データ）を無効化 |

`.env.example` を `.env` にコピーして編集すると、`uv run` / `ai-keihi` / Docker のどれでも読み込まれます。

### 開発

```bash
uv run --extra dev pytest -q      # AI 呼び出しはモックなので、キーもネットワークも不要
```

### 注意

- AI の読み取り結果は候補です。保存前に必ず人が確認してください。電子帳簿保存法の要件（タイムスタンプ、検索要件など）を満たすことは保証しません。
- 一人またはチーム内で使うための小さなツールです。ユーザー管理や承認フローの権限分けはありません。

## API の設定

AI 読み取りは OpenAI 互換の Chat Completions API（画像入力）で呼びます。`.env` の `OPENAI_BASE_URL` と `OPENAI_API_KEY` を変えれば、どの互換サービスにもつながります。キーがなくても手入力で使えます。

おすすめは [APIRouter](https://apirouter.jp/register?utm_source=github&utm_medium=readme&utm_campaign=ai-keihi) です。1 つのキーで主要なモデルをまとめて使えます。もちろん各社の公式 API や、ほかの互換サービスもそのまま使えます。

領収書の画像は読み取りのときだけ、設定した API に送られます。社外に出したくない場合はキーを設定せずに使うか、社内の互換サーバーを `OPENAI_BASE_URL` に指定してください。

## コントリビュート

Issue や Pull Request を歓迎します。[CONTRIBUTING.md](CONTRIBUTING.md) をご覧ください。
質問や雑談は [JClawAI コミュニティ](https://jclawai.net) へどうぞ。

## ライセンス

[MIT](LICENSE)

---

<a href="https://jclawai.net">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logotype-dark-bg.svg">
    <img alt="JClawAI" src="docs/brand/logotype.svg" width="140">
  </picture>
</a>

日本の AI ビルダーのための、オープンソースとコミュニティ。 Powered by [APIRouter](https://apirouter.jp/register?utm_source=github&utm_medium=readme&utm_campaign=ai-keihi).
