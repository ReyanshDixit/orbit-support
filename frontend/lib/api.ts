export type Session = {
  signed_in: boolean;
  username?: string;
  workspace?: string;
  role?: string;
};

export type LessonCard = {
  id: number;
  slug: string;
  title: string;
  version: number;
  status: string;
};

export type ProjectCard = {
  id: number;
  slug: string;
  title: string;
  summary: string;
  github_url: string;
  commit_sha: string;
  license: string;
  required_skills: string[];
  memory_mb: number;
  estimated_minutes: number;
  setup_steps: string;
  review_status: string;
  last_reviewed_at: string | null;
  average_score: number | null;
  vote_count: number;
  common_problems: string;
  lesson?: { slug: string; title: string } | null;
};

export type Source = {
  id: number;
  title: string;
  body: string;
  source: string;
  version: string;
};

export type AskResult = {
  mode: string;
  answer: string;
  sources: Source[];
  draft?: {
    project: string | null;
    project_slug: string | null;
    error: string;
    target_team: string;
    body: string;
    idempotency_key: string;
    editable: boolean;
  };
  tool?: { name: string; result: { id: string; status: string; last_reply_at: string | null } };
  offer_support?: boolean;
};

export type Ticket = {
  id: string;
  created: string;
  body: string;
  status: string;
  project_id: number | null;
  replies: { body: string; created: string }[];
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Fieldbook", "demo");
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let response: Response;
  try {
    response = await fetch(path, { ...init, headers, credentials: "include" });
  } catch {
    throw new ApiError(0, "The network request failed. Your draft is still here.");
  }
  if (!response.ok) {
    let detail = "Request failed. Try again.";
    try {
      const payload = await response.json();
      if (payload.detail) detail = String(payload.detail);
    } catch {
      detail = response.status === 422 ? "Check the form fields and try again." : detail;
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
