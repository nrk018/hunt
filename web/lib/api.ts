export type Quota = {
  plan: string;
  plan_name: string;
  alerts: boolean;
  watchlist_limit: number;
  free_remaining: number;
  free_limit: number;
  sub_remaining: number;
  sub_limit: number;
  credits: number;
  email_verified: boolean;
};

export type HuntFilters = {
  locations: string[];
  seniority: string;
  min_years: number | null;
  max_years: number | null;
  remote: "any" | "remote" | "onsite";
  roles: string[];
  keywords: string[];
  exclude: string[];
};

export function emptyFilters(): HuntFilters {
  return {
    locations: [],
    seniority: "any",
    min_years: null,
    max_years: null,
    remote: "any",
    roles: [],
    keywords: [],
    exclude: [],
  };
}

export type User = {
  id: string;
  email: string;
  name: string;
  home_country: string;
  home_city: string;
  prefs: Record<string, unknown>;
  email_verified: boolean;
  profile_ready: boolean;
  quota: Quota;
};

export type Profile = {
  target_roles?: string[];
  skills?: string[];
  seniority?: string;
  years_experience?: number;
  search_queries?: string[];
  locations?: string[];
  summary?: string;
};

export type ResumeInfo = {
  profile: Profile | null;
  version: number;
  filename?: string;
  parser?: string;
};

export function homeFor(user: Pick<User, "profile_ready">) {
  return user.profile_ready ? "/feed" : "/onboarding";
}

export type BoardLink = { host: string; url: string };

export type Job = {
  id: string;
  title: string;
  company: string;
  location: string;
  lane: string;
  region: string;
  apply_url: string;
  career_url: string;
  completeness: string;
  verification: string;
  geo_policy: string;
  score: number | null;
  explanation: string | null;
  missing_skills: string[];
  eligible: boolean;
  pasted?: boolean;
  description?: string;
  requirements?: Record<string, unknown>;
  company_info?: {
    name?: string;
    industry?: string;
    size?: string;
    headquarters?: string;
    about?: string;
    url?: string;
    followers?: string;
  };
  extra_apply_urls?: string[];
  interview?: {
    brief: string;
    process: string[];
    questions: string[];
    difficulty: string;
    hits: { site: string; title: string; url: string; snippet: string; kind: string }[];
  };
};

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Hunt-Client", "web");
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(path, { ...init, headers, credentials: "include" });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const raw =
      (detail && typeof detail === "object" && detail.message) ||
      (typeof detail === "string" ? detail : "") ||
      res.statusText;
    const message =
      raw === "Internal Server Error"
        ? "The server dropped the request. Try Score again — job pages no longer wait on interview search."
        : raw;
    const err = new Error(message);
    (err as Error & { status: number; payload: unknown }).status = res.status;
    (err as Error & { status: number; payload: unknown }).payload = data;
    throw err;
  }
  return data as T;
}

export const api = {
  me: () => req<User>("/api/auth/me"),
  signup: (body: object) => req<User>("/api/auth/signup", { method: "POST", body: JSON.stringify(body) }),
  login: (body: object) => req<User>("/api/auth/login", { method: "POST", body: JSON.stringify(body) }),
  logout: () => req("/api/auth/logout", { method: "POST" }),
  updateMe: (body: object) => req<User>("/api/auth/me", { method: "PATCH", body: JSON.stringify(body) }),
  verify: (token: string) => req("/api/auth/verify", { method: "POST", body: JSON.stringify({ token }) }),
  forgot: (email: string) => req("/api/auth/forgot", { method: "POST", body: JSON.stringify({ email }) }),
  reset: (token: string, password: string) =>
    req("/api/auth/reset", { method: "POST", body: JSON.stringify({ token, password }) }),
  jobs: (lane?: string) => req<Job[]>(`/api/jobs${lane ? `?lane=${lane}` : ""}`),
  job: (id: string) => req<Job>(`/api/jobs/${id}`),
  hunt: () =>
    req<{ quota: Quota; matched: number; reason?: string; hint?: string | null }>("/api/hunt", {
      method: "POST",
    }),
  pasteJob: (url: string, text = "") =>
    req<{ quota: Quota; job: Job }>("/api/jobs/paste", {
      method: "POST",
      body: JSON.stringify({ url, text }),
    }),
  openBoards: () => req<{ query: string; boards: BoardLink[] }>("/api/open-boards"),
  refreshInterview: (id: string) => req(`/api/jobs/${id}/interview`, { method: "POST" }),
  companies: () => req<any[]>("/api/companies"),
  watch: (company_id: string) =>
    req("/api/companies/watch", { method: "POST", body: JSON.stringify({ company_id }) }),
  pipeline: () => req<any[]>("/api/pipeline"),
  setStage: (job_id: string, stage: string, notes = "") =>
    req("/api/pipeline", { method: "POST", body: JSON.stringify({ job_id, stage, notes }) }),
  notifications: () => req<any[]>("/api/notifications"),
  catalog: () => req<any>("/api/billing/catalog"),
  subscribe: (plan_code: string) =>
    req("/api/billing/subscribe", { method: "POST", body: JSON.stringify({ plan_code }) }),
  pack: (pack_code: string) =>
    req("/api/billing/pack", { method: "POST", body: JSON.stringify({ pack_code }) }),
  quota: () => req<Quota>("/api/quota"),
  uploadResume: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<ResumeInfo>("/api/resumes/upload", { method: "POST", body: fd });
  },
  resume: () => req<ResumeInfo>("/api/resumes/me"),
};
