<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useCartStore } from '~/features/cart/store'
import { useAddToCart } from '~/features/cart/useAddToCart'
import CatalogSearch from '~/features/catalog/components/CatalogSearch.vue'
import ProductCard from '~/features/catalog/components/ProductCard.vue'
import { useCatalogApi } from '~/features/catalog/api'
import type { Product } from '~/features/catalog/types'
import { useMediaUrl } from '~/shared/lib/media'
import { useAbsoluteUrl, useJsonLd, useSeo } from '~/shared/lib/seo'

const PAGE_SIZE = 48

const route = useRoute()
const api = useCatalogApi()
const cart = useCartStore()
const addToCart = useAddToCart()
const mediaUrl = useMediaUrl()

const queryValue = (value: unknown) => (typeof value === 'string' && value ? value : undefined)
const category = computed(() => queryValue(route.query.category))
const search = computed(() => queryValue(route.query.search))

const { data: categories } = await useAsyncData('catalog-categories', () => api.listCategories())
const current = computed(() => categories.value?.find((item) => item.slug === category.value) ?? null)
// В разделе показываем его подразделы, в подразделе — соседние
const section = computed(() => {
  if (!current.value) return null
  const parentId = current.value.parent_id
  return parentId === null ? current.value : (categories.value?.find((item) => item.id === parentId) ?? null)
})
const subcategories = computed(() =>
  section.value ? (categories.value?.filter((item) => item.parent_id === section.value?.id) ?? []) : [],
)
const title = computed(() => (search.value ? `Поиск: ${search.value}` : (current.value?.name ?? 'Каталог')))

const { data, error } = await useAsyncData(
  'catalog-products',
  () => api.listProducts({ category: category.value, search: search.value, limit: PAGE_SIZE }),
  { watch: [category, search] },
)

// Следующие страницы догружаются кнопкой и сбрасываются при смене раздела или поиска
const more = ref<Product[]>([])
const isLoadingMore = ref(false)
const moreError = ref(false)
watch(data, () => {
  more.value = []
  moreError.value = false
})
const items = computed(() => [...(data.value?.items ?? []), ...more.value])
const hasMore = computed(() => items.value.length < (data.value?.total ?? 0))

async function loadMore() {
  isLoadingMore.value = true
  moreError.value = false
  try {
    const page = await api.listProducts({
      category: category.value,
      search: search.value,
      skip: items.value.length,
      limit: PAGE_SIZE,
    })
    more.value.push(...page.items)
  } catch {
    moreError.value = true
  } finally {
    isLoadingMore.value = false
  }
}

// Корзина есть только в браузере: до монтирования показываем как пустую, чтобы не спорить с SSR
const isMounted = ref(false)
onMounted(() => {
  isMounted.value = true
})

const absolute = useAbsoluteUrl()
const canonicalPath = computed(() => (current.value ? `/catalog?category=${current.value.slug}` : '/catalog'))
const sectionNames = computed(() =>
  (current.value ? subcategories.value.filter((item) => item.id !== current.value?.id) : (categories.value ?? []).filter((item) => item.parent_id === null))
    .slice(0, 6)
    .map((item) => item.name.toLowerCase()),
)

useSeo({
  title: () =>
    current.value
      ? `${current.value.name} — купить в Москве с доставкой | Строй База`
      : 'Каталог строительных материалов с доставкой по Москве | Строй База',
  description: () => {
    const count = data.value?.total ? ` ${data.value.total} товаров в наличии.` : ''
    const list = sectionNames.value.length ? ` ${sectionNames.value.join(', ')}.` : ''
    return current.value
      ? `${current.value.name} в интернет-магазине «Строй База»: цены, фото, наличие.${count} Доставка по Москве, подъём в квартиру, оплата при получении.`
      : `Строительные материалы и инструмент в Москве.${list}${count} Доставка и подъём в квартиру, оплата при получении.`
  },
  path: canonicalPath,
  image: () => (current.value?.image ? mediaUrl(current.value.image) : null),
  // Выдачу поиска и несуществующие разделы не индексируем
  noindex: () => Boolean(search.value) || (Boolean(category.value) && !current.value),
})

useJsonLd(() =>
  current.value
    ? {
        '@context': 'https://schema.org',
        '@type': 'BreadcrumbList',
        itemListElement: [
          { name: 'Каталог', url: absolute('/catalog') },
          ...(section.value && section.value.id !== current.value.id
            ? [{ name: section.value.name, url: absolute(`/catalog?category=${section.value.slug}`) }]
            : []),
          { name: current.value.name, url: absolute(canonicalPath.value) },
        ].map((item, index) => ({ '@type': 'ListItem', position: index + 1, name: item.name, item: item.url })),
      }
    : null,
)
</script>

<template>
  <div class="container catalog">
    <CatalogSearch class="catalog__search" :value="search" />
    <h1 class="catalog__title">{{ title }}</h1>

    <nav v-if="section && subcategories.length && !search" class="catalog__sections" aria-label="Подразделы">
      <NuxtLink
        class="catalog__chip"
        :class="{ 'is-active': current?.id === section.id }"
        :to="{ path: '/catalog', query: { category: section.slug } }"
      >
        Все
      </NuxtLink>
      <NuxtLink
        v-for="item in subcategories"
        :key="item.id"
        class="catalog__chip"
        :class="{ 'is-active': current?.id === item.id }"
        :to="{ path: '/catalog', query: { category: item.slug } }"
      >
        {{ item.name }}
      </NuxtLink>
    </nav>

    <p v-if="error" class="catalog__message" role="alert">
      Не удалось загрузить товары. Обновите страницу.
    </p>
    <p v-else-if="!items.length" class="catalog__message">
      Ничего не нашли. Попробуйте другой запрос.
    </p>
    <template v-else>
      <p class="catalog__count">{{ data?.total }} товаров в наличии</p>
      <div class="catalog__list">
        <ProductCard
          v-for="product in items"
          :key="product.id"
          :product="product"
          :in-cart="isMounted ? cart.quantityOf(product.id) : 0"
          @add="addToCart"
        />
      </div>
      <p v-if="moreError" class="catalog__message" role="alert">Не удалось загрузить. Попробуйте ещё раз.</p>
      <button v-if="hasMore" class="catalog__more" type="button" :disabled="isLoadingMore" @click="loadMore">
        {{ isLoadingMore ? 'Загружаем…' : 'Показать ещё' }}
      </button>
    </template>
  </div>
</template>

<style scoped lang="scss">
.catalog {
  display: flex;
  flex-direction: column;
  gap: 16px;

  &__title {
    font-size: 22px;
    font-weight: 700;
  }

  &__sections {
    display: flex;
    gap: 8px;
    // На телефоне подразделы листаются вбок, страница не уезжает
    margin: 0 -16px;
    padding: 0 16px 4px;
    overflow-x: auto;
    scrollbar-width: none;
  }

  &__chip {
    flex: none;
    display: flex;
    align-items: center;
    min-height: 40px;
    padding: 0 14px;
    border-radius: 20px;
    background: var(--color-surface);
    font-size: 14px;
    font-weight: 600;
    white-space: nowrap;

    &.is-active {
      background: var(--color-text);
      color: var(--color-inverse);
    }
  }

  &__message,
  &__count {
    color: var(--color-text-muted);
  }

  &__count {
    font-size: 14px;
  }

  &__list {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
  }

  &__more {
    align-self: center;
    min-height: var(--tap-size);
    padding: 0 24px;
    border: 1.5px solid var(--color-text);
    border-radius: var(--radius-control);
    background: transparent;
    color: var(--color-text);
    font: inherit;
    font-weight: 600;
    cursor: pointer;

    &:disabled {
      opacity: 0.5;
      cursor: default;
    }
  }
}

@media (min-width: 768px) {
  .catalog__list {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

/* На десктопе поиск в шапке, а карточек в ряд четыре */
@media (min-width: 1024px) {
  .catalog__search {
    display: none;
  }

  .catalog__title {
    font-size: 28px;
  }

  .catalog__sections {
    flex-wrap: wrap;
    margin: 0;
    padding: 0;
    overflow: visible;
  }

  .catalog__list {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
  }
}
</style>
