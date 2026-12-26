import { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

const maxBodyBytes = 16384;
const segmentPattern = /^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/;

type Session = {
  signed_in: boolean;
  role?: string;
};

function backendOrigin() {
  const raw = process.env.BACKEND_URL || "http://127.0.0.1:8000";
  const url = new URL(raw);
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new Error("Invalid backend");
  }
  return url.origin;
}

function safePath(path: string[]) {
  if (!path.length || path.length > 6) return null;
  for (const segment of path) {
    if (!segmentPattern.test(segment) || segment === "." || segment === "..") {
      return null;
    }
  }
  return path.join("/");
}

function isPublic(method: string, joined: string) {
  if (method === "GET") {
    return (
      joined === "health" ||
      joined === "session" ||
      joined === "search" ||
      joined === "lessons" ||
      joined === "projects" ||
      joined === "github" ||
      joined === "providers" ||
      /^lessons\/[a-z0-9][a-z0-9_-]*$/.test(joined) ||
      /^projects\/[a-z0-9][a-z0-9_-]*$/.test(joined)
    );
  }
  if (method === "POST") {
    return joined === "login" || joined === "logout" || joined === "ask";
  }
  return false;
}

function allowedRoles(method: string, joined: string) {
  if (joined.startsWith("staff/")) return ["support_agent"];
  if (joined.startsWith("review/")) return ["reviewer", "moderator"];
  if (joined.startsWith("moderation/")) return ["moderator"];
  if (joined === "lessons" && method === "POST") return ["student", "reviewer"];
  if (joined === "projects" && method === "POST") return ["student"];
  if (/^lessons\/[a-z0-9][a-z0-9_-]*\/save$/.test(joined)) return ["student"];
  if (/^projects\/[a-z0-9][a-z0-9_-]*\/rating$/.test(joined)) return ["student"];
  if (joined === "reports" && method === "POST") return ["student"];
  if (joined === "tickets" || joined.startsWith("tickets/") || joined === "events") {
    if (method === "GET" && /^tickets\/[A-Za-z0-9]+$/.test(joined)) {
      return ["student", "support_agent", "moderator"];
    }
    return ["student"];
  }
  if (/^review\/lessons\/[0-9]+$/.test(joined) || /^review\/projects\/[a-z0-9][a-z0-9_-]*$/.test(joined)) {
    return ["reviewer", "moderator"];
  }
  return null;
}

async function readSession(request: NextRequest): Promise<Session> {
  const cookie = request.headers.get("cookie") || "";
  const response = await fetch(`${backendOrigin()}/api/session`, {
    headers: { cookie, accept: "application/json" },
    cache: "no-store",
  });
  if (!response.ok) return { signed_in: false };
  return response.json() as Promise<Session>;
}

async function readBody(request: NextRequest) {
  const declared = Number(request.headers.get("content-length") || "0");
  if (declared > maxBodyBytes) return null;
  const buffer = await request.arrayBuffer();
  if (buffer.byteLength > maxBodyBytes) return null;
  return buffer;
}

function outboundHeaders(request: NextRequest) {
  const headers = new Headers();
  const cookie = request.headers.get("cookie");
  if (cookie) headers.set("cookie", cookie);
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  headers.set("accept", "application/json");
  headers.set("x-fieldbook", "demo");
  return headers;
}

function inboundHeaders(upstream: Response) {
  const headers = new Headers();
  const contentType = upstream.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  headers.set("cache-control", "no-store");
  for (const cookie of upstream.headers.getSetCookie()) {
    headers.append("set-cookie", cookie);
  }
  return headers;
}

async function proxy(request: NextRequest, path: string[]) {
  const joined = safePath(path);
  if (!joined) {
    return Response.json({ detail: "Invalid request path" }, { status: 400 });
  }
  const method = request.method;
  if (!isPublic(method, joined)) {
    const roles = allowedRoles(method, joined);
    if (!roles) {
      return Response.json({ detail: "Not found" }, { status: 404 });
    }
    const session = await readSession(request);
    if (!session.signed_in) {
      return Response.json({ detail: "Sign in" }, { status: 401 });
    }
    if (!session.role || !roles.includes(session.role)) {
      return Response.json({ detail: "Wrong role" }, { status: 403 });
    }
  }
  const target = new URL(`/api/${joined}`, backendOrigin());
  target.search = request.nextUrl.search;
  const init: RequestInit = {
    method,
    headers: outboundHeaders(request),
    redirect: "manual",
    cache: "no-store",
  };
  if (method !== "GET" && method !== "HEAD") {
    const body = await readBody(request);
    if (body === null) {
      return Response.json({ detail: "Request too large" }, { status: 413 });
    }
    init.body = body;
  }
  const upstream = await fetch(target, init);
  return new Response(upstream.body, {
    status: upstream.status,
    headers: inboundHeaders(upstream),
  });
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  return proxy(request, path);
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  return proxy(request, path);
}

export async function PUT(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  return proxy(request, path);
}

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  return proxy(request, path);
}
