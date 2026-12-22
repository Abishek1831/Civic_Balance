"use client";

import type L from "leaflet";
import { useEffect, useRef } from "react";
import type { FairnessWardMetric } from "@/lib/api/types";

interface CityLeafletMapProps {
  wards: FairnessWardMetric[];
  layerMode: "selected" | "all";
}

function needColor(needIndex: number): string {
  if (needIndex >= 0.85) return "#dc2626";
  if (needIndex >= 0.7) return "#f97316";
  if (needIndex >= 0.5) return "#eab308";
  return "#22c55e";
}

export function CityLeafletMap({ wards, layerMode }: CityLeafletMapProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const leafletRef = useRef<typeof L | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const groupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let cancelled = false;

    import("leaflet").then((mod) => {
      if (cancelled || !hostRef.current) return;
      const leaflet = mod.default;
      leafletRef.current = leaflet;

      const map = leaflet.map(host, {
        center: [13.079, 80.268],
        zoom: 14,
      });

      leaflet
        .tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
          attribution: "&copy; OpenStreetMap contributors",
          maxZoom: 19,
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

      const group = leaflet.layerGroup().addTo(map);
      mapRef.current = map;
      groupRef.current = group;
    });

    return () => {
      cancelled = true;
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
      }
      groupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const leaflet = leafletRef.current;
    const map = mapRef.current;
    const group = groupRef.current;
    if (!leaflet || !map || !group) return;

    let cancelled = false;
    group.clearLayers();

    const drawRectangles = () => {
      wards.forEach((w) => {
        const color = needColor(w.needIndex);
        const count = layerMode === "selected" ? w.selectedPlansCount : w.totalPlansCount;
        leaflet
          .rectangle(
            [
              [w.bounds.south, w.bounds.west],
              [w.bounds.north, w.bounds.east],
            ],
            {
              color,
              weight: count > 0 ? 3 : 1.5,
              fillColor: color,
              fillOpacity: count > 0 ? 0.35 : 0.15,
            },
          )
          .bindTooltip(
            `${w.code} · Need ${Math.round(w.needIndex * 100)}% · ${count} ${layerMode} plan(s)`,
          )
          .addTo(group);
      });
    };

    if (wards.length > 0) {
      const latLngBounds = wards.map((w) => [
        [w.bounds.south, w.bounds.west] as [number, number],
        [w.bounds.north, w.bounds.east] as [number, number],
      ]);
      map.fitBounds(latLngBounds.flat(), { padding: [20, 20] });
    }

    const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
    if (!apiBase) {
      drawRectangles();
      return () => {
        cancelled = true;
      };
    }

    fetch(`${apiBase}/api/wards/geojson`)
      .then((r) => (r.ok ? r.json() : null))
      .then((fc) => {
        if (cancelled) return;
        if (!fc?.features?.length) {
          drawRectangles();
          return;
        }
        group.clearLayers();
        const byId = new Map(wards.map((w) => [w.wardId, w]));
        for (const feat of fc.features) {
          const id = feat.id ?? feat.properties?.id;
          const w = byId.get(id);
          if (!w) continue;
          const color = needColor(w.needIndex);
          const count = layerMode === "selected" ? w.selectedPlansCount : w.totalPlansCount;
          leaflet
            .geoJSON(feat, {
              style: {
                color,
                weight: count > 0 ? 3 : 1.5,
                fillColor: color,
                fillOpacity: count > 0 ? 0.35 : 0.15,
              },
            })
            .bindTooltip(
              `${w.code} · Need ${Math.round(w.needIndex * 100)}% · ${count} ${layerMode} plan(s)`,
            )
            .addTo(group);
        }
      })
      .catch(() => {
        if (!cancelled) drawRectangles();
      });

    return () => {
      cancelled = true;
    };
  }, [wards, layerMode]);

  return (
    <div
      ref={hostRef}
      data-testid="city-leaflet-map"
      className="h-80 w-full overflow-hidden rounded-xl border border-[var(--civic-slate-200)] bg-slate-900"
    />
  );
}
