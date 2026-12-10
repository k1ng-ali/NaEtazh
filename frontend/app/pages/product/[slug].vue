<script setup lang="ts">
import { computed, ref } from 'vue'
import QuantityStepper from '~/features/cart/components/QuantityStepper.vue'
import { useCartStore } from '~/features/cart/store'
import { useAddToCart } from '~/features/cart/useAddToCart'
import { useCatalogApi } from '~/features/catalog/api'
import ProductDescription from '~/features/catalog/components/ProductDescription.vue'
import ProductSpecs from '~/features/catalog/components/ProductSpecs.vue'
import { htmlToText, keySpecs, productSpecs, truncate } from '~/features/catalog/specs'
import { AVAILABILITY } from '~/features/checkout/labels'
import { formatPrice } from '~/shared/lib/format'
import { SELLER } from '~/shared/lib/legal'
import { useMediaUrl } from '~/shared/lib/media'
import { useAbsoluteUrl, useJsonLd, useSeo } from '~/shared/lib/seo'

const route = useRoute()
const api = useCatalogApi()
const cart = useCartStore()
const addToCart = useAddToCart()
const mediaUrl = useMediaUrl()

const slug = computed(() => String(route.params.slug))
const { data: product, error } = await useAsyncData(`product-${slug.value}`, () => api.getProduct(slug.value))
if (error.value) {
  throw createError({ statusCode: 404, statusMessage: 'Товар не найден', fatal: true })
}

const quantity = ref(1)
const activeImage = ref(0)
const justAdded = ref(false)

const images = computed(() => (product.value?.images ?? []).map(mediaUrl))
const availability = computed(() => (product.value ? AVAILABILITY[product.value.availability] : null))
const total = computed(() => (product.value ? Number(product.value.price) * quantity.value : 0))
const specs = computed(() => (product.value ? productSpecs(product.value) : []))
const shortSpecs = computed(() => keySpecs(specs.value))
const hasDescription = computed(() => Boolean(product.value?.description || product.value?.description_html))
// Все характеристики уже видны в кратком блоке: таблица ниже ничего не добавит
const showAllSpecs = computed(() => specs.value.length > shortSpecs.value.length)

function add() {
  if (!product.value) return
  addToCart(product.value, quantity.value)
  justAdded.value = true
}

const { data: categories } = await useAsyncData('catalog-categories', () => api.listCategories())
// Цепочка разделов для хлебных крошек: раздел → подраздел
const trail = computed(() => {
  const list = categories.value ?? []
  const chain: typeof list = []
  let current = list.find((item) => item.id === product.value?.category_id)
  while (current && chain.length < 5) {
    chain.unshift(current)
    const parentId = current.parent_id
    current = parentId === null ? undefined : list.find((item) => item.id === parentId)
  }
  return chain
})

const absolute = useAbsoluteUrl()
const seoDescription = computed(() => {
  if (!product.value) return ''
  if (product.value.description) return truncate(product.value.description, 200)
  if (product.value.description_html) return truncate(htmlToText(product.value.description_html), 200)
  const category = trail.value.at(-1)?.name
  return `${product.value.name} — ${formatPrice(product.value.price)} за ${product.value.unit}.${category ? ` ${category}` : ''} с доставкой по Москве и подъёмом в квартиру. Оплата при получении.`
})

useSeo({
  title: () => (product.value ? `${product.value.name} — купить в Москве | Строй База` : 'Строй База'),
  description: seoDescription,
  path: () => `/product/${slug.value}`,
  image: () => images.value[0],
})

// «Под заказ» для Google тоже InStock: товар есть у партнёра и заказ принимаем сейчас.
// PreOrder значит «ещё не вышел в продажу», а фид Merchant Center отдаёт in_stock, и они должны совпадать
const SCHEMA_AVAILABILITY = {
  in_stock: 'https://schema.org/InStock',
  on_order: 'https://schema.org/InStock',
  unavailable: 'https://schema.org/OutOfStock',
} as const

useJsonLd(() => {
  if (!product.value) return null
  const url = absolute(`/product/${product.value.slug}`)
  const brand = product.value.attributes['Бренд']
  return {
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': 'Product',
        name: product.value.name,
        sku: product.value.sku,
        url,
        description: seoDescription.value,
        image: images.value.map(absolute),
        ...(typeof brand === 'string' && brand ? { brand: { '@type': 'Brand', name: brand } } : {}),
        ...(trail.value.length ? { category: trail.value.map((item) => item.name).join(' / ') } : {}),
        offers: {
          '@type': 'Offer',
          url,
          price: Number(product.value.price).toFixed(2),
          priceCurrency: 'RUB',
          availability: SCHEMA_AVAILABILITY[product.value.availability],
          itemCondition: 'https://schema.org/NewCondition',
          seller: { '@type': 'Organization', name: SELLER.shopName },
        },
      },
      {
        '@type': 'BreadcrumbList',
        itemListElement: [
          { name: 'Каталог', url: absolute('/catalog') },
          ...trail.value.map((item) => ({ name: item.name, url: absolute(`/catalog?category=${item.slug}`) })),
          { name: product.value.name, url },
        ].map((item, index) => ({ '@type': 'ListItem', position: index + 1, name: item.name, item: item.url })),
      },
    ],
  }
})
</script>

<template>
  <div v-if="product" class="container product">
    <nav class="product__crumbs" aria-label="Разделы каталога">
      <NuxtLink to="/catalog" class="muted">Каталог</NuxtLink>
      <template v-for="item in trail" :key="item.id">
        <span class="muted" aria-hidden="true">›</span>
        <NuxtLink :to="{ path: '/catalog', query: { category: item.slug } }" class="muted">{{ item.name }}</NuxtLink>
      </template>
    </nav>

    <div class="product__layout">
      <section class="product__gallery">
        <div class="product__photo">
          <img v-if="images.length" :src="images[activeImage]" :alt="product.name">
          <span v-else class="muted">Фото скоро появится</span>
        </div>
        <div v-if="images.length > 1" class="product__thumbs">
          <button
            v-for="(url, index) in images"
            :key="url"
            class="product__thumb"
            :class="{ 'is-active': index === activeImage }"
            type="button"
            :aria-label="`Фото ${index + 1}`"
            @click="activeImage = index"
          >
            <img :src="url" alt="">
          </button>
        </div>
      </section>

      <section class="product__info">
        <h1 class="product__name">{{ product.name }}</h1>
        <span v-if="availability" class="badge" :class="`badge--${availability.modifier}`">{{ availability.label }}</span>
        <p class="product__price">
          {{ formatPrice(product.price) }} <span class="muted">/ {{ product.unit }}</span>
        </p>

        <div v-if="product.availability !== 'unavailable'" class="product__buy card">
          <div class="product__qty">
            <QuantityStepper v-model="quantity" :unit="product.unit" />
            <span class="product__total">{{ formatPrice(total) }}</span>
          </div>
          <button class="btn btn--block btn--large" type="button" @click="add">Добавить в корзину</button>
          <p v-if="justAdded" class="product__added">
            В корзине {{ cart.quantityOf(product.id) }} {{ product.unit }}.
            <NuxtLink to="/cart" class="product__link">Перейти в корзину</NuxtLink>
          </p>
        </div>
        <p v-else class="muted">Сейчас нет в наличии.</p>

        <div v-if="shortSpecs.length" class="product__short">
          <h2 class="product__short-title">Коротко о товаре</h2>
          <dl class="product__short-list">
            <div v-for="spec in shortSpecs" :key="spec.name" class="product__short-row">
              <dt>{{ spec.name }}</dt>
              <dd>{{ spec.value }}</dd>
            </div>
          </dl>
          <a v-if="showAllSpecs" href="#specs" class="product__link">Все характеристики</a>
        </div>
      </section>
    </div>

    <div
      v-if="hasDescription || showAllSpecs"
      class="product__details"
      :class="{ 'product__details--single': !hasDescription || !showAllSpecs }"
    >
      <ProductDescription v-if="hasDescription" :text="product.description" :html="product.description_html" />
      <ProductSpecs v-if="showAllSpecs" :specs="specs" />
    </div>
  </div>
</template>

<style scoped lang="scss">
.product {
  display: flex;
  flex-direction: column;
  gap: 16px;

  &__crumbs {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 8px;
    font-size: 14px;
  }

  &__layout {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  &__gallery {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  &__photo {
    display: flex;
    align-items: center;
    justify-content: center;
    aspect-ratio: 1;
    overflow: hidden;
    border-radius: var(--radius-card);
    background: var(--color-surface);

    img {
      width: 100%;
      height: 100%;
      object-fit: contain;
    }
  }

  &__thumbs {
    display: flex;
    gap: 8px;
    overflow-x: auto;
  }

  &__thumb {
    flex-shrink: 0;
    width: 64px;
    height: 64px;
    padding: 0;
    overflow: hidden;
    border: 1.5px solid var(--color-line);
    border-radius: 8px;
    background: var(--color-surface);
    cursor: pointer;

    &.is-active {
      border-color: var(--color-text);
    }

    img {
      width: 100%;
      height: 100%;
      object-fit: contain;
    }
  }

  &__info {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }

  &__name {
    font-size: 22px;
    font-weight: 700;
  }

  &__price {
    font-size: 26px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;

    .muted {
      font-size: 16px;
      font-weight: 400;
    }
  }

  &__buy {
    display: flex;
    flex-direction: column;
    gap: 12px;
    width: 100%;
  }

  &__qty {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  &__total {
    font-size: 18px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }

  &__added {
    font-size: 15px;
  }

  &__link {
    font-weight: 600;
    text-decoration: underline;
  }

  &__short {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
    width: 100%;
    margin-top: 8px;
  }

  &__short-title {
    font-size: 17px;
    font-weight: 700;
  }

  &__short-list {
    width: 100%;
    margin: 0;
  }

  // Название слева, значение справа, между ними пунктир: читается как строка прайса
  &__short-row {
    display: flex;
    align-items: baseline;
    gap: 8px;
    padding: 4px 0;

    dt {
      flex-shrink: 0;
      max-width: 55%;
      color: var(--color-text-muted);
    }

    &::after {
      content: '';
      flex: 1;
      order: 1;
      min-width: 16px;
      border-bottom: 1px dotted #b5b5b5;
    }

    dd {
      order: 2;
      margin: 0;
      font-weight: 500;
      text-align: right;
    }
  }

  &__details {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
}

/* Десктоп: фото слева, покупка справа */
@media (min-width: 1024px) {
  .product {
    &__layout {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      gap: 40px;
      align-items: start;
    }

    &__gallery {
      position: sticky;
      top: 96px;
    }

    &__name {
      font-size: 30px;
    }

    &__buy,
    &__short {
      max-width: 420px;
    }

    // Описание шире, характеристики узкой колонкой рядом, как в спецификации
    &__details {
      display: grid;
      grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr);
      gap: 24px;
      align-items: start;
      margin-top: 24px;

      &--single {
        grid-template-columns: minmax(0, 1fr);
      }
    }
  }
}
</style>
