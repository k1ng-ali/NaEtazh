import { computed, toValue, type MaybeRefOrGetter } from 'vue'
import { SELLER } from './legal'

export interface SeoOptions {
  title: MaybeRefOrGetter<string>
  description?: MaybeRefOrGetter<string | null | undefined>
  // Адрес страницы без домена; по умолчанию текущий путь без query
  path?: MaybeRefOrGetter<string | null | undefined>
  image?: MaybeRefOrGetter<string | null | undefined>
  type?: 'website' | 'article'
  // Страницы, которые не нужны в поиске: результаты поиска, пустые выдачи
  noindex?: MaybeRefOrGetter<boolean | undefined>
}

const DESCRIPTION_LIMIT = 160

// Описание для сниппета: одна строка, обрезанная по слову
export const toDescription = (text: string | null | undefined) => {
  const flat = (text ?? '').replace(/\s+/g, ' ').trim()
  if (flat.length <= DESCRIPTION_LIMIT) return flat
  const cut = flat.slice(0, DESCRIPTION_LIMIT - 1)
  return `${cut.slice(0, cut.lastIndexOf(' ') > 80 ? cut.lastIndexOf(' ') : cut.length)}…`
}

// Абсолютные адреса: поисковики и соцсети не понимают относительные
export const useAbsoluteUrl = () => {
  const siteUrl = useRuntimeConfig().public.siteUrl.replace(/\/$/, '')
  return (path: string) => (/^https?:\/\//.test(path) ? path : `${siteUrl}${path.startsWith('/') ? '' : '/'}${path}`)
}

export const useSeo = (options: SeoOptions) => {
  const route = useRoute()
  const absolute = useAbsoluteUrl()

  const url = computed(() => absolute(toValue(options.path) || route.path))
  const description = computed(() => toDescription(toValue(options.description)))
  const image = computed(() => absolute(toValue(options.image) || '/og-image.png'))

  useSeoMeta({
    title: () => toValue(options.title),
    description: () => description.value || undefined,
    ogTitle: () => toValue(options.title),
    ogDescription: () => description.value || undefined,
    ogType: options.type ?? 'website',
    ogUrl: url,
    ogImage: image,
    ogSiteName: SELLER.shopName,
    ogLocale: 'ru_RU',
    twitterCard: 'summary_large_image',
    robots: () => (toValue(options.noindex) ? 'noindex, follow' : 'index, follow'),
  })
  useHead({
    link: [{ rel: 'canonical', href: url }],
  })
}

// Разметка schema.org для расширенных сниппетов Яндекса и Google
export const useJsonLd = (data: MaybeRefOrGetter<Record<string, unknown> | null>) => {
  useHead({
    script: [
      {
        type: 'application/ld+json',
        // < внутри строк не должен закрыть тег script
        innerHTML: () => {
          const value = toValue(data)
          return value ? JSON.stringify(value).replace(/</g, '\\u003c') : ''
        },
      },
    ],
  })
}
