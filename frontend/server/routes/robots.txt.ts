// Правила для поисковых роботов. Адрес сайта берётся из NUXT_PUBLIC_SITE_URL
export default defineEventHandler((event) => {
  const siteUrl = useRuntimeConfig(event).public.siteUrl.replace(/\/$/, '')
  setHeader(event, 'Content-Type', 'text/plain; charset=utf-8')
  setHeader(event, 'Cache-Control', 'public, max-age=3600')

  return [
    'User-agent: *',
    'Disallow: /admin',
    'Disallow: /manager',
    'Disallow: /courier',
    'Disallow: /login',
    'Disallow: /cart',
    'Disallow: /checkout',
    'Disallow: /order/',
    'Disallow: /k/',
    'Disallow: /api/',
    // Выдача поиска по сайту — бесконечное число дублей
    'Disallow: /*search=',
    '',
    // Яндексу то же самое, плюс метки рекламы, которые не создают новых страниц
    'User-agent: Yandex',
    'Disallow: /admin',
    'Disallow: /manager',
    'Disallow: /courier',
    'Disallow: /login',
    'Disallow: /cart',
    'Disallow: /checkout',
    'Disallow: /order/',
    'Disallow: /k/',
    'Disallow: /api/',
    'Disallow: /*search=',
    'Clean-param: utm_source&utm_medium&utm_campaign&utm_content&utm_term&yclid&gclid&fbclid&from',
    '',
    `Sitemap: ${siteUrl}/sitemap.xml`,
    '',
  ].join('\n')
})
