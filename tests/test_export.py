import csv
import io

import httpx
from fastapi.testclient import TestClient

from keihi.app import create_app
from keihi.export import to_csv

from .conftest import make_settings


def rows_of(data: bytes, encoding: str):
    return list(csv.reader(io.StringIO(data.decode(encoding))))


def seed(client, report):
    rid = report["id"]
    client.post(f"/api/reports/{rid}/expenses", json={
        "date": "2026-12-01", "vendor": "東京駅", "account_title": "旅費交通費", "amount": 14170,
        "tax_10": 1288, "invoice_number": "T1234567890123", "payment_method": "card", "description": "出張",
    })
    client.post(f"/api/reports/{rid}/expenses", json={
        "date": "2026-11-30", "vendor": "=HYPERLINK(\"http://x\")", "account_title": "雑費", "amount": 500,
    })


def test_report_csv_utf8(client, report):
    seed(client, report)
    r = client.get(f"/api/reports/{report['id']}/export.csv")
    assert r.status_code == 200
    assert r.content.startswith(b"\xef\xbb\xbf")  # BOM for Excel
    assert "attachment" in r.headers["content-disposition"]
    rows = rows_of(r.content, "utf-8-sig")
    header = rows[0]
    assert header[:3] == ["日付", "精算書", "申請者"]
    assert "登録番号" in header and "勘定科目" in header
    first = dict(zip(header, rows[1]))
    assert first["日付"] == "2026-11-30"
    assert first["支払先"].startswith("'=")  # formula injection neutralized
    second = dict(zip(header, rows[2]))
    assert second["金額（税込・円）"] == "14170" and second["登録番号"] == "T1234567890123"
    assert second["適格請求書"] == "○" and second["支払方法"] == "クレジットカード"
    assert second["申請者"] == "山田 太郎" and second["状態"] == "下書き"


def test_csv_shift_jis_and_filters(client, report):
    seed(client, report)
    r = client.get("/api/export.csv?encoding=sjis&period=2026-12")
    assert r.status_code == 200 and "Shift_JIS" in r.headers["content-type"]
    rows = rows_of(r.content, "cp932")
    assert len(rows) == 2 and rows[1][0] == "2026-12-01"
    assert len(rows_of(client.get("/api/export.csv").content, "utf-8-sig")) == 3
    assert len(rows_of(client.get("/api/export.csv?status=approved").content, "utf-8-sig")) == 1
    assert client.get("/api/export.csv?encoding=latin1").status_code == 422
    assert client.get("/api/export.csv?period=12-2026").status_code == 422


def test_sjis_replaces_unencodable():
    data = to_csv([{"date": "2026-12-01", "vendor": "🍣 寿司"}], "sjis")
    assert "寿司" in data.decode("cp932")


def test_rate_lookup_mocked(tmp_path):
    def reply(req):
        assert "usd.min.json" in str(req.url)
        return httpx.Response(200, json={"date": "2026-12-01", "usd": {"jpy": 151.2}})
    c = TestClient(create_app(make_settings(tmp_path), transport=httpx.MockTransport(reply)))
    assert c.get("/api/rate?currency=USD&on=2026-12-01").json()["rate"] == 151.2
    assert c.get("/api/rate?currency=JPY&on=2026-12-01").json()["rate"] == 1


def test_rate_lookup_failure(tmp_path):
    c = TestClient(create_app(make_settings(tmp_path), transport=httpx.MockTransport(lambda r: httpx.Response(404))))
    assert c.get("/api/rate?currency=EUR&on=2026-12-01").status_code == 502
