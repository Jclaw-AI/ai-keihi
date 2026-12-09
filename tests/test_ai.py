import json

import httpx
from fastapi.testclient import TestClient

from keihi import ai
from keihi.app import create_app

from .conftest import FakeLLM, chat_reply, jpeg_bytes, make_settings

GOOD = {
    "date": "2026-12-05", "vendor": "サンプル文具店", "total": "¥3,300", "currency": "JPY",
    "tax_10": 300, "tax_8": None, "invoice_number": "Ｔ１２３４５６７８９０１２３",
    "account_title": "消耗品費", "description": "コピー用紙",
}


def ai_client(tmp_path, reply):
    fake = FakeLLM(reply)
    app = create_app(make_settings(tmp_path, api_key="test-key"), transport=httpx.MockTransport(fake))
    return TestClient(app), fake


def upload(c):
    return c.post("/api/receipts", files={"file": ("r.jpg", jpeg_bytes(), "image/jpeg")})


def test_extract_fills_fields(tmp_path):
    c, fake = ai_client(tmp_path, GOOD)
    assert c.get("/api/config").json()["ai_enabled"] is True
    r = upload(c)
    assert r.status_code == 201
    x = r.json()["extracted"]
    assert x == {
        "date": "2026-12-05", "vendor": "サンプル文具店", "amount": 3300, "currency": "JPY",
        "tax_10": 300, "tax_8": None, "invoice_number": "T1234567890123",
        "invoice_number_raw": "T1234567890123", "account_title": "消耗品費", "description": "コピー用紙",
    }
    # request shape: OpenAI-compatible chat completions with an image part
    req = fake.requests[0]
    assert str(req.url) == "https://llm.test/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer test-key"
    body = json.loads(req.content)
    assert body["model"] == "test-vision"
    parts = body["messages"][0]["content"]
    assert parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_extract_handles_code_fence_and_bad_values(tmp_path):
    reply = "結果です:\n```json\n" + json.dumps({
        "date": "令和8年12月5日", "vendor": None, "total": "abc", "currency": "XYZ",
        "invoice_number": "T123", "account_title": "存在しない科目",
    }, ensure_ascii=False) + "\n```"
    c, _ = ai_client(tmp_path, reply)
    x = upload(c).json()["extracted"]
    assert x["date"] is None and x["vendor"] is None and x["amount"] is None
    assert x["currency"] == "JPY" and x["account_title"] is None
    assert x["invoice_number"] is None and x["invoice_number_raw"] == "T123"


def test_extract_errors_do_not_block_upload(tmp_path):
    for reply in (lambda req: httpx.Response(500, json={"error": "boom"}),
                  lambda req: chat_reply("I cannot read this."),
                  lambda req: httpx.Response(200, json={"unexpected": True})):
        c, _ = ai_client(tmp_path, reply)
        r = upload(c)
        assert r.status_code == 201
        body = r.json()
        assert body["extracted"] is None and body["ai_error"]
        assert c.get(f"/api/receipts/{body['receipt_file']}").status_code == 200


def test_extract_network_error(tmp_path):
    def boom(req):
        raise httpx.ConnectError("down", request=req)
    c, _ = ai_client(tmp_path, boom)
    assert "接続" in upload(c).json()["ai_error"]


def test_extract_skip_flag_and_pdf(tmp_path):
    c, fake = ai_client(tmp_path, GOOD)
    r = c.post("/api/receipts?extract=false", files={"file": ("r.jpg", jpeg_bytes(), "image/jpeg")}).json()
    assert r["extracted"] is None and not fake.requests
    r = c.post("/api/receipts", files={"file": ("r.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")}).json()
    assert r["extracted"] is None and "PDF" in r["ai_error"] and not fake.requests


def test_extract_without_key_raises():
    from keihi.config import Settings
    from pathlib import Path
    s = Settings(data_dir=Path("."), base_url="https://x/v1", api_key="", model="m", password="")
    try:
        ai.extract(s, b"")
    except ai.AIError:
        pass
    else:
        raise AssertionError("expected AIError")


def test_content_parts_response(tmp_path):
    def reply(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": [
            {"type": "text", "text": json.dumps({"total": 1200, "currency": "JPY"})}]}}]})
    c, _ = ai_client(tmp_path, reply)
    assert upload(c).json()["extracted"]["amount"] == 1200
