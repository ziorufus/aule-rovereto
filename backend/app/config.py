from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # Login con Google
    google_client_id: str = ""
    google_client_secret: str = ""
    # Chiave per firmare il cookie di sessione
    secret_key: str = "change-me"
    # Unico utente ammesso nell'admin
    admin_email: str = ""

    database_url: str = f"sqlite:///{BACKEND_DIR / 'aule.db'}"

    # URL pubblico del frontend (redirect dopo il login)
    frontend_url: str = "http://localhost:5173"
    # URL pubblico a cui il browser raggiunge /api (per la redirect URI di Google).
    # Se vuoto coincide con FRONTEND_URL (stesso dominio).
    backend_url: str = ""

    # Sincronizzazione con EasyAcademy
    num_days: int = 90  # giorni nel futuro (oggi compreso)
    query_interval: float = 10  # minuti tra una richiesta e la successiva
    today_every_n_ticks: int = 2  # ogni N tick si riaggiorna oggi (0 = mai a parte)
    sync_enabled: bool = True
    lock_file: str = str(BACKEND_DIR / "sync.lock")

    # Se esiste, la build del frontend viene servita da FastAPI
    frontend_dist: str = str(BACKEND_DIR.parent / "frontend" / "dist")

    timezone: str = "Europe/Rome"

    @property
    def public_backend_url(self) -> str:
        return (self.backend_url or self.frontend_url).rstrip("/")

    @property
    def secure_cookies(self) -> bool:
        return self.frontend_url.startswith("https://")


@lru_cache
def get_settings() -> Settings:
    return Settings()
