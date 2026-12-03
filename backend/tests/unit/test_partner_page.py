from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx

from app.core.partner_page import PartnerDetails, decode_page, parse_partner_page, sanitize_html
from app.services import partner_catalog_service as module
from app.services.partner_catalog_service import PartnerCatalogService, apply_details, page_url

SPECS = (
    '<table class="vendorenabled" itemprop="additionalProperty" itemscope>'
    '<tr><td><b itemprop="name">Толщина (мм)</b>: </td><td><span itemprop="value">12,5</span></td></tr>'
    '<tr><td><b itemprop="name">Бренд</b>: </td>'
    '<td><a href="/brand/knauf.html"><span itemprop="value">Кнауф (Knauf)</span></a></td></tr>'
    '<tr><td><b itemprop="name">Длина (мм)</b>: </td><td><span itemprop="value">2500</span></td></tr>'
    '<tr><td><b itemprop="name">Вес (кг)</b>: </td><td><span itemprop="value">26,5</span></td></tr>'
    '<tr><td><b itemprop="name">Поставщик</b>: </td><td><span itemprop="value">Фамаркет</span></td></tr>'
    "</table>"
)

PAGE = f"""
<html><head><meta charset="windows-1251"><title>Лист</title></head><body>
<h1 itemprop="name">Лист влагостойкий</h1>
<div class="tab-pane" id="desc">
  <div itemprop="description">
    <ul><li><a href="/page/certificates.html">Сертификаты</a></li></ul>
    <p>Лист для <b>влажных</b> помещений. Купить в <a href="https://famarket.ru/">магазине</a> Фамаркет.</p>
    <h2 style="color:red" onclick="alert(1)">Применение</h2>
    <ul><li>стены;</li><li>потолки</li></ul>
    <script>alert(1)</script>
    <iframe src="https://famarket.ru/cert.pdf"></iframe>
    <img src="/x.jpg" onerror="alert(1)">
    <div><span>Текст без абзаца</span></div>
  </div>
</div>
<div id="setting">{SPECS}</div>
<div>{SPECS}</div>
</body></html>
"""


def test_parse_page_takes_specs_and_clean_description():
    details = parse_partner_page(PAGE)

    assert details.attributes == {"Толщина (мм)": "12,5", "Бренд": "Кнауф (Knauf)"}
    assert details.weight_kg == Decimal("26.500")
    assert details.length_mm == 2500
    assert details.description_html == (
        "<p>Лист для <strong>влажных</strong> помещений. Купить в магазине.</p>"
        "<h3>Применение</h3>"
        "<ul><li>стены;</li><li>потолки</li></ul>"
        "<p>Текст без абзаца</p>"
    )


def test_long_length_stays_a_spec():
    page = PAGE.replace(">2500<", ">10000<")

    details = parse_partner_page(page)

    assert details.length_mm is None
    assert details.attributes["Длина (мм)"] == "10000"


def test_page_without_details():
    details = parse_partner_page("<html><body><p>Нет товара</p></body></html>")

    assert details == PartnerDetails(description_html=None, attributes={})


def test_sanitize_html_drops_attributes_and_scripts():
    html = sanitize_html(
        '<p class="x" onclick="y">Текст <a href="javascript:1">ссылка</a></p><script>z</script>'
    )

    assert html == "<p>Текст ссылка</p>"
    assert sanitize_html("<p> </p>") is None


def test_decode_page_uses_header_then_meta():
    content = "<meta charset=windows-1251>Гипс".encode("cp1251")

    assert decode_page(content, None).endswith("Гипс")
    assert decode_page("Гипс".encode(), "text/html; charset=utf-8") == "Гипс"


def test_page_url_keeps_supplier_site_and_drops_query():
    feed = "https://famarket.ru/yml/"

    assert page_url("https://famarket.ru/id/a-1.html?option=5", feed) == "https://famarket.ru/id/a-1.html"
    assert page_url("https://www.famarket.ru/id/a-1.html", feed) == "https://www.famarket.ru/id/a-1.html"
    assert page_url("https://evil.example/id/a-1.html", feed) is None
    assert page_url("file:///etc/passwd", feed) is None
    assert page_url(None, feed) is None


def make_product(**values):
    defaults = dict(description_html=None, attributes={}, weight_kg=None, length_mm=None)
    return SimpleNamespace(**{**defaults, **values})


DETAILS = PartnerDetails(
    description_html="<p>Новое</p>",
    attributes={"Бренд": "Кнауф (Knauf)", "Цвет": "Зелёный"},
    weight_kg=Decimal("26"),
    length_mm=2500,
)


def test_import_fills_only_empty_fields():
    product = make_product(
        description_html="<p>Своё</p>", attributes={"Бренд": "Knauf"}, weight_kg=Decimal("25")
    )

    apply_details(product, DETAILS, overwrite=False)

    assert product.description_html == "<p>Своё</p>"
    assert product.attributes == {"Бренд": "Knauf", "Цвет": "Зелёный"}
    assert product.weight_kg == Decimal("25")
    assert product.length_mm == 2500


def test_manual_refresh_overwrites_but_keeps_own_specs():
    product = make_product(
        description_html="<p>Старое</p>", attributes={"Бренд": "Knauf", "Своё": "да"}, weight_kg=Decimal("25")
    )

    apply_details(product, DETAILS, overwrite=True)

    assert product.description_html == "<p>Новое</p>"
    assert product.attributes == {"Бренд": "Кнауф (Knauf)", "Своё": "да", "Цвет": "Зелёный"}
    assert product.weight_kg == Decimal("26")


async def test_fill_missing_details_marks_parsed_and_gone_pages(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/id/gone.html":
            return httpx.Response(404)
        if request.url.path == "/id/broken.html":
            return httpx.Response(503)
        assert not request.url.query
        return httpx.Response(200, content=PAGE.encode("cp1251"), headers={"content-type": "text/html"})

    monkeypatch.setattr(module, "DETAILS_PAUSE_S", 0)
    monkeypatch.setattr(
        PartnerCatalogService,
        "_page_client",
        staticmethod(lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))),
    )
    feed = "https://famarket.ru/yml/"
    offers = [
        SimpleNamespace(url=f"https://famarket.ru/id/{name}.html?option=1", details_fetched_at=None)
        for name in ("ok", "gone", "broken")
    ]
    products = [make_product() for _ in offers]
    service = PartnerCatalogService(db=AsyncMock())
    service.repo = SimpleNamespace(
        get_offers_without_details=AsyncMock(
            return_value=[(offer, product, feed) for offer, product in zip(offers, products)]
        )
    )

    saved, failed = await service.fill_missing_details(limit=10)

    assert (saved, failed) == (1, 1)
    assert products[0].attributes == {"Толщина (мм)": "12,5", "Бренд": "Кнауф (Knauf)"}
    assert products[0].weight_kg == Decimal("26.500")
    assert isinstance(offers[0].details_fetched_at, datetime)
    # Страницы нет — больше не ходим, сбой сети — попробуем в следующий раз
    assert isinstance(offers[1].details_fetched_at, datetime)
    assert offers[2].details_fetched_at is None
