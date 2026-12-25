"use client";

import { Pause, Play, X } from "lucide-react";
import { useEffect, useState } from "react";
import type { ScoreCard, SimResult, WardTwinGrid } from "@/lib/api/types";

interface StormTestPanelProps {
  grid: WardTwinGrid;
  simResult: SimResult | null;
  scoreCard: ScoreCard | null;
  loading: boolean;
  error: string | null;
  onClose: () => void;
}

function depthToColor(depthMeters: number): string {
  if (depthMeters <= 0.05) return "#d1fae5";
  if (depthMeters <= 0.2) return "#93c5fd";
  if (depthMeters <= 0.4) return "#3b82f6";
  return "#1d4ed8";
}

function buildBaselineFrame(grid: WardTwinGrid, frameIndex: number): number[][] {
  const stormProgress =
    frameIndex <= 2 ? (frameIndex + 1) / 3 : Math.max(0.35, 1 - (frameIndex - 2) * 0.25);
  return grid.layers.landUse.map((row) =>
    row.map((land) =>
      Number(((land === "flood_basin" ? 0.65 : 0.12) * stormProgress).toFixed(2)),
    ),
  );
}

export function StormTestPanel({
  grid,
  simResult,
  scoreCard,
  loading,
  error,
  onClose,
}: StormTestPanelProps) {
  const [frameIndex, setFrameIndex] = useState(0);
  const [playing, setPlaying] = useState(true);

  const frameCount = simResult?.waterDepthFrames.length ?? 0;

  useEffect(() => {
    if (!playing || frameCount <= 1) return;
    const timer = window.setInterval(() => {
      setFrameIndex((prev) => (prev + 1) % frameCount);
    }, 900);
    return () => window.clearInterval(timer);
  }, [playing, frameCount]);

  const safeFrameIndex = frameCount > 0 ? frameIndex % frameCount : 0;
  const afterFrame = simResult?.waterDepthFrames[safeFrameIndex] ?? [];
  const beforeFrame = buildBaselineFrame(grid, safeFrameIndex);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Storm Test Replay and ScoreCard"
      className="fixed inset-0 z-[1000] flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs"
    >
      <div className="civic-dialog-enter max-h-[90vh] w-full max-w-5xl overflow-y-auto rounded-2xl border border-[#3a7046] bg-[#132a1a] p-4 text-white shadow-2xl sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#2d5a36] pb-4">
          <div className="flex items-center gap-3">
            <h2 className="text-xl font-bold">Storm Test &amp; Plan ScoreCard</h2>
            <span className="rounded-full bg-amber-500/20 px-3 py-0.5 text-xs font-semibold text-amber-200">
              Simulated Estimate
            </span>
          </div>
          <button
            type="button"
            aria-label="Close"
            title="Close"
            onClick={onClose}
            className="civic-press inline-flex items-center justify-center rounded-lg border border-[#3a7046] bg-[#20452b] p-1.5 text-emerald-100 hover:bg-[#2a5938]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {loading && (
          <div className="py-12 text-center text-sm text-emerald-200">
            Running deterministic Storm Test and computing Plan Score...
          </div>
        )}

        {error && !loading && (
          <div
            role="alert"
            className="mt-4 rounded-xl border border-red-400 bg-red-950/90 p-4 text-sm text-red-100"
          >
            {error}
          </div>
        )}

        {!loading && !error && simResult && scoreCard && (
          <div className="mt-5 grid gap-6 lg:grid-cols-2">
            {/* Left: Water-Depth Replay + Indicator Cards */}
            <section className="space-y-4">
              <div className="rounded-xl border border-[#2d5a36] bg-[#183521] p-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-emerald-100">
                    Before / After Water-Depth Replay
                  </h3>
                  <span className="text-xs text-emerald-200/80">
                    Frame {safeFrameIndex + 1} / {frameCount}
                  </span>
                </div>

                <div className="mt-3 grid grid-cols-2 gap-3">
                  <div>
                    <p className="mb-1 text-xs font-medium text-emerald-200/80">
                      Before Plan (Baseline)
                    </p>
                    <div
                      className="grid gap-px rounded border border-[#2d5a36] bg-[#0f2114] p-1"
                      style={{
                        gridTemplateColumns: `repeat(${grid.width}, minmax(0, 1fr))`,
                      }}
                    >
                      {beforeFrame.flatMap((row, y) =>
                        row.map((depth, x) => (
                          <span
                            key={`b-${x}-${y}`}
                            title={`Baseline (${x},${y}): ${depth}m`}
                            className="aspect-square block rounded-[1px] transition-colors duration-300 ease-out"
                            style={{ backgroundColor: depthToColor(depth) }}
                          />
                        )),
                      )}
                    </div>
                  </div>

                  <div>
                    <p className="mb-1 text-xs font-medium text-emerald-200/80">
                      After Plan (Simulated)
                    </p>
                    <div
                      className="grid gap-px rounded border border-[#2d5a36] bg-[#0f2114] p-1"
                      style={{
                        gridTemplateColumns: `repeat(${grid.width}, minmax(0, 1fr))`,
                      }}
                    >
                      {afterFrame.flatMap((row, y) =>
                        row.map((depth, x) => (
                          <span
                            key={`a-${x}-${y}`}
                            title={`After (${x},${y}): ${depth}m`}
                            className="aspect-square block rounded-[1px] transition-colors duration-300 ease-out"
                            style={{ backgroundColor: depthToColor(depth) }}
                          />
                        )),
                      )}
                    </div>
                  </div>
                </div>

                <div className="mt-3 flex items-center gap-3">
                  <button
                    type="button"
                    aria-label={playing ? "Pause" : "Play"}
                    title={playing ? "Pause" : "Play"}
                    onClick={() => setPlaying((p) => !p)}
                    className="civic-press inline-flex items-center justify-center rounded-lg bg-emerald-600 p-1.5 text-white hover:bg-emerald-500"
                  >
                    {playing ? (
                      <Pause className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <Play className="h-4 w-4" aria-hidden="true" />
                    )}
                  </button>
                  <input
                    aria-label="Replay frame"
                    type="range"
                    min={0}
                    max={Math.max(0, frameCount - 1)}
                    value={safeFrameIndex}
                    onChange={(e) => {
                      setPlaying(false);
                      setFrameIndex(Number(e.target.value));
                    }}
                    className="flex-1"
                  />
                </div>
              </div>

              {/* Indicator Cards */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {[
                  {
                    label: "Households Flooded",
                    value: `${simResult.indicators.householdsFloodedBefore} → ${simResult.indicators.householdsFloodedAfter}`,
                  },
                  {
                    label: "Water Shortage Days",
                    value: `${simResult.indicators.waterShortageDaysBefore}d → ${simResult.indicators.waterShortageDaysAfter}d`,
                  },
                  {
                    label: "Waste Coverage",
                    value: `${simResult.indicators.wasteCoveragePercentBefore}% → ${simResult.indicators.wasteCoveragePercentAfter}%`,
                  },
                  {
                    label: "Tree Canopy",
                    value: `${simResult.indicators.canopyPercentBefore}% → ${simResult.indicators.canopyPercentAfter}%`,
                  },
                  {
                    label: "Road Lighting",
                    value: `${simResult.indicators.roadLitPercentBefore}% → ${simResult.indicators.roadLitPercentAfter}%`,
                  },
                ].map((card) => (
                  <div
                    key={card.label}
                    className="rounded-xl border border-[#2d5a36] bg-[#183521] p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs text-emerald-200/80">{card.label}</span>
                      <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium text-amber-200">
                        Simulated Estimate
                      </span>
                    </div>
                    <p className="mt-1 text-base font-bold text-white">{card.value}</p>
                  </div>
                ))}
              </div>
            </section>

            {/* Right: Explainable Plan ScoreCard */}
            <section className="rounded-xl border border-[#2d5a36] bg-[#183521] p-4 space-y-4">
              <div className="flex items-center justify-between border-b border-[#2d5a36] pb-3">
                <div>
                  <p className="text-xs uppercase tracking-wider text-emerald-200/80">
                    Plan Score
                  </p>
                  <p className="text-3xl font-extrabold text-amber-300">
                    {scoreCard.totalScore} <span className="text-sm font-normal text-emerald-200">/ 100</span>
                  </p>
                </div>
                <span
                  className={`rounded-full px-3 py-1 text-xs font-semibold ${
                    scoreCard.gatesPassed
                      ? "bg-emerald-500/20 text-emerald-200"
                      : "bg-red-500/20 text-red-200"
                  }`}
                >
                  {scoreCard.gatesPassed ? "✓ Hard Gates Passed" : "✕ Gate Failed"}
                </span>
              </div>

              <div className="space-y-3">
                {scoreCard.components.map((comp) => (
                  <div
                    key={comp.key}
                    className="rounded-lg border border-[#2d5a36] bg-[#122919] p-3"
                  >
                    <div className="flex items-center justify-between text-xs font-semibold">
                      <span>
                        {comp.label} ({Math.round(comp.weight * 100)}%)
                      </span>
                      <span className="text-amber-300">
                        {comp.score}/100 (+{comp.weightedContribution})
                      </span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[#244a30]">
                      <div
                        className="h-full bg-emerald-400 transition-[width] duration-500 ease-out"
                        style={{ width: `${Math.min(100, comp.score)}%` }}
                      />
                    </div>
                    <p className="mt-2 text-xs text-emerald-100">{comp.explanation}</p>
                    <p className="mt-1 text-[11px] text-emerald-200/70">
                      Assumption: {comp.assumption}
                    </p>
                  </div>
                ))}
              </div>
            </section>
          </div>
        )}
      </div>
    </div>
  );
}
