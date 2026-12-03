<script setup lang="ts">
import type { Spec } from '../specs'

defineProps<{
  specs: Spec[]
}>()
</script>

<template>
  <section id="specs" class="specs card" aria-labelledby="product-specs">
    <h2 id="product-specs" class="specs__title">Характеристики</h2>
    <dl class="specs__list">
      <div v-for="spec in specs" :key="spec.name" class="specs__row" :class="{ 'specs__row--chips': spec.chips.length }">
        <dt>{{ spec.name }}</dt>
        <dd>
          <ul v-if="spec.chips.length" class="specs__chips">
            <li v-for="chip in spec.chips" :key="chip">{{ chip }}</li>
          </ul>
          <template v-else>{{ spec.value }}</template>
        </dd>
      </div>
    </dl>
  </section>
</template>

<style scoped lang="scss">
.specs {
  display: flex;
  flex-direction: column;
  gap: 4px;
  scroll-margin-top: 96px;

  &__title {
    margin-bottom: 8px;
    font-size: 20px;
    font-weight: 700;
  }

  &__list {
    margin: 0;
  }

  &__row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr);
    gap: 16px;
    padding: 10px 0;
    border-bottom: 1px solid var(--color-line);

    &:last-child {
      border-bottom: 0;
    }

    dt {
      color: var(--color-text-muted);
    }

    dd {
      margin: 0;
      font-weight: 500;
      overflow-wrap: anywhere;
    }

    // Длинное перечисление уходит под название, чтобы плашкам хватило ширины
    &--chips {
      grid-template-columns: minmax(0, 1fr);
      gap: 8px;
    }
  }

  &__chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin: 0;
    padding: 0;
    list-style: none;

    li {
      padding: 4px 10px;
      border-radius: 999px;
      background: var(--color-bg);
      font-size: 14px;
      font-weight: 500;
    }
  }
}
</style>
