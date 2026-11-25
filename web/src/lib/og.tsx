import { ImageResponse } from "next/og";
import { KIND_LABEL, headlineDate } from "./format";
import { templateOf } from "./templates";
import type { PublicEvent } from "./types";

export const ogSize = { width: 1200, height: 630 };

const luminance = (hex: string) => {
  const n = parseInt(hex.slice(1), 16);
  return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
};

/** The picture WhatsApp draws next to the link, in the colours of the chosen template: names, date, city. Never a guest's name. (The photo is a WebP, which the image generator cannot read, so it stays on the page.) */
export function ogImage(e: PublicEvent) {
  const hommage = e.tone === "hommage";
  const [bg, mid, third] = templateOf(e.card_template, e.tone).swatch;
  const light = luminance(bg) > 0.6;
  const fg = light ? "#272b31" : "#ffffff";
  const accent = light ? mid : (luminance(mid) > 0.25 ? mid : third);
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
