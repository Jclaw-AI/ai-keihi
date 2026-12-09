"""Receipt reading with a vision model over an OpenAI-compatible API.

The model only *proposes* values. The user reviews them in the form before saving.
"""

from __future__ import annotations

import base64
import json
import re
from datetime import date

import httpx

from .config import Settings
from .japan import ACCOUNT_NAMES, CURRENCIES, is_valid_invoice_number, normalize_invoice_number

PROMPT = """あなたは日本の経費精算の担当者です。添付の領収書・レシートの画像を読み取り、次のキーだけを持つ JSON オブジェクトを 1 つだけ返してください。説明文やコードブロックは不要です。

{
  "date": "YYYY-MM-DD（取引日。和暦は西暦に直す。読めなければ null）",
  "vendor": "店名・発行者名（読めなければ null）",
  "total": 税込の合計金額（数値。カンマや円記号は付けない。読めなければ null）,
  "currency": "ISO 4217 の通貨コード（円なら JPY）",
  "tax_10": 10% 対象の消費税額（数値。記載がなければ null）,
  "tax_8": 8%（軽減税率）対象の消費税額（数値。記載がなければ null）,
  "invoice_number": "登録番号（T で始まる 13 桁の数字。記載がなければ null）",
  "account_title": "次の勘定科目から最も近いもの: {accounts}",
  "description": "品目や内容の短い要約（20 文字以内）"
}

画像に書かれていない値を推測で埋めないでください。"""


class AIError(RuntimeError):
    pass


def _strip_fence(text: str) -> str:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        return m.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


def _num(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return value
    s = re.sub(r"[^\d.\-]", "", str(value).translate(str.maketrans("０１２３４５６７８９．", "0123456789.")))
    try:
        f = float(s)
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


def _date(value) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None


def clean(raw: dict) -> dict:
    """Turn the model's JSON into safe form values. Unknown or invalid values become None."""
    currency = str(raw.get("currency") or "JPY").upper().strip()
    if currency not in CURRENCIES:
        currency = "JPY"
    invoice = normalize_invoice_number(raw.get("invoice_number") or "")
    account = raw.get("account_title")
    tax_10, tax_8 = _num(raw.get("tax_10")), _num(raw.get("tax_8"))
    return {
        "date": _date(raw.get("date")),
        "vendor": (str(raw["vendor"]).strip()[:200] if raw.get("vendor") else None),
        "amount": _num(raw.get("total")),
        "currency": currency,
        "tax_10": int(tax_10) if tax_10 is not None else None,
        "tax_8": int(tax_8) if tax_8 is not None else None,
        "invoice_number": invoice if is_valid_invoice_number(invoice) else None,
        "invoice_number_raw": invoice or None,
        "account_title": account if account in ACCOUNT_NAMES else None,
        "description": (str(raw["description"]).strip()[:200] if raw.get("description") else None),
    }


def extract(settings: Settings, image_jpeg: bytes, *, transport: httpx.BaseTransport | None = None) -> dict:
    """Ask the vision model to read a receipt image. Raises AIError on any failure."""
    if not settings.ai_enabled:
        raise AIError("OPENAI_API_KEY が設定されていません")
    data_url = "data:image/jpeg;base64," + base64.b64encode(image_jpeg).decode()
    body = {
        "model": settings.model,
        "temperature": 0,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": PROMPT.replace("{accounts}", "、".join(ACCOUNT_NAMES))},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
    }
    headers = {"Authorization": f"Bearer {settings.api_key}"}
    try:
        with httpx.Client(timeout=60, transport=transport) as client:
            resp = client.post(f"{settings.base_url}/chat/completions", json=body, headers=headers)
    except httpx.HTTPError as exc:
        raise AIError(f"API に接続できませんでした: {exc.__class__.__name__}") from exc
    if resp.status_code != 200:
        raise AIError(f"API がエラーを返しました（HTTP {resp.status_code}）")
    try:
        content = resp.json()["choices"][0]["message"]["content"]
        if isinstance(content, list):  # some providers return content parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        raw = json.loads(_strip_fence(content))
        if not isinstance(raw, dict):
            raise ValueError("not an object")
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise AIError("モデルの応答を読み取れませんでした") from exc
    return clean(raw)
