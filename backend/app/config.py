from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings. Set REPO_ROOT in Docker to the directory that contains data/ and index.html."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://hoodoo:hoodoo@localhost:5432/hoodoo"
    catalog_seed_path: str = "data/catalog.json"
    repo_root: str | None = None
    cart_cookie_name: str = "hoodoo_cart_id"
    cart_cookie_max_age: int = 60 * 60 * 24 * 60  # 60 days

    jwt_secret: str = "dev-only-change-me-use-long-random-string-in-production"  # override with JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 days

    # Optional: create a staff user on startup if email is not registered (dev / first deploy).
    bootstrap_staff_email: str | None = None
    bootstrap_staff_username: str | None = None  # default "admin"; must be unused if set
    bootstrap_staff_password: str | None = None
    bootstrap_staff_role: str = "staff"  # staff | admin

    # Aliases for the same staff bootstrap (Shannon / configurator admin).
    hoodoo_admin_user: str | None = None
    hoodoo_admin_password: str | None = None

    # Password reset links: no trailing slash. Docker users often set http://localhost:8004
    public_base_url: str = "http://localhost:8004"
    password_reset_token_hours: int = 24

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_use_tls: bool = True
    # Implicit TLS (port 465, e.g. Bluehost). When true, smtp_use_tls (STARTTLS) is ignored.
    smtp_use_ssl: bool = False
    # Where shop alerts go (new web orders, quote requests, contact messages).
    store_notify_email: str = "shannon@hoodooak.com"
    # Storefront links in customer emails. Defaults to public_base_url.
    store_base_url: str | None = None

    # Portable site-guide chat (OpenAI-compatible; optional — retrieval works without a key).
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    site_guide_knowledge_path: str = "data/site-guide.json"
    site_guide_enabled: bool = True
    site_guide_rate_per_minute: int = 20

    # Private manufacturing file store. Empty until configured. Never a path inside the git repo or /3d.
    mfg_storage_root: str = ""
    # Grant mfg_admin only to this existing user. Does not grant every shop admin.
    mfg_owner_email: str | None = None
    # Enable only for isolated customer-preview fixtures.
    mfg_allow_test_proof_models: bool = False
    # Absolute ceiling. Category rows carry the tighter limit.
    mfg_upload_ceiling_bytes: int = 2 * 1024 * 1024 * 1024

    # Dropbox OAuth. Secrets stay empty here. The setup script writes them outside the repository.
    mfg_dropbox_app_key: str = ""
    mfg_dropbox_app_secret: str = ""
    mfg_backup_dropbox_app_key: str = ""
    mfg_backup_dropbox_app_secret: str = ""
    # Public origin Dropbox redirects back to. Production default is the live site, not the Docker localhost URL.
    mfg_dropbox_redirect_base: str = "https://www.hoodooak.com"
    # 32-byte key files. Never point these at the git checkout or at Dropbox.
    mfg_token_key_file: str = ""
    mfg_backup_key_file: str = ""
    mfg_backup_work_dir: str = ""
    mfg_nginx_config: str = "/etc/nginx/sites-enabled/hoodooak.com"


@lru_cache
def get_settings() -> Settings:
    return Settings()
