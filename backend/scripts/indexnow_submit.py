"""
Отправляет в IndexNow все адреса из sitemap.xml сайта. Нужен один раз после подключения
IndexNow или после крупных изменений витрины, дальше изменения отправляются сами.

Запуск: python -m scripts.indexnow_submit
"""

import asyncio
import sys

import httpx
from defusedxml.ElementTree import fromstring

from app.core.config import settings
from app.core.indexnow import is_enabled, submit_urls

SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


async def main() -> int:
    if not is_enabled():
        print("IndexNow выключен: задайте INDEXNOW_KEY и адрес сайта в SITE_URL", file=sys.stderr)
        return 1
    sitemap_url = settings.SITE_URL.rstrip("/") + "/sitemap.xml"
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.get(sitemap_url)
        response.raise_for_status()
    urls = [loc.text.strip() for loc in fromstring(response.content).iter(f"{SITEMAP_NS}loc") if loc.text]
    sent = await submit_urls(urls)
    print(f"IndexNow: отправлено {sent} из {len(urls)}")
    return 0 if sent == len(urls) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
