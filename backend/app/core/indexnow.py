"""
IndexNow: сообщаем Яндексу (и через него Bing и другим участникам протокола) об изменённых
страницах витрины, чтобы новые товары и цены попадали в поиск за часы, а не за недели.

Файл с ключом отдаёт фронтенд по адресу /indexnow-key.txt, ключ берётся из INDEXNOW_KEY.
"""

import logging
from urllib.parse import quote, urlsplit

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

ENDPOINT = "https://yandex.com/indexnow"
KEY_PATH = "/indexnow-key.txt"
# Ограничение протокола на один запрос
MAX_URLS = 10_000
TIMEOUT_S = 20


def is_enabled() -> bool:
    """Без ключа и на локальной машине ничего не отправляем."""
    host = urlsplit(settings.SITE_URL).hostname or ""
    return bool(settings.INDEXNOW_KEY) and host not in {"localhost", "127.0.0.1"}


def product_path(slug: str) -> str:
    return f"/product/{quote(slug)}"


def service_path(slug: str) -> str:
    return f"/services/{quote(slug)}"


def build_payloads(paths: list[str]) -> list[dict]:
    """Запросы к IndexNow: адреса без повторов, не больше MAX_URLS в одном запросе."""
    site = settings.SITE_URL.rstrip("/")
    urls = list(dict.fromkeys(path if path.startswith("http") else site + path for path in paths))
    return [
        {
            "host": urlsplit(site).hostname,
            "key": settings.INDEXNOW_KEY,
            "keyLocation": site + KEY_PATH,
            "urlList": urls[start : start + MAX_URLS],
        }
        for start in range(0, len(urls), MAX_URLS)
    ]


async def submit_urls(paths: list[str]) -> int:
    """
    Отправляет адреса страниц, возвращает, сколько принято.

    Ошибка не должна ломать сохранение товара или импорт, поэтому только пишем в лог.
    """
    if not paths or not is_enabled():
        return 0
    sent = 0
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            for payload in build_payloads(paths):
                response = await client.post(ENDPOINT, json=payload)
                response.raise_for_status()
                sent += len(payload["urlList"])
    except httpx.HTTPStatusError as exc:
        logger.warning("IndexNow отклонил адреса: %s %s", exc.response.status_code, exc.response.text[:200])
    except httpx.HTTPError as exc:
        logger.warning("IndexNow недоступен: %s", type(exc).__name__)
    return sent
