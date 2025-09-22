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
    # Application
    project_name: str = Field(default="Barber Reservation API")
    version: str = Field(default="0.1.0")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    
    # Database
    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_user: str = Field(default="app")
    postgres_password: str = Field(default="changeme123")
    postgres_password_file: Optional[str] = Field(default=None)
    postgres_db: str = Field(default="barber_reservation")
    
    # Security
    secret_key: str = Field(default="your-secret-key-here")
    secret_key_file: Optional[str] = Field(default=None)
    
    # CORS
    cors_origins: CorsOrigins = Field(default_factory=lambda: ["http://localhost:4510"])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # Read secrets from files if specified
        if self.postgres_password_file:
            self.postgres_password = read_secret_file(
                self.postgres_password_file, 
                self.postgres_password
            )
        
        if self.secret_key_file:
            self.secret_key = read_secret_file(
                self.secret_key_file, 
                self.secret_key
            )
    
    @property
    def database_url(self) -> str:
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
    
settings = Settings()
