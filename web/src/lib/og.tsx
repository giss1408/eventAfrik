import { ImageResponse } from "next/og";
import { KIND_LABEL, headlineDate } from "./format";
import type { PublicEvent } from "./types";

export const ogSize = { width: 1200, height: 630 };

/** The picture WhatsApp draws next to the link: names, date, city. Never a guest's name. */
export function ogImage(e: PublicEvent) {
  const hommage = e.tone === "hommage";
  const bg = hommage ? "#f1f1ee" : "#141b4d";
  const fg = hommage ? "#272b31" : "#ffffff";
  const accent = hommage ? "#5e6b4a" : "#f2a900";
  const when = headlineDate(e);
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "center", padding: "0 90px", background: bg, color: fg }}>
        <div style={{ display: "flex", height: 14, width: 220, background: accent, marginBottom: 48 }} />
        <div style={{ display: "flex", fontSize: 30, opacity: 0.85, marginBottom: 20 }}>{hommage ? "La famille vous informe du décès de" : KIND_LABEL[e.kind]}</div>
        <div style={{ display: "flex", fontSize: 92, fontWeight: 700, lineHeight: 1.05, letterSpacing: -1 }}>{e.host_names}</div>
        <div style={{ display: "flex", fontSize: 34, marginTop: 36, opacity: 0.9 }}>{[when, e.city].filter(Boolean).join(" · ")}</div>
      </div>
    ),
    ogSize,
  );
}
