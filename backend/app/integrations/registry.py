from __future__ import annotations

from dataclasses import dataclass

from app.gis.adapter import ReferenceGISAdapter
from app.integrations.contracts import GISAdapter, OptimizerAdapter, ScoringAdapter, SimulationAdapter
from app.optimizer.engine import ReferenceOptimizerAdapter
from app.scoring.engine import ReferenceScoringAdapter
from app.simulation.engine import ReferenceSimulationAdapter


@dataclass
class AdapterRegistry:
    gis: GISAdapter
    simulation: SimulationAdapter
    scoring: ScoringAdapter
    optimizer: OptimizerAdapter


_registry = AdapterRegistry(
    gis=ReferenceGISAdapter(),
    simulation=ReferenceSimulationAdapter(),
    scoring=ReferenceScoringAdapter(),
    optimizer=ReferenceOptimizerAdapter(),
)


def get_adapters() -> AdapterRegistry:
    return _registry


def override_adapters(
    *,
    gis: GISAdapter | None = None,
    simulation: SimulationAdapter | None = None,
    scoring: ScoringAdapter | None = None,
    optimizer: OptimizerAdapter | None = None,
) -> None:
    """Hook allowing Members 4 & 5 modules or tests to inject official engines cleanly."""
    if gis is not None:
        _registry.gis = gis
    if simulation is not None:
        _registry.simulation = simulation
    if scoring is not None:
        _registry.scoring = scoring
    if optimizer is not None:
        _registry.optimizer = optimizer
