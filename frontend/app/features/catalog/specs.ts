import { formatQuantity } from '~/shared/lib/format'
import type { Product } from './types'

export interface Spec {
  name: string
  value: string
  // Перечисление вроде «Для стен, Для потолка, …» показываем плашками
  chips: string[]
}

// Что покупатель смотрит первым: размеры, вес, марка. Порядок здесь и есть порядок в карточке
const KEY_SPECS = [
  /толщин/i,
  /ширин/i,
  /^длина/i,
  /высот/i,
  /размер/i,
  /объ[её]м/i,
  /^вес/i,
  /фасовк|масса/i,
  /марка|прочност/i,
  /цвет/i,
  /материал/i,
  /бренд/i,
]

const MIN_CHIPS = 3
const MAX_CHIP_LENGTH = 40

function toSpec(name: string, value: string): Spec {
  // Делим только по «, »: «12,5» — это число, а не перечисление
  const parts = value.split(', ').map((part) => part.trim()).filter(Boolean)
  const chips = parts.length >= MIN_CHIPS && parts.every((part) => part.length <= MAX_CHIP_LENGTH) ? parts : []
  return { name, value, chips }
}

/** Все характеристики товара: свойства из карточки плюс вес и длина из своих полей. */
export function productSpecs(product: Product): Spec[] {
  const specs = Object.entries(product.attributes ?? {})
    .filter(([, value]) => value !== null && value !== undefined && String(value).trim() !== '')
    .map(([name, value]) => toSpec(name, String(value)))
  if (product.length_mm) specs.push(toSpec('Длина', `${product.length_mm} мм`))
  if (product.weight_kg) specs.push(toSpec('Вес', `${formatQuantity(product.weight_kg)} кг`))
  return specs
}

/** Главные характеристики для блока рядом с ценой. */
export function keySpecs(specs: Spec[], limit = 5): Spec[] {
  const rank = (spec: Spec) => {
    const index = KEY_SPECS.findIndex((pattern) => pattern.test(spec.name))
    return index === -1 ? KEY_SPECS.length : index
  }
  return specs
    .filter((spec) => !spec.chips.length && spec.value.length <= 60)
    .map((spec, order) => ({ spec, order, rank: rank(spec) }))
    .sort((a, b) => a.rank - b.rank || a.order - b.order)
    .slice(0, limit)
    .map(({ spec }) => spec)
}

const ENTITIES: Record<string, string> = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'" }

/** Текст описания для мета-тегов: HTML с сервера уже очищен, достаточно снять теги. */
export function htmlToText(html: string): string {
  return html
    .replace(/<[^>]+>/g, ' ')
    .replace(/&(?:amp|lt|gt|quot|#39);/g, (entity) => ENTITIES[entity] ?? entity)
    .replace(/\s+/g, ' ')
    .replace(/\s+([.,;:!?])/g, '$1')
    .trim()
}

export function truncate(text: string, max: number): string {
  if (text.length <= max) return text
  const cut = text.slice(0, max)
  return `${cut.slice(0, cut.lastIndexOf(' ') > max * 0.6 ? cut.lastIndexOf(' ') : max).replace(/[\s,.;:–-]+$/, '')}…`
}
