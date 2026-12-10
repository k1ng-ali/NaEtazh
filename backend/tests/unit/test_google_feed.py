from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from xml.etree.ElementTree import fromstring

import pytest

from app.core.config import settings
from app.core.google_feed import G_NS, FeedProduct, build_google_feed, html_to_text
from app.services.catalog_service import CatalogService


def g(item, tag):
    return item.findtext(f"{{{G_NS}}}{tag}")


def make_feed_product(**overrides):
    values = {
        "id": 7,
        "name": "Ротбанд 30 кг",
        "slug": "rotband-30",
        "price": Decimal("430.00"),
        "images": ["/media/products/a.webp", "https://partner.example/b.jpg"],
    }
    return FeedProduct(**{**values, **overrides})


def test_feed_item_has_required_fields():
    xml = build_google_feed(
        [
            make_feed_product(
                brand="Knauf",
                category_path=["Смеси строительные", "Штукатурки"],
                weight_kg=Decimal("30.000"),
                description_html="<p>Гипсовая штукатурка&nbsp;для стен .</p>",
            )
        ],
        site_url="https://stroybaza97.ru/",
    )

    (item,) = fromstring(xml).findall("channel/item")
    assert g(item, "id") == "7"
    assert g(item, "title") == "Ротбанд 30 кг"
    assert g(item, "link") == "https://stroybaza97.ru/product/rotband-30"
    assert g(item, "image_link") == "https://stroybaza97.ru/media/products/a.webp"
    assert g(item, "additional_image_link") == "https://partner.example/b.jpg"
    assert g(item, "price") == "430.00 RUB"
    assert g(item, "availability") == "in_stock"
    assert g(item, "condition") == "new"
    assert g(item, "brand") == "Knauf"
    assert g(item, "identifier_exists") == "no"
    assert g(item, "product_type") == "Смеси строительные > Штукатурки"
    assert g(item, "shipping_weight") == "30 kg"
    assert g(item, "description") == "Гипсовая штукатурка для стен."


def test_feed_skips_products_without_photo_and_falls_back_to_name():
    xml = build_google_feed(
        [make_feed_product(id=1, images=[]), make_feed_product(id=2)],
        site_url="https://stroybaza97.ru",
    )

    (item,) = fromstring(xml).findall("channel/item")
    assert g(item, "id") == "2"
    assert g(item, "description") == "Ротбанд 30 кг"
    assert g(item, "brand") is None


def test_html_to_text_drops_tags_and_entities():
    assert (
        html_to_text("<ul><li>Вес: 30 кг</li><li>Цвет &laquo;белый&raquo;</li></ul>")
        == "Вес: 30 кг Цвет «белый»"
    )


@pytest.mark.asyncio
async def test_service_builds_category_path_and_partner_photo(monkeypatch):
    monkeypatch.setattr(settings, "SITE_URL", "https://stroybaza97.ru")
    service = CatalogService(db=AsyncMock())
    service.repo.get_active_categories = AsyncMock(
        return_value=[
            SimpleNamespace(id=1, parent_id=None, name="Смеси"),
            SimpleNamespace(id=2, parent_id=1, name="Штукатурки"),
        ]
    )
    product = SimpleNamespace(
        id=5,
        category_id=2,
        sku="SKU-5",
        name="Ротбанд",
        slug="rotband",
        description=None,
        description_html=None,
        unit="мешок",
        price=Decimal("430.00"),
        weight_kg=None,
        length_mm=None,
        images=[],
        attributes={"Бренд": "Knauf"},
    )
    service.repo.get_all_published_products = AsyncMock(return_value=[product])
    service.repo.get_partner_pictures = AsyncMock(return_value={5: "https://partner.example/r.jpg"})

    (item,) = fromstring(await service.google_feed()).findall("channel/item")

    assert g(item, "product_type") == "Смеси > Штукатурки"
    assert g(item, "image_link") == "https://partner.example/r.jpg"
    assert g(item, "brand") == "Knauf"
