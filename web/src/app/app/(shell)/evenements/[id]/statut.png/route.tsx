import { ImageResponse } from "next/og";
import { headlineDate } from "@/lib/format";
import { accessToken, org } from "@/lib/org";
import type { OrgEvent } from "@/lib/org-types";
import { templateOf } from "@/lib/templates";
import { kindLabel } from "@/lib/server-values";

/** A 9:16 picture for the WhatsApp Status or an Instagram story. A Status cannot hold a link: the organizer pastes the invitation link in the caption. */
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
  const t = templateOf(e.card_template, e.tone);
  const hommage = e.tone === "hommage";
  const [bg, mid, fg] = t.swatch;
  const light = hommage && t.key !== "bougie";
  const ink = light ? "#272b31" : "#ffffff";
  const when = headlineDate({ ...e, sessions: e.sessions ?? [], status: "published", verified: e.verified, cagnotte: { enabled: false, goal_xof: null } });
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", background: bg, color: ink }}>
        <div style={{ display: "flex", height: 36, background: mid }} />
        <div style={{ display: "flex", flex: 1, flexDirection: "column", justifyContent: "center", padding: "0 96px" }}>
          <div style={{ display: "flex", width: 180, height: 10, background: light ? mid : fg, marginBottom: 64 }} />
          <div style={{ display: "flex", fontSize: 44, opacity: 0.9, marginBottom: 28 }}>{hommage ? "La famille vous informe du décès de" : `${kindLabel(e.kind)} · vous êtes invités`}</div>
          <div style={{ display: "flex", fontSize: 150, fontWeight: 700, lineHeight: 1.02, letterSpacing: -2 }}>{e.host_names}</div>
          {when && <div style={{ display: "flex", fontSize: 54, marginTop: 56 }}>{when}</div>}
          {e.city && <div style={{ display: "flex", fontSize: 44, marginTop: 14, opacity: 0.85 }}>{e.city}</div>}
          <div style={{ display: "flex", fontSize: 38, marginTop: 120, opacity: 0.85 }}>{hommage ? "Programme et hommage : lien en légende" : "Invitation et réponse : lien en légende"}</div>
        </div>
        <div style={{ display: "flex", justifyContent: "center", padding: "0 0 70px", fontSize: 32, opacity: 0.7 }}>eventAfrik</div>
      </div>
    ),
    { width: 1080, height: 1920, headers: { "content-disposition": `attachment; filename="statut-${e.slug}.png"`, "cache-control": "private, no-store" } },
  );
}
