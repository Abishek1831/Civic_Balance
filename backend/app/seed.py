"""Idempotent seed script for PostgreSQL or in-memory verification."""
from __future__ import annotations

from backend.app.store import store


def run_seed() -> None:
    store.reset_and_seed()
    print(
        f"Seeded {len(store.wards)} synthetic wards, "
        f"{len(store.catalogue_map)} interventions, "
        f"{len(store.plans)} sample plans, and {len(store.users)} demo users."
    )


if __name__ == "__main__":
    run_seed()
