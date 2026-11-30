// Файл ключа IndexNow: по нему Яндекс проверяет, что адреса прислал владелец сайта.
// Ключ общий с бэкендом, берётся из INDEXNOW_KEY в deploy/.env
export default defineEventHandler((event) => {
  const key = process.env.INDEXNOW_KEY?.trim()
  if (!key) {
    throw createError({ statusCode: 404 })
  }
  setHeader(event, 'Content-Type', 'text/plain; charset=utf-8')
  return key
})
