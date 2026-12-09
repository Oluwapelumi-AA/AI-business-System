// Typed client for the backend. All calls go to /api on this origin (proxied to FastAPI).

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: { loc: string[]; msg: string }[],
  ) {
    super(message);
  }
}

type Method = "GET" | "POST" | "PATCH" | "DELETE";

export async function api<T = unknown>(
  path: string,
  opts: { method?: Method; body?: unknown; idempotencyKey?: string } = {},
): Promise<T> {
  const headers: Record<string, string> = { "X-Requested-With": "fetch" };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.idempotencyKey) headers["Idempotency-Key"] = opts.idempotencyKey;

  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method: opts.method ?? "GET",
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      credentials: "same-origin",
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "network", "Can't reach the server. Check your connection and try again.");
  }

  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const err = data?.error;
    throw new ApiError(res.status, err?.code ?? "error", err?.message ?? "Something went wrong.", err?.details);
  }
  return data as T;
}

/** Field-level messages from a 422, keyed by the last path segment. */
export function fieldErrors(err: unknown): Record<string, string> {
  if (!(err instanceof ApiError) || !err.details) return {};
  const out: Record<string, string> = {};
  for (const d of err.details) {
    const key = d.loc[d.loc.length - 1];
    if (key && !out[key]) out[key] = d.msg.replace(/^Value error, /, "");
  }
  return out;
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

// ---------- types mirrored from the API ----------

export type Me = {
  id: string;
  email: string;
  display_name: string;
  email_verified: boolean;
  mfa_enabled: boolean;
  created_at: string;
};

export type Business = {
  id: string;
  name: string;
  legal_name: string | null;
  country_code: string;
  currency: string;
  timezone: string;
  default_language: string;
  industry: string | null;
  status: string;
  created_at: string;
};

export type MyBusiness = { id: string; name: string; status: string; role_key: string; role_name: string };

export type MyAccess = {
  business: Business;
  membership_id: string;
  role_key: string;
  role_name: string;
  permissions: string[];
};

export type Member = {
  id: string;
  user_id: string;
  email: string;
  display_name: string;
  role_id: string;
  role_key: string;
  status: string;
  created_at: string;
};

export type Invitation = {
  id: string;
  email: string;
  role_id: string;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  created_at: string;
};

export type Role = {
  id: string;
  key: string;
  name: string;
  description: string | null;
  is_system: boolean;
  permissions: string[];
};

export type AuditEvent = {
  id: string;
  actor_user_id: string | null;
  actor_type: string;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  outcome: string;
  data: Record<string, unknown>;
  correlation_id: string | null;
  occurred_at: string;
};

export type AuditPage = { items: AuditEvent[]; next_cursor: string | null; chain_intact: boolean | null };

export type ProductCategory = { id: string; name: string; created_at: string };

export type Product = {
  id: string;
  kind: "product" | "service";
  name: string;
  description: string | null;
  sku: string | null;
  category_id: string | null;
  price_minor: number;
  track_inventory: boolean;
  stock_qty: number;
  status: "active" | "archived";
  created_at: string;
  updated_at: string;
};

export type ProductPage = { items: Product[]; next_cursor: string | null };

export type Customer = {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  notes: string | null;
  status: "active" | "archived";
  created_at: string;
  updated_at: string;
};

export type CustomerPage = { items: Customer[]; next_cursor: string | null };

export type Country = {
  code: string;
  name: string;
  currencies: { code: string; name: string; minor_units: number }[];
  timezones: string[];
  signup_available: boolean;
};
