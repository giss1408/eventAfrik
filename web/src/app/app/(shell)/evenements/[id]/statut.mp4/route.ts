import { Busy, renderStatusVideo } from "@/lib/status-video";
import { accessToken, org } from "@/lib/org";
import type { OrgEvent } from "@/lib/org-types";

export const runtime = "nodejs";
export const maxDuration = 120;

/** The card as a 12 second video for the WhatsApp Status or an Instagram story (a Status cannot hold a link: paste it in the caption). */
export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d{1,9}$/.test(id)) return new Response("Introuvable", { status: 404 });
  if (!(await accessToken())) return new Response("Connexion requise", { status: 401 });
  let e: OrgEvent;
  try {
    e = await org<OrgEvent>(`/v1/events/${id}`);
  } catch {
    return new Response("Introuvable", { status: 404 });
  }
  if (e.status !== "published" && e.status !== "closed") return new Response("Publiez d'abord la page.", { status: 409 });
  try {
    const video = await renderStatusVideo(e);
    return new Response(new Uint8Array(video), { headers: { "content-type": "video/mp4", "content-length": String(video.length), "content-disposition": `attachment; filename="statut-${e.slug}.mp4"`, "cache-control": "private, no-store" } });
  } catch (err) {
    if (err instanceof Busy) return new Response("Plusieurs vidéos sont en cours de préparation. Réessayez dans une minute.", { status: 503, headers: { "retry-after": "60" } });
    return new Response("La vidéo n'a pas pu être préparée. Réessayez.", { status: 500 });
  }
}
