"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { getApiClient } from "@/lib/api/client";
import type { AuthSession, LoginRequest, RegisterRequest, User } from "@/lib/api/types";

const SESSION_STORAGE_KEY = "civic_balance_session";
const SESSION_EVENT = "civic_balance_session_change";

interface AuthContextValue {
  user: User | null;
  token: string | null;
  isHydrated: boolean;
  login: (input: LoginRequest) => Promise<AuthSession>;
  register: (input: RegisterRequest) => Promise<AuthSession>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

let cachedRaw: string | null | undefined;
let cachedSession: AuthSession | null = null;

function getSessionSnapshot(): AuthSession | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(SESSION_STORAGE_KEY);
  if (raw === cachedRaw) return cachedSession;
  cachedRaw = raw;
  if (!raw) {
    cachedSession = null;
    return null;
  }
  try {
    cachedSession = JSON.parse(raw) as AuthSession;
  } catch {
    window.localStorage.removeItem(SESSION_STORAGE_KEY);
    cachedSession = null;
  }
  return cachedSession;
}

function getServerSnapshot(): AuthSession | null {
  return null;
}

function subscribeSession(callback: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const handler = () => callback();
  window.addEventListener("storage", handler);
  window.addEventListener(SESSION_EVENT, handler);
  return () => {
    window.removeEventListener("storage", handler);
    window.removeEventListener(SESSION_EVENT, handler);
  };
}

function subscribeHydrated(): () => void {
  return () => {};
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const session = useSyncExternalStore(
    subscribeSession,
    getSessionSnapshot,
    getServerSnapshot,
  );
  const isHydrated = useSyncExternalStore(
    subscribeHydrated,
    () => true,
    () => false,
  );

  useEffect(() => {
    getApiClient().setToken(session?.accessToken ?? null);
  }, [session?.accessToken]);

  const persistSession = useCallback((next: AuthSession | null) => {
    if (typeof window !== "undefined") {
      if (next) {
        window.localStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(next));
      } else {
        window.localStorage.removeItem(SESSION_STORAGE_KEY);
      }
      window.dispatchEvent(new Event(SESSION_EVENT));
    }
    getApiClient().setToken(next?.accessToken ?? null);
  }, []);

  const login = useCallback(
    async (input: LoginRequest) => {
      const next = await getApiClient().login(input);
      persistSession(next);
      return next;
    },
    [persistSession],
  );

  const register = useCallback(
    async (input: RegisterRequest) => {
      const next = await getApiClient().register(input);
      persistSession(next);
      return next;
    },
    [persistSession],
  );

  const logout = useCallback(() => {
    persistSession(null);
  }, [persistSession]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user: session?.user ?? null,
      token: session?.accessToken ?? null,
      isHydrated,
      login,
      register,
      logout,
    }),
    [session, isHydrated, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
