import { readCookie } from "./utils";

export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let accessToken: string | null = null;
let refreshing: Promise<string | null> | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}

export function getAccessToken() {
  return accessToken;
}

export async function refreshSession(): Promise<{ token: string; user: SessionUser } | null> {
  if (!refreshing) {
    refreshing = (async () => {
      const response = await fetch("/api/v1/auth/refresh", {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRF-Token": readCookie("csrf_token") },
      });
      if (!response.ok) {
        accessToken = null;
        return null;
      }
      const data = await response.json();
      accessToken = data.access_token;
      return data.access_token as string;
    })().finally(() => {
      refreshing = null;
    });
  }
  const token = await refreshing;
  if (!token) return null;
  const user = await api<SessionUser>("/api/v1/auth/me", {}, false);
  return { token, user };
}

export async function api<T>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  let response: Response;
  try {
    response = await fetch(path, { ...options, headers, credentials: "include" });
  } catch (error) {
    throw new ApiError(0, "OFFLINE", "You appear to be offline", {});
  }
  if (response.status === 401 && retry && !path.includes("/auth/login") && !path.includes("/auth/refresh")) {
    const renewed = await refreshSession();
    if (renewed) return api<T>(path, options, false);
  }
  if (!response.ok) {
    let payload: { error?: { code?: string; message?: string; details?: Record<string, unknown> } } | null = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    throw new ApiError(
      response.status,
      payload?.error?.code || "REQUEST_FAILED",
      payload?.error?.message || "Request failed",
      payload?.error?.details || {},
    );
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export type SessionUser = {
  id: string;
  full_name: string;
  role: "admin" | "agent";
  email: string | null;
  phone: string | null;
  locale: string;
  is_active: boolean;
  agent_id?: string;
  approval_status?: string;
};

export type PublicSettings = {
  company_name: string;
  logo_url: string | null;
  colors: Record<string, string>;
  map: { lat: number; lng: number; zoom: number };
  timezone: string;
  navigation_url_template: string;
  tiles: {
    street: { url: string; attribution: string } | null;
    satellite: { url: string; attribution: string } | null;
  };
  call_integration_configured: boolean;
};

export type Order = {
  id: string;
  reference: string;
  customer_id: string;
  customer_name: string | null;
  customer_phone: string;
  pickup_address: string;
  pickup_lat: number | null;
  pickup_lng: number | null;
  delivery_address: string;
  delivery_lat: number | null;
  delivery_lng: number | null;
  delivery_date: string;
  assigned_agent: { id: string; full_name: string; phone: string; vehicle_type: string } | null;
  delivery_fee: string;
  delivery_fee_currency: string;
  cod_amount: string | null;
  cod_currency: string | null;
  payment_method: string;
  payment_status: string;
  status: string;
  description: string | null;
  instructions: string | null;
  priority: string;
  failure_reason: string | null;
  failure_notes: string | null;
  fee_collected: boolean;
  cod_collected: boolean;
  completed_at: string | null;
  created_at: string;
};

export type Page<T> = { items: T[]; total: number; page: number; page_size: number };
