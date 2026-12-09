<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { formatPrice } from '~/shared/lib/format'
import type { OrderLineAdmin } from '../types'

// Своя наценка заказа к закупке. Сохраняет страница заказа
const props = defineProps<{
  lines: OrderLineAdmin[]
  markupPercent: string | null
  goodsTotal: string
  isSaving: boolean
}>()

const emit = defineEmits<{
  // null: снять наценку и вернуть цены витрины
  (e: 'save', markupPercent: string | null): void
}>()

const percent = ref('')
watch(
  () => props.markupPercent,
  (value) => {
    percent.value = value === null ? '' : String(Number(value))
  },
  { immediate: true },
)

const toNumber = (value: string) => Number(value.replace(',', '.'))
const isValid = computed(() => /^\d+([.,]\d{1,2})?$/.test(percent.value.trim()) && toNumber(percent.value) <= 1000)

// Средняя закупка единицы строки. Пусто, если закупка известна не у всего количества
function averageCost(line: OrderLineAdmin): number | null {
  const quantity = line.allocations.reduce((sum, item) => sum + Number(item.quantity), 0)
  if (quantity <= 0 || line.allocations.some((item) => item.unit_cost === null)) return null
  return line.allocations.reduce((sum, item) => sum + Number(item.unit_cost) * Number(item.quantity), 0) / quantity
}

// Тот же расчёт, что на сервере: закупка плюс наценка, вверх до рубля
const preview = computed(() => {
  if (!isValid.value) return null
  const markup = toNumber(percent.value)
  let total = 0
  let skipped = 0
  for (const line of props.lines) {
    const cost = averageCost(line)
    if (cost === null) {
      skipped += 1
      total += Number(line.total)
      continue
    }
    // Округление до копеек убирает хвосты float перед ceil: 400 × 1.1 = 440.00000000000006
    const price = Math.ceil(Math.round(cost * (1 + markup / 100) * 100) / 100)
    total += Math.round(price * Number(line.quantity) * 100) / 100
  }
  return { total, skipped }
})

function submit() {
  if (isValid.value) emit('save', percent.value.trim().replace(',', '.'))
}
</script>

<template>
  <section class="a-card markup">
    <div class="markup__head">
      <h2 class="a-subtitle">Наценка на заказ</h2>
      <span v-if="markupPercent !== null" class="a-badge a-badge--success">{{ Number(markupPercent) }}% к закупке</span>
      <span v-else class="a-muted">цены витрины</span>
    </div>

    <form class="markup__form" @submit.prevent="submit">
      <label class="a-field markup__field">
        <span class="a-field__label">Наценка к закупке, %</span>
        <input v-model="percent" class="a-input" inputmode="decimal" placeholder="Например, 10" required pattern="\d+([.,]\d{1,2})?">
      </label>
      <button class="a-btn" type="submit" :disabled="isSaving || !isValid">
        {{ isSaving ? 'Пересчитываем…' : 'Пересчитать цены' }}
      </button>
      <button
        v-if="markupPercent !== null"
        class="a-btn a-btn--ghost"
        type="button"
        :disabled="isSaving"
        @click="emit('save', null)"
      >
        Вернуть цены витрины
      </button>
    </form>

    <p v-if="preview" class="a-muted">
      Товары: {{ formatPrice(goodsTotal) }} → {{ formatPrice(preview.total) }}
      <template v-if="preview.skipped">. У {{ preview.skipped }} поз. нет закупки, их цена не изменится</template>
    </p>
    <p class="a-field__hint">
      Цена каждого товара — средняя закупка плюс наценка, вверх до рубля. Договорные цены тоже пересчитаются.
      Доставка и подъём не меняются. Покупатель сразу увидит новые цены по своей ссылке.
    </p>
  </section>
</template>

<style scoped lang="scss">
.markup {
  p {
    margin: 0;
  }

  &__head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  &__form {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: 8px;
  }

  &__field {
    flex: 1 1 160px;
    max-width: 220px;
  }
}
</style>
