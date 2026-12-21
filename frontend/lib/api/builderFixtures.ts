import type { InterventionCatalogueItem, WardTwinGrid } from "./types";

export const INTERVENTION_CATALOGUE: InterventionCatalogueItem[] = [
  {
    id: "storm-drain",
    name: "Storm Drain",
    nameTa: "மழைநீர் வடிகால்",
    category: "flood",
    costInr: 220000,
    buildTimeDays: 14,
    effectRadiusMeters: 40,
    capacity: 120,
    placementRules: {
      publicLandOnly: true,
      maxSlopePercent: 12,
      minDistanceMeters: 10,
      disallowOnBuildingsOrRoads: true,
    },
  },
  {
    id: "rainwater-tank",
    name: "Rainwater Tank",
    nameTa: "மழைநீர் சேமிப்புத் தொட்டி",
    category: "water",
    costInr: 150000,
    buildTimeDays: 10,
    effectRadiusMeters: 30,
    capacity: 80,
    placementRules: {
      publicLandOnly: true,
      maxSlopePercent: 8,
      minDistanceMeters: 10,
      disallowOnBuildingsOrRoads: true,
    },
  },
  {
    id: "percolation-pit",
    name: "Percolation Pit",
    nameTa: "நிலத்தடி நீர் உறிஞ்சு குழி",
    category: "water",
    costInr: 65000,
    buildTimeDays: 5,
    effectRadiusMeters: 25,
    capacity: 45,
    placementRules: {
      publicLandOnly: true,
      maxSlopePercent: 10,
      minDistanceMeters: 10,
      disallowOnBuildingsOrRoads: true,
    },
  },
  {
    id: "bio-swale",
    name: "Bio-Swale",
    nameTa: "பசுமை வடிகால்",
    category: "flood",
    costInr: 110000,
    buildTimeDays: 8,
    effectRadiusMeters: 35,
    capacity: 75,
    placementRules: {
      publicLandOnly: true,
      maxSlopePercent: 10,
      minDistanceMeters: 10,
      disallowOnBuildingsOrRoads: true,
    },
  },
  {
    id: "tree-cluster",
    name: "Tree Cluster",
    nameTa: "மரக் கூட்டம்",
    category: "green",
    costInr: 45000,
    buildTimeDays: 4,
    effectRadiusMeters: 30,
    capacity: 60,
    placementRules: {
      publicLandOnly: true,
      maxSlopePercent: 15,
      minDistanceMeters: 10,
      disallowOnBuildingsOrRoads: true,
    },
  },
  {
    id: "waste-point",
    name: "Waste Collection Point",
    nameTa: "குப்பை சேகரிப்பு மையம்",
    category: "waste",
    costInr: 85000,
    buildTimeDays: 6,
    effectRadiusMeters: 60,
    capacity: 150,
    placementRules: {
      publicLandOnly: true,
      maxSlopePercent: 8,
      minDistanceMeters: 20,
      disallowOnBuildingsOrRoads: true,
    },
  },
  {
    id: "streetlight",
    name: "Solar Streetlight",
    nameTa: "சூரிய ஒளி தெருவிளக்கு",
    category: "lighting",
    costInr: 35000,
    buildTimeDays: 3,
    effectRadiusMeters: 25,
    capacity: 40,
    placementRules: {
      publicLandOnly: true,
      maxSlopePercent: 15,
      minDistanceMeters: 10,
      disallowOnBuildingsOrRoads: true,
    },
  },
  {
    id: "footpath",
    name: "Accessible Footpath",
    nameTa: "நடைபாதை",
    category: "access",
    costInr: 95000,
    buildTimeDays: 9,
    effectRadiusMeters: 40,
    capacity: 100,
    placementRules: {
      publicLandOnly: true,
      maxSlopePercent: 10,
      minDistanceMeters: 0,
      disallowOnBuildingsOrRoads: true,
    },
  },
  {
    id: "road-repair",
    name: "Permeable Road Repair",
    nameTa: "சாலை சீரமைப்பு",
    category: "access",
    costInr: 180000,
    buildTimeDays: 12,
    effectRadiusMeters: 35,
    capacity: 110,
    placementRules: {
      publicLandOnly: true,
      maxSlopePercent: 12,
      minDistanceMeters: 0,
      disallowOnBuildingsOrRoads: false,
    },
  },
  {
    id: "toilet-block",
    name: "Community Toilet Block",
    nameTa: "பொது கழிப்பறை",
    category: "waste",
    costInr: 210000,
    buildTimeDays: 18,
    effectRadiusMeters: 70,
    capacity: 160,
    placementRules: {
      publicLandOnly: true,
      maxSlopePercent: 8,
      minDistanceMeters: 20,
      disallowOnBuildingsOrRoads: true,
    },
  },
];

export function buildSyntheticWardGrid(wardId: string): WardTwinGrid {
  const width = 18;
  const height = 14;
  const seed = wardId.split("").reduce((acc, ch) => acc + ch.charCodeAt(0), 0);

  const elevation: number[][] = [];
  const landUse: string[][] = [];
  const population: number[][] = [];
  const ownership: ("public" | "private")[][] = [];
  const existingAssets: string[][] = [];

  for (let y = 0; y < height; y++) {
    const elevRow: number[] = [];
    const landRow: string[] = [];
    const popRow: number[] = [];
    const ownRow: ("public" | "private")[] = [];
    const assetRow: string[] = [];

    for (let x = 0; x < width; x++) {
      // Create a realistic lowland basin in the middle-right for flood-prone wards
      const baseElev = 18 - Math.abs(x - 10) * 0.4 - Math.abs(y - 7) * 0.3;
      const basinDip = x >= 8 && x <= 14 && y >= 6 && y <= 11 ? 4.5 : 0;
      const elev = Math.max(4, Math.round((baseElev - basinDip + ((x + y + seed) % 3) * 0.4) * 10) / 10);

      const isMainRoad = y === 5 || x === 6;
      const isBuilding =
        !isMainRoad &&
        ((x >= 2 && x <= 4 && y >= 2 && y <= 3) ||
          (x >= 8 && x <= 10 && y >= 2 && y <= 3) ||
          (x >= 2 && x <= 4 && y >= 8 && y <= 10) ||
          (x >= 13 && x <= 15 && y >= 2 && y <= 4));
      const isPrivateYard =
        !isMainRoad &&
        !isBuilding &&
        ((x === 5 && y >= 2 && y <= 4) || (x === 12 && y >= 2 && y <= 4));
      const isSteep = x <= 1 && y <= 2;

      let tileLand = "grass";
      if (isMainRoad) tileLand = "road";
      else if (isBuilding) tileLand = "building";
      else if (elev < 11.5) tileLand = "flood_basin";
      else if (x >= 14 && y >= 8) tileLand = "park";

      const tileOwnership: "public" | "private" =
        isBuilding || isPrivateYard ? "private" : "public";

      let asset = "";
      if (x === 7 && y === 5) asset = "light";
      if (x === 15 && y === 9) asset = "tree";
      if (x === 9 && y === 6) asset = "drain";

      elevRow.push(isSteep ? elev + 9 : elev);
      landRow.push(tileLand);
      popRow.push(isBuilding ? 42 : tileLand === "flood_basin" ? 18 : 8);
      ownRow.push(tileOwnership);
      assetRow.push(asset);
    }

    elevation.push(elevRow);
    landUse.push(landRow);
    population.push(popRow);
    ownership.push(ownRow);
    existingAssets.push(assetRow);
  }

  const wardOffsets: Record<string, [number, number]> = {
    "ward-01": [13.0827, 80.2707],
    "ward-02": [13.0765, 80.2615],
    "ward-03": [13.089, 80.258],
    "ward-04": [13.079, 80.279],
    "ward-05": [13.071, 80.274],
  };
  const [baseLat, baseLng] = wardOffsets[wardId] ?? [13.0827, 80.2707];
  const latSpan = height * 0.00018;
  const lngSpan = width * 0.00018;

  return {
    wardId,
    tileSizeMeters: 10,
    width,
    height,
    isSynthetic: true,
    geoBounds: {
      south: baseLat - latSpan / 2,
      north: baseLat + latSpan / 2,
      west: baseLng - lngSpan / 2,
      east: baseLng + lngSpan / 2,
    },
    layers: {
      elevation,
      landUse,
      population,
      ownership,
      existingAssets,
    },
  };
}
