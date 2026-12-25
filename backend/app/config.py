from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Dict

import yaml

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"

STORAGE_MODE = os.getenv("STORAGE_MODE", "memory").strip().lower()
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://civic:civic_dev_password@localhost:5432/civic_balance",
)
_DEFAULT_JWT_SECRET = "dev-only-replace-with-strong-random-secret"
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", _DEFAULT_JWT_SECRET)
if JWT_SECRET_KEY == _DEFAULT_JWT_SECRET:
    logger.warning(
        "Using default dev JWT_SECRET_KEY. Set a strong random secret in production."
    )

JWT_EXPIRE_SECONDS = int(os.getenv("JWT_EXPIRE_MINUTES", "720")) * 60
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]
ALLOW_DEMO_ROLE_REGISTRATION = (
    os.getenv("ALLOW_DEMO_ROLE_REGISTRATION", "false").strip().lower() in ("1", "true", "yes")
)


def load_catalogue() -> Dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / "catalogue.yaml").read_text(encoding="utf-8"))


def load_catalogue_map() -> Dict[str, Dict[str, Any]]:
    data = load_catalogue()
    return {item["id"]: item for item in data["interventions"]}


def load_parameters() -> Dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / "parameters.yaml").read_text(encoding="utf-8"))


def load_rubric() -> Dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / "rubric.yaml").read_text(encoding="utf-8"))
