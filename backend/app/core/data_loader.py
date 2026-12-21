from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.core.config import get_settings


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected YAML mapping in {path}")
    return data


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


@lru_cache(maxsize=1)
def load_catalogue_config() -> dict[str, Any]:
    return _load_yaml(get_settings().config_dir / "catalogue.yaml")


@lru_cache(maxsize=1)
def load_parameters_config() -> dict[str, Any]:
    return _load_yaml(get_settings().config_dir / "parameters.yaml")


@lru_cache(maxsize=1)
def load_rubric_config() -> dict[str, Any]:
    return _load_yaml(get_settings().config_dir / "rubric.yaml")


@lru_cache(maxsize=1)
def load_wards_dataset() -> dict[str, Any]:
    return _load_json(get_settings().data_dir / "wards.json")


@lru_cache(maxsize=1)
def load_sample_plans_dataset() -> dict[str, Any]:
    return _load_json(get_settings().data_dir / "sample_plans.json")


@lru_cache(maxsize=1)
def load_ward_boundaries_geojson() -> dict[str, Any]:
    return _load_json(get_settings().data_dir / "ward_boundaries.geojson")


def clear_config_caches() -> None:
    load_catalogue_config.cache_clear()
    load_parameters_config.cache_clear()
    load_rubric_config.cache_clear()
    load_wards_dataset.cache_clear()
    load_sample_plans_dataset.cache_clear()
    load_ward_boundaries_geojson.cache_clear()
