// Карта сайта для Яндекса и Google: главная, разделы каталога, товары, услуги и документы.
// Собирается из API и кэшируется, чтобы роботы не нагружали базу
interface SitemapCategory {
  slug: string
}
interface SitemapProduct {
  slug: string
}
interface SitemapService {
  slug: string
}

const PAGE_SIZE = 100
// Защита от бесконечного цикла, если API вдруг вернёт неверный total
const MAX_PAGES = 500
const STATIC_PAGES = ['/legal/returns', '/legal/privacy', '/legal/consent']

const escapeXml = (value: string) =>
  value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

export default defineCachedEventHandler(
  async (event) => {
    const config = useRuntimeConfig(event)
    const siteUrl = config.public.siteUrl.replace(/\/$/, '')
    const api = $fetch.create({ baseURL: config.apiInternalUrl })

    const [categories, services] = await Promise.all([
      api<SitemapCategory[]>('/categories/'),
      api<SitemapService[]>('/services/').catch(() => [] as SitemapService[]),
    ])

    const products: SitemapProduct[] = []
    for (let page = 0; page < MAX_PAGES; page++) {
      const batch = await api<{ items: SitemapProduct[]; total: number }>('/products/', {
        query: { skip: page * PAGE_SIZE, limit: PAGE_SIZE },
      })
      products.push(...batch.items)
      if (!batch.items.length || products.length >= batch.total) break
    }

    const urls: { path: string; priority: string; changefreq: string }[] = [
      { path: '/', priority: '1.0', changefreq: 'daily' },
      { path: '/catalog', priority: '0.9', changefreq: 'daily' },
      ...categories.map((item) => ({
        path: `/catalog?category=${encodeURIComponent(item.slug)}`,
        priority: '0.8',
        changefreq: 'daily',
      })),
      { path: '/services', priority: '0.7', changefreq: 'weekly' },
      ...services.map((item) => ({ path: `/services/${encodeURIComponent(item.slug)}`, priority: '0.7', changefreq: 'weekly' })),
      ...products.map((item) => ({ path: `/product/${encodeURIComponent(item.slug)}`, priority: '0.6', changefreq: 'weekly' })),
      ...STATIC_PAGES.map((path) => ({ path, priority: '0.3', changefreq: 'monthly' })),
    ]

    const body = urls
      .map(
        (url) =>
          `  <url><loc>${escapeXml(siteUrl + url.path)}</loc><changefreq>${url.changefreq}</changefreq><priority>${url.priority}</priority></url>`,
      )
      .join('\n')

    setHeader(event, 'Content-Type', 'application/xml; charset=utf-8')
    return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${body}\n</urlset>\n`
  },
  {
    name: 'sitemap',
    getKey: () => 'xml',
    // Шесть часов: цены и наличие обновляются синхронизацией, новые товары появляются нечасто
    maxAge: 60 * 60 * 6,
    swr: true,
  },
)
