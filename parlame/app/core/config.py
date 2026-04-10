from pydantic_settings import BaseSettings, SettingsConfigDict



class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")
    
    DB_URL: str
    GEMINI_API_KEY: str
    HF_API_KEY: str
    JWT_ALGORITHM: str
    JWT_SECRET: str
    ACCESS_TOKEN_EXPIRE_HOURS: int



settings = Settings()
