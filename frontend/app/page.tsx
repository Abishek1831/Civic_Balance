"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/lib/auth/AuthContext";
import { getHomeRouteForRole } from "@/lib/auth/roles";

export default function HomePage() {
  const { user, isHydrated } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!isHydrated) return;
    router.replace(user ? getHomeRouteForRole(user.role) : "/login");
  }, [isHydrated, user, router]);

  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <p className="text-sm text-[var(--civic-slate-600)]">Loading CIVIC-BALANCE...</p>
    </main>
  );
}
