"use client";

import type L from "leaflet";
import { useEffect, useMemo, useRef } from "react";
import type { LayerVisibility } from "@/components/builder/VillageCanvas";
import type {
  InterventionCatalogueItem,
  PlacementValidationItem,
  PlanPlacement,
  WardTwinGrid,
} from "@/lib/api/types";

interface RealWardLeafletMapProps {
  grid: WardTwinGrid;
  catalogue: InterventionCatalogueItem[];
  placements: PlanPlacement[];
  layers: LayerVisibility;
  selectedTile: { x: number; y: number } | null;
  hoverTile: { x: number; y: number } | null;
  hoverValidation: PlacementValidationItem | null;
  selectedPlacementIndex: number | null;
  onTileHover: (tile: { x: number; y: number } | null) => void;
  onTileClick: (tile: { x: number; y: number }) => void;
}

const DEFAULT_BOUNDS = {
  south: 13.0814,
  north: 13.084,
  west: 80.269,
  east: 80.2724,
};

function tileToLatLngBounds(
  grid: WardTwinGrid,
  x: number,
  y: number,
): [[number, number], [number, number]] {
  const b = grid.geoBounds ?? DEFAULT_BOUNDS;
  const latStep = (b.north - b.south) / grid.height;
  const lngStep = (b.east - b.west) / grid.width;
  const north = b.north - y * latStep;
  const south = north - latStep;
  const west = b.west + x * lngStep;
  const east = west + lngStep;
  return [
    [south, west],
    [north, east],
  ];
}

function latLngToTile(
  grid: WardTwinGrid,
  lat: number,
  lng: number,
): { x: number; y: number } | null {
  const b = grid.geoBounds ?? DEFAULT_BOUNDS;
  if (lat < b.south || lat > b.north || lng < b.west || lng > b.east) return null;
  const x = Math.floor(((lng - b.west) / (b.east - b.west)) * grid.width);
  const y = Math.floor(((b.north - lat) / (b.north - b.south)) * grid.height);
  if (x < 0 || y < 0 || x >= grid.width || y >= grid.height) return null;
  return { x, y };
}

export function RealWardLeafletMap({
  grid,
  catalogue,
  placements,
  layers,
  selectedTile,
  hoverTile,
  hoverValidation,
  selectedPlacementIndex,
  onTileHover,
  onTileClick,
}: RealWardLeafletMapProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const leafletRef = useRef<typeof L | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const overlayGroupRef = useRef<L.LayerGroup | null>(null);

  const callbacksRef = useRef({ onTileHover, onTileClick });
  useEffect(() => {
    callbacksRef.current = { onTileHover, onTileClick };
  }, [onTileHover, onTileClick]);

  const bounds = useMemo(() => grid.geoBounds ?? DEFAULT_BOUNDS, [grid.geoBounds]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    let cancelled = false;

    import("leaflet").then((mod) => {
      if (cancelled || !hostRef.current) return;
      const leaflet = mod.default;
      leafletRef.current = leaflet;

      const map = leaflet.map(host, {
        zoomControl: false,
        attributionControl: true,
      });

      leaflet
        .tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
          attribution: "&copy; OpenStreetMap contributors",
          maxZoom: 20,
        })
        .addTo(map);

      const wmsUrl = process.env.NEXT_PUBLIC_GEOSERVER_WMS_URL;
      if (wmsUrl) {
        leaflet.tileLayer
          .wms(wmsUrl, {
            layers: process.env.NEXT_PUBLIC_GEOSERVER_WMS_LAYER ?? "civic_balance:wards",
            format: "image/png",
            transparent: true,
            attribution: "GeoServer WMS",
          })
          .addTo(map);
      }

      map.fitBounds([
        [bounds.south, bounds.west],
        [bounds.north, bounds.east],
      ]);

      const boundaryGroup = leaflet.layerGroup().addTo(map);
      const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
      if (apiBase) {
        fetch(`${apiBase}/api/wards/geojson`)
          .then((r) => (r.ok ? r.json() : null))
          .then((fc) => {
            if (cancelled || !fc?.features) return;
            const feat = fc.features.find(
              (f: { id?: string; properties?: { id?: string } }) =>
                f.id === grid.wardId || f.properties?.id === grid.wardId,
            );
            if (feat) {
              leaflet
                .geoJSON(feat, {
                  style: {
                    color: "#059669",
                    weight: 2.5,
                    dashArray: "6 4",
                    fillColor: "#10b981",
                    fillOpacity: 0.06,
                  },
                })
                .addTo(boundaryGroup);
            }
          })
          .catch(() => {
            // Offline / fixture mode: bounds rectangle still renders tiles cleanly
          });
      }

      const group = leaflet.layerGroup().addTo(map);
      mapRef.current = map;
      overlayGroupRef.current = group;

      map.on("mousemove", (e: L.LeafletMouseEvent) => {
        callbacksRef.current.onTileHover(latLngToTile(grid, e.latlng.lat, e.latlng.lng));
      });
      map.on("click", (e: L.LeafletMouseEvent) => {
        const tile = latLngToTile(grid, e.latlng.lat, e.latlng.lng);
        if (tile) callbacksRef.current.onTileClick(tile);
      });
    });

    return () => {
      cancelled = true;
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
      }
      overlayGroupRef.current = null;
    };
  }, [grid, bounds]);

  useEffect(() => {
    const leaflet = leafletRef.current;
    const group = overlayGroupRef.current;
    if (!leaflet || !group) return;

    group.clearLayers();
    const catById = new Map(catalogue.map((c) => [c.id, c]));

    // Ward outer boundary
    leaflet
      .rectangle(
        [
          [bounds.south, bounds.west],
          [bounds.north, bounds.east],
        ],
        { color: "#1b6b3a", weight: 2, fillOpacity: 0.04, interactive: false },
      )
      .addTo(group);

    // Flood-prone & existing asset overlays
    for (let y = 0; y < grid.height; y++) {
      for (let x = 0; x < grid.width; x++) {
        const land = grid.layers.landUse[y][x];
        const asset = grid.layers.existingAssets[y][x];

        if (layers.flood && land === "flood_basin") {
          leaflet
            .rectangle(tileToLatLngBounds(grid, x, y), {
              color: "#0284c7",
              weight: 0.5,
              fillColor: "#38bdf8",
              fillOpacity: 0.35,
              interactive: false,
            })
            .addTo(group);
        }

        if (layers.assets && asset) {
          const [[s, w], [n, e]] = tileToLatLngBounds(grid, x, y);
          leaflet
            .circleMarker([(s + n) / 2, (w + e) / 2], {
              radius: 5,
              color: "#ffffff",
              weight: 1.5,
              fillColor: asset === "drain" ? "#0ea5e9" : asset === "tree" ? "#16a34a" : "#eab308",
              fillOpacity: 0.9,
              interactive: false,
            })
            .addTo(group);
        }
      }
    }

    // Placed interventions
    placements.forEach((p, idx) => {
      const [[s, w], [n, e]] = tileToLatLngBounds(grid, p.x, p.y);
      const item = catById.get(p.interventionId);
      const isSelected = idx === selectedPlacementIndex;
      leaflet
        .circleMarker([(s + n) / 2, (w + e) / 2], {
          radius: isSelected ? 9 : 7,
          color: isSelected ? "#fef08a" : "#ffffff",
          weight: isSelected ? 3 : 2,
          fillColor: "#1b6b3a",
          fillOpacity: 0.95,
          interactive: false,
        })
        .bindTooltip(item?.name ?? p.interventionId)
        .addTo(group);
    });

    // Selected tile outline
    if (selectedTile) {
      leaflet
        .rectangle(tileToLatLngBounds(grid, selectedTile.x, selectedTile.y), {
          color: "#ffffff",
          weight: 2,
          fillOpacity: 0,
          interactive: false,
        })
        .addTo(group);
    }

    // Green/Red placement validity ghost
    if (hoverTile && hoverValidation) {
      const color = hoverValidation.valid ? "#22c55e" : "#ef4444";
      leaflet
        .rectangle(tileToLatLngBounds(grid, hoverTile.x, hoverTile.y), {
          color,
          weight: 2.5,
          fillColor: color,
          fillOpacity: 0.4,
          interactive: false,
        })
        .addTo(group);
    }
  }, [
    grid,
    bounds,
    catalogue,
    placements,
    layers,
    selectedTile,
    hoverTile,
    hoverValidation,
    selectedPlacementIndex,
  ]);

  return (
    <div
      ref={hostRef}
      data-testid="real-ward-map"
      className="relative h-full w-full overflow-hidden bg-slate-100"
    />
  );
}
