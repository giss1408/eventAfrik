import "server-only";
import sharp from "sharp";

const BASE = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

/**
 * The card's photo as a small JPEG data address for the WhatsApp link-preview picture (the image generator cannot read WebP). The file comes from a
 * user: it is size-checked, decoded with hard limits (no huge images, no animations, no metadata kept), and any failure just means "no photo here".
 */
export async function previewPhoto(slug: string): Promise<string | null> {
  if (!/^[A-Za-z0-9_-]{4,24}$/.test(slug)) return null;
  try {
    const r = await fetch(`${BASE}/v1/public/events/${slug}/photo`, { cache: "no-store", signal: AbortSignal.timeout(6000) });
    if (!r.ok) return null;
    const buf = Buffer.from(await r.arrayBuffer());
    if (buf.length === 0 || buf.length > 400_000) return null;
    const jpeg = await sharp(buf, { limitInputPixels: 12_000_000, failOn: "error", animated: false }).rotate().resize(420, 420, { fit: "cover" }).jpeg({ quality: 80 }).toBuffer();
    return `data:image/jpeg;base64,${jpeg.toString("base64")}`;
  } catch {
    return null;
  }
}

/** The photo as a round PNG with a coloured ring, for the Status video. Same limits as above; null if there is no photo or it cannot be read. */
export async function roundPhoto(slug: string, ring: string, size = 480): Promise<Buffer | null> {
  if (!/^[A-Za-z0-9_-]{4,24}$/.test(slug) || !/^#[0-9a-fA-F]{6}$/.test(ring)) return null;
  try {
    const r = await fetch(`${BASE}/v1/public/events/${slug}/photo`, { cache: "no-store", signal: AbortSignal.timeout(6000) });
    if (!r.ok) return null;
    const buf = Buffer.from(await r.arrayBuffer());
    if (buf.length === 0 || buf.length > 400_000) return null;
    const mask = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}"><circle cx="${size / 2}" cy="${size / 2}" r="${size / 2}" fill="#fff"/></svg>`);
    const border = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}"><circle cx="${size / 2}" cy="${size / 2}" r="${size / 2 - 7}" fill="none" stroke="${ring}" stroke-width="14"/></svg>`);
    return await sharp(buf, { limitInputPixels: 12_000_000, failOn: "error", animated: false })
      .rotate().resize(size, size, { fit: "cover" }).ensureAlpha()
      .composite([{ input: mask, blend: "dest-in" }, { input: border, blend: "over" }])
      .png().toBuffer();
  } catch {
    return null;
  }
}
