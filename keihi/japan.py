"""Japan-specific rules: invoice registration numbers, account titles, currencies."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# 適格請求書発行事業者の登録番号: "T" + 13 digits.
_INVOICE_RE = re.compile(r"^T\d{13}$")
_FULLWIDTH = str.maketrans("０１２３４５６７８９Ｔｔ", "0123456789TT")


def normalize_invoice_number(value: str | None) -> str:
    """Normalize user / OCR input: full-width to half-width, drop spaces and hyphens.

    Returns "" for empty input. Does not validate; see ``is_valid_invoice_number``.
    """
    if not value:
        return ""
    s = value.translate(_FULLWIDTH)
    s = re.sub(r"[\s\-‐－ー―]", "", s).upper()
    if re.fullmatch(r"\d{13}", s):
        s = "T" + s
    return s


def is_valid_invoice_number(value: str) -> bool:
    """Format check only (T + 13 digits).

    Whether the number is actually registered can be checked on the National Tax
    Agency's public site: https://www.invoice-kohyo.nta.go.jp/
    """
    return bool(_INVOICE_RE.match(value))


# 勘定科目 (account titles) commonly used for employee expense claims.
# Editable in a real deployment by changing this list.
ACCOUNT_TITLES: list[dict[str, str]] = [
    {"ja": "旅費交通費", "en": "Travel & transportation"},
    {"ja": "会議費", "en": "Meeting expenses"},
    {"ja": "交際費", "en": "Entertainment"},
    {"ja": "消耗品費", "en": "Supplies"},
    {"ja": "通信費", "en": "Communication"},
    {"ja": "新聞図書費", "en": "Books & subscriptions"},
    {"ja": "支払手数料", "en": "Fees & commissions"},
    {"ja": "研修費", "en": "Training"},
    {"ja": "福利厚生費", "en": "Employee welfare"},
    {"ja": "荷造運賃", "en": "Shipping"},
    {"ja": "広告宣伝費", "en": "Advertising"},
    {"ja": "雑費", "en": "Miscellaneous"},
]
ACCOUNT_NAMES = [a["ja"] for a in ACCOUNT_TITLES]

PAYMENT_METHODS = ["cash", "card", "emoney", "bank", "other"]
PAYMENT_LABELS_JA = {
    "cash": "現金",
    "card": "クレジットカード",
    "emoney": "電子マネー・QR",
    "bank": "振込",
    "other": "その他",
}

CURRENCIES = ["JPY", "USD", "EUR", "GBP", "CNY", "KRW", "TWD", "HKD", "SGD", "THB", "AUD", "CAD"]

REPORT_STATUSES = ["draft", "submitted", "approved", "rejected"]
STATUS_LABELS_JA = {"draft": "下書き", "submitted": "申請中", "approved": "承認済み", "rejected": "差し戻し"}


def to_decimal(value) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"not a number: {value!r}")


def to_jpy(amount, currency: str, rate) -> int:
    """Convert an amount to whole yen (round half up). JPY ignores ``rate``."""
    amt = to_decimal(amount)
    if currency == "JPY":
        return int(amt.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    r = to_decimal(rate)
    if r <= 0:
        raise ValueError("exchange rate must be positive")
    return int((amt * r).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
