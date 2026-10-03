from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440
    upload_dir: str = "./uploads"
    frontend_origin: str = "http://localhost:5173"

    # Supabase Storage — used to store uploaded X-ray images instead of
    # the local ./uploads folder. supabase_service_key must be the
    # service_role key (Project Settings -> API), not the anon key,
    # since uploads happen server-side.
    supabase_url: str = ""
    supabase_service_key: str = ""
    supabase_storage_bucket: str = "xray-scans"

    class Config:
        env_file = ".env"


settings = Settings()