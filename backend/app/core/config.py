from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://swiftdeliver:swiftdeliver@localhost:5432/swiftdeliver"
    jwt_secret: str = "dev-only-change-me"
    jwt_access_minutes: int = 15
    jwt_refresh_days: int = 7
    cookie_secure: bool = False
    cors_origins: str = "http://localhost"
    upload_dir: str = "/data/uploads"
    max_upload_bytes: int = 5 * 1024 * 1024
    login_max_attempts: int = 8
    login_window_seconds: int = 900
    call_webhook_secret: str = ""
    tile_url: str = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    tile_attribution: str = "© OpenStreetMap contributors"
    satellite_tile_url: str = ""
    satellite_tile_attribution: str = ""
    timezone: str = "Asia/Beirut"
    map_default_lat: float = 33.25389
    map_default_lng: float = 35.27167
    map_default_zoom: int = 14

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    def assert_production_safe(self) -> None:
        if self.environment != "production":
            return
        if len(self.jwt_secret) < 32 or self.jwt_secret == "dev-only-change-me":
            raise RuntimeError("JWT_SECRET must be at least 32 characters in production")
        if "swiftdeliver:swiftdeliver@" in self.database_url:
            raise RuntimeError("Replace the default database credentials in production")


settings = Settings()
