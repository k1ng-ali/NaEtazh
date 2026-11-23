const NOINDEX = { 'X-Robots-Tag': 'noindex, nofollow' }

export default defineNuxtConfig({
  compatibilityDate: '2026-11-01',
  modules: ['@pinia/nuxt'],
  // Компоненты импортируются явно из фич
  components: false,
  css: ['@fontsource-variable/golos-text', '~/assets/scss/main.scss'],
  typescript: {
    strict: true,
  },
  // Админке не нужен серверный рендеринг: токен живёт только в браузере.
  // Служебные страницы закрыты от поисковиков заголовком X-Robots-Tag
  routeRules: {
    // Кабинеты сотрудников: токен живёт только в браузере
    '/login': { ssr: false, headers: NOINDEX },
    '/admin': { ssr: false, headers: NOINDEX },
    '/admin/**': { ssr: false, headers: NOINDEX },
    '/manager/**': { ssr: false, headers: NOINDEX },
    '/courier': { ssr: false, headers: NOINDEX },
    '/courier/**': { ssr: false, headers: NOINDEX },
    // Корзина и корпус живут в localStorage, на сервере их нет
    '/cart': { ssr: false, headers: NOINDEX },
    '/checkout': { ssr: false, headers: NOINDEX },
    '/k/**': { ssr: false, headers: NOINDEX },
    // Статус заказа по личной ссылке покупателя
    '/order/**': { headers: NOINDEX },
  },
  runtimeConfig: {
    // NUXT_API_INTERNAL_URL: адрес API для серверного рендеринга
    apiInternalUrl: 'http://localhost:8000/api/v1',
    public: {
      // NUXT_PUBLIC_API_URL: адрес API для браузера
      apiUrl: 'http://localhost:8000/api/v1',
      // NUXT_PUBLIC_MEDIA_URL: откуда брать загруженные фото, на сервере пусто (тот же домен)
      mediaUrl: 'http://localhost:8000',
      // NUXT_PUBLIC_SITE_URL: адрес сайта для QR-кодов корпусов, canonical и sitemap.xml
      siteUrl: 'http://localhost:3000',
      // NUXT_PUBLIC_YANDEX_VERIFICATION / NUXT_PUBLIC_GOOGLE_VERIFICATION: коды подтверждения
      // из Яндекс Вебмастера и Google Search Console, пусто — тег не выводим
      yandexVerification: '',
      googleVerification: '',
      // NUXT_PUBLIC_METRIKA_ID: номер счётчика Яндекс Метрики, пусто — Метрика выключена
      metrikaId: '',
    },
  },
  app: {
    head: {
      htmlAttrs: { lang: 'ru' },
      title: 'Строй База',
      meta: [
        { name: 'description', content: 'Стройматериалы с доставкой и подъёмом в квартиру' },
        { name: 'theme-color', content: '#111111' },
      ],
      // Значок «97» из brand/logo
      link: [
        { rel: 'icon', href: '/favicon.ico', sizes: '48x48' },
        { rel: 'icon', href: '/favicon.svg', type: 'image/svg+xml' },
        { rel: 'apple-touch-icon', href: '/apple-touch-icon.png' },
      ],
    },
  },
})
