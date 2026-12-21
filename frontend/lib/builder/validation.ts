import type {
  InterventionCatalogueItem,
  PlacementValidationItem,
  PlanInput,
  PlanPlacement,
  PlanValidationResult,
  WardSummary,
  WardTwinGrid,
} from "@/lib/api/types";

export function validateTilePlacement(
  grid: WardTwinGrid,
  item: InterventionCatalogueItem,
  x: number,
  y: number,
  otherPlacements: PlanPlacement[],
): PlacementValidationItem {
  if (x < 0 || y < 0 || x >= grid.width || y >= grid.height) {
    return { x, y, interventionId: item.id, valid: false, reason: "Outside ward boundary" };
  }

  const ownership = grid.layers.ownership[y][x];
  const landUse = grid.layers.landUse[y][x];
  const existingAsset = grid.layers.existingAssets[y][x];

  if (item.placementRules.publicLandOnly && ownership !== "public") {
    return { x, y, interventionId: item.id, valid: false, reason: "Private land — public land only" };
  }

  if (item.placementRules.disallowOnBuildingsOrRoads && (landUse === "building" || landUse === "road")) {
    return {
      x,
      y,
      interventionId: item.id,
      valid: false,
      reason: `Cannot place on ${landUse}`,
    };
  }

  if (!item.placementRules.disallowOnBuildingsOrRoads && landUse === "building") {
    return { x, y, interventionId: item.id, valid: false, reason: "Cannot place on building" };
  }

  if (existingAsset) {
    return {
      x,
      y,
      interventionId: item.id,
      valid: false,
      reason: `Tile already has ${existingAsset}`,
    };
  }

  // Approximate local slope from neighbor elevation difference
  const elev = grid.layers.elevation[y][x];
  const rightElev = x + 1 < grid.width ? grid.layers.elevation[y][x + 1] : elev;
  const downElev = y + 1 < grid.height ? grid.layers.elevation[y + 1][x] : elev;
  const maxDrop = Math.max(Math.abs(elev - rightElev), Math.abs(elev - downElev));
  const slopePercent = (maxDrop / grid.tileSizeMeters) * 100;
  if (slopePercent > item.placementRules.maxSlopePercent) {
    return {
      x,
      y,
      interventionId: item.id,
      valid: false,
      reason: `Slope too steep (${Math.round(slopePercent)}%)`,
    };
  }

  const occupiedSameTile = otherPlacements.some((p) => p.x === x && p.y === y);
  if (occupiedSameTile) {
    return { x, y, interventionId: item.id, valid: false, reason: "Tile already occupied" };
  }

  if (item.placementRules.minDistanceMeters > grid.tileSizeMeters) {
    const minTiles = item.placementRules.minDistanceMeters / grid.tileSizeMeters;
    const tooClose = otherPlacements.some(
      (p) =>
        p.interventionId === item.id &&
        Math.hypot(p.x - x, p.y - y) < minTiles,
    );
    if (tooClose) {
      return {
        x,
        y,
        interventionId: item.id,
        valid: false,
        reason: `Minimum ${item.placementRules.minDistanceMeters}m spacing required`,
      };
    }
  }

  return { x, y, interventionId: item.id, valid: true, reason: "Valid public land" };
}

export function validatePlanLocally(
  grid: WardTwinGrid,
  ward: WardSummary,
  catalogue: InterventionCatalogueItem[],
  plan: PlanInput,
): PlanValidationResult {
  const byId = new Map(catalogue.map((c) => [c.id, c]));
  const gateFailures: string[] = [];
  const placementResults: PlacementValidationItem[] = [];

  if (plan.placements.length === 0) {
    gateFailures.push("Add at least one intervention before submitting.");
  }

  let totalCostInr = 0;
  plan.placements.forEach((placement, idx) => {
    const item = byId.get(placement.interventionId);
    if (!item) {
      gateFailures.push(`Unknown intervention: ${placement.interventionId}`);
      return;
    }
    totalCostInr += item.costInr;
    const others = plan.placements.filter((_, i) => i !== idx);
    const res = validateTilePlacement(grid, item, placement.x, placement.y, others);
    placementResults.push(res);
    if (!res.valid) {
      gateFailures.push(`Tile (${placement.x}, ${placement.y}) ${item.name}: ${res.reason}`);
    }
  });

  const budgetLimitInr =
    plan.budgetPool === "csr" ? ward.csrPoolInr : ward.municipalBudgetInr;
  if (totalCostInr > budgetLimitInr) {
    gateFailures.push(
      `Total cost Rs ${(totalCostInr / 100000).toFixed(2)} lakh exceeds ${plan.budgetPool} budget (Rs ${(budgetLimitInr / 100000).toFixed(2)} lakh).`,
    );
  }

  return {
    valid: gateFailures.length === 0,
    totalCostInr,
    budgetLimitInr,
    gateFailures,
    placementResults,
  };
}
