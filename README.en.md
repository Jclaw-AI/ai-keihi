<p align="center">
  <img src="docs/brand/hero.png" alt="ai-keihi — A small expense tool for Japan that runs on your own server: snap a receipt, let AI read it, review, and export CSV with invoice numbers and account titles" width="100%">
</p>

<p align="center"><b>A small expense tool for Japan that runs on your own server: snap a receipt, let AI read it, review, and export CSV with invoice numbers and account titles</b></p>

<p align="center">
  <a href="https://github.com/Jclaw-AI/ai-keihi/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/Jclaw-AI/ai-keihi/ci.yml?branch=main&style=for-the-badge&label=CI&labelColor=0A0D14&color=00D2FF"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/License-MIT-2E5BFF?style=for-the-badge&labelColor=0A0D14"></a>
  <a href="https://apirouter.jp/register?utm_source=github&utm_medium=readme&utm_campaign=ai-keihi"><img alt="Powered by APIRouter" src="https://img.shields.io/badge/Powered_by-APIRouter-2E5BFF?style=for-the-badge&labelColor=0A0D14"></a>
  <a href="https://jclawai.net"><img alt="JClawAI" src="https://img.shields.io/badge/JClawAI-open_source-00D2FF?style=for-the-badge&labelColor=0A0D14"></a>
</p>

<p align="center"><a href="README.md">日本語</a> · <b>English</b> · <a href="#quick-start">Quick start</a> · <a href="https://jclawai.net">jclawai.net</a></p>


## Features

- **Snap a receipt**: drop an image and a vision model fills in the date, amount, vendor, invoice registration number (T + 13 digits), consumption tax per rate (10% / 8%) and a suggested account title. AI-filled fields are highlighted until you review and save.
- **Built for Japanese expense claims**: JPY by default, foreign currencies converted with a rate you enter (or look up). Tracks invoice registration numbers, tax per rate, account titles (勘定科目) and payment methods, with draft → submitted → approved / returned per report.
- **CSV for your accounting software**: generic CSV in UTF-8 (with BOM) or Shift_JIS. It is not a vendor-specific import format; map the columns when importing.
- **Works without an API key**: with no key it is a manual-entry tool and everything else still works. The API is any OpenAI-compatible `base_url`; APIRouter is the default.
- **Runs on your machine**: a small FastAPI + SQLite app. Data and receipt images stay in `data/`. Uploaded images are auto-rotated and stripped of metadata such as GPS before they are stored.

<p align="center"><img src="docs/screenshot-ai.jpg" alt="AI-filled expense form, highlighted fields" width="80%"></p>

## Quick start

```bash
git clone https://github.com/Jclaw-AI/ai-keihi.git
cd ai-keihi
cp .env.example .env   # optional: set an API key for AI reading
```

The easiest way is [uv](https://docs.astral.sh/uv/) (Python 3.10+):

```bash
uv run ai-keihi          # open http://127.0.0.1:8000
```

With Docker:

```bash
docker compose up -d --build   # http://127.0.0.1:8000
```

With pip:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
ai-keihi --port 8000
```

Without `OPENAI_API_KEY`, AI reading is off and you enter values by hand. Data is stored in `./data/`.

### Usage

1. Create a report with the month and applicant
2. Add an expense and drop a receipt image (JPEG / PNG / WebP; PDFs are attached but not read)
3. Check the highlighted fields and save. Invoice registration numbers are format-checked (T + 13 digits); whether a number is registered can be checked on the [National Tax Agency's public site](https://www.invoice-kohyo.nta.go.jp/)
4. Submit, then approve. Approved reports are read-only
5. Export as CSV (UTF-8 or Shift_JIS) and import into your accounting software

All expenses can be exported with filters, e.g. `/api/export.csv?period=2026-12&status=approved&encoding=sjis`. The API reference is at `/api/docs`.

### Configuration

| Variable | Default | Description |
|---|---|---|
| `OPENAI_BASE_URL` | `https://apirouter.jp/v1` | OpenAI-compatible endpoint |
| `OPENAI_API_KEY` | (empty) | Empty means AI reading is off (manual entry) |
| `KEIHI_VISION_MODEL` | `gpt-4.1-mini` | A model that can read images |
| `KEIHI_PASSWORD` | (empty) | Enables HTTP Basic auth (any user name). Set it whenever others can reach the port |
| `KEIHI_DATA_DIR` | `./data` | SQLite database and receipt images |
| `KEIHI_MAX_UPLOAD_MB` | `10` | Upload size limit |
| `KEIHI_RATE_LOOKUP` | `1` | `0` disables the exchange-rate lookup (public data on cdn.jsdelivr.net) |

Copy `.env.example` to `.env`; it is read by `uv run`, `ai-keihi` and Docker.

### Development

```bash
uv run --extra dev pytest -q      # the vision API is mocked: no key or network needed
```

### Notes

- AI results are suggestions. A person must review them before saving. This tool does not claim to meet the requirements of Japan's Electronic Bookkeeping Act (timestamps, search requirements, etc.).
- It is a small tool for one person or a small team. There are no user accounts or approval permissions.

## API configuration

AI reading uses an OpenAI-compatible Chat Completions API with image input. Point `OPENAI_BASE_URL` and `OPENAI_API_KEY` in `.env` at any compatible service. Without a key the tool still works with manual entry.

We recommend [APIRouter](https://apirouter.jp/register?utm_source=github&utm_medium=readme&utm_campaign=ai-keihi): one key for all major models. Official provider APIs and other compatible services work just as well.

Receipt images are sent to the configured API only when they are read. If they must not leave your network, run without a key or point `OPENAI_BASE_URL` at an in-house compatible server.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).
For questions and discussion, join the [JClawAI community](https://jclawai.net).

## License

[MIT](LICENSE)

---

<a href="https://jclawai.net">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logotype-dark-bg.svg">
    <img alt="JClawAI" src="docs/brand/logotype.svg" width="140">
  </picture>
</a>

Open source and community for AI builders in Japan. Powered by [APIRouter](https://apirouter.jp/register?utm_source=github&utm_medium=readme&utm_campaign=ai-keihi).
