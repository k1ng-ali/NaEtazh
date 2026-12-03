"""
Разбор страницы товара на сайте партнёра: полное описание и характеристики.

В выгрузке описание в одну фразу и почти нет характеристик, полные данные есть только на
странице товара. Характеристики там размечены schema.org (itemprop name/value), описание лежит
в блоке itemprop="description".

Описание пересобирается заново по белому списку тегов без атрибутов: ссылки, картинки, фреймы
и скрипты партнёра на витрину не попадают, результат можно выводить как HTML.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from html import escape
from html.parser import HTMLParser

from app.core.yml_feed import clean_name

# Теги описания и во что они превращаются. Заголовки опускаем на уровень ниже: h2 у страницы свой
_TAG_MAP = {
    "p": "p",
    "h1": "h3",
    "h2": "h3",
    "h3": "h3",
    "h4": "h4",
    "h5": "h4",
    "h6": "h4",
    "ul": "ul",
    "ol": "ol",
    "li": "li",
    "b": "strong",
    "strong": "strong",
    "i": "em",
    "em": "em",
    "br": "br",
    "table": "table",
    "thead": "thead",
    "tbody": "tbody",
    "tr": "tr",
    "th": "th",
    "td": "td",
}
_VOID_TAGS = {"br", "img", "hr", "input", "meta", "link", "source", "wbr", "area", "col", "embed"}
# Содержимое этих тегов выбрасываем целиком
_DROP_TAGS = {
    "script",
    "style",
    "iframe",
    "noscript",
    "video",
    "audio",
    "object",
    "form",
    "button",
    "svg",
    "select",
}
_BLOCK_TAGS = {"p", "h3", "h4", "ul", "ol", "li", "table", "thead", "tbody", "tr", "th", "td"}
# Пустые после чистки элементы не нужны. br и ячейки таблицы оставляем
_DROP_IF_EMPTY = {"p", "h3", "h4", "ul", "ol", "li", "strong", "em", "table", "thead", "tbody", "tr"}

_SITE_RE = re.compile(r"\b(?:www\.)?famarket\.ru\b|\bfamarket\b", re.IGNORECASE)
MAX_DESCRIPTION_CHARS = 20_000
MAX_ATTRIBUTES = 40
MAX_ATTRIBUTE_CHARS = 250

_WEIGHT_KEY_RE = re.compile(r"^вес\b.*\(кг\)$", re.IGNORECASE)
_LENGTH_KEY_RE = re.compile(r"^длина\b.*\(мм\)$", re.IGNORECASE)
# Длиннее — скорее рулон или бухта, у них «длина» не мешает поднять товар в лифте
MAX_RIGID_LENGTH_MM = 6000


@dataclass
class Node:
    tag: str
    children: list["Node | str"] = field(default_factory=list)
    # Текст внутри ссылок: пункт списка из одной ссылки партнёра выбрасываем
    link_text: int = 0


@dataclass
class PartnerDetails:
    description_html: str | None
    attributes: dict[str, str]
    weight_kg: Decimal | None = None
    length_mm: int | None = None


def _clean_text(value: str) -> str:
    return clean_name(_SITE_RE.sub(" ", value))


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        # Характеристики: таблица itemprop="additionalProperty", берём первую
        self.specs: list[tuple[str, str]] = []
        self._specs_done = False
        self._table_depth = 0
        self._capture: str | None = None
        self._capture_tag: str | None = None
        self._capture_depth = 0
        self._buffer: list[str] = []
        self._pending_name: str | None = None

        # Описание: первый div itemprop="description"
        self.description: Node | None = None
        self._desc_done = False
        self._div_depth = 0
        self._stack: list[Node] = []
        self._drop_depth = 0
        self._link_depth = 0

    # ─── Разбор ───────────────────────────────────────────────────────────────

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        itemprop = dict(attrs).get("itemprop")
        self._specs_start(tag, itemprop)
        self._desc_start(tag, itemprop)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        self._specs_end(tag)
        self._desc_end(tag)

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._buffer.append(data)
        if self._stack and not self._drop_depth:
            self._stack[-1].children.append(data)
            if self._link_depth:
                for node in self._stack:
                    if node.tag == "li":
                        node.link_text += len(data.strip())

    # ─── Характеристики ───────────────────────────────────────────────────────

    def _specs_start(self, tag: str, itemprop: str | None) -> None:
        if self._specs_done:
            return
        if tag == "table":
            if self._table_depth or itemprop == "additionalProperty":
                self._table_depth += 1
            return
        if not self._table_depth:
            return
        if self._capture:
            if tag == self._capture_tag:
                self._capture_depth += 1
        elif itemprop in ("name", "value"):
            self._capture, self._capture_tag, self._capture_depth = itemprop, tag, 1
            self._buffer = []

    def _specs_end(self, tag: str) -> None:
        if self._specs_done or not self._table_depth:
            return
        if self._capture and tag == self._capture_tag:
            self._capture_depth -= 1
            if not self._capture_depth:
                text = " ".join("".join(self._buffer).split())
                if self._capture == "name":
                    self._pending_name = text
                elif self._pending_name:
                    self.specs.append((self._pending_name, text))
                    self._pending_name = None
                self._capture = self._capture_tag = None
        if tag == "table":
            self._table_depth -= 1
            if not self._table_depth:
                self._specs_done = True

    # ─── Описание ─────────────────────────────────────────────────────────────

    def _desc_start(self, tag: str, itemprop: str | None) -> None:
        if self._desc_done:
            return
        if not self._stack:
            if tag == "div" and itemprop == "description":
                self.description = Node("root")
                self._stack = [self.description]
                self._div_depth = 1
            return
        if tag == "div":
            self._div_depth += 1
        if self._drop_depth:
            if tag in _DROP_TAGS:
                self._drop_depth += 1
            return
        if tag in _DROP_TAGS:
            self._drop_depth = 1
            return
        if tag == "a":
            self._link_depth += 1
            return
        mapped = _TAG_MAP.get(tag)
        if mapped is None:
            # div, span, font и прочее разворачиваем, но абзацы не склеиваем
            if tag == "div":
                self._stack[-1].children.append(Node("br"))
            return
        node = Node(mapped)
        self._stack[-1].children.append(node)
        if mapped != "br":
            self._stack.append(node)

    def _desc_end(self, tag: str) -> None:
        if self._desc_done or not self._stack:
            return
        if tag == "div":
            self._div_depth -= 1
            if not self._div_depth:
                self._stack = []
                self._desc_done = True
            return
        if self._drop_depth:
            if tag in _DROP_TAGS:
                self._drop_depth -= 1
            return
        if tag == "a":
            self._link_depth = max(self._link_depth - 1, 0)
            return
        mapped = _TAG_MAP.get(tag)
        if mapped is None or mapped == "br":
            return
        # Закрываем до ближайшего такого же элемента: в разметке бывают незакрытые теги
        for index in range(len(self._stack) - 1, 0, -1):
            if self._stack[index].tag == mapped:
                del self._stack[index:]
                break


# ─── Сборка HTML ──────────────────────────────────────────────────────────────


def _text_length(node: Node | str) -> int:
    if isinstance(node, str):
        return len(node.strip())
    return sum(_text_length(child) for child in node.children)


def _prune(node: Node) -> Node | None:
    children: list[Node | str] = []
    for child in node.children:
        if isinstance(child, str):
            children.append(child)
        elif (pruned := _prune(child)) is not None:
            children.append(pruned)
    node.children = children
    if node.tag == "li" and node.link_text and node.link_text >= _text_length(node):
        return None
    if node.tag in _DROP_IF_EMPTY and not _text_length(node):
        return None
    return node


def _render(node: Node | str) -> str:
    if isinstance(node, str):
        return escape(_clean_text_keep_edges(node), quote=False)
    if node.tag == "br":
        return "<br>"
    inner = "".join(_render(child) for child in node.children)
    if node.tag == "root":
        return inner
    if node.tag in _BLOCK_TAGS:
        inner = inner.strip()
        inner = re.sub(r"^(?:<br>\s*)+|(?:\s*<br>)+$", "", inner)
    return f"<{node.tag}>{inner}</{node.tag}>"


def _clean_text_keep_edges(value: str) -> str:
    """Чистит текст, сохраняя пробел по краям: он отделяет слово от соседнего тега."""
    cleaned = _clean_text(value)
    if not cleaned:
        return " " if value and value[0].isspace() else ""
    lead = " " if value[:1].isspace() else ""
    tail = " " if value[-1:].isspace() else ""
    return f"{lead}{cleaned}{tail}"


def build_description(root: Node | None) -> str | None:
    if root is None or _prune(root) is None:
        return None
    # Голый текст без абзацев оборачиваем, чтобы вёрстка не зависела от разметки партнёра
    blocks: list[Node | str] = []
    loose: Node | None = None
    for child in root.children:
        if isinstance(child, Node) and child.tag in _BLOCK_TAGS:
            loose = None
            blocks.append(child)
        else:
            if loose is None:
                loose = Node("p")
                blocks.append(loose)
            loose.children.append(child)
    root.children = blocks
    if _prune(root) is None:
        return None
    html = re.sub(r"\s+", " ", _render(root)).strip()
    html = re.sub(r"\s*(</?(?:p|h3|h4|ul|ol|li|table|thead|tbody|tr|th|td)>)\s*", r"\1", html)
    # После вырезанного имени партнёра остаётся пробел перед знаком препинания
    html = re.sub(r"\s+([.,;:!?])", r"\1", html)
    if not html or len(html) > MAX_DESCRIPTION_CHARS:
        return None
    return html


def sanitize_html(content: str) -> str | None:
    """Пропускает HTML через тот же белый список, что и описание партнёра."""
    parser = _PageParser()
    parser.feed(f'<div itemprop="description">{content}</div>')
    parser.close()
    return build_description(parser.description)


# ─── Характеристики ───────────────────────────────────────────────────────────


def _number(value: str) -> Decimal | None:
    try:
        number = Decimal(value.replace(",", ".").replace(" ", "").replace("\xa0", ""))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number > 0 else None


def build_details(specs: list[tuple[str, str]], description_html: str | None) -> PartnerDetails:
    details = PartnerDetails(description_html=description_html, attributes={})
    for raw_name, raw_value in specs:
        name = _clean_text(raw_name).rstrip(":").strip()[:MAX_ATTRIBUTE_CHARS]
        value = _clean_text(raw_value)[:MAX_ATTRIBUTE_CHARS]
        if not name or not value or name in details.attributes:
            continue
        # Вес и длину страница товара показывает из своих полей, в характеристиках они не нужны
        if _WEIGHT_KEY_RE.match(name):
            if (weight := _number(value)) is not None:
                details.weight_kg = weight.quantize(Decimal("0.001"))
            continue
        if _LENGTH_KEY_RE.match(name):
            length = _number(value)
            if length is not None and length <= MAX_RIGID_LENGTH_MM:
                details.length_mm = int(length)
                continue
        if len(details.attributes) < MAX_ATTRIBUTES:
            details.attributes[name] = value
    return details


def parse_partner_page(html: str) -> PartnerDetails:
    parser = _PageParser()
    parser.feed(html)
    parser.close()
    return build_details(parser.specs, build_description(parser.description))


def decode_page(content: bytes, content_type: str | None) -> str:
    """Сайт партнёра отдаёт windows-1251, но кодировку берём из заголовка или meta."""
    match = re.search(r"charset=([\w-]+)", content_type or "", re.IGNORECASE)
    charset = match.group(1) if match else None
    if charset is None:
        meta = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", content[:4096], re.IGNORECASE)
        charset = meta.group(1).decode("ascii") if meta else "utf-8"
    try:
        return content.decode(charset, errors="replace")
    except LookupError:
        return content.decode("utf-8", errors="replace")
