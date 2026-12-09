from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.enums.order import OrderStatusEnum
from app.schemas.admin_order import OrderLineIn, OrderLineUpdateIn
from app.services.admin_order_service import AdminOrderService


def make_service(order_status: str, allocations=()):
    service = AdminOrderService(db=AsyncMock())
    order = SimpleNamespace(id=1, status=order_status, courier_id=5, total=Decimal("100"))
    service.repo.get_order_for_update = AsyncMock(return_value=order)
    service.repo.get_warehouse_allocations_for_update = AsyncMock(return_value=list(allocations))
    service.repo.add = AsyncMock()
    service._order_out = AsyncMock(return_value="out")
    return service, order


async def test_change_status_rejects_skipping_steps():
    service, _ = make_service(OrderStatusEnum.new.value)

    with pytest.raises(HTTPException) as exc:
        await service.change_status(order_id=1, new_status=OrderStatusEnum.delivered, user_id=1)

    assert exc.value.status_code == 409


async def test_cancel_releases_reserve():
    stock = SimpleNamespace(quantity=Decimal("12"), reserved=Decimal("12"))
    allocation = SimpleNamespace(quantity=Decimal("10"))
    service, order = make_service(OrderStatusEnum.confirmed.value, [(allocation, stock)])

    await service.change_status(order_id=1, new_status=OrderStatusEnum.canceled, user_id=1)

    assert order.status == "canceled"
    assert stock.reserved == Decimal("2")
    assert stock.quantity == Decimal("12")


async def test_delivered_writes_off_stock():
    stock = SimpleNamespace(quantity=Decimal("12"), reserved=Decimal("10"))
    allocation = SimpleNamespace(quantity=Decimal("10"))
    service, _ = make_service(OrderStatusEnum.in_delivery.value, [(allocation, stock)])

    await service.change_status(order_id=1, new_status=OrderStatusEnum.delivered, user_id=1)

    assert stock.reserved == Decimal("0")
    assert stock.quantity == Decimal("2")


async def test_in_delivery_requires_courier():
    service, order = make_service(OrderStatusEnum.confirmed.value)
    order.courier_id = None

    with pytest.raises(HTTPException) as exc:
        await service.change_status(order_id=1, new_status=OrderStatusEnum.in_delivery, user_id=1)

    assert exc.value.detail == "Courier not assigned"


async def test_delivered_records_cash_and_event():
    service, order = make_service(OrderStatusEnum.in_delivery.value)

    await service.apply_status(
        order=order, new_status=OrderStatusEnum.delivered, user_id=5, cash_received=Decimal("90")
    )

    assert order.cash_received == Decimal("90")
    assert order.delivered_at is not None
    event = service.repo.add.await_args.args[0]
    assert (event.action, event.status, event.user_id) == ("status", "delivered", 5)


def make_line_service(order_status: str, lines=(), product_status: str = "published"):
    service = AdminOrderService(db=AsyncMock())
    order = SimpleNamespace(
        id=1, status=order_status, goods_total=Decimal("1000"), total=Decimal("1300"), markup_percent=None
    )
    product = SimpleNamespace(
        id=5, name="Ротбанд 30 кг", unit="мешок", price=Decimal("516"), status=product_status
    )
    service.repo.get_order_for_update = AsyncMock(return_value=order)
    service.repo.get_products = AsyncMock(return_value={5: product})
    service.repo.get_lines = AsyncMock(return_value=list(lines))
    service.repo.get_stock_items_for_update = AsyncMock(return_value=[])
    service.repo.merge_line = AsyncMock()
    service.repo.add = AsyncMock()
    service.pricing.get_best_offers = AsyncMock(
        return_value={5: SimpleNamespace(id=7, quantity=Decimal("100"), price=Decimal("430"))}
    )
    service._order_out = AsyncMock(return_value="out")
    return service, order


def added(service, cls_name: str):
    return [
        call.args[0] for call in service.repo.add.await_args_list if type(call.args[0]).__name__ == cls_name
    ]


async def test_add_line_allocates_and_updates_totals():
    service, order = make_line_service(OrderStatusEnum.confirmed.value)

    await service.add_line(order_id=1, data=OrderLineIn(product_id=5, quantity=Decimal("2")), user_id=3)

    (line,) = added(service, "OrderLine")
    assert line.unit_price == Decimal("516")
    assert line.total == Decimal("1032.00")
    (allocation,) = added(service, "OrderAllocation")
    assert (allocation.source_type, allocation.quantity, allocation.unit_cost) == (
        "supplier",
        Decimal("2"),
        Decimal("430"),
    )
    assert order.goods_total == Decimal("2032.00")
    assert order.total == Decimal("2332.00")
    (event,) = added(service, "OrderEvent")
    assert event.action == "line_added"
    assert event.comment == "Ротбанд 30 кг: 2 мешок × 516 ₽"
    service.repo.merge_line.assert_not_awaited()


async def test_add_line_merges_same_product_and_price():
    existing = SimpleNamespace(id=9, product_id=5, unit_price=Decimal("516.00"))
    service, _ = make_line_service(OrderStatusEnum.new.value, lines=[existing])

    await service.add_line(order_id=1, data=OrderLineIn(product_id=5, quantity=Decimal("1")), user_id=3)

    service.repo.merge_line.assert_awaited_once()
    assert service.repo.merge_line.await_args.kwargs["target"] is existing


async def test_add_line_with_agreed_price_is_separate_line():
    existing = SimpleNamespace(id=9, product_id=5, unit_price=Decimal("516"))
    service, order = make_line_service(OrderStatusEnum.new.value, lines=[existing])

    await service.add_line(
        order_id=1,
        data=OrderLineIn(product_id=5, quantity=Decimal("1"), unit_price=Decimal("490")),
        user_id=3,
    )

    service.repo.merge_line.assert_not_awaited()
    assert order.goods_total == Decimal("1490.00")


async def test_add_line_rejected_after_dispatch():
    service, _ = make_line_service(OrderStatusEnum.in_delivery.value)

    with pytest.raises(HTTPException) as exc:
        await service.add_line(order_id=1, data=OrderLineIn(product_id=5, quantity=Decimal("1")), user_id=3)

    assert exc.value.status_code == 409


async def test_add_line_rejects_archived_product():
    service, _ = make_line_service(OrderStatusEnum.new.value, product_status="archived")

    with pytest.raises(HTTPException) as exc:
        await service.add_line(order_id=1, data=OrderLineIn(product_id=5, quantity=Decimal("1")), user_id=3)

    assert exc.value.status_code == 404


async def test_add_line_without_enough_stock_is_409():
    service, order = make_line_service(OrderStatusEnum.new.value)

    with pytest.raises(HTTPException) as exc:
        await service.add_line(order_id=1, data=OrderLineIn(product_id=5, quantity=Decimal("500")), user_id=3)

    assert exc.value.status_code == 409
    assert order.total == Decimal("1300")


async def test_add_line_with_order_markup_prices_by_cost():
    service, order = make_line_service(OrderStatusEnum.new.value)
    order.markup_percent = Decimal("10")

    await service.add_line(order_id=1, data=OrderLineIn(product_id=5, quantity=Decimal("2")), user_id=3)

    (line,) = added(service, "OrderLine")
    # 430 + 10% = 473
    assert (line.unit_price, line.total) == (Decimal("473"), Decimal("946.00"))
    assert order.goods_total == Decimal("1946.00")


# ─── Правка и удаление строки, наценка ────────────────────────────────────────


def alloc(id_, source, quantity, unit_cost, warehouse_id=None):
    return SimpleNamespace(
        id=id_,
        order_line_id=9,
        source_type=source,
        warehouse_id=warehouse_id,
        quantity=Decimal(quantity),
        unit_cost=None if unit_cost is None else Decimal(unit_cost),
    )


def make_edit_service(order_status="confirmed", rows=(), lines=None, markup=None):
    service = AdminOrderService(db=AsyncMock())
    order = SimpleNamespace(
        id=1, status=order_status, goods_total=Decimal("2000"), total=Decimal("2300"), markup_percent=markup
    )
    line = SimpleNamespace(
        id=9,
        order_id=1,
        product_id=5,
        name="Ротбанд 30 кг",
        unit="мешок",
        quantity=Decimal("4"),
        unit_price=Decimal("500"),
        total=Decimal("2000"),
    )
    service.repo.get_order_for_update = AsyncMock(return_value=order)
    service.repo.get_line_for_update = AsyncMock(return_value=line)
    service.repo.get_line_allocations_for_update = AsyncMock(return_value=list(rows))
    service.repo.get_lines = AsyncMock(return_value=lines if lines is not None else [line])
    service.repo.get_allocations = AsyncMock(return_value=[(a, None, None, None) for a, _ in rows])
    service.repo.get_stock_items_for_update = AsyncMock(return_value=[])
    service.repo.merge_line = AsyncMock()
    service.repo.add = AsyncMock()
    service.repo.delete = AsyncMock()
    service.pricing.get_best_offers = AsyncMock(
        return_value={5: SimpleNamespace(id=7, quantity=Decimal("100"), price=Decimal("430"))}
    )
    service._order_out = AsyncMock(return_value="out")
    return service, order, line


async def test_decrease_quantity_returns_partner_first_then_warehouse():
    stock = SimpleNamespace(reserved=Decimal("3"))
    warehouse = alloc(1, "warehouse", "3", "400", warehouse_id=2)
    supplier = alloc(2, "supplier", "1", "430")
    service, order, line = make_edit_service(rows=[(warehouse, stock), (supplier, None)])

    await service.update_line(order_id=1, line_id=9, data=OrderLineUpdateIn(quantity=Decimal("2")), user_id=3)

    assert line.quantity == Decimal("2")
    assert line.total == Decimal("1000.00")
    service.repo.delete.assert_awaited_once_with(supplier)
    assert warehouse.quantity == Decimal("2")
    assert stock.reserved == Decimal("2")
    assert (order.goods_total, order.total) == (Decimal("1000.00"), Decimal("1300.00"))
    (event,) = added(service, "OrderEvent")
    assert (event.action, event.comment) == ("line_changed", "Ротбанд 30 кг: 4 → 2 мешок × 500 ₽")


async def test_increase_quantity_allocates_only_added():
    service, order, line = make_edit_service()

    await service.update_line(order_id=1, line_id=9, data=OrderLineUpdateIn(quantity=Decimal("6")), user_id=3)

    (draft,) = added(service, "OrderLine")
    assert draft.quantity == Decimal("2")
    (allocation,) = added(service, "OrderAllocation")
    assert allocation.quantity == Decimal("2")
    service.repo.merge_line.assert_awaited_once()


async def test_change_price_only_updates_totals():
    service, order, line = make_edit_service()

    await service.update_line(
        order_id=1,
        line_id=9,
        data=OrderLineUpdateIn(quantity=Decimal("4"), unit_price=Decimal("450")),
        user_id=3,
    )

    assert line.total == Decimal("1800.00")
    assert order.total == Decimal("2100.00")
    (event,) = added(service, "OrderEvent")
    assert event.comment == "Ротбанд 30 кг: 4 мешок × 500 ₽ → 450 ₽"


async def test_remove_last_line_is_409():
    service, _, _ = make_edit_service()

    with pytest.raises(HTTPException) as exc:
        await service.remove_line(order_id=1, line_id=9, user_id=3)

    assert exc.value.status_code == 409


async def test_remove_line_releases_reserve_and_totals():
    stock = SimpleNamespace(reserved=Decimal("10"))
    warehouse = alloc(1, "warehouse", "4", "400", warehouse_id=2)
    service, order, line = make_edit_service(rows=[(warehouse, stock)])
    service.repo.get_lines = AsyncMock(return_value=[line, SimpleNamespace(id=10)])

    await service.remove_line(order_id=1, line_id=9, user_id=3)

    assert stock.reserved == Decimal("6")
    assert (order.goods_total, order.total) == (Decimal("0"), Decimal("300"))
    assert service.repo.delete.await_args_list[-1].args[0] is line


async def test_edit_line_of_other_order_is_404():
    service, _, line = make_edit_service()
    line.order_id = 2

    with pytest.raises(HTTPException) as exc:
        await service.remove_line(order_id=1, line_id=9, user_id=3)

    assert exc.value.status_code == 404


async def test_markup_reprices_lines_by_average_cost():
    # 2 по 400 со склада и 2 по 430 у партнёра: средняя 415, +10% = 456.5 → 457
    rows = [
        (alloc(1, "warehouse", "2", "400", warehouse_id=2), None),
        (alloc(2, "supplier", "2", "430"), None),
    ]
    service, order, line = make_edit_service(rows=rows)

    await service.set_markup(order_id=1, markup_percent=Decimal("10"), user_id=3)

    assert line.unit_price == Decimal("457")
    assert line.total == Decimal("1828.00")
    assert (order.goods_total, order.total, order.markup_percent) == (
        Decimal("1828.00"),
        Decimal("2128.00"),
        Decimal("10"),
    )
    (event,) = added(service, "OrderEvent")
    assert (event.action, event.comment) == ("markup", "10% к закупке. Товары: 2000 → 1828 ₽")


async def test_markup_keeps_price_without_cost():
    rows = [(alloc(1, "warehouse", "4", None, warehouse_id=2), None)]
    service, order, line = make_edit_service(rows=rows)

    await service.set_markup(order_id=1, markup_percent=Decimal("10"), user_id=3)

    assert line.unit_price == Decimal("500")
    (event,) = added(service, "OrderEvent")
    assert event.comment.endswith("Без закупки, цена прежняя: 1 поз.")


async def test_clear_markup_returns_storefront_prices():
    service, order, line = make_edit_service(markup=Decimal("10"))
    service.repo.get_products = AsyncMock(return_value={5: SimpleNamespace(price=Decimal("516"))})

    await service.set_markup(order_id=1, markup_percent=None, user_id=3)

    assert line.unit_price == Decimal("516")
    assert order.markup_percent is None
    assert order.total == Decimal("2364.00")


async def test_markup_rejected_after_dispatch():
    service, _, _ = make_edit_service(order_status="in_delivery")

    with pytest.raises(HTTPException) as exc:
        await service.set_markup(order_id=1, markup_percent=Decimal("10"), user_id=3)

    assert exc.value.status_code == 409


def test_line_image_prefers_own_photo_then_partner():
    from app.services.checkout_service import line_image

    own = SimpleNamespace(id=1, images=["/media/products/own.webp"])
    partner = SimpleNamespace(id=2, images=[])
    pictures = {2: "https://partner.example/2.jpg"}

    assert line_image(own, pictures) == "/media/products/own.webp"
    assert line_image(partner, pictures) == "https://partner.example/2.jpg"
    assert line_image(None, pictures) is None


def test_catalog_slug_only_for_published_products():
    from app.services.checkout_service import catalog_slug

    assert catalog_slug(SimpleNamespace(slug="rotband-30", status="published")) == "rotband-30"
    assert catalog_slug(SimpleNamespace(slug="old", status="archived")) is None
    assert catalog_slug(None) is None
