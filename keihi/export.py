"""Generic CSV export (not tied to any specific accounting product's import format)."""

from __future__ import annotations

import csv
import io

from .japan import PAYMENT_LABELS_JA, STATUS_LABELS_JA

COLUMNS = [
    ("date", "日付"),
    ("report_title", "精算書"),
    ("applicant", "申請者"),
    ("department", "部署"),
    ("status", "状態"),
    ("account_title", "勘定科目"),
    ("vendor", "支払先"),
    ("description", "内容"),
    ("amount_jpy", "金額（税込・円）"),
    ("tax_10", "消費税額（10%）"),
    ("tax_8", "消費税額（8%）"),
    ("invoice_number", "登録番号"),
    ("qualified", "適格請求書"),
    ("currency", "通貨"),
    ("amount", "原通貨金額"),
    ("rate", "為替レート"),
    ("payment_method", "支払方法"),
    ("receipt_file", "領収書ファイル"),
    ("note", "備考"),
]

ENCODINGS = {"utf-8": "utf-8-sig", "sjis": "cp932"}


def _sanitize(value) -> str:
    """Prevent spreadsheet formula injection when the CSV is opened in Excel."""
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r") and not _is_number(s):
        return "'" + s
    return s


def _is_number(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


def to_csv(rows: list[dict], encoding: str = "utf-8") -> bytes:
    codec = ENCODINGS.get(encoding)
    if codec is None:
        raise ValueError(f"unsupported encoding: {encoding}")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([label for _, label in COLUMNS])
    for r in rows:
        r = dict(r)
        r["qualified"] = "○" if r.get("invoice_number") else ""
        r["status"] = STATUS_LABELS_JA.get(r.get("status", ""), r.get("status", ""))
        r["payment_method"] = PAYMENT_LABELS_JA.get(r.get("payment_method", ""), r.get("payment_method", ""))
        w.writerow([_sanitize(r.get(key)) for key, _ in COLUMNS])
    return buf.getvalue().encode(codec, errors="replace")
