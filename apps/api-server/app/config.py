from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "AVERGEO Command OS"
    database_url: str = "sqlite:///./avergeo_command_os.db"
    api_key: str = "change-this-local-api-key"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    owner_bootstrap_key: str = ""
    session_cookie_secure: bool = True
    session_ttl_hours: int = 24
    github_token: str = ""
    github_api_url: str = "https://api.github.com"
    ai_provider: str = "openai-compatible"
    ai_base_url: str = "http://127.0.0.1:11434/v1"
    ai_model: str = ""
    ai_api_key: str = ""
    ai_timeout_seconds: int = 60
    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
settings = Settings()
