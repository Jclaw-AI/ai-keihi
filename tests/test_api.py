import base64

from fastapi.testclient import TestClient

from keihi.app import create_app

from .conftest import jpeg_bytes, make_settings


def test_health_and_config(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    cfg = client.get("/api/config").json()
    assert cfg["ai_enabled"] is False
    assert cfg["model"] is None
    assert any(a["ja"] == "旅費交通費" for a in cfg["accounts"])
    assert cfg["currencies"][0] == "JPY"


def test_index_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "ai-keihi" in r.text
    assert client.get("/static/app.js").status_code == 200


def test_report_crud(client, report):
    assert report["status"] == "draft" and report["total_jpy"] == 0
    rid = report["id"]
    listed = client.get("/api/reports").json()
    assert [r["id"] for r in listed] == [rid]
    r = client.patch(f"/api/reports/{rid}", json={"status": "submitted", "department": "開発部"}).json()
    assert r["status"] == "submitted" and r["department"] == "開発部"
    assert client.patch(f"/api/reports/{rid}", json={"status": "bogus"}).status_code == 422
    assert client.post("/api/reports", json={"title": "x", "period": "2026-13"}).status_code == 422
    assert client.delete(f"/api/reports/{rid}").status_code == 204
    assert client.get(f"/api/reports/{rid}").status_code == 404


def test_expenses_totals_and_foreign_currency(client, report):
    rid = report["id"]
    e1 = client.post(f"/api/reports/{rid}/expenses", json={
        "date": "2026-12-01", "vendor": "東京駅 みどりの窓口", "account_title": "旅費交通費",
        "amount": 14170, "tax_10": 1288, "invoice_number": "t1234567890123", "payment_method": "card",
    })
    assert e1.status_code == 201, e1.text
    assert e1.json()["invoice_number"] == "T1234567890123"
    e2 = client.post(f"/api/reports/{rid}/expenses", json={
        "date": "2026-12-03", "vendor": "Example SaaS", "account_title": "通信費",
        "amount": 20, "currency": "usd", "rate": 150.25,
    }).json()
    assert e2["currency"] == "USD" and e2["amount_jpy"] == 3005 and e2["amount"] == "20" and e2["rate"] == "150.25"
    big = client.post(f"/api/reports/{rid}/expenses", json={
        "date": "2026-12-03", "amount": 1234567.89, "currency": "EUR", "rate": 160}).json()
    assert big["amount"] == "1234567.89" and big["amount_jpy"] == 197530862
    client.delete(f"/api/expenses/{big['id']}")
    client.post(f"/api/reports/{rid}/expenses", json={
        "date": "2026-12-04", "vendor": "カフェ", "account_title": "会議費", "amount": 1080, "tax_8": 80,
    })
    r = client.get(f"/api/reports/{rid}").json()
    assert r["total_jpy"] == 14170 + 3005 + 1080
    assert r["by_account"] == {"旅費交通費": 14170, "通信費": 3005, "会議費": 1080}
    assert r["tax_10_total"] == 1288 and r["tax_8_total"] == 80
    assert [e["date"] for e in r["expenses"]] == ["2026-12-01", "2026-12-03", "2026-12-04"]


def test_expense_validation(client, report):
    url = f"/api/reports/{report['id']}/expenses"
    base = {"date": "2026-12-01", "amount": 100}
    assert client.post(url, json={**base, "invoice_number": "T123"}).status_code == 422
    assert client.post(url, json={**base, "currency": "USD"}).status_code == 422  # no rate
    assert client.post(url, json={**base, "currency": "XXX", "rate": 1}).status_code == 422
    assert client.post(url, json={**base, "amount": -1}).status_code == 422
    assert client.post(url, json={**base, "receipt_file": "../keihi.db"}).status_code == 422
    assert client.post(url, json={**base, "payment_method": "bitcoin"}).status_code == 422
    assert client.post("/api/reports/999/expenses", json=base).status_code == 404


def test_update_delete_and_lock(client, report):
    rid = report["id"]
    e = client.post(f"/api/reports/{rid}/expenses", json={"date": "2026-12-01", "amount": 500}).json()
    u = client.put(f"/api/expenses/{e['id']}", json={"date": "2026-12-02", "amount": 600, "vendor": "書店"})
    assert u.status_code == 200 and u.json()["amount_jpy"] == 600 and u.json()["vendor"] == "書店"
    client.patch(f"/api/reports/{rid}", json={"status": "approved"})
    assert client.put(f"/api/expenses/{e['id']}", json={"date": "2026-12-02", "amount": 1}).status_code == 409
    assert client.delete(f"/api/expenses/{e['id']}").status_code == 409
    assert client.post(f"/api/reports/{rid}/expenses", json={"date": "2026-12-01", "amount": 1}).status_code == 409
    client.patch(f"/api/reports/{rid}", json={"status": "draft"})
    assert client.delete(f"/api/expenses/{e['id']}").status_code == 204


def test_receipt_upload_without_ai_key(client, report):
    r = client.post("/api/receipts", files={"file": ("r.jpg", jpeg_bytes(with_exif=True), "image/jpeg")})
    assert r.status_code == 201
    body = r.json()
    assert body["ai_enabled"] is False and body["extracted"] is None and body["ai_error"] is None
    name = body["receipt_file"]
    got = client.get(f"/api/receipts/{name}")
    assert got.status_code == 200 and got.headers["content-type"] == "image/jpeg"
    assert b"TestCam" not in got.content  # metadata stripped
    # manual entry still works and links the receipt
    e = client.post(f"/api/reports/{report['id']}/expenses",
                    json={"date": "2026-12-01", "amount": 300, "receipt_file": name})
    assert e.status_code == 201 and e.json()["receipt_file"] == name


def test_receipt_rejects_bad_files(client):
    assert client.post("/api/receipts", files={"file": ("x.txt", b"hello", "text/plain")}).status_code == 415
    assert client.post("/api/receipts", files={"file": ("x.jpg", b"\xff\xd8\xffgarbage", "image/jpeg")}).status_code == 415
    pdf = client.post("/api/receipts", files={"file": ("r.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")})
    assert pdf.status_code == 201 and pdf.json()["receipt_file"].endswith(".pdf")
    for bad in ["../keihi.db", "keihi.db", "..%2Fkeihi.db"]:
        assert client.get(f"/api/receipts/{bad}").status_code == 404


def test_upload_size_limit(tmp_path):
    from dataclasses import replace
    s = replace(make_settings(tmp_path), max_upload_mb=1)
    c = TestClient(create_app(s))
    big = b"\xff\xd8\xff" + b"0" * (1024 * 1024 + 10)
    assert c.post("/api/receipts", files={"file": ("big.jpg", big, "image/jpeg")}).status_code == 413


def test_basic_auth(tmp_path):
    c = TestClient(create_app(make_settings(tmp_path, password="s3cret")))
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/reports").status_code == 401
    assert c.get("/").status_code == 401
    bad = base64.b64encode(b"user:nope").decode()
    assert c.get("/api/reports", headers={"Authorization": f"Basic {bad}"}).status_code == 401
    good = base64.b64encode(b"anyone:s3cret").decode()
    assert c.get("/api/reports", headers={"Authorization": f"Basic {good}"}).status_code == 200
