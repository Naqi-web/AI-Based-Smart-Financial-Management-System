"""Central application configuration."""

from pathlib import Path

APP_NAME = "AI-Based Smart Financial Management System"
APP_VERSION = "0.2.0"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "finance.db"
