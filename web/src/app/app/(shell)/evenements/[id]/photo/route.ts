import { accessToken } from "@/lib/org";

const BASE = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const MAX = 300_000;

/** The browser sends the (already shrunk) picture here. Same-origin only: this is a state-changing request that carries the login cookie. */
function sameOrigin(req: Request): boolean {
  const origin = req.headers.get("origin");
  if (!origin) return false;
  try {
    return new URL(origin).host === (req.headers.get("x-forwarded-host") ?? req.headers.get("host"));
  } catch {
    return false;
  }
}

async function forward(req: Request, id: string, method: "PUT" | "DELETE", body?: ArrayBuffer) {
  if (!sameOrigin(req)) return Response.json({ detail: "forbidden_origin", message: "Requête refusée." }, { status: 403 });
  const token = await accessToken();
  if (!token) return Response.json({ detail: "unauthenticated", message: "Votre session a pris fin. Reconnectez-vous." }, { status: 401 });
  if (!/^\d{1,9}$/.test(id)) return Response.json({ detail: "not_found" }, { status: 404 });
  const r = await fetch(`${BASE}/v1/events/${id}/photo`, { method, headers: { authorization: `Bearer ${token}`, ...(body ? { "content-type": "application/octet-stream" } : {}) }, body, cache: "no-store", signal: AbortSignal.timeout(15000) });
  return new Response(r.status === 204 ? null : await r.text(), { status: r.status, headers: { "content-type": "application/json", "cache-control": "no-store" } });
}

export async function PUT(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const declared = Number(req.headers.get("content-length") ?? 0);
  if (declared > MAX) return Response.json({ detail: "image_too_large", message: "La photo est trop lourde (300 Ko au plus)." }, { status: 400 });
  const buf = await req.arrayBuffer();
  if (buf.byteLength > MAX) return Response.json({ detail: "image_too_large", message: "La photo est trop lourde (300 Ko au plus)." }, { status: 400 });
  return forward(req, (await params).id, "PUT", buf);
}

export async function DELETE(req: Request, { params }: { params: Promise<{ id: string }> }) {
  return forward(req, (await params).id, "DELETE");
}
