"use client";

import {
  ArrowLeft,
  Check,
  Droplets,
  Lightbulb,
  Move,
  Recycle,
  Redo2,
  RotateCcw,
  Route,
  Trash2,
  Trees,
  Undo2,
  Waves,
  X,
  ZoomIn,
  ZoomOut,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { RealWardLeafletMap } from "@/components/builder/RealWardLeafletMap";
import { VillageCanvas, type LayerVisibility } from "@/components/builder/VillageCanvas";
import { StormTestPanel } from "@/components/simulation/StormTestPanel";
import { ApiClientError, getApiClient } from "@/lib/api/client";
import type {
  InterventionCatalogueItem,
  PlanInput,
  PlanPlacement,
  PlanRecord,
  ScoreCard,
  SimResult,
  WardSummary,
  WardTwinGrid,
} from "@/lib/api/types";
import { validatePlanLocally, validateTilePlacement } from "@/lib/builder/validation";
import { useI18n } from "@/lib/i18n/I18nContext";

const CATEGORY_ICONS: Record<string, LucideIcon> = {
  flood: Waves,
  water: Droplets,
  waste: Recycle,
  green: Trees,
  green_heat: Trees,
  lighting: Lightbulb,
  access: Route,
};

const MAX_BUILDERS = 3;
const SIMPLE_MODE_IDS = new Set([
  "storm-drain",
  "storm_drain",
  "rainwater-tank",
  "rainwater_tank",
  "tree-cluster",
  "tree_cluster",
  "streetlight",
]);

function formatLakhs(inr: number): string {
  return `Rs ${(inr / 100000).toFixed(2)} L`;
}

export function CommunityBuilderWorkspace() {
  const { lang, setLang, simpleMode, setSimpleMode, communityHallMode, setCommunityHallMode, t } =
    useI18n();
  const searchParams = useSearchParams();
  const requestedWardId = searchParams.get("wardId") ?? "ward-01";
  const forkPlanId = searchParams.get("forkPlanId");

  const [wards, setWards] = useState<WardSummary[]>([]);
  const [grid, setGrid] = useState<WardTwinGrid | null>(null);
  const [catalogue, setCatalogue] = useState<InterventionCatalogueItem[]>([]);
  const [loading, setLoading] = useState(true);

  const [planTitle, setPlanTitle] = useState("Ward Resilience Plan");
  const [budgetPool, setBudgetPool] = useState<"municipal" | "csr">("municipal");
  const [planId, setPlanId] = useState<string | undefined>(undefined);
  const [savedRecord, setSavedRecord] = useState<PlanRecord | null>(null);

  // Undo/Redo history for placements
  const [history, setHistory] = useState<PlanPlacement[][]>([[]]);
  const [historyIndex, setHistoryIndex] = useState(0);
  const placements = useMemo(() => history[historyIndex] ?? [], [history, historyIndex]);

  const [selectedToolId, setSelectedToolId] = useState<string | null>(null);
  const [facilityQuery, setFacilityQuery] = useState("");
  const [selectedPlacementIndex, setSelectedPlacementIndex] = useState<number | null>(null);
  const [movingPlacementIndex, setMovingPlacementIndex] = useState<number | null>(null);

  const [mapMode, setMapMode] = useState<"village" | "real_map">("village");
  const [layers, setLayers] = useState<LayerVisibility>({
    terrain: true,
    flood: true,
    population: false,
    assets: true,
  });

  const [hoverTile, setHoverTile] = useState<{ x: number; y: number } | null>(null);
  const [targetTile, setTargetTile] = useState<{ x: number; y: number }>({ x: 8, y: 7 });
  const [zoom, setZoom] = useState(1);
  const [resetSignal, setResetSignal] = useState(0);

  const [gateErrors, setGateErrors] = useState<string[]>([]);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<"save" | "submit" | null>(null);

  const [stormOpen, setStormOpen] = useState(false);
  const [stormLoading, setStormLoading] = useState(false);
  const [stormError, setStormError] = useState<string | null>(null);
  const [simResult, setSimResult] = useState<SimResult | null>(null);
  const [scoreCard, setScoreCard] = useState<ScoreCard | null>(null);

  useEffect(() => {
    let active = true;
    const api = getApiClient();
    Promise.all([
      api.listWards(),
      api.getWardTwin(requestedWardId),
      api.getCatalogue(),
      forkPlanId ? api.getPlanForFork(forkPlanId) : Promise.resolve(null),
    ])
      .then(([wardList, twin, cat, forked]) => {
        if (!active) return;
        setWards(wardList);
        setGrid(twin);
        setCatalogue(cat);
        if (cat.length > 0) {
          setSelectedToolId(cat[0].id);
        }
        if (forked) {
          setPlanTitle(forked.title);
          setBudgetPool(forked.budgetPool);
          setHistory([forked.placements]);
          setHistoryIndex(0);
          setStatusMessage(`Forked "${forked.title}" into editable draft.`);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [requestedWardId, forkPlanId]);

  const ward = useMemo(
    () => wards.find((w) => w.id === requestedWardId) ?? wards[0] ?? null,
    [wards, requestedWardId],
  );

  const catalogueById = useMemo(
    () => new Map(catalogue.map((c) => [c.id, c])),
    [catalogue],
  );

  const filteredCatalogue = useMemo(() => {
    const base = simpleMode
      ? catalogue.filter((item) => SIMPLE_MODE_IDS.has(item.id))
      : catalogue;
    const q = facilityQuery.trim().toLowerCase();
    if (!q) return base;
    return base.filter(
      (item) =>
        item.name.toLowerCase().includes(q) ||
        item.nameTa.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q),
    );
  }, [catalogue, facilityQuery, simpleMode]);

  const activeTool = useMemo(() => {
    if (movingPlacementIndex !== null) {
      const p = placements[movingPlacementIndex];
      return p ? catalogueById.get(p.interventionId) ?? null : null;
    }
    return selectedToolId ? catalogueById.get(selectedToolId) ?? null : null;
  }, [movingPlacementIndex, placements, selectedToolId, catalogueById]);

  const commitPlacements = useCallback(
    (next: PlanPlacement[]) => {
      setHistory((prev) => [...prev.slice(0, historyIndex + 1), next]);
      setHistoryIndex((prev) => prev + 1);
      setGateErrors([]);
      setStatusMessage(null);
    },
    [historyIndex],
  );

  const canUndo = historyIndex > 0;
  const canRedo = historyIndex < history.length - 1;

  const activeTileForPreview = hoverTile ?? targetTile;
  const hoverValidation = useMemo(() => {
    if (!grid || !activeTool || !activeTileForPreview) return null;
    const others =
      movingPlacementIndex !== null
        ? placements.filter((_, i) => i !== movingPlacementIndex)
        : placements;
    return validateTilePlacement(
      grid,
      activeTool,
      activeTileForPreview.x,
      activeTileForPreview.y,
      others,
    );
  }, [grid, activeTool, activeTileForPreview, placements, movingPlacementIndex]);

  const handleTileAction = useCallback(
    (tile: { x: number; y: number }) => {
      setTargetTile(tile);

      // Check if clicking an existing placement when not moving
      if (movingPlacementIndex === null) {
        const existingIdx = placements.findIndex((p) => p.x === tile.x && p.y === tile.y);
        if (existingIdx !== -1) {
          setSelectedPlacementIndex(existingIdx);
          return;
        }
      }

      if (!grid || !activeTool) return;

      if (movingPlacementIndex !== null) {
        const others = placements.filter((_, i) => i !== movingPlacementIndex);
        const check = validateTilePlacement(grid, activeTool, tile.x, tile.y, others);
        if (!check.valid) {
          setGateErrors([check.reason]);
          return;
        }
        const next = placements.map((p, idx) =>
          idx === movingPlacementIndex ? { ...p, x: tile.x, y: tile.y } : p,
        );
        commitPlacements(next);
        setMovingPlacementIndex(null);
        setSelectedPlacementIndex(movingPlacementIndex);
        return;
      }

      const check = validateTilePlacement(grid, activeTool, tile.x, tile.y, placements);
      if (!check.valid) {
        setGateErrors([check.reason]);
        return;
      }

      const next = [...placements, { interventionId: activeTool.id, x: tile.x, y: tile.y }];
      commitPlacements(next);
      setSelectedPlacementIndex(next.length - 1);
    },
    [grid, activeTool, movingPlacementIndex, placements, commitPlacements],
  );

  const totalCostInr = useMemo(
    () =>
      placements.reduce(
        (sum, p) => sum + (catalogueById.get(p.interventionId)?.costInr ?? 0),
        0,
      ),
    [placements, catalogueById],
  );

  const budgetLimitInr = ward
    ? budgetPool === "csr"
      ? ward.csrPoolInr
      : ward.municipalBudgetInr
    : 0;
  const remainingBudgetInr = budgetLimitInr - totalCostInr;
  const budgetUsedPercent =
    budgetLimitInr > 0 ? Math.min(100, Math.round((totalCostInr / budgetLimitInr) * 100)) : 0;

  const estimatedDays = useMemo(() => {
    if (placements.length === 0) return 0;
    const totalWorkDays = placements.reduce(
      (sum, p) => sum + (catalogueById.get(p.interventionId)?.buildTimeDays ?? 0),
      0,
    );
    return Math.ceil(totalWorkDays / Math.min(MAX_BUILDERS, placements.length));
  }, [placements, catalogueById]);

  const activeBuilders = Math.min(MAX_BUILDERS, placements.length);

  async function handleSaveDraft() {
    if (!ward) return;
    setBusyAction("save");
    setGateErrors([]);
    try {
      const payload: PlanInput = {
        wardId: ward.id,
        title: planTitle,
        budgetPool,
        placements,
      };
      const record = await getApiClient().savePlanDraft(payload, planId);
      setPlanId(record.id);
      setSavedRecord(record);
      setStatusMessage("Draft saved.");
    } catch (err) {
      setGateErrors([err instanceof ApiClientError ? err.message : "Failed to save draft."]);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleRunStormTest() {
    if (!ward) return;
    if (placements.length === 0) {
      setGateErrors(["Place at least one intervention to run a Storm Test."]);
      return;
    }
    setStormOpen(true);
    setStormLoading(true);
    setStormError(null);
    try {
      const payload: PlanInput = {
        wardId: ward.id,
        title: planTitle,
        budgetPool,
        placements,
      };
      const targetId = planId ?? `draft-${ward.id}`;
      const [sim, score] = await Promise.all([
        getApiClient().simulatePlan(targetId, payload),
        getApiClient().scorePlan(targetId, payload),
      ]);
      setSimResult(sim);
      setScoreCard(score);
    } catch (err) {
      setStormError(err instanceof ApiClientError ? err.message : "Storm Test failed.");
    } finally {
      setStormLoading(false);
    }
  }

  async function handleSubmitPlan() {
    if (!ward || !grid) return;
    setBusyAction("submit");
    setGateErrors([]);
    setStatusMessage(null);
    const payload: PlanInput = {
      wardId: ward.id,
      title: planTitle,
      budgetPool,
      placements,
    };

    const localCheck = validatePlanLocally(grid, ward, catalogue, payload);
    if (!localCheck.valid) {
      setGateErrors(localCheck.gateFailures);
      setBusyAction(null);
      return;
    }

    try {
      const draft = planId ? { id: planId } : await getApiClient().savePlanDraft(payload);
      const submitted = await getApiClient().submitPlan(draft.id, payload);
      setPlanId(submitted.id);
      setSavedRecord(submitted);
      setStatusMessage(`Plan submitted (${submitted.status})!`);
    } catch (err) {
      setGateErrors([err instanceof ApiClientError ? err.message : "Submission failed."]);
    } finally {
      setBusyAction(null);
    }
  }

  if (loading || !grid || !ward) {
    return (
      <main className="min-h-screen flex items-center justify-center bg-[#f6faf7] text-[var(--foreground)]">
        <p className="text-sm">Loading ward village twin...</p>
      </main>
    );
  }

  const selectedPlacement =
    selectedPlacementIndex !== null ? placements[selectedPlacementIndex] ?? null : null;
  const selectedPlacementItem = selectedPlacement
    ? catalogueById.get(selectedPlacement.interventionId) ?? null
    : null;

  return (
    <div className="h-screen w-screen flex flex-col md:flex-row overflow-hidden bg-[#f6faf7] text-[var(--foreground)]">
      {/* Full-bleed Map Viewport (Neal.fun inspired) */}
      <main className="relative flex-1 min-h-0 h-full overflow-hidden">
        {mapMode === "village" ? (
          <VillageCanvas
            grid={grid}
            catalogue={catalogue}
            placements={placements}
            layers={layers}
            selectedTile={targetTile}
            hoverTile={activeTileForPreview}
            hoverValidation={hoverValidation}
            selectedPlacementIndex={selectedPlacementIndex}
            zoom={zoom}
            resetSignal={resetSignal}
            onTileHover={setHoverTile}
            onTileClick={handleTileAction}
          />
        ) : (
          <RealWardLeafletMap
            grid={grid}
            catalogue={catalogue}
            placements={placements}
            layers={layers}
            selectedTile={targetTile}
            hoverTile={activeTileForPreview}
            hoverValidation={hoverValidation}
            selectedPlacementIndex={selectedPlacementIndex}
            onTileHover={setHoverTile}
            onTileClick={handleTileAction}
          />
        )}

        {/* Top-left Floating Brand & Ward Pill */}
        <div className="absolute left-3 top-3 z-[500] flex max-w-[calc(100%-1.5rem)] items-center gap-2 rounded-full border border-[var(--civic-slate-200)] bg-white/90 px-3 py-1.5 shadow-md backdrop-blur-md sm:left-5 sm:top-5 sm:gap-2.5 sm:px-4 sm:py-2">
          <Link
            href="/resident"
            className="inline-flex items-center gap-1 text-xs font-bold text-[var(--civic-green-700)] hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Wards</span>
          </Link>
          <span className="h-3.5 w-px bg-[var(--civic-slate-200)]" />
          <span className="rounded bg-[var(--civic-green-100)] px-2 py-0.5 text-[11px] font-bold text-[var(--civic-green-800)]">
            {ward.code}
          </span>
          <input
            aria-label="Plan title"
            value={planTitle}
            onChange={(e) => setPlanTitle(e.target.value)}
            className="w-28 bg-transparent text-xs font-semibold text-[var(--foreground)] focus:outline-none sm:w-40"
          />
        </div>

        {/* Floating Map View & Layer Controls (Top-left below brand pill) */}
        <aside className="absolute left-3 top-16 z-[500] flex flex-col gap-1.5 rounded-2xl border border-[var(--civic-slate-200)] bg-white/90 p-2.5 shadow-md backdrop-blur-md sm:left-5 sm:top-18 sm:gap-2 sm:p-3">
          <div className="grid grid-cols-2 gap-1 rounded-lg bg-[var(--civic-green-50)] p-1">
            <button
              type="button"
              aria-pressed={mapMode === "village"}
              onClick={() => setMapMode("village")}
              className={`rounded px-2.5 py-1 text-[11px] font-semibold ${
                mapMode === "village"
                  ? "bg-[var(--civic-green-600)] text-white"
                  : "text-[var(--civic-slate-600)] hover:text-[var(--foreground)]"
              }`}
            >
              Village 2.5D
            </button>
            <button
              type="button"
              aria-pressed={mapMode === "real_map"}
              onClick={() => setMapMode("real_map")}
              className={`rounded px-2.5 py-1 text-[11px] font-semibold ${
                mapMode === "real_map"
                  ? "bg-[var(--civic-green-600)] text-white"
                  : "text-[var(--civic-slate-600)] hover:text-[var(--foreground)]"
              }`}
            >
              Real Map
            </button>
          </div>
          {mapMode === "real_map" && (
            <p className="text-[10px] font-medium text-[var(--civic-green-800)]">
              {grid.isSynthetic ? "OSM Basemap · Synthetic Grid" : "Real Ward GIS"}
            </p>
          )}
          <div className="space-y-1 pt-1">
            {(
              [
                ["terrain", "Terrain"],
                ["flood", "Flood-prone"],
                ["population", "Population"],
                ["assets", "Existing Assets"],
              ] as [keyof LayerVisibility, string][]
            ).map(([key, label]) => (
              <label
                key={key}
                className="flex items-center gap-2 text-xs text-[var(--foreground)] cursor-pointer"
              >
                <input
                  type="checkbox"
                  checked={layers[key]}
                  onChange={(e) => setLayers((prev) => ({ ...prev, [key]: e.target.checked }))}
                />
                <span>{label}</span>
              </label>
            ))}
          </div>
        </aside>

        {/* Selected Placement Inspector (Floating Top-Right of Map) */}
        {selectedPlacement && selectedPlacementItem && (
          <div className="absolute right-3 top-16 z-[500] w-52 rounded-2xl border border-[var(--civic-green-600)] bg-white/95 p-3 shadow-lg backdrop-blur-md sm:right-5 sm:top-5 sm:w-60 sm:p-3.5">
            <p className="text-[11px] font-bold uppercase tracking-wider text-[var(--civic-green-700)]">
              Selected Structure
            </p>
            <p className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-[var(--foreground)]">
              {(() => {
                const Icon = CATEGORY_ICONS[selectedPlacementItem.category] ?? Route;
                return <Icon className="h-4 w-4 text-[var(--civic-green-700)]" aria-hidden="true" />;
              })()}
              <span>{selectedPlacementItem.name}</span>
            </p>
            <p className="text-xs text-[var(--civic-slate-600)]">
              Tile ({selectedPlacement.x}, {selectedPlacement.y}) ·{" "}
              {formatLakhs(selectedPlacementItem.costInr)}
            </p>
            <div className="mt-2.5 flex gap-2">
              <button
                type="button"
                aria-label={movingPlacementIndex === selectedPlacementIndex ? "Cancel Move" : "Move"}
                title={movingPlacementIndex === selectedPlacementIndex ? "Cancel Move" : "Move"}
                onClick={() =>
                  setMovingPlacementIndex(
                    movingPlacementIndex === selectedPlacementIndex ? null : selectedPlacementIndex,
                  )
                }
                className="civic-press flex-1 inline-flex items-center justify-center gap-1 rounded-lg border border-[var(--civic-slate-200)] bg-[var(--civic-green-50)] px-2.5 py-1.5 text-xs font-semibold text-[var(--civic-green-800)] hover:bg-[var(--civic-green-100)]"
              >
                <Move className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{movingPlacementIndex === selectedPlacementIndex ? "Cancel" : "Move"}</span>
              </button>
              <button
                type="button"
                aria-label="Remove"
                title="Remove"
                onClick={() => {
                  const next = placements.filter((_, i) => i !== selectedPlacementIndex);
                  commitPlacements(next);
                  setSelectedPlacementIndex(null);
                  setMovingPlacementIndex(null);
                }}
                className="civic-press inline-flex items-center justify-center rounded-lg bg-red-600 px-3 py-1.5 text-white hover:bg-red-700"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          </div>
        )}

        {/* Bottom-Left Ward Stats Strip */}
        <div
          data-testid="ward-stats-bar"
          className="hidden sm:flex absolute bottom-4 left-5 z-[500] flex-wrap items-center gap-3 rounded-2xl border border-[var(--civic-slate-200)] bg-white/90 px-3.5 py-2 text-[11px] shadow-md backdrop-blur-md"
        >
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
              grid.isSynthetic
                ? "bg-slate-100 text-slate-600"
                : "bg-emerald-100 text-emerald-800"
            }`}
          >
            {grid.isSynthetic ? "Synthetic" : "Real GIS"}
          </span>
          <span className="text-[var(--civic-slate-600)]">
            Pop <strong className="text-[var(--foreground)]">{ward.population.toLocaleString()}</strong>
          </span>
          <span className="text-[var(--civic-slate-600)]">
            HH <strong className="text-[var(--foreground)]">{ward.households.toLocaleString()}</strong>
          </span>
          <span className="text-[var(--civic-slate-600)]">
            Budget <strong className="text-[var(--civic-green-700)]">{formatLakhs(ward.municipalBudgetInr)}</strong>
          </span>
          <span className="text-[var(--civic-slate-600)]">
            CSR <strong className="text-[var(--foreground)]">{formatLakhs(ward.csrPoolInr)}</strong>
          </span>
          <span className="text-[var(--civic-slate-600)]">
            Need <strong className="text-rose-700">{Math.round(ward.needIndex * 100)}%</strong>
          </span>
        </div>

        {/* Bottom-Center Floating Action / Validity Pill (Neal.fun style) */}
        {hoverValidation && activeTool && (
          <div
            data-testid="placement-validity"
            className={`civic-dialog-enter absolute bottom-14 left-1/2 z-[500] -translate-x-1/2 inline-flex max-w-[calc(100%-1.5rem)] items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-[11px] font-semibold tracking-wide shadow-lg backdrop-blur-md transition-colors duration-150 sm:bottom-6 sm:px-5 sm:py-2 sm:text-xs ${
              hoverValidation.valid
                ? "border-emerald-400 bg-white/95 text-emerald-900"
                : "border-red-400 bg-white/95 text-red-800"
            }`}
          >
            {hoverValidation.valid ? (
              <Check className="h-3.5 w-3.5 shrink-0 text-emerald-700" aria-hidden="true" />
            ) : (
              <X className="h-3.5 w-3.5 shrink-0 text-red-700" aria-hidden="true" />
            )}
            <span>
              {activeTool.name} @ ({hoverValidation.x}, {hoverValidation.y}):{" "}
              {hoverValidation.reason}
            </span>
          </div>
        )}

        {simpleMode && (
          <div
            data-testid="simple-mode-prompt"
            className="absolute bottom-16 left-1/2 z-[500] -translate-x-1/2 rounded-full border border-[var(--civic-green-600)] bg-white/95 px-4 py-1.5 text-xs font-medium text-[var(--civic-green-800)] shadow-md backdrop-blur-md"
          >
            {t("simplePrompt")}
          </div>
        )}

        {/* Gate Failures or Status Banner (Bottom-Left) */}
        {(gateErrors.length > 0 || statusMessage) && (
          <div
            role="status"
            className={`absolute bottom-6 left-5 z-[500] max-w-sm rounded-2xl border p-3 text-xs shadow-lg backdrop-blur-md ${
              gateErrors.length > 0
                ? "border-red-300 bg-red-50/95 text-red-900"
                : "border-emerald-300 bg-white/95 text-emerald-900"
            }`}
          >
            {gateErrors.length > 0 ? (
              <ul className="list-disc pl-4 space-y-1">
                {gateErrors.map((err) => (
                  <li key={err}>{err}</li>
                ))}
              </ul>
            ) : (
              <p className="font-semibold">
                ✓ {statusMessage}{" "}
                {savedRecord && (
                  <span className="font-normal text-[var(--civic-slate-600)]">
                    ({savedRecord.placements.length} interventions ·{" "}
                    {formatLakhs(savedRecord.totalCostInr)})
                  </span>
                )}
              </p>
            )}
          </div>
        )}

        {/* Bottom-Right Floating Zoom Pill */}
        <div className="absolute bottom-6 right-5 z-[500] flex items-center gap-1 rounded-full border border-[var(--civic-slate-200)] bg-white/90 px-2 py-1 shadow-md backdrop-blur-md">
          <button
            type="button"
            aria-label="Zoom out"
            title="Zoom out"
            onClick={() => setZoom((z) => Math.max(0.7, Number((z - 0.15).toFixed(2))))}
            className="civic-press rounded-full p-1.5 text-[var(--foreground)] hover:bg-[var(--civic-green-50)]"
          >
            <ZoomOut className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
          <button
            type="button"
            aria-label="Zoom in"
            title="Zoom in"
            onClick={() => setZoom((z) => Math.min(1.8, Number((z + 0.15).toFixed(2))))}
            className="civic-press rounded-full p-1.5 text-[var(--foreground)] hover:bg-[var(--civic-green-50)]"
          >
            <ZoomIn className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
          <button
            type="button"
            aria-label="Reset"
            title="Reset view"
            onClick={() => {
              setZoom(1);
              setResetSignal((s) => s + 1);
            }}
            className="civic-press rounded-full p-1.5 text-[var(--civic-slate-600)] hover:bg-[var(--civic-green-50)]"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      </main>

      {/* Frosted Right Control Sidebar (Neal.fun inspired) */}
      <aside
        aria-label="Build menu"
        className="w-full h-[46vh] md:h-full md:w-80 shrink-0 flex flex-col border-t md:border-t-0 md:border-l border-[var(--civic-slate-200)] bg-white/95 p-4 md:p-5 backdrop-blur-md"
      >
        <div className="text-center">
          <h1 className="text-lg font-light tracking-[0.18em] uppercase text-[var(--foreground)]">
            Community Builder
          </h1>
          <p className="mt-1 text-[11px] text-[var(--civic-slate-600)]">
            Builders: {activeBuilders} / {MAX_BUILDERS} busy · Est. {estimatedDays} days · Synthetic
          </p>
        </div>

        {/* Budget Pool & Resource Bar */}
        <div className="mt-4 rounded-xl border border-[var(--civic-slate-200)] bg-[var(--civic-green-50)]/70 p-3">
          <div className="flex items-center justify-between gap-2">
            <select
              aria-label="Budget pool"
              value={budgetPool}
              onChange={(e) => setBudgetPool(e.target.value as "municipal" | "csr")}
              className="rounded border border-[var(--civic-slate-200)] bg-white px-2 py-0.5 text-xs font-semibold text-[var(--civic-green-800)]"
            >
              <option value="municipal">Municipal Gold</option>
              <option value="csr">CSR Climate Pool</option>
            </select>
            <span
              className={`text-xs font-bold ${
                remainingBudgetInr < 0 ? "text-red-700" : "text-[var(--civic-green-800)]"
              }`}
            >
              {formatLakhs(remainingBudgetInr)} left
            </span>
          </div>
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[var(--civic-slate-200)]">
            <div
              className={`h-full transition-all ${
                remainingBudgetInr < 0 ? "bg-red-500" : "bg-[var(--civic-green-600)]"
              }`}
              style={{ width: `${budgetUsedPercent}%` }}
            />
          </div>
        </div>

        {/* Search & Facilities List */}
        <div className="mt-4 flex items-center justify-between">
          <h2 className="text-xs font-bold uppercase tracking-wider text-[var(--civic-slate-600)]">
            {t("facilities")} ({filteredCatalogue.length})
          </h2>
          <div className="flex items-center gap-1">
            <button
              type="button"
              aria-label="Undo"
              title="Undo"
              disabled={!canUndo}
              onClick={() => setHistoryIndex((i) => Math.max(0, i - 1))}
              className="civic-press rounded border border-[var(--civic-slate-200)] p-1 text-[var(--foreground)] hover:bg-[var(--civic-green-50)] disabled:opacity-40"
            >
              <Undo2 className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-label="Redo"
              title="Redo"
              disabled={!canRedo}
              onClick={() => setHistoryIndex((i) => Math.min(history.length - 1, i + 1))}
              className="civic-press rounded border border-[var(--civic-slate-200)] p-1 text-[var(--foreground)] hover:bg-[var(--civic-green-50)] disabled:opacity-40"
            >
              <Redo2 className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>

        <input
          type="search"
          aria-label="Search facilities"
          value={facilityQuery}
          onChange={(e) => setFacilityQuery(e.target.value)}
          placeholder={t("searchFacilities")}
          className="mt-2 w-full rounded-lg border border-[var(--civic-slate-200)] bg-[var(--civic-green-50)]/40 px-3 py-1.5 text-xs text-[var(--foreground)] placeholder:text-[var(--civic-slate-600)] focus:border-[var(--civic-green-600)] focus:outline-none"
        />

        <div className="mt-2.5 flex-1 min-h-0 space-y-1.5 overflow-y-auto pr-1">
          {filteredCatalogue.length === 0 ? (
            <p className="text-xs text-[var(--civic-slate-600)]">
              No facilities match &ldquo;{facilityQuery}&rdquo;.
            </p>
          ) : (
            filteredCatalogue.map((item) => {
              const selected = selectedToolId === item.id && movingPlacementIndex === null;
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => {
                    setMovingPlacementIndex(null);
                    setSelectedToolId(item.id);
                  }}
                  className={`civic-press w-full rounded-xl border px-3 py-2 text-left ${
                    selected
                      ? "border-[var(--civic-green-600)] bg-[var(--civic-green-50)] ring-2 ring-[var(--civic-green-600)]/20"
                      : "border-[var(--civic-slate-200)] bg-white hover:bg-[var(--civic-green-50)]/60"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {(() => {
                        const Icon = CATEGORY_ICONS[item.category] ?? Route;
                        return (
                          <Icon
                            className="h-4 w-4 shrink-0 text-[var(--civic-green-700)]"
                            aria-hidden="true"
                          />
                        );
                      })()}
                      <span className="text-xs font-semibold text-[var(--foreground)]">
                        {lang === "ta" ? item.nameTa : item.name}
                      </span>
                    </div>
                    <span className="text-[11px] font-medium text-[var(--civic-green-700)]">
                      {formatLakhs(item.costInr)}
                    </span>
                  </div>
                </button>
              );
            })
          )}
        </div>

        {/* Tile Target + Primary Actions */}
        <div className="mt-3 space-y-2.5 border-t border-[var(--civic-slate-200)] pt-3">
          <div className="flex items-center justify-between gap-2">
            <label className="text-xs text-[var(--civic-slate-600)]">
              X
              <input
                aria-label="Target tile X"
                type="number"
                min={0}
                max={grid.width - 1}
                value={targetTile.x}
                onChange={(e) =>
                  setTargetTile((t) => ({
                    ...t,
                    x: Math.max(0, Math.min(grid.width - 1, Number(e.target.value) || 0)),
                  }))
                }
                className="ml-1 w-12 rounded border border-[var(--civic-slate-200)] px-1.5 py-1 text-xs"
              />
            </label>
            <label className="text-xs text-[var(--civic-slate-600)]">
              Y
              <input
                aria-label="Target tile Y"
                type="number"
                min={0}
                max={grid.height - 1}
                value={targetTile.y}
                onChange={(e) =>
                  setTargetTile((t) => ({
                    ...t,
                    y: Math.max(0, Math.min(grid.height - 1, Number(e.target.value) || 0)),
                  }))
                }
                className="ml-1 w-12 rounded border border-[var(--civic-slate-200)] px-1.5 py-1 text-xs"
              />
            </label>
            <button
              type="button"
              onClick={() => handleTileAction(targetTile)}
              className="flex-1 rounded-lg border border-[var(--civic-green-600)] bg-[var(--civic-green-50)] px-2.5 py-1.5 text-xs font-semibold text-[var(--civic-green-800)] hover:bg-[var(--civic-green-100)]"
            >
              {movingPlacementIndex !== null ? "Move Here" : t("placeOnTile")}
            </button>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={handleSaveDraft}
              className="rounded-lg border border-[var(--civic-slate-200)] bg-white px-3 py-2 text-xs font-semibold text-[var(--foreground)] hover:bg-[var(--civic-green-50)] disabled:opacity-50"
            >
              {busyAction === "save" ? "Saving..." : t("saveDraft")}
            </button>
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={handleRunStormTest}
              className="rounded-lg border border-sky-600 bg-sky-50 px-3 py-2 text-xs font-bold text-sky-900 hover:bg-sky-100 disabled:opacity-50"
            >
              {t("runStormTest")}
            </button>
          </div>

          <button
            type="button"
            disabled={busyAction !== null}
            onClick={handleSubmitPlan}
            className="civic-press w-full rounded-xl bg-[var(--civic-green-600)] px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-white shadow-xs hover:bg-[var(--civic-green-700)] disabled:opacity-50"
          >
            {busyAction === "submit" ? "Submitting..." : t("submitPlan")}
          </button>

          {/* Subtle Accessibility Footer */}
          <div className="flex items-center justify-between pt-1 text-[11px] text-[var(--civic-slate-600)]">
            <button
              type="button"
              aria-pressed={simpleMode}
              onClick={() => setSimpleMode(!simpleMode)}
              className={`hover:underline ${simpleMode ? "font-bold text-[var(--civic-green-700)]" : ""}`}
            >
              {t("simpleMode")}
            </button>
            <button
              type="button"
              aria-pressed={communityHallMode}
              onClick={() => setCommunityHallMode(!communityHallMode)}
              className={`hover:underline ${communityHallMode ? "font-bold text-[var(--civic-green-700)]" : ""}`}
            >
              {t("hallMode")}
            </button>
            <button
              type="button"
              onClick={() => setLang(lang === "en" ? "ta" : "en")}
              className="font-semibold text-[var(--civic-green-800)] hover:underline"
            >
              {lang === "en" ? "தமிழ்" : "EN"}
            </button>
          </div>
        </div>
      </aside>
      {stormOpen && (
        <StormTestPanel
          grid={grid}
          simResult={simResult}
          scoreCard={scoreCard}
          loading={stormLoading}
          error={stormError}
          onClose={() => setStormOpen(false)}
        />
      )}
    </div>
  );
}
