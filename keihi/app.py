"""FastAPI application."""

from __future__ import annotations

import base64
import os
import re
import secrets
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from importlib import resources
from typing import Literal, Optional

import httpx
from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import __version__, ai, db, export, receipts
from .config import Settings
from .japan import (
    ACCOUNT_TITLES,
    CURRENCIES,
    PAYMENT_METHODS,
    REPORT_STATUSES,
    is_valid_invoice_number,
    normalize_invoice_number,
    to_jpy,
)

PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
RATE_URL = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{date}/v1/currencies/{cur}.min.json"


# ---------- request models ----------

class ReportIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    applicant: str = Field(default="", max_length=100)
    department: str = Field(default="", max_length=100)
    period: str = Field(default="", max_length=7)
    note: str = Field(default="", max_length=2000)

    @field_validator("period")
    @classmethod
    def _period(cls, v: str) -> str:
        if v and not PERIOD_RE.match(v):
            raise ValueError("period must be YYYY-MM")
        return v


class ReportPatch(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    applicant: Optional[str] = Field(default=None, max_length=100)
    department: Optional[str] = Field(default=None, max_length=100)
    period: Optional[str] = Field(default=None, max_length=7)
    note: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[Literal["draft", "submitted", "approved", "rejected"]] = None

    @field_validator("period")
    @classmethod
    def _period(cls, v):
        if v and not PERIOD_RE.match(v):
            raise ValueError("period must be YYYY-MM")
        return v


class ExpenseIn(BaseModel):
    date: date
    vendor: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=500)
    account_title: str = Field(default="", max_length=50)
    amount: float = Field(ge=0)
    currency: str = "JPY"
    rate: Optional[float] = Field(default=None, gt=0)
    tax_10: Optional[int] = Field(default=None, ge=0)
    tax_8: Optional[int] = Field(default=None, ge=0)
    invoice_number: str = Field(default="", max_length=20)
    payment_method: str = "cash"
    receipt_file: str = ""
    note: str = Field(default="", max_length=2000)
    ai_extracted: bool = False

    @field_validator("currency")
    @classmethod
    def _currency(cls, v: str) -> str:
        v = v.upper()
        if v not in CURRENCIES:
            raise ValueError(f"currency must be one of {CURRENCIES}")
        return v

    @field_validator("payment_method")
    @classmethod
    def _pm(cls, v: str) -> str:
        if v not in PAYMENT_METHODS:
            raise ValueError(f"payment_method must be one of {PAYMENT_METHODS}")
        return v

    @field_validator("invoice_number")
    @classmethod
    def _invoice(cls, v: str) -> str:
        v = normalize_invoice_number(v)
        if v and not is_valid_invoice_number(v):
            raise ValueError("invoice_number must be T + 13 digits")
        return v


# ---------- app ----------

def create_app(settings: Settings | None = None, *, transport: httpx.BaseTransport | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    db.init(settings.db_path)

    app = FastAPI(title="ai-keihi", version=__version__, docs_url="/api/docs", redoc_url=None)
    app.state.settings = settings

    @app.middleware("http")
    async def basic_auth(request: Request, call_next):
        if settings.password and request.url.path != "/api/health":
            ok = False
            header = request.headers.get("authorization", "")
            if header.lower().startswith("basic "):
                try:
                    _, _, pw = base64.b64decode(header[6:]).decode("utf-8").partition(":")
                    ok = secrets.compare_digest(pw.encode(), settings.password.encode())
                except Exception:
                    ok = False
            if not ok:
                return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="ai-keihi"'})
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        if request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @contextmanager
    def conn():
        c = db.connect(settings.db_path)
        try:
            yield c
            c.commit()
        finally:
            c.close()

    def get_conn():
        with conn() as c:
            yield c

    def get_report(c, report_id: int) -> dict:
        row = db.row_to_dict(c.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone())
        if row is None:
            raise HTTPException(404, "精算書が見つかりません")
        return row

    def report_with_expenses(c, report_id: int) -> dict:
        report = get_report(c, report_id)
        rows = c.execute(
            "SELECT * FROM expenses WHERE report_id = ? ORDER BY date, id", (report_id,)
        ).fetchall()
        report["expenses"] = [dict(r) for r in rows]
        report["total_jpy"] = sum(r["amount_jpy"] for r in report["expenses"])
        by_account: dict[str, int] = {}
        for r in report["expenses"]:
            key = r["account_title"] or "未設定"
            by_account[key] = by_account.get(key, 0) + r["amount_jpy"]
        report["by_account"] = by_account
        report["tax_10_total"] = sum(r["tax_10"] or 0 for r in report["expenses"])
        report["tax_8_total"] = sum(r["tax_8"] or 0 for r in report["expenses"])
        return report

    def expense_values(body: ExpenseIn) -> dict:
        if body.currency != "JPY" and body.rate is None:
            raise HTTPException(422, "外貨の場合は為替レートを入力してください")
        if body.receipt_file and receipts.resolve(settings.receipts_dir, body.receipt_file) is None:
            raise HTTPException(422, "領収書ファイルが見つかりません")
        rate = 1 if body.currency == "JPY" else body.rate
        values = body.model_dump()
        values["date"] = body.date.isoformat()
        values["amount_jpy"] = to_jpy(body.amount, body.currency, rate)
        values["amount"] = (format(Decimal(str(body.amount)).normalize(), "f")
                            if body.currency != "JPY" else str(values["amount_jpy"]))
        values["rate"] = format(Decimal(str(rate)).normalize(), "f")
        values["ai_extracted"] = int(body.ai_extracted)
        return values

    # --- meta ---

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/config")
    def config():
        return {
            "version": __version__,
            "ai_enabled": settings.ai_enabled,
            "model": settings.model if settings.ai_enabled else None,
            "accounts": ACCOUNT_TITLES,
            "currencies": CURRENCIES,
            "payment_methods": PAYMENT_METHODS,
            "statuses": REPORT_STATUSES,
        }

    # --- reports ---

    @app.get("/api/reports")
    def list_reports(c=Depends(get_conn)):
        rows = c.execute(
            """SELECT r.*, COUNT(e.id) AS expense_count, COALESCE(SUM(e.amount_jpy), 0) AS total_jpy
               FROM reports r LEFT JOIN expenses e ON e.report_id = r.id
               GROUP BY r.id ORDER BY r.period DESC, r.id DESC"""
        ).fetchall()
        return [dict(r) for r in rows]

    @app.post("/api/reports", status_code=201)
    def create_report(body: ReportIn, c=Depends(get_conn)):
        cur = c.execute(
            "INSERT INTO reports (title, applicant, department, period, note) VALUES (?, ?, ?, ?, ?)",
            (body.title, body.applicant, body.department, body.period, body.note),
        )
        return report_with_expenses(c, cur.lastrowid)

    @app.get("/api/reports/{report_id}")
    def read_report(report_id: int, c=Depends(get_conn)):
        return report_with_expenses(c, report_id)

    @app.patch("/api/reports/{report_id}")
    def update_report(report_id: int, body: ReportPatch, c=Depends(get_conn)):
        get_report(c, report_id)
        changes = body.model_dump(exclude_none=True)
        if changes:
            cols = ", ".join(f"{k} = ?" for k in changes)
            c.execute(
                f"UPDATE reports SET {cols}, updated_at = datetime('now') WHERE id = ?",
                (*changes.values(), report_id),
            )
        return report_with_expenses(c, report_id)

    @app.delete("/api/reports/{report_id}", status_code=204)
    def delete_report(report_id: int, c=Depends(get_conn)):
        get_report(c, report_id)
        c.execute("DELETE FROM reports WHERE id = ?", (report_id,))
        return Response(status_code=204)

    # --- expenses ---

    def ensure_editable(report: dict):
        if report["status"] == "approved":
            raise HTTPException(409, "承認済みの精算書は編集できません")

    @app.post("/api/reports/{report_id}/expenses", status_code=201)
    def add_expense(report_id: int, body: ExpenseIn, c=Depends(get_conn)):
        ensure_editable(get_report(c, report_id))
        v = expense_values(body)
        v["report_id"] = report_id
        cols = ", ".join(v)
        cur = c.execute(f"INSERT INTO expenses ({cols}) VALUES ({', '.join('?' * len(v))})", tuple(v.values()))
        return dict(c.execute("SELECT * FROM expenses WHERE id = ?", (cur.lastrowid,)).fetchone())

    def get_expense(c, expense_id: int) -> dict:
        row = db.row_to_dict(c.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone())
        if row is None:
            raise HTTPException(404, "明細が見つかりません")
        return row

    @app.put("/api/expenses/{expense_id}")
    def update_expense(expense_id: int, body: ExpenseIn, c=Depends(get_conn)):
        old = get_expense(c, expense_id)
        ensure_editable(get_report(c, old["report_id"]))
        v = expense_values(body)
        c.execute(
            f"UPDATE expenses SET {', '.join(f'{k} = ?' for k in v)} WHERE id = ?",
            (*v.values(), expense_id),
        )
        return get_expense(c, expense_id)

    @app.delete("/api/expenses/{expense_id}", status_code=204)
    def delete_expense(expense_id: int, c=Depends(get_conn)):
        old = get_expense(c, expense_id)
        ensure_editable(get_report(c, old["report_id"]))
        c.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        return Response(status_code=204)

    # --- receipts + AI ---

    @app.post("/api/receipts", status_code=201)
    async def upload_receipt(file: UploadFile = File(...), extract: bool = True):
        limit = settings.max_upload_mb * 1024 * 1024
        data = await file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, f"ファイルは {settings.max_upload_mb} MB までです")
        try:
            name, kind = receipts.save(settings.receipts_dir, data)
        except receipts.ReceiptError as exc:
            raise HTTPException(415, str(exc))
        result = {"receipt_file": name, "media_type": kind, "ai_enabled": settings.ai_enabled,
                  "extracted": None, "ai_error": None}
        if extract and settings.ai_enabled:
            if kind != "image/jpeg":
                result["ai_error"] = "PDF の読み取りには対応していません。手入力してください"
            else:
                image = (settings.receipts_dir / name).read_bytes()
                try:
                    result["extracted"] = ai.extract(settings, image, transport=transport)
                except ai.AIError as exc:
                    result["ai_error"] = str(exc)
        return result

    @app.get("/api/receipts/{name}")
    def get_receipt(name: str):
        path = receipts.resolve(settings.receipts_dir, name)
        if path is None:
            raise HTTPException(404, "ファイルが見つかりません")
        media = "application/pdf" if name.endswith(".pdf") else "image/jpeg"
        return FileResponse(path, media_type=media, headers={"Cache-Control": "private, max-age=86400"})

    # --- exchange rate (optional helper; the rate can always be typed by hand) ---

    @app.get("/api/rate")
    def rate(currency: str, on: date):
        cur = currency.upper()
        if cur not in CURRENCIES:
            raise HTTPException(422, "unsupported currency")
        if cur == "JPY":
            return {"currency": "JPY", "rate": 1, "date": on.isoformat()}
        if os.environ.get("KEIHI_RATE_LOOKUP", "1") == "0":
            raise HTTPException(503, "為替レートの自動取得は無効です")
        try:
            with httpx.Client(timeout=10, transport=transport) as client:
                for d in (on.isoformat(), "latest"):
                    resp = client.get(RATE_URL.format(date=d, cur=cur.lower()))
                    if resp.status_code == 200:
                        data = resp.json()
                        return {"currency": cur, "rate": data[cur.lower()]["jpy"], "date": data.get("date", d)}
        except (httpx.HTTPError, KeyError, ValueError):
            pass
        raise HTTPException(502, "為替レートを取得できませんでした。手入力してください")

    # --- CSV ---

    def export_rows(c, where: str, params: tuple) -> list[dict]:
        rows = c.execute(
            f"""SELECT e.*, r.title AS report_title, r.applicant, r.department, r.status
                FROM expenses e JOIN reports r ON r.id = e.report_id
                WHERE {where} ORDER BY e.date, e.id""",
            params,
        ).fetchall()
        return [dict(r) for r in rows]

    def csv_response(rows: list[dict], encoding: str, filename: str) -> Response:
        try:
            body = export.to_csv(rows, encoding)
        except ValueError:
            raise HTTPException(422, "encoding must be utf-8 or sjis")
        charset = "Shift_JIS" if encoding == "sjis" else "utf-8"
        return Response(
            body,
            media_type=f"text/csv; charset={charset}",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/reports/{report_id}/export.csv")
    def export_report(report_id: int, encoding: str = "utf-8", c=Depends(get_conn)):
        get_report(c, report_id)
        rows = export_rows(c, "e.report_id = ?", (report_id,))
        return csv_response(rows, encoding, f"keihi-report-{report_id}.csv")

    @app.get("/api/export.csv")
    def export_all(
        period: str = "",
        status: str = "",
        encoding: str = "utf-8",
        c=Depends(get_conn),
    ):
        where, params = ["1 = 1"], []
        if period:
            if not PERIOD_RE.match(period):
                raise HTTPException(422, "period must be YYYY-MM")
            where.append("e.date LIKE ?")
            params.append(period + "-%")
        if status:
            if status not in REPORT_STATUSES:
                raise HTTPException(422, "unknown status")
            where.append("r.status = ?")
            params.append(status)
        rows = export_rows(c, " AND ".join(where), tuple(params))
        return csv_response(rows, encoding, f"keihi-{period or 'all'}.csv")

    # --- frontend ---

    static_dir = resources.files("keihi") / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index():
        return HTMLResponse((static_dir / "index.html").read_text(encoding="utf-8"),
                            headers={"Cache-Control": "no-cache"})

    return app
