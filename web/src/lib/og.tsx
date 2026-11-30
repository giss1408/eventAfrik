import { ImageResponse } from "next/og";
import { headlineDate } from "./format";
import { templateOf } from "./templates";
import type { PublicEvent } from "./types";
import { kindLabel } from "./server-values";

export const ogSize = { width: 1200, height: 630 };

const luminance = (hex: string) => {
  const n = parseInt(hex.slice(1), 16);
  return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
};

/** The picture WhatsApp draws next to the link, in the colours of the chosen template: names, date, city, and the couple's or the person's photo when there is one. Never a guest's name. */
export function ogImage(e: PublicEvent, photo?: string | null) {
  const hommage = e.tone === "hommage";
  const [bg, mid, third] = templateOf(e.card_template, e.tone).swatch;
  const light = luminance(bg) > 0.6;
  const fg = light ? "#272b31" : "#ffffff";
  const accent = light ? mid : (luminance(mid) > 0.25 ? mid : third);
  const when = headlineDate(e);
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", padding: "0 80px", background: bg, color: fg }}>
        <div style={{ display: "flex", flexDirection: "column", flex: 1, paddingRight: photo ? 40 : 0 }}>
          <div style={{ display: "flex", height: 14, width: 220, background: accent, marginBottom: 44 }} />
          <div style={{ display: "flex", fontSize: 30, opacity: 0.85, marginBottom: 18 }}>{hommage ? "La famille vous informe du décès de" : kindLabel(e.kind)}</div>
          <div style={{ display: "flex", fontSize: photo ? 76 : 92, fontWeight: 700, lineHeight: 1.05, letterSpacing: -1 }}>{e.host_names}</div>
          <div style={{ display: "flex", fontSize: 32, marginTop: 32, opacity: 0.9 }}>{[when, e.city].filter(Boolean).join(" · ")}</div>
        </div>
        {photo && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={photo} width={360} height={360} alt="" style={{ width: 360, height: 360, borderRadius: 180, objectFit: "cover", border: `10px solid ${accent}` }} />
        )}
      </div>
    ),
    ogSize,
  );
}
