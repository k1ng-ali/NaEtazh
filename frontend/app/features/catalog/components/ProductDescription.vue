<script setup lang="ts">
import { computed, ref } from 'vue'
import { htmlToText } from '../specs'

const props = defineProps<{
  // Своё описание менеджера, простой текст
  text: string | null
  // Описание партнёра: HTML очищен на сервере по белому списку тегов
  html: string | null
}>()

// Длинное описание сворачиваем, но весь текст остаётся в разметке страницы для поисковиков
const COLLAPSE_AFTER_CHARS = 900

const expanded = ref(false)
const length = computed(() => (props.text ? props.text.length : htmlToText(props.html ?? '').length))
const collapsible = computed(() => length.value > COLLAPSE_AFTER_CHARS)
</script>

<template>
  <section class="description card" aria-labelledby="product-description">
    <h2 id="product-description" class="description__title">Описание</h2>
    <div
      id="product-description-body"
      class="description__body"
      :class="{ 'is-collapsed': collapsible && !expanded }"
    >
      <p v-if="text" class="description__text">{{ text }}</p>
      <!-- v-html безопасен: HTML прошёл белый список тегов на сервере -->
      <div v-else-if="html" class="description__html" v-html="html" />
    </div>
    <button
      v-if="collapsible"
      class="description__more"
      type="button"
      aria-controls="product-description-body"
      :aria-expanded="expanded"
      @click="expanded = !expanded"
    >
      {{ expanded ? 'Свернуть' : 'Читать полностью' }}
    </button>
  </section>
</template>

<style scoped lang="scss">
.description {
  display: flex;
  flex-direction: column;
  gap: 12px;

  &__title {
    font-size: 20px;
    font-weight: 700;
  }

  &__body {
    position: relative;
    max-width: 72ch;
    line-height: 1.55;

    &.is-collapsed {
      max-height: 320px;
      overflow: hidden;

      &::after {
        content: '';
        position: absolute;
        inset: auto 0 0;
        height: 96px;
        background: linear-gradient(to bottom, transparent, var(--color-surface));
        pointer-events: none;
      }
    }
  }

  &__text {
    white-space: pre-line;
  }

  &__more {
    align-self: flex-start;
    min-height: var(--tap-size);
    padding: 0;
    border: 0;
    background: none;
    font-weight: 600;
    text-decoration: underline;
    text-underline-offset: 3px;
    cursor: pointer;
  }

  // Разметка пришла с сервера, scoped-стили до неё не дотягиваются без :deep
  &__html {
    :deep(p) {
      margin: 0 0 12px;
    }

    :deep(h3),
    :deep(h4) {
      margin: 20px 0 8px;
      font-size: 17px;
      font-weight: 700;
      line-height: 1.3;
    }

    :deep(h4) {
      font-size: 16px;
    }

    :deep(ul),
    :deep(ol) {
      margin: 0 0 12px;
      padding-left: 22px;
    }

    :deep(li) {
      margin-bottom: 6px;
      padding-left: 2px;
    }

    :deep(ul li::marker) {
      color: var(--color-text-muted);
    }

    :deep(strong) {
      font-weight: 600;
    }

    :deep(table) {
      display: block;
      max-width: 100%;
      margin: 0 0 12px;
      overflow-x: auto;
      border-collapse: collapse;
      font-size: 15px;
    }

    :deep(th),
    :deep(td) {
      padding: 8px 12px;
      border: 1px solid var(--color-line);
      text-align: left;
      vertical-align: top;
    }

    :deep(th) {
      background: var(--color-bg);
      font-weight: 600;
    }

    :deep(> :first-child) {
      margin-top: 0;
    }

    :deep(> :last-child) {
      margin-bottom: 0;
    }
  }
}
</style>
