import type { LiftingType } from '~/features/cart/types'
import type { ContactChannel, DeliverySlot, MissingItemPolicy, OrderStatus } from '~/features/checkout/types'

export interface OrderRow {
  id: number
  status: OrderStatus
  created_at: string
  customer_name: string
  customer_phone: string
  address: string
  delivery_date: string | null
  delivery_slot: DeliverySlot | null
  planned_date: string | null
  planned_slot: DeliverySlot | null
  courier_name: string | null
  total: string
  has_supplier_items: boolean
}

export interface OrderRowList {
  items: OrderRow[]
  total: number
}

export interface OrderFilters {
  status?: OrderStatus
  search?: string
  skip?: number
  limit?: number
}

export interface Allocation {
  source_type: 'warehouse' | 'supplier'
  source_name: string
  source_url: string | null
  quantity: string
  unit_cost: string | null
}

export interface OrderLineAdmin {
  id: number
  product_id: number
  name: string
  // Своё фото или фото поставщика по ссылке
  image: string | null
  // Пусто, если товар снят с витрины
  product_slug: string | null
  unit: string
  quantity: string
  unit_price: string
  total: string
  allocations: Allocation[]
}

export interface ServiceLineAdmin {
  id: number
  type: 'delivery' | 'lifting'
  name: string
  price: string
  // Только у владельца
  cost?: string | null
}

export type OrderEventAction =
  | 'created'
  | 'status'
  | 'delivery'
  | 'problem'
  | 'line_added'
  | 'line_changed'
  | 'line_removed'
  | 'markup'

export interface OrderEvent {
  action: OrderEventAction
  status: OrderStatus | null
  comment: string | null
  user_name: string | null
  created_at: string
}

export interface Courier {
  id: number
  name: string
}

export interface OrderLinePayload {
  product_id: number
  quantity: string
  // Пусто: текущая цена товара
  unit_price: string | null
}

export interface OrderLineUpdatePayload {
  quantity: string
  // Пусто: цена не меняется, а при наценке заказа пересчитывается по закупке
  unit_price: string | null
}

export interface DeliveryPayload {
  courier_id: number | null
  planned_date: string | null
  planned_slot: DeliverySlot | null
}

// Заказ для менеджера. Владелец получает тот же заказ с деньгами: OrderMoney
export interface OrderAdmin {
  id: number
  public_token: string
  status: OrderStatus
  next_statuses: OrderStatus[]
  created_at: string
  updated_at: string
  customer_name: string
  customer_phone: string
  contact_channel: ContactChannel | null
  missing_item_policy: MissingItemPolicy | null
  address: string
  entrance: string | null
  floor: string | null
  apartment: string | null
  lifting_type: LiftingType
  delivery_date: string | null
  delivery_slot: DeliverySlot | null
  planned_date: string | null
  planned_slot: DeliverySlot | null
  courier_id: number | null
  courier_name: string | null
  cash_received: string | null
  delivered_at: string | null
  comment: string | null
  source_code: string | null
  lines: OrderLineAdmin[]
  services: ServiceLineAdmin[]
  // Своя наценка заказа к закупке, %. Пусто: цены витрины
  markup_percent: string | null
  goods_total: string
  services_total: string
  total: string
  events: OrderEvent[]
}

export interface OrderMoney extends OrderAdmin {
  goods_cost: string
  services_cost: string
  profit: string
  profit_complete: boolean
}
