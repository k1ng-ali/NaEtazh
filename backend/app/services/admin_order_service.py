from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pricing import calc_sale_price
from app.enums.order import AllocationSourceEnum, DeliverySlotEnum, OrderEventActionEnum, OrderStatusEnum
from app.enums.product_status import ProductStatusEnum
from app.enums.role import UserRoleEnum
from app.models.order import Order, OrderAllocation, OrderEvent, OrderLine
from app.repositories.catalog_repo import CatalogRepository
from app.repositories.location_repo import LocationRepository
from app.repositories.order_repo import OrderRepository
from app.repositories.pricing_repo import PricingRepository
from app.repositories.user_repo import UserRepository
from app.schemas.admin_order import (
    AllocationOut,
    CourierOut,
    OrderDeliveryIn,
    OrderEventOut,
    OrderLineAdmin,
    OrderLineIn,
    OrderLineUpdateIn,
    OrderListOutAdmin,
    OrderOutAdmin,
    OrderRowAdmin,
    ServiceLineAdmin,
)
from app.services.checkout_service import allocate_line, catalog_slug, format_address, line_image

ZERO = Decimal("0")

S = OrderStatusEnum
# Заказ движется только вперёд, отменить можно до доставки
TRANSITIONS: dict[OrderStatusEnum, list[OrderStatusEnum]] = {
    S.new: [S.checking, S.confirmed, S.canceled],
    S.checking: [S.confirmed, S.canceled],
    S.confirmed: [S.in_delivery, S.canceled],
    S.in_delivery: [S.delivered, S.canceled],
    S.delivered: [],
    S.canceled: [],
}
FINAL_STATUSES = (S.delivered, S.canceled)
# Состав меняем, пока заказ не уехал к покупателю
EDITABLE_STATUSES = (S.new, S.checking, S.confirmed)
CENT = Decimal("0.01")

SLOT_LABELS = {
    DeliverySlotEnum.morning.value: "утро",
    DeliverySlotEnum.day.value: "день",
    DeliverySlotEnum.evening.value: "вечер",
}


def average_cost(allocations: list[OrderAllocation]) -> Decimal | None:
    """Средняя закупка единицы. Пусто без распределения или если у части нет закупки."""
    quantity = sum((allocation.quantity for allocation in allocations), ZERO)
    if quantity <= 0 or any(allocation.unit_cost is None for allocation in allocations):
        return None
    return sum((allocation.unit_cost * allocation.quantity for allocation in allocations), ZERO) / quantity


def _qty(value: Decimal) -> str:
    """2.000 → «2», 1.500 → «1.5»."""
    return f"{value.normalize():f}"


class AdminOrderService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = OrderRepository(db=db)
        self.locations = LocationRepository(db=db)
        self.users = UserRepository(db=db)
        self.pricing = PricingRepository(db=db)

    # ─── Чтение ───────────────────────────────────────────────────────────────

    async def list_orders(
        self,
        status: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> OrderListOutAdmin:
        rows, total = await self.repo.get_orders(status=status, search=search, skip=skip, limit=limit)
        buildings = await self.locations.get_buildings_with_complexes(
            list({order.building_id for order, _ in rows if order.building_id})
        )
        couriers = await self.users.get_names(
            list({order.courier_id for order, _ in rows if order.courier_id})
        )
        items = [
            OrderRowAdmin(
                id=order.id,
                status=order.status,
                created_at=order.created_at,
                customer_name=order.customer_name,
                customer_phone=order.customer_phone,
                address=format_address(order, *buildings.get(order.building_id, (None, None))),
                delivery_date=order.delivery_date,
                delivery_slot=order.delivery_slot,
                planned_date=order.planned_date,
                planned_slot=order.planned_slot,
                courier_name=couriers.get(order.courier_id),
                total=order.total,
                has_supplier_items=has_supplier,
            )
            for order, has_supplier in rows
        ]
        return OrderListOutAdmin(items=items, total=total)

    async def get_order(self, order_id: int) -> OrderOutAdmin:
        order = await self.repo.get_order(order_id)
        if order is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
        return await self._order_out(order)

    async def list_couriers(self) -> list[CourierOut]:
        return [CourierOut(id=user.id, name=user.name) for user in await self.users.get_active_couriers()]

    # ─── Действия ─────────────────────────────────────────────────────────────

    async def change_status(self, order_id: int, new_status: OrderStatusEnum, user_id: int) -> OrderOutAdmin:
        order = await self._get_order_for_update_or_404(order_id)
        await self.apply_status(order=order, new_status=new_status, user_id=user_id)
        await self.db.commit()
        await self.db.refresh(order)
        return await self._order_out(order)

    async def apply_status(
        self,
        order: Order,
        new_status: OrderStatusEnum,
        user_id: int | None,
        cash_received: Decimal | None = None,
    ) -> None:
        """Переход статуса со складом и историей. Не делает commit, им пользуется и кабинет курьера."""
        if new_status not in TRANSITIONS[OrderStatusEnum(order.status)]:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Status change not allowed")
        if new_status == S.in_delivery and order.courier_id is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Courier not assigned")

        if new_status in FINAL_STATUSES:
            # Резерв снимаем в обоих случаях, при доставке ещё и списываем со склада
            for allocation, stock in await self.repo.get_warehouse_allocations_for_update(order_id=order.id):
                stock.reserved = max(stock.reserved - allocation.quantity, ZERO)
                if new_status == S.delivered:
                    stock.quantity = max(stock.quantity - allocation.quantity, ZERO)
        if new_status == S.delivered:
            order.delivered_at = datetime.now(timezone.utc)
            order.cash_received = cash_received

        order.status = new_status.value
        comment = f"Получено наличными: {cash_received:.0f} ₽" if cash_received is not None else None
        await self.repo.add(
            OrderEvent(
                order_id=order.id,
                user_id=user_id,
                action=OrderEventActionEnum.status.value,
                status=new_status.value,
                comment=comment,
            )
        )

    async def set_delivery(self, order_id: int, data: OrderDeliveryIn, user_id: int) -> OrderOutAdmin:
        order = await self._get_order_for_update_or_404(order_id)
        if OrderStatusEnum(order.status) in FINAL_STATUSES:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Order is closed")

        courier_name = None
        if data.courier_id is not None:
            courier = await self.users.get_by_id(data.courier_id)
            if courier is None or courier.role != UserRoleEnum.courier.value or not courier.is_active:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Courier not found")
            courier_name = courier.name
        # Курьер в пути должен оставаться назначенным
        if data.courier_id is None and order.status == S.in_delivery.value:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Courier not assigned")

        order.courier_id = data.courier_id
        order.planned_date = data.planned_date
        order.planned_slot = data.planned_slot.value if data.planned_slot else None

        parts = [f"Курьер: {courier_name}" if courier_name else "Курьер не назначен"]
        if data.planned_date:
            when = f"{data.planned_date:%d.%m}"
            if order.planned_slot:
                when += f", {SLOT_LABELS[order.planned_slot]}"
            parts.append(when)
        await self.repo.add(
            OrderEvent(
                order_id=order.id,
                user_id=user_id,
                action=OrderEventActionEnum.delivery.value,
                comment=", ".join(parts),
            )
        )
        await self.db.commit()
        await self.db.refresh(order)
        return await self._order_out(order)

    async def add_line(self, order_id: int, data: OrderLineIn, user_id: int) -> OrderOutAdmin:
        """
        Менеджер добавляет товар в заказ, например по просьбе покупателя по телефону.

        Количество берётся как при оформлении: свой склад с резервом, остаток у партнёра.
        Цена — указанная менеджером, иначе по наценке заказа от закупки, иначе цена витрины.
        Тот же товар по той же цене добавляется к уже имеющейся строке. Услуги не
        пересчитываются: доставку и подъём менеджер обсуждает с покупателем.
        """
        order = await self._get_editable_order(order_id)

        product = (await self.repo.get_products([data.product_id])).get(data.product_id)
        if product is None or product.status == ProductStatusEnum.archived.value:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        unit_price = data.unit_price or product.price
        offer = (await self.pricing.get_best_offers([product.id], storefront_only=True)).get(product.id)

        # Распределяем только добавленное количество, отдельной строкой-черновиком
        added = OrderLine(
            order_id=order.id,
            product_id=product.id,
            name=product.name,
            unit=product.unit,
            quantity=data.quantity,
            unit_price=unit_price,
            total=(unit_price * data.quantity).quantize(CENT),
        )
        await self.repo.add(added)
        allocations = await allocate_line(self.repo, order_line=added, offer=offer)
        if data.unit_price is None and order.markup_percent is not None:
            cost = average_cost(allocations)
            if cost is not None:
                unit_price = calc_sale_price(cost, order.markup_percent, ZERO)
                added.unit_price = unit_price
                added.total = (unit_price * data.quantity).quantize(CENT)

        line = next(
            (
                line
                for line in await self.repo.get_lines(order_id=order.id)
                if line.id != added.id and line.product_id == product.id and line.unit_price == unit_price
            ),
            None,
        )
        if line is not None:
            await self.repo.merge_line(target=line, source=added)

        order.goods_total += added.total
        order.total += added.total
        await self.repo.add(
            OrderEvent(
                order_id=order.id,
                user_id=user_id,
                action=OrderEventActionEnum.line_added.value,
                comment=f"{product.name}: {data.quantity.normalize():f} {product.unit} × {unit_price:.0f} ₽",
            )
        )
        await self.db.commit()
        await self.db.refresh(order)
        return await self._order_out(order)

    async def update_line(
        self, order_id: int, line_id: int, data: OrderLineUpdateIn, user_id: int
    ) -> OrderOutAdmin:
        """
        Менеджер меняет количество или цену строки.

        Добавленное количество распределяется как при оформлении, убранное возвращается:
        сначала то, что брали у партнёра, потом резерв своего склада. Без новой цены при
        наценке заказа цена пересчитывается по закупке, иначе остаётся прежней.
        """
        order = await self._get_editable_order(order_id)
        line = await self._get_line_for_update_or_404(order=order, line_id=line_id)
        old_quantity, old_price, old_total = line.quantity, line.unit_price, line.total

        if data.quantity > line.quantity:
            offer = (await self.pricing.get_best_offers([line.product_id], storefront_only=True)).get(
                line.product_id
            )
            draft = OrderLine(
                order_id=order.id,
                product_id=line.product_id,
                name=line.name,
                unit=line.unit,
                quantity=data.quantity - line.quantity,
                unit_price=line.unit_price,
                total=ZERO,
            )
            await self.repo.add(draft)
            await allocate_line(self.repo, order_line=draft, offer=offer)
            await self.repo.merge_line(target=line, source=draft)
        elif data.quantity < line.quantity:
            await self._release(line=line, quantity=line.quantity - data.quantity)
            line.quantity = data.quantity

        if data.unit_price is not None:
            line.unit_price = data.unit_price
        elif order.markup_percent is not None and line.quantity != old_quantity:
            costs = await self._line_costs([line])
            if costs.get(line.id) is not None:
                line.unit_price = calc_sale_price(costs[line.id], order.markup_percent, ZERO)
        line.total = (line.unit_price * line.quantity).quantize(CENT)
        if line.quantity == old_quantity and line.unit_price == old_price:
            return await self._order_out(order)

        order.goods_total += line.total - old_total
        order.total += line.total - old_total
        parts = [f"{line.name}: {_qty(old_quantity)}"]
        if line.quantity != old_quantity:
            parts.append(f" → {_qty(line.quantity)}")
        parts.append(f" {line.unit} × {old_price:.0f} ₽")
        if line.unit_price != old_price:
            parts.append(f" → {line.unit_price:.0f} ₽")
        await self.repo.add(
            OrderEvent(
                order_id=order.id,
                user_id=user_id,
                action=OrderEventActionEnum.line_changed.value,
                comment="".join(parts),
            )
        )
        await self.db.commit()
        await self.db.refresh(order)
        return await self._order_out(order)

    async def remove_line(self, order_id: int, line_id: int, user_id: int) -> OrderOutAdmin:
        """Менеджер убирает товар: резерв склада снимается. Последний товар не убрать, заказ отменяют."""
        order = await self._get_editable_order(order_id)
        line = await self._get_line_for_update_or_404(order=order, line_id=line_id)
        if len(await self.repo.get_lines(order_id=order.id)) <= 1:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Order must have lines")

        await self._release(line=line, quantity=line.quantity)
        order.goods_total -= line.total
        order.total -= line.total
        comment = f"{line.name}: {_qty(line.quantity)} {line.unit} × {line.unit_price:.0f} ₽"
        await self.repo.delete(line)
        await self.repo.add(
            OrderEvent(
                order_id=order.id,
                user_id=user_id,
                action=OrderEventActionEnum.line_removed.value,
                comment=comment,
            )
        )
        await self.db.commit()
        await self.db.refresh(order)
        return await self._order_out(order)

    async def set_markup(self, order_id: int, markup_percent: Decimal | None, user_id: int) -> OrderOutAdmin:
        """
        Своя наценка заказа: цена каждого товара — закупка плюс наценка, вверх до рубля.

        Закупка строки — средняя по её распределению. У строки без закупки цена не меняется.
        Без наценки товары возвращаются к текущим ценам витрины. Договорные цены строк
        тоже пересчитываются: наценка задаёт цены всего заказа. Услуги не меняются.
        """
        order = await self._get_editable_order(order_id)
        lines = await self.repo.get_lines(order_id=order.id)

        if markup_percent is None:
            products = await self.repo.get_products(list({line.product_id for line in lines}))
            prices = {
                line.id: products[line.product_id].price for line in lines if line.product_id in products
            }
        else:
            prices = {
                line_id: calc_sale_price(cost, markup_percent, ZERO)
                for line_id, cost in (await self._line_costs(lines)).items()
                if cost is not None
            }
        for line in lines:
            if line.id in prices:
                line.unit_price = prices[line.id]
                line.total = (line.unit_price * line.quantity).quantize(CENT)

        old_goods = order.goods_total
        goods_total = sum((line.total for line in lines), ZERO)
        order.total += goods_total - order.goods_total
        order.goods_total = goods_total
        order.markup_percent = markup_percent

        if markup_percent is None:
            comment = f"Наценка снята, цены витрины. Товары: {old_goods:.0f} → {goods_total:.0f} ₽"
        else:
            comment = f"{_qty(markup_percent)}% к закупке. Товары: {old_goods:.0f} → {goods_total:.0f} ₽"
            skipped = len(lines) - len(prices)
            if skipped:
                comment += f". Без закупки, цена прежняя: {skipped} поз."
        await self.repo.add(
            OrderEvent(
                order_id=order.id,
                user_id=user_id,
                action=OrderEventActionEnum.markup.value,
                comment=comment,
            )
        )
        await self.db.commit()
        await self.db.refresh(order)
        return await self._order_out(order)

    async def set_service_cost(self, order_id: int, service_id: int, cost: Decimal | None) -> OrderOutAdmin:
        service = await self.repo.get_service(service_id)
        if service is None or service.order_id != order_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found")
        service.cost = cost
        await self.db.commit()
        return await self.get_order(order_id)

    async def add_problem(self, order: Order, user_id: int, comment: str) -> None:
        """Проблема в доставке попадает в историю заказа. Не делает commit."""
        await self.repo.add(
            OrderEvent(
                order_id=order.id,
                user_id=user_id,
                action=OrderEventActionEnum.problem.value,
                comment=comment,
            )
        )

    # ─── Хелперы ──────────────────────────────────────────────────────────────

    async def _get_order_for_update_or_404(self, order_id: int) -> Order:
        order = await self.repo.get_order_for_update(order_id)
        if order is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
        return order

    async def _get_editable_order(self, order_id: int) -> Order:
        order = await self._get_order_for_update_or_404(order_id)
        if OrderStatusEnum(order.status) not in EDITABLE_STATUSES:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Order can not be changed")
        return order

    async def _get_line_for_update_or_404(self, order: Order, line_id: int) -> OrderLine:
        line = await self.repo.get_line_for_update(line_id)
        if line is None or line.order_id != order.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order line not found")
        return line

    async def _release(self, line: OrderLine, quantity: Decimal) -> None:
        """
        Возвращает часть распределения строки. Не делает commit.

        Сначала то, что брали у партнёра: свой склад выгоднее. Резерв склада снимается.
        """
        rows = await self.repo.get_line_allocations_for_update(line)
        rows.sort(key=lambda row: (row[0].source_type == AllocationSourceEnum.warehouse.value, -row[0].id))
        remaining = quantity
        for allocation, stock in rows:
            if remaining <= 0:
                break
            take = min(allocation.quantity, remaining)
            if stock is not None:
                stock.reserved = max(stock.reserved - take, ZERO)
            allocation.quantity -= take
            remaining -= take
            if allocation.quantity <= 0:
                await self.repo.delete(allocation)
        await self.db.flush()

    async def _line_costs(self, lines: list[OrderLine]) -> dict[int, Decimal | None]:
        """Средняя закупка единицы каждой строки. Пусто, если закупка известна не у всего количества."""
        by_line: dict[int, list[OrderAllocation]] = {}
        for allocation, *_ in await self.repo.get_allocations(line_ids=[line.id for line in lines]):
            by_line.setdefault(allocation.order_line_id, []).append(allocation)
        return {line.id: average_cost(by_line.get(line.id, [])) for line in lines}

    async def _order_out(self, order: Order) -> OrderOutAdmin:
        buildings = await self.locations.get_buildings_with_complexes(
            [order.building_id] if order.building_id else []
        )
        building, complex_ = buildings.get(order.building_id, (None, None))
        lines = await self.repo.get_lines(order_id=order.id)
        products = await self.repo.get_products(list({line.product_id for line in lines}))
        partner_pictures = await CatalogRepository(db=self.db).get_partner_pictures(
            [pid for pid, product in products.items() if not product.images]
        )
        services = await self.repo.get_services(order_id=order.id)
        allocations = await self.repo.get_allocations(line_ids=[line.id for line in lines])
        events = await self.repo.get_events(order_id=order.id)
        couriers = await self.users.get_names([order.courier_id] if order.courier_id else [])

        by_line: dict[int, list[AllocationOut]] = {}
        goods_cost, complete = ZERO, True
        for allocation, warehouse_name, supplier_name, offer_url in allocations:
            is_warehouse = allocation.source_type == AllocationSourceEnum.warehouse.value
            by_line.setdefault(allocation.order_line_id, []).append(
                AllocationOut(
                    source_type=allocation.source_type,
                    source_name=(warehouse_name if is_warehouse else supplier_name) or "Источник удалён",
                    source_url=None if is_warehouse else offer_url,
                    quantity=allocation.quantity,
                    unit_cost=allocation.unit_cost,
                )
            )
            if allocation.unit_cost is None:
                complete = False
            else:
                goods_cost += allocation.unit_cost * allocation.quantity

        services_cost = ZERO
        for service in services:
            if service.cost is None:
                complete = False
            else:
                services_cost += service.cost
        goods_cost = goods_cost.quantize(Decimal("0.01"))

        return OrderOutAdmin(
            id=order.id,
            public_token=order.public_token,
            status=order.status,
            next_statuses=TRANSITIONS[OrderStatusEnum(order.status)],
            created_at=order.created_at,
            updated_at=order.updated_at,
            customer_name=order.customer_name,
            customer_phone=order.customer_phone,
            contact_channel=order.contact_channel,
            missing_item_policy=order.missing_item_policy,
            address=format_address(order, building, complex_),
            entrance=order.entrance,
            floor=order.floor,
            apartment=order.apartment,
            lifting_type=order.lifting_type,
            delivery_date=order.delivery_date,
            delivery_slot=order.delivery_slot,
            planned_date=order.planned_date,
            planned_slot=order.planned_slot,
            courier_id=order.courier_id,
            courier_name=couriers.get(order.courier_id),
            cash_received=order.cash_received,
            delivered_at=order.delivered_at,
            comment=order.comment,
            source_code=order.source_code,
            lines=[
                OrderLineAdmin(
                    id=line.id,
                    product_id=line.product_id,
                    name=line.name,
                    image=line_image(products.get(line.product_id), partner_pictures),
                    product_slug=catalog_slug(products.get(line.product_id)),
                    unit=line.unit,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    total=line.total,
                    allocations=by_line.get(line.id, []),
                )
                for line in lines
            ],
            services=[ServiceLineAdmin.model_validate(service, from_attributes=True) for service in services],
            markup_percent=order.markup_percent,
            goods_total=order.goods_total,
            services_total=order.services_total,
            total=order.total,
            events=[
                OrderEventOut(
                    action=event.action,
                    status=event.status,
                    comment=event.comment,
                    user_name=user_name,
                    created_at=event.created_at,
                )
                for event, user_name in events
            ],
            goods_cost=goods_cost,
            services_cost=services_cost,
            profit=order.total - goods_cost - services_cost,
            profit_complete=complete,
        )
