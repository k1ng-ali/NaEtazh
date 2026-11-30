from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", env_file=".env")

    # Ключ подписи токенов
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_MINUTES: int = 15
    REFRESH_TOKEN_DAYS: int = 30

    COOKIE_SECURE: bool = True
    # Включает документацию API, на сервере выключен
    DEV_MODE: bool = False
    # Разрешённые адреса фронтенда через запятую
    CORS_ORIGINS: str = ""

    DB_HOST: str
    DB_PORT: int
    DB_USER: str
    DB_PASSWORD: str
    DB_NAME: str

    # Папка загруженных фото и адрес, по которому их отдаёт nginx
    MEDIA_ROOT: str = "media"
    MEDIA_URL: str = "/media"

    # Часовой пояс магазина: по нему считается «сегодня» у курьера и в сводке
    TIMEZONE: str = "Europe/Moscow"

    # Адрес сайта для ссылок в уведомлениях
    SITE_URL: str = "http://localhost:3000"
    # Уведомления менеджеру о новых заказах, пусто — не отправляем
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    # Прокси Bot API: с российского сервера api.telegram.org недоступен. Пусто — напрямую
    TELEGRAM_API_URL: str = ""
    # Ключ IndexNow для быстрой индексации в Яндексе, пусто — не отправляем
    INDEXNOW_KEY: str = ""

    @property
    def get_db_url(self) -> str:
        return f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
