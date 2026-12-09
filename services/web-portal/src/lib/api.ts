export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const S3_PUBLIC_ENDPOINT = process.env.NEXT_PUBLIC_S3_ENDPOINT ?? "https://s3.labskj.internal";

export interface UserProfile {
  id: number;
  email: string;
  full_name: string;
  role: string;
  is_student_verified: boolean;
  plan_code: string;
  quota_bytes: number;
  is_active: boolean;
  created_at: string;
}

export interface BucketItem {
  id: number;
  name: string;
  owner_id: number;
  quota_bytes: number;
  used_bytes: number;
  object_lock_enabled: boolean;
  retention_mode: string;
  retention_days: number;
  is_public: boolean;
  is_frozen: boolean;
  created_at: string;
}

export interface ObjectEntry {
  key: string;
  size_bytes: number;
  etag: string;
  last_modified: string;
  retention_until: string | null;
  worm_locked: boolean;
}

export interface AccessKeyItem {
  id: number;
  access_key_id: string;
  label: string;
  policy_scope: string;
  expires_at: string | null;
  is_revoked: boolean;
  created_at: string;
  secret_access_key?: string;
}

export interface ResticBundle {
  bucket_name: string;
  repository_uri: string;
  zsh_commands: string;
  restore_verify_commands: string;
  systemd_service: string;
  systemd_timer: string;
}

export interface PlanSpec {
  code: string;
  name: string;
  quota_gb: number;
  egress_policy: string;
  monthly_price_idr: number;
  price_per_tb_idr: number | null;
  target_segment: string;
  features: string[];
}

export interface AuditLogItem {
  id: number;
  actor_email: string;
  action: string;
  resource_type: string;
  resource_id: string;
  status: string;
  ip_address: string;
  details_json: string;
  created_at: string;
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("monggo_token");
}

export function saveAuthSession(token: string, user: UserProfile): void {
  window.localStorage.setItem("monggo_token", token);
  window.localStorage.setItem("monggo_user", JSON.stringify(user));
}

export function clearAuthSession(): void {
  window.localStorage.removeItem("monggo_token");
  window.localStorage.removeItem("monggo_user");
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (!response.ok) {
    const errPayload = await response.json().catch(() => ({ detail: `HTTP ${response.status}` }));
    throw new Error(errPayload.detail || `HTTP ${response.status}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}
