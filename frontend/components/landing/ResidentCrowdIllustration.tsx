"use client";

import Image from "next/image";

interface ScatteredPeep {
  id: number;
  leftPercent: number;
  bottomPx: number;
  size: number;
  blurPx: number;
  zIndex: number;
  flip: boolean;
}

// Deterministic pseudo-random generator for organic crowd scattering (SSR-safe)
function seeded(i: number, salt: number): number {
  const x = Math.sin(i * 12.9898 + salt * 78.233) * 43758.5453;
  return x - Math.floor(x);
}

const CROWD_BACK: ScatteredPeep[] = Array.from({ length: 24 }, (_, i) => {
  const depth = 0.55 + seeded(i, 1) * 0.45;
  return {
    id: ((i * 7 + 3) % 100) + 1,
    leftPercent: i * 4.15 + (seeded(i, 2) - 0.5) * 2.4,
    bottomPx: Math.round(65 + depth * 75),
    size: Math.round(145 + (1 - depth) * 45),
    blurPx: Number((0.9 + depth * 1.1).toFixed(1)),
    zIndex: Math.round(10 - depth * 8),
    flip: seeded(i, 3) > 0.5,
  };
});

const CROWD_FRONT: ScatteredPeep[] = Array.from({ length: 22 }, (_, i) => {
  const rawLeft = i * 4.5 + (seeded(i, 4) - 0.5) * 2.8;
  const inCenterGap = rawLeft > 43 && rawLeft < 57;
  const bottomPx = inCenterGap
    ? Math.round(28 + seeded(i, 5) * 32)
    : Math.round(seeded(i, 5) * 48);
  const depthRatio = bottomPx / 80;
  return {
    id: ((i * 9 + 11) % 100) + 1,
    leftPercent: rawLeft,
    bottomPx,
    size: Math.round(235 - depthRatio * 65),
    blurPx: bottomPx < 38 ? 0 : Number(((bottomPx - 38) * 0.032).toFixed(1)),
    zIndex: 30 - Math.round(bottomPx / 5),
    flip: seeded(i, 6) > 0.55,
  };
});

function ScatteredStrip({
  items,
  maxHeightClass,
}: {
  items: ScatteredPeep[];
  maxHeightClass: string;
}) {
  return (
    <div className="relative h-full w-1/2 shrink-0">
      {items.map((peep, idx) => (
        <Image
          key={`${peep.id}-${idx}`}
          src={`/peeps/${peep.id}.svg`}
          alt=""
          width={peep.size}
          height={peep.size}
          unoptimized
          style={{
            left: `${peep.leftPercent}%`,
            bottom: `${peep.bottomPx}px`,
            zIndex: peep.zIndex,
            transform: peep.flip ? "scaleX(-1)" : undefined,
            filter: `${peep.blurPx > 0 ? `blur(${peep.blurPx}px) ` : ""}drop-shadow(2px 0 0 #ffffff) drop-shadow(-2px 0 0 #ffffff) drop-shadow(0 -2px 0 #ffffff)`,
          }}
          className={`absolute h-auto w-auto object-contain ${maxHeightClass}`}
        />
      ))}
    </div>
  );
}

export function ResidentCrowdIllustration() {
  return (
    <div
      aria-hidden="true"
      data-testid="resident-crowd"
      className="pointer-events-none relative z-20 mt-auto h-60 w-full overflow-x-clip select-none sm:h-80 md:h-[25rem]"
    >
      {/* Farther scattered crowd (slow drift left) */}
      <div className="civic-crowd-back absolute inset-0 flex w-[200%]">
        <ScatteredStrip items={CROWD_BACK} maxHeightClass="max-h-32 sm:max-h-48" />
        <ScatteredStrip items={CROWD_BACK} maxHeightClass="max-h-32 sm:max-h-48" />
      </div>

      {/* Closer scattered crowd (smooth drift right) */}
      <div className="civic-crowd-mid absolute inset-0 z-20 flex w-[200%]">
        <ScatteredStrip items={CROWD_FRONT} maxHeightClass="max-h-44 sm:max-h-72" />
        <ScatteredStrip items={CROWD_FRONT} maxHeightClass="max-h-44 sm:max-h-72" />
      </div>
    </div>
  );
}
