import type { UserRole } from "@/lib/api/types";

export const ROLE_HOME_ROUTES: Record<UserRole, string> = {
  resident: "/resident",
  municipal: "/municipal",
  analyst: "/analyst",
  youth_council: "/youth-council",
};

export const ROLE_LABELS: Record<UserRole, string> = {
  resident: "Resident",
  municipal: "Municipal Officer",
  analyst: "Policy & GIS Analyst",
  youth_council: "Youth & Future Generations Council",
};

export interface NavItem {
  href: string;
  label: string;
}

export const ROLE_NAV_ITEMS: Record<UserRole, NavItem[]> = {
  resident: [
    { href: "/resident", label: "Ward Home" },
    { href: "/leaderboard", label: "Leaderboard" },
    { href: "/sms-simulator", label: "SMS Simulator" },
    { href: "/tracking", label: "Project Tracking" },
    { href: "/decisions", label: "Decision Log" },
  ],
  municipal: [
    { href: "/municipal", label: "Approval Console" },
    { href: "/leaderboard", label: "Leaderboard" },
    { href: "/optimizer", label: "WARDWISE Optimizer" },
    { href: "/fairness", label: "Fairness Audit" },
    { href: "/tracking", label: "Project Tracking" },
    { href: "/decisions", label: "Decision Log" },
  ],
  analyst: [
    { href: "/analyst", label: "Analyst Home" },
    { href: "/leaderboard", label: "Leaderboard" },
    { href: "/optimizer", label: "WARDWISE Optimizer" },
    { href: "/fairness", label: "Fairness Audit" },
    { href: "/tracking", label: "Project Tracking" },
    { href: "/decisions", label: "Decision Log" },
  ],
  youth_council: [
    { href: "/youth-council", label: "Council Review" },
    { href: "/resident", label: "Ward Home" },
    { href: "/leaderboard", label: "Leaderboard" },
    { href: "/tracking", label: "Project Tracking" },
    { href: "/decisions", label: "Decision Log" },
  ],
};

export function getHomeRouteForRole(role: UserRole): string {
  return ROLE_HOME_ROUTES[role];
}
