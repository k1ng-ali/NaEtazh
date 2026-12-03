<script setup lang="ts">
defineProps<{
  // Очищенный на сервере HTML со страницы товара у партнёра
  html: string | null
  // Своё описание менеджера: если есть, покупатель видит его, а не описание партнёра
  hasOwnDescription: boolean
  canRefresh: boolean
  isBusy: boolean
}>()

const emit = defineEmits<{
  (e: 'refresh'): void
  (e: 'remove'): void
}>()
</script>

<template>
  <section class="a-card partner">
    <h2 class="a-subtitle">Описание с сайта партнёра</h2>
    <p v-if="html && hasOwnDescription" class="a-muted partner__note">
      Покупатель видит ваше описание из формы, это скрыто.
    </p>
    <!-- v-html безопасен: HTML прошёл белый список тегов на сервере -->
    <div v-if="html" class="partner__preview" v-html="html" />
    <p v-else class="a-muted">
      {{ canRefresh ? 'Ещё не загружено. Импорт заберёт его сам в течение нескольких часов.' : 'Товар не привязан к странице партнёра.' }}
    </p>
    <div class="partner__actions">
      <button
        v-if="canRefresh"
        class="a-btn a-btn--ghost a-btn--small"
        type="button"
        :disabled="isBusy"
        @click="emit('refresh')"
      >
        {{ isBusy ? 'Загружаем…' : 'Обновить с сайта партнёра' }}
      </button>
      <button
        v-if="html"
        class="a-btn a-btn--ghost a-btn--small"
        type="button"
        :disabled="isBusy"
        @click="emit('remove')"
      >
        Убрать
      </button>
    </div>
    <p v-if="canRefresh" class="a-muted partner__note">
      Обновление заменит описание и характеристики данными со страницы. Ваши характеристики, которых там нет, останутся.
    </p>
  </section>
</template>

<style scoped lang="scss">
.partner {
  &__preview {
    max-height: 320px;
    overflow-y: auto;
    padding: 12px;
    border: 1px solid var(--color-line);
    border-radius: 8px;
    font-size: 14px;
    line-height: 1.5;

    :deep(p),
    :deep(ul),
    :deep(ol) {
      margin: 0 0 8px;
    }

    :deep(ul),
    :deep(ol) {
      padding-left: 20px;
    }

    :deep(h3),
    :deep(h4) {
      margin: 12px 0 6px;
      font-size: 15px;
    }
  }

  &__actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  &__note {
    font-size: 13px;
  }
}
</style>
