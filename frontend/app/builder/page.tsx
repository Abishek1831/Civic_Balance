"use client";

import { Suspense } from "react";
import { RoleGuard } from "@/components/RoleGuard";
import { CommunityBuilderWorkspace } from "@/components/builder/CommunityBuilderWorkspace";

export default function BuilderPage() {
  return (
    <RoleGuard allowedRoles={["resident", "municipal", "youth_council"]}>
      <Suspense
        fallback={
          <main className="min-h-screen flex items-center justify-center bg-[#132a1a] text-white">
            <p className="text-sm">Loading Community Builder...</p>
          </main>
        }
      >
        <CommunityBuilderWorkspace />
      </Suspense>
    </RoleGuard>
  );
}
