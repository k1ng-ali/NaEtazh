// Фид товаров для Google Merchant Center. Собирает бэкенд, здесь только кэш,
// чтобы Google и повторные загрузки не нагружали базу
export default defineCachedEventHandler(
  async (event) => {
    const config = useRuntimeConfig(event)
    const xml = await $fetch<string>('/feeds/google.xml', {
      baseURL: config.apiInternalUrl,
      responseType: 'text',
    })
    setHeader(event, 'Content-Type', 'application/xml; charset=utf-8')
    return xml
  },
  {
    name: 'google-feed',
    getKey: () => 'xml',
    // Час: Merchant Center забирает фид раз в сутки, цены меняет синхронизация с партнёром
    maxAge: 60 * 60,
    swr: true,
  },
)
