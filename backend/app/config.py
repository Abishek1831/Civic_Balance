from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

import yaml

ROOT_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"

STORAGE_MODE = os.getenv("STORAGE_MODE", "memory")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://civic:civic_dev_password@localhost:5432/civic_balance")
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-only-replace-with-strong-random-secret")
JWT_EXPIRE_SECONDS = int(os.getenv("JWT_EXPIRE_MINUTES", "720")) * 60
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]


def load_catalogue() -> Dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / "catalogue.yaml").read_text(encoding="utf-8"))


def load_catalogue_map() -> Dict[str, Dict[str, Any]]:
    data = load_catalogue()
    return {item["id"]: item for item in data["interventions"]}


def load_parameters() -> Dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / "parameters.yaml").read_text(encoding="utf-8"))


def load_rubric() -> Dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / "rubric.yaml").read_text(encoding="utf-8"))
