"""
Фид товаров для Google Merchant Center: RSS 2.0 с атрибутами g:.

Merchant Center забирает его по расписанию и получает весь каталог сразу,
не дожидаясь, пока робот обойдёт страницы товаров.
"""

import html
import re
from dataclasses import dataclass, field
from decimal import Decimal
from xml.etree.ElementTree import Element, SubElement, register_namespace, tostring

G_NS = "http://base.google.com/ns/1.0"
register_namespace("g", G_NS)

SHOP_NAME = "Строй База"
# Ограничения Merchant Center на длину полей и число доп. фото
MAX_TITLE = 150
MAX_DESCRIPTION = 5000
MAX_ADDITIONAL_IMAGES = 10

_TAG_RE = re.compile(r"<[^>]+>")


@dataclass
class FeedProduct:
    id: int
    name: str
    slug: str
    price: Decimal
    images: list[str]
    description: str | None = None
    description_html: str | None = None
    brand: str | None = None
    # Путь разделов от корня: «Стройматериалы > Сухие смеси»
    category_path: list[str] = field(default_factory=list)
    weight_kg: Decimal | None = None


def html_to_text(value: str) -> str:
    text = html.unescape(_TAG_RE.sub(" ", value))
    return re.sub(r"\s+([.,;:!?])", r"\1", " ".join(text.split()))


def _cut(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def _absolute(site_url: str, path: str) -> str:
    """Свои фото приходят путём /media/..., фото поставщика — полной ссылкой."""
    return f"{site_url}{path}" if path.startswith("/") else path


def _g(parent: Element, tag: str, text: str) -> None:
    SubElement(parent, f"{{{G_NS}}}{tag}").text = text


def build_google_feed(products: list[FeedProduct], site_url: str) -> bytes:
    """
    Товары без фото пропускаются: Merchant Center их всё равно отклонит.

    Всё, что видно на витрине, можно заказать: со своего склада или у партнёра,
    поэтому наличие у всех in_stock. Штрихкодов у товаров нет, отсюда identifier_exists=no.
    """
    site_url = site_url.rstrip("/")
    rss = Element("rss", {"version": "2.0"})
    channel = SubElement(rss, "channel")
    SubElement(channel, "title").text = SHOP_NAME
    SubElement(channel, "link").text = site_url
    SubElement(channel, "description").text = "Стройматериалы с доставкой и подъёмом в квартиру"

    for product in products:
        if not product.images:
            continue
        link = f"{site_url}/product/{product.slug}"
        description = product.description or (
            html_to_text(product.description_html) if product.description_html else ""
        )

        item = SubElement(channel, "item")
        _g(item, "id", str(product.id))
        _g(item, "title", _cut(product.name, MAX_TITLE))
        _g(item, "description", _cut(description or product.name, MAX_DESCRIPTION))
        _g(item, "link", link)
        _g(item, "image_link", _absolute(site_url, product.images[0]))
        for image in product.images[1 : MAX_ADDITIONAL_IMAGES + 1]:
            _g(item, "additional_image_link", _absolute(site_url, image))
        _g(item, "availability", "in_stock")
        _g(item, "price", f"{product.price:.2f} RUB")
        _g(item, "condition", "new")
        if product.brand:
            _g(item, "brand", product.brand)
        _g(item, "identifier_exists", "no")
        if product.category_path:
            _g(item, "product_type", " > ".join(product.category_path))
        if product.weight_kg:
            _g(item, "shipping_weight", f"{product.weight_kg.normalize():f} kg")

    return tostring(rss, encoding="utf-8", xml_declaration=True)
