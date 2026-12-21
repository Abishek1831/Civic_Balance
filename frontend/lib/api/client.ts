import { buildMockSession, DEMO_USERS, SYNTHETIC_WARDS } from "./fixtures";
import type {
  ApiErrorPayload,
  AuthSession,
  LoginRequest,
  RegisterRequest,
  User,
  UserRole,
  WardSummary,
} from "./types";

export class ApiClientError extends Error {
  readonly status: number;
  readonly payload: ApiErrorPayload;

  constructor(status: number, payload: ApiErrorPayload) {
    super(payload.message);
    this.name = "ApiClientError";
    this.status = status;
    this.payload = payload;
  }
}

export interface ApiClientConfig {
  mode: "mock" | "live";
  baseUrl: string;
}

export function resolveApiConfig(): ApiClientConfig {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
  const explicitMode = process.env.NEXT_PUBLIC_API_MODE;
  const mode = explicitMode === "live" && baseUrl ? "live" : "mock";
  return { mode, baseUrl };
}

function inferRoleFromEmail(email: string): UserRole {
  const normalized = email.toLowerCase();
  if (normalized.includes("municipal")) return "municipal";
  if (normalized.includes("analyst")) return "analyst";
  if (normalized.includes("youth")) return "youth_council";
  return "resident";
}

export class CivicApiClient {
  private readonly config: ApiClientConfig;
  private token: string | null = null;

  constructor(config: ApiClientConfig = resolveApiConfig()) {
    this.config = config;
  }

  get mode(): "mock" | "live" {
    return this.config.mode;
  }

  setToken(token: string | null): void {
    this.token = token;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    if (!headers.has("Content-Type") && init.body) {
      headers.set("Content-Type", "application/json");
    }
    if (this.token) {
      headers.set("Authorization", `Bearer ${this.token}`);
    }

    const res = await fetch(`${this.config.baseUrl}${path}`, {
      ...init,
      headers,
    });

    if (!res.ok) {
      let payload: ApiErrorPayload = {
        code: `HTTP_${res.status}`,
        message: res.statusText || "Request failed",
      };
      try {
        const parsed = (await res.json()) as Partial<ApiErrorPayload>;
        if (parsed.message) {
          payload = {
            code: parsed.code ?? payload.code,
            message: parsed.message,
            details: parsed.details,
          };
        }
      } catch {
        // Keep fallback HTTP error payload when body is not JSON.
      }
      throw new ApiClientError(res.status, payload);
    }

    return (await res.json()) as T;
  }

  async login(input: LoginRequest): Promise<AuthSession> {
    if (this.config.mode === "mock") {
      if (!input.email.trim() || !input.password.trim()) {
        throw new ApiClientError(400, {
          code: "INVALID_CREDENTIALS",
          message: "Email and password are required.",
        });
      }
      const role = inferRoleFromEmail(input.email);
      return buildMockSession(role, undefined, input.email);
    }

    return this.request<AuthSession>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }

  async register(input: RegisterRequest): Promise<AuthSession> {
    if (this.config.mode === "mock") {
      if (!input.name.trim() || !input.email.trim() || !input.password.trim()) {
        throw new ApiClientError(400, {
          code: "VALIDATION_ERROR",
          message: "Name, email, and password are required.",
        });
      }
      const session = buildMockSession(input.role, input.name, input.email);
      if (input.wardId) {
        session.user.wardId = input.wardId;
      }
      return session;
    }

    return this.request<AuthSession>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }

  async getCurrentUser(): Promise<User> {
    if (this.config.mode === "mock") {
      const role = this.token?.replace("mock-jwt-", "") as UserRole | undefined;
      if (!role || !(role in DEMO_USERS)) {
        throw new ApiClientError(401, {
          code: "UNAUTHORIZED",
          message: "Not authenticated.",
        });
      }
      return DEMO_USERS[role];
    }

    return this.request<User>("/api/auth/me");
  }

  async listWards(): Promise<WardSummary[]> {
    if (this.config.mode === "mock") {
      return SYNTHETIC_WARDS;
    }
    return this.request<WardSummary[]>("/api/wards");
  }
}

let sharedClient: CivicApiClient | null = null;

export function getApiClient(): CivicApiClient {
  if (!sharedClient) {
    sharedClient = new CivicApiClient();
  }
  return sharedClient;
}
