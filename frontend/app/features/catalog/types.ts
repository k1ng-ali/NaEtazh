export interface Category {
  id: number
  parent_id: number | null
  name: string
  slug: string
  position: number
  // Своя картинка раздела или фото ходового товара из него
  image: string | null
}

export interface Product {
  id: number
  category_id: number
  sku: string
  name: string
  slug: string
  description: string | null
  unit: string
  price: string
  weight_kg: string | null
  length_mm: number | null
  images: string[]
  attributes: Record<string, unknown>
}

export interface ProductList {
  items: Product[]
  total: number
}

export interface ProductFilters {
  category?: string
  search?: string
  skip?: number
  limit?: number
}

export interface ProductDetail extends Product {
  // Описание со страницы партнёра, очищенный на сервере HTML
  description_html: string | null
  availability: 'in_stock' | 'on_order' | 'unavailable'
}
