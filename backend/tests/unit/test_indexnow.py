from app.core import indexnow
from app.core.config import settings


def test_build_payloads_makes_absolute_unique_urls(monkeypatch):
    monkeypatch.setattr(settings, "SITE_URL", "https://stroybaza97.ru/")
    monkeypatch.setattr(settings, "INDEXNOW_KEY", "abc123")

    payloads = indexnow.build_payloads(
        [indexnow.product_path("cement-m500"), "/product/cement-m500", "https://stroybaza97.ru/catalog"]
    )

    assert payloads == [
        {
            "host": "stroybaza97.ru",
            "key": "abc123",
            "keyLocation": "https://stroybaza97.ru/indexnow-key.txt",
            "urlList": ["https://stroybaza97.ru/product/cement-m500", "https://stroybaza97.ru/catalog"],
        }
    ]


def test_build_payloads_splits_by_protocol_limit(monkeypatch):
    monkeypatch.setattr(settings, "SITE_URL", "https://stroybaza97.ru")
    monkeypatch.setattr(settings, "INDEXNOW_KEY", "abc123")

    payloads = indexnow.build_payloads([f"/product/p{i}" for i in range(indexnow.MAX_URLS + 5)])

    assert [len(payload["urlList"]) for payload in payloads] == [indexnow.MAX_URLS, 5]


def test_disabled_without_key_or_on_localhost(monkeypatch):
    monkeypatch.setattr(settings, "SITE_URL", "https://stroybaza97.ru")
    monkeypatch.setattr(settings, "INDEXNOW_KEY", "")
    assert not indexnow.is_enabled()

    monkeypatch.setattr(settings, "INDEXNOW_KEY", "abc123")
    assert indexnow.is_enabled()

    monkeypatch.setattr(settings, "SITE_URL", "http://localhost:3000")
    assert not indexnow.is_enabled()


async def test_submit_does_nothing_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "INDEXNOW_KEY", "")
    assert await indexnow.submit_urls(["/product/x"]) == 0
