<script setup lang="ts">
import { computed, reactive } from 'vue'
import { formatPrice } from '~/shared/lib/format'
import type { OrderLineAdmin, OrderLineUpdatePayload } from '../types'

// Правка строки заказа: количество и цена. Сохраняет и убирает товар страница заказа
const props = defineProps<{
  line: OrderLineAdmin
  isSaving: boolean
  // У заказа своя наценка: без новой цены она пересчитается по закупке
  hasMarkup: boolean
}>()

const emit = defineEmits<{
  (e: 'save', payload: OrderLineUpdatePayload): void
  (e: 'remove'): void
  (e: 'cancel'): void
}>()

const toNumber = (value: string) => Number(value.replace(',', '.'))
const form = reactive({
  quantity: String(Number(props.line.quantity)),
  unit_price: String(Number(props.line.unit_price)),
})

const isPriceChanged = computed(() => toNumber(form.unit_price) !== Number(props.line.unit_price))
const isQuantityChanged = computed(() => toNumber(form.quantity) !== Number(props.line.quantity))
const total = computed(() => {
  const quantity = toNumber(form.quantity)
  const price = toNumber(form.unit_price)
  return quantity > 0 && price > 0 ? quantity * price : null
})

function submit() {
  emit('save', {
    quantity: form.quantity.replace(',', '.'),
    unit_price: isPriceChanged.value ? form.unit_price.replace(',', '.') : null,
  })
}
</script>

<template>
  <form class="edit-line" @submit.prevent="submit">
    <div class="a-grid a-grid--2">
      <label class="a-field">
        <span class="a-field__label">Количество, {{ line.unit }}</span>
        <input v-model="form.quantity" class="a-input" inputmode="decimal" required pattern="\d+([.,]\d{1,3})?">
      </label>
      <label class="a-field">
        <span class="a-field__label">Цена за {{ line.unit }}, ₽</span>
        <input v-model="form.unit_price" class="a-input" inputmode="decimal" required pattern="\d+([.,]\d{1,2})?">
      </label>
    </div>

    <p v-if="total !== null" class="a-muted">
      Строка на {{ formatPrice(total) }}, было {{ formatPrice(line.total) }}
    </p>
    <p v-if="hasMarkup && isQuantityChanged && !isPriceChanged" class="a-field__hint">
      Цена пересчитается по наценке заказа от закупки добавленного количества.
    </p>
    <p class="a-field__hint">Доставка и подъём не пересчитываются, их обсудите с покупателем.</p>

    <div class="edit-line__actions">
      <button class="a-btn" type="submit" :disabled="isSaving || (!isPriceChanged && !isQuantityChanged)">
        {{ isSaving ? 'Сохраняем…' : 'Сохранить' }}
      </button>
      <button class="a-btn a-btn--ghost" type="button" @click="emit('cancel')">Отмена</button>
      <button class="a-btn a-btn--danger edit-line__remove" type="button" :disabled="isSaving" @click="emit('remove')">
        Убрать из заказа
      </button>
    </div>
  </form>
</template>

<style scoped lang="scss">
.edit-line {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 8px;

  p {
    margin: 0;
  }

  &__actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  &__remove {
    margin-left: auto;
  }
}
</style>
