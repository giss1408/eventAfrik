import { accessToken } from "@/lib/org";

const BASE = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const token = await accessToken();
  if (!token) return new Response("Connexion requise", { status: 401 });
  if (!/^\d{1,9}$/.test(id)) return new Response("Introuvable", { status: 404 });
  const r = await fetch(`${BASE}/v1/events/${id}/contributions.csv`, { headers: { authorization: `Bearer ${token}` }, cache: "no-store", signal: AbortSignal.timeout(15000) });
  if (!r.ok) return new Response(r.status === 404 ? "Introuvable" : "Accès refusé", { status: r.status === 404 ? 404 : 403 });
  return new Response(await r.text(), { headers: { "content-type": "text/csv; charset=utf-8", "content-disposition": r.headers.get("content-disposition") ?? 'attachment; filename="cagnotte.csv"', "cache-control": "private, no-store" } });
}
