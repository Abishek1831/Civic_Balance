"use client";

import { Application, Container, Graphics } from "pixi.js";
import { useEffect, useRef } from "react";
import type {
  InterventionCatalogueItem,
  PlacementValidationItem,
  PlanPlacement,
  WardTwinGrid,
} from "@/lib/api/types";

export interface LayerVisibility {
  terrain: boolean;
  flood: boolean;
  population: boolean;
  assets: boolean;
}

interface VillageCanvasProps {
  grid: WardTwinGrid;
  catalogue: InterventionCatalogueItem[];
  placements: PlanPlacement[];
  layers: LayerVisibility;
  selectedTile: { x: number; y: number } | null;
  hoverTile: { x: number; y: number } | null;
  hoverValidation: PlacementValidationItem | null;
  selectedPlacementIndex: number | null;
  zoom: number;
  resetSignal: number;
  onTileHover: (tile: { x: number; y: number } | null) => void;
  onTileClick: (tile: { x: number; y: number }) => void;
}

const TILE_W = 56;
const TILE_H = 28;

function gridToIso(x: number, y: number): { isoX: number; isoY: number } {
  return {
    isoX: (x - y) * (TILE_W / 2),
    isoY: (x + y) * (TILE_H / 2),
  };
}

function isoToGrid(isoX: number, isoY: number): { x: number; y: number } {
  const gx = (isoX / (TILE_W / 2) + isoY / (TILE_H / 2)) / 2;
  const gy = (isoY / (TILE_H / 2) - isoX / (TILE_W / 2)) / 2;
  return { x: Math.floor(gx), y: Math.floor(gy) };
}

function drawDiamond(g: Graphics, cx: number, cy: number, w: number, h: number) {
  g.moveTo(cx, cy);
  g.lineTo(cx + w / 2, cy + h / 2);
  g.lineTo(cx, cy + h);
  g.lineTo(cx - w / 2, cy + h / 2);
  g.closePath();
}

const CATEGORY_COLORS: Record<InterventionCatalogueItem["category"], number> = {
  flood: 0x0284c7,
  water: 0x0d9488,
  waste: 0xd97706,
  green: 0x16a34a,
  lighting: 0xeab308,
  access: 0x7c3aed,
};

export function VillageCanvas({
  grid,
  catalogue,
  placements,
  layers,
  selectedTile,
  hoverTile,
  hoverValidation,
  selectedPlacementIndex,
  zoom,
  resetSignal,
  onTileHover,
  onTileClick,
}: VillageCanvasProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const appRef = useRef<Application | null>(null);
  const worldRef = useRef<Container | null>(null);
  const mapLayerRef = useRef<Graphics | null>(null);
  const overlayLayerRef = useRef<Graphics | null>(null);

  const callbacksRef = useRef({ onTileHover, onTileClick });
  useEffect(() => {
    callbacksRef.current = { onTileHover, onTileClick };
  }, [onTileHover, onTileClick]);

  // Initialize PixiJS application once
  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    let destroyed = false;
    const app = new Application();

    const init = async () => {
      await app.init({
        resizeTo: host,
        backgroundColor: 0xeef8f1,
        antialias: true,
        resolution: typeof window !== "undefined" ? Math.min(window.devicePixelRatio || 1, 2) : 1,
        autoDensity: true,
      });

      if (destroyed) {
        app.destroy(true);
        return;
      }

      host.innerHTML = "";
      host.appendChild(app.canvas);
      app.canvas.style.display = "block";
      app.canvas.style.touchAction = "none";

      const world = new Container();
      world.x = host.clientWidth / 2;
      world.y = 96;
      world.scale.set(zoom);

      const mapLayer = new Graphics();
      const overlayLayer = new Graphics();
      world.addChild(mapLayer);
      world.addChild(overlayLayer);
      app.stage.addChild(world);

      appRef.current = app;
      worldRef.current = world;
      mapLayerRef.current = mapLayer;
      overlayLayerRef.current = overlayLayer;

      // Pan & click handling
      let dragging = false;
      let moved = false;
      let startX = 0;
      let startY = 0;
      let worldStartX = 0;
      let worldStartY = 0;

      const onPointerDown = (e: PointerEvent) => {
        dragging = true;
        moved = false;
        startX = e.clientX;
        startY = e.clientY;
        worldStartX = world.x;
        worldStartY = world.y;
      };

      const onPointerMove = (e: PointerEvent) => {
        const rect = app.canvas.getBoundingClientRect();
        const localX = (e.clientX - rect.left - world.x) / world.scale.x;
        const localY = (e.clientY - rect.top - world.y) / world.scale.y;
        const tile = isoToGrid(localX, localY);

        if (tile.x >= 0 && tile.y >= 0 && tile.x < grid.width && tile.y < grid.height) {
          callbacksRef.current.onTileHover(tile);
        } else {
          callbacksRef.current.onTileHover(null);
        }

        if (!dragging) return;
        const dx = e.clientX - startX;
        const dy = e.clientY - startY;
        if (Math.hypot(dx, dy) > 6) moved = true;
        if (moved) {
          world.x = worldStartX + dx;
          world.y = worldStartY + dy;
        }
      };

      const onPointerUp = (e: PointerEvent) => {
        if (dragging && !moved) {
          const rect = app.canvas.getBoundingClientRect();
          const localX = (e.clientX - rect.left - world.x) / world.scale.x;
          const localY = (e.clientY - rect.top - world.y) / world.scale.y;
          const tile = isoToGrid(localX, localY);
          if (tile.x >= 0 && tile.y >= 0 && tile.x < grid.width && tile.y < grid.height) {
            callbacksRef.current.onTileClick(tile);
          }
        }
        dragging = false;
      };

      app.canvas.addEventListener("pointerdown", onPointerDown);
      window.addEventListener("pointermove", onPointerMove);
      window.addEventListener("pointerup", onPointerUp);

      return () => {
        app.canvas.removeEventListener("pointerdown", onPointerDown);
        window.removeEventListener("pointermove", onPointerMove);
        window.removeEventListener("pointerup", onPointerUp);
      };
    };

    let cleanupListeners: (() => void) | undefined;
    init().then((fn) => {
      cleanupListeners = fn;
    });

    return () => {
      destroyed = true;
      cleanupListeners?.();
      if (appRef.current) {
        appRef.current.destroy(true);
        appRef.current = null;
      }
      worldRef.current = null;
      mapLayerRef.current = null;
      overlayLayerRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [grid.wardId]);

  // Sync zoom & reset view
  useEffect(() => {
    if (worldRef.current) {
      worldRef.current.scale.set(zoom);
    }
  }, [zoom]);

  useEffect(() => {
    if (worldRef.current && hostRef.current) {
      worldRef.current.x = hostRef.current.clientWidth / 2;
      worldRef.current.y = 96;
    }
  }, [resetSignal]);

  // Render village tiles, buildings, assets, placements, and validity ghost
  useEffect(() => {
    const mapLayer = mapLayerRef.current;
    const overlayLayer = overlayLayerRef.current;
    if (!mapLayer || !overlayLayer) return;

    mapLayer.clear();
    overlayLayer.clear();

    const catById = new Map(catalogue.map((c) => [c.id, c]));

    for (let y = 0; y < grid.height; y++) {
      for (let x = 0; x < grid.width; x++) {
        const { isoX, isoY } = gridToIso(x, y);
        const land = grid.layers.landUse[y][x];
        const ownership = grid.layers.ownership[y][x];
        const elev = grid.layers.elevation[y][x];
        const pop = grid.layers.population[y][x];
        const asset = grid.layers.existingAssets[y][x];

        // Base Clash-style grass checkerboard
        let fill = (x + y) % 2 === 0 ? 0x62b84a : 0x56aa40;
        if (land === "road") fill = 0x8b867d;
        else if (land === "park") fill = 0x3b9c4a;
        else if (ownership === "private" && land !== "building") fill = 0x839e59;

        if (layers.terrain && elev > 18) {
          fill = 0x739954;
        }
        if (layers.flood && land === "flood_basin") {
          fill = 0x3898ec;
        }

        drawDiamond(mapLayer, isoX, isoY, TILE_W, TILE_H);
        mapLayer.fill(fill);
        mapLayer.stroke({ width: 1, color: 0x356b29, alpha: 0.35 });

        // 2.5D village buildings
        if (land === "building") {
          const wallH = 14;
          mapLayer.poly([
            isoX - TILE_W / 2 + 6,
            isoY + TILE_H / 2,
            isoX,
            isoY + TILE_H - 3,
            isoX,
            isoY + TILE_H - 3 - wallH,
            isoX - TILE_W / 2 + 6,
            isoY + TILE_H / 2 - wallH,
          ]);
          mapLayer.fill(0xe2d5be);

          mapLayer.poly([
            isoX,
            isoY + TILE_H - 3,
            isoX + TILE_W / 2 - 6,
            isoY + TILE_H / 2,
            isoX + TILE_W / 2 - 6,
            isoY + TILE_H / 2 - wallH,
            isoX,
            isoY + TILE_H - 3 - wallH,
          ]);
          mapLayer.fill(0xc9b89c);

          drawDiamond(mapLayer, isoX, isoY - wallH + 2, TILE_W - 12, TILE_H - 6);
          mapLayer.fill(0xb94a38);
          mapLayer.stroke({ width: 1, color: 0x7f2d20 });
        }

        // Population density heat dot
        if (layers.population && pop >= 18) {
          mapLayer.circle(isoX, isoY + TILE_H / 2, Math.min(8, 3 + pop / 10));
          mapLayer.fill({ color: 0xf97316, alpha: 0.55 });
        }

        // Existing municipal assets
        if (layers.assets && asset) {
          const assetColor =
            asset === "drain" ? 0x0ea5e9 : asset === "tree" ? 0x15803d : 0xfacc15;
          mapLayer.circle(isoX, isoY + TILE_H / 2 - 2, 6);
          mapLayer.fill(assetColor);
          mapLayer.stroke({ width: 1.5, color: 0xffffff });
        }
      }
    }

    // Render placed interventions
    placements.forEach((p, idx) => {
      const { isoX, isoY } = gridToIso(p.x, p.y);
      const item = catById.get(p.interventionId);
      const color = item ? CATEGORY_COLORS[item.category] : 0x1b6b3a;
      const isSelected = idx === selectedPlacementIndex;

      if (isSelected) {
        drawDiamond(overlayLayer, isoX, isoY, TILE_W, TILE_H);
        overlayLayer.stroke({ width: 3, color: 0xfef08a });
      }

      // Raised 2.5D structure marker
      overlayLayer.roundRect(isoX - 10, isoY + TILE_H / 2 - 14, 20, 16, 4);
      overlayLayer.fill(color);
      overlayLayer.stroke({ width: 2, color: 0xffffff });
    });

    // Render selected tile cursor
    if (selectedTile) {
      const { isoX, isoY } = gridToIso(selectedTile.x, selectedTile.y);
      drawDiamond(overlayLayer, isoX, isoY, TILE_W, TILE_H);
      overlayLayer.stroke({ width: 2, color: 0xffffff, alpha: 0.9 });
    }

    // Render green/red placement validity ghost
    if (hoverTile && hoverValidation) {
      const { isoX, isoY } = gridToIso(hoverTile.x, hoverTile.y);
      const ghostColor = hoverValidation.valid ? 0x22c55e : 0xef4444;
      drawDiamond(overlayLayer, isoX, isoY, TILE_W, TILE_H);
      overlayLayer.fill({ color: ghostColor, alpha: 0.45 });
      overlayLayer.stroke({ width: 2.5, color: ghostColor });
    }
  }, [grid, catalogue, placements, layers, selectedTile, hoverTile, hoverValidation, selectedPlacementIndex]);

  return (
    <div
      ref={hostRef}
      data-testid="village-canvas"
      className="relative h-full w-full select-none overflow-hidden rounded-2xl border border-[var(--civic-slate-200)] bg-[#eef8f1] shadow-inner"
    />
  );
}
