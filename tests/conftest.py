import io
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from keihi.app import create_app
from keihi.config import Settings


def make_settings(tmp_path, **kw):
    base = dict(data_dir=tmp_path, base_url="https://llm.test/v1", api_key="", model="test-vision", password="")
    base.update(kw)
    return Settings(**base)


def jpeg_bytes(with_exif=False):
    im = Image.new("RGB", (60, 90), "white")
    out = io.BytesIO()
    if with_exif:
        exif = Image.Exif()
        exif[0x010F] = "TestCam"  # Make
        im.save(out, format="JPEG", exif=exif)
    else:
        im.save(out, format="JPEG")
    return out.getvalue()


def chat_reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": content}}]})


class FakeLLM:
    """Mock transport for the OpenAI-compatible endpoint."""

    def __init__(self, reply):
        self.reply = reply
        self.requests = []

    def __call__(self, request: httpx.Request):
        self.requests.append(request)
        if callable(self.reply):
            return self.reply(request)
        return chat_reply(self.reply if isinstance(self.reply, str) else json.dumps(self.reply, ensure_ascii=False))


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(make_settings(tmp_path)))


@pytest.fixture
def report(client):
    return client.post("/api/reports", json={"title": "2026-12 経費", "applicant": "山田 太郎", "period": "2026-12"}).json()
