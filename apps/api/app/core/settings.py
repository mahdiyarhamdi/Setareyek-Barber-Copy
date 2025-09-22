from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, BeforeValidator
from typing import Optional, Annotated
import os
import json


def safe_env_json_loads(value: str):
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def parse_cors_origins(value):
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return []
        if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
            value = value[1:-1].strip()
        if value.startswith("[") and value.endswith("]"):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                pass
        return [origin.strip() for origin in value.split(",") if origin.strip()]
    return value

CorsOrigins = Annotated[list[str], BeforeValidator(parse_cors_origins)]

def read_secret_file(file_path: str, default: str = "") -> str:
    """Read secret from file if it exists, otherwise return default."""
    if os.path.exists(file_path):
        with open(file_path, 'r') as f:
            return f.read().strip()
    return default


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_json_loads=safe_env_json_loads,
    )
    # Core
    environment: str = Field(default="development")
    tz: str = Field(default="Asia/Tehran")
    
    # Application
    project_name: str = Field(default="Barber Reservation API")
    version: str = Field(default="0.1.0")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    
    # Database
    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_user: str = Field(default="app")
    postgres_password: str = Field(default="change_me_in_secrets")
    postgres_password_file: Optional[str] = Field(default=None)
    postgres_db: str = Field(default="barber_reservation")
    
    # API Security
    api_secret_key: str = Field(default="change_me")
    api_secret_key_file: Optional[str] = Field(default=None)
    access_token_expire_minutes: int = Field(default=60)
    
    # CORS
    cors_origins: CorsOrigins = Field(default_factory=lambda: ["http://localhost:4510"])

    # Email/SMTP
    email_host: str = Field(default="localhost")
    email_port: int = Field(default=1025)
    email_user: str = Field(default="")
    email_pass: str = Field(default="")
    email_from: str = Field(default="Barber <no-reply@local.test>")
    email_use_tls: bool = Field(default=False)
    email_use_ssl: bool = Field(default=False)
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # Read secrets from files if specified
        if self.postgres_password_file:
            self.postgres_password = read_secret_file(
                self.postgres_password_file, 
                self.postgres_password
            )
        
        if self.api_secret_key_file:
            self.api_secret_key = read_secret_file(
                self.api_secret_key_file, 
                self.api_secret_key
            )
    
    @property
    def database_url(self) -> str:
        # Try PostgreSQL first, fallback to SQLite if PostgreSQL is not available
        if os.environ.get("USE_SQLITE", "false").lower() == "true":
            return "sqlite:///./barber_reservation.db"
        return f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
    
settings = Settings()
