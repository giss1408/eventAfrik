const BASE = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

/** The card's picture, relayed from the private API. The address carries a version (?v=), so a new photo shows at once and the old one is cached for an hour. */
export async function GET(_req: Request, { params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  if (!/^[A-Za-z0-9_-]{4,24}$/.test(slug)) return new Response("Introuvable", { status: 404 });
  const r = await fetch(`${BASE}/v1/public/events/${slug}/photo`, { cache: "no-store", signal: AbortSignal.timeout(8000) }).catch(() => null);
  if (!r || !r.ok) return new Response("Introuvable", { status: 404 });
  return new Response(await r.arrayBuffer(), { headers: { "content-type": r.headers.get("content-type") ?? "image/webp", "cache-control": "public, max-age=3600", "x-content-type-options": "nosniff" } });
}
