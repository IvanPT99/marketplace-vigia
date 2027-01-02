"""Rutas de la app: datos del usuario en %APPDATA%, recursos en la carpeta del proyecto."""
import os
from pathlib import Path

APP_NAME = "MarketplaceVigia"
APP_TITLE = "Marketplace Vigía"
PROJECT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_DIR / "assets"
ICON_PNG = ASSETS_DIR / "icon.png"
ICON_ICO = ASSETS_DIR / "icon.ico"
GOOGLE_SVG = ASSETS_DIR / "google.svg"


def data_dir() -> Path:
    override = os.environ.get("MV_DATA_DIR")
    base = Path(override) if override else Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def db_path() -> Path:
    return data_dir() / "datos.sqlite3"


def profile_dir() -> Path:
    d = data_dir() / "navegador"
    d.mkdir(parents=True, exist_ok=True)
    return d


def thumbs_dir() -> Path:
    d = data_dir() / "miniaturas"
    d.mkdir(parents=True, exist_ok=True)
    return d
