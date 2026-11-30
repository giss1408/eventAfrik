import "server-only";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { createHash } from "node:crypto";
import { ImageResponse } from "next/og";
import sharp from "sharp";
import { headlineDate } from "./format";
import { roundPhoto } from "./photo";
import { trackOf } from "./music";
import { templateOf } from "./templates";
import type { OrgEvent } from "./org-types";
import { kindLabel } from "./server-values";

const W = 1080, H = 1920, SECONDS = 12;
// The video itself is 720x1280: WhatsApp recompresses a Status to about that, and it renders in a third of the time.
const VW = 720, VH = 1280;
const MUSIC_DIR = path.join(process.cwd(), "public", "music");

// Only one video is rendered at a time (it is CPU work), and the line behind it is short: past that the answer is "try again in a minute".
let chain: Promise<unknown> = Promise.resolve();
let waiting = 0;
export class Busy extends Error {}
function exclusive<T>(job: () => Promise<T>): Promise<T> {
  if (waiting >= 3) throw new Busy();
  waiting++;
  const run = chain.then(job, job).finally(() => waiting--);
  chain = run.catch(() => {});
  return run;
}

const lum = (hex: string) => {
  const n = parseInt(hex.slice(1), 16);
  return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
};

async function png(node: React.ReactElement): Promise<Buffer> {
  return Buffer.from(await new ImageResponse(node, { width: W, height: H }).arrayBuffer());
}

function ffmpeg(args: string[], cwd: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const p = spawn("ffmpeg", args, { cwd, stdio: ["ignore", "ignore", "pipe"] });
    let err = "";
    p.stderr.on("data", (d) => (err = (err + d).slice(-2000)));
    const kill = setTimeout(() => p.kill("SIGKILL"), 90_000);
    p.on("error", (e) => { clearTimeout(kill); reject(e); });
    p.on("close", (code) => { clearTimeout(kill); code === 0 ? resolve() : reject(new Error("ffmpeg " + code + ": " + err.slice(-400))); });
  });
}

// A finished video is kept for 15 minutes (a few entries only): pressing the button twice, or a second person of the committee, costs nothing.
const cache = new Map<string, { at: number; video: Buffer }>();
const keyOf = (e: OrgEvent) => createHash("sha256").update(JSON.stringify([e.id, e.card_template, e.host_names, e.title, e.city, e.starts_on, e.death_date, e.music, e.photo_ver, e.kind, (e.sessions ?? []).map((x) => x.starts_at)])).digest("hex");

/** A 12 second 9:16 H.264 video of the card: the cloth parts (or a slow fade for a hommage), the photo and the names appear, the music plays. */
export async function renderStatusVideo(e: OrgEvent): Promise<Buffer> {
  const key = keyOf(e);
  const hit = cache.get(key);
  if (hit && Date.now() - hit.at < 15 * 60_000) return hit.video;
  const video = await exclusive(() => render(e));
  cache.set(key, { at: Date.now(), video });
  while (cache.size > 4) cache.delete(cache.keys().next().value as string);
  return video;
}

async function render(e: OrgEvent): Promise<Buffer> {
  {
    const t = templateOf(e.card_template, e.tone);
    const hommage = e.tone === "hommage";
    const [bg, mid, third] = t.swatch;
    const light = hommage && lum(bg) > 0.6;
    const ink = light ? "#272b31" : "#ffffff";
    const accent = light ? mid : lum(mid) > 0.25 ? mid : third;
    const when = headlineDate({ ...e, sessions: e.sessions ?? [], status: "published", verified: e.verified, photo_ver: e.photo_ver, music: e.music, cagnotte: { enabled: false, goal_xof: null } });
    const photo = e.photo_ver > 0 ? await roundPhoto(e.slug, accent) : null;
    const track = trackOf(e.music, e.tone);
    const dir = await mkdtemp(path.join(tmpdir(), "eva-video-"));
    try {
      await writeFile(path.join(dir, "bg.png"), await png(
        <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", background: bg }}>
          <div style={{ display: "flex", height: 36, background: mid }} />
          <div style={{ display: "flex", flex: 1 }} />
          <div style={{ display: "flex", justifyContent: "center", paddingBottom: 70, fontSize: 32, color: ink, opacity: 0.7 }}>eventAfrik</div>
          <div style={{ display: "flex", height: 36, background: mid }} />
        </div>,
      ));
      await writeFile(path.join(dir, "text.png"), await png(
        <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", color: ink, textAlign: "center", padding: "0 80px" }}>
          <div style={{ display: "flex", height: photo ? 520 : 0 }} />
          <div style={{ display: "flex", fontSize: 44, opacity: 0.9, marginBottom: 26 }}>{hommage ? "La famille vous informe du décès de" : `${kindLabel(e.kind)} · vous êtes invités`}</div>
          <div style={{ display: "flex", fontSize: 140, fontWeight: 700, lineHeight: 1.04, letterSpacing: -2 }}>{e.host_names}</div>
          {when && <div style={{ display: "flex", fontSize: 54, marginTop: 52 }}>{when}</div>}
          {e.city && <div style={{ display: "flex", fontSize: 44, marginTop: 14, opacity: 0.85 }}>{e.city}</div>}
          <div style={{ display: "flex", fontSize: 38, marginTop: 110, opacity: 0.85 }}>{hommage ? "Programme et hommage : lien en légende" : "Invitation et réponse : lien en légende"}</div>
        </div>,
      ));
      // one still for the background, one for everything that fades in (photo + words): two inputs, one overlay per frame
      const textPng = await readFile(path.join(dir, "text.png"));
      const content = await sharp({ create: { width: W, height: H, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 0 } } })
        .composite([...(photo ? [{ input: photo, left: (W - 480) / 2, top: 300 }] : []), { input: textPng, left: 0, top: 0 }]).png().toBuffer();
      await writeFile(path.join(dir, "bg.png"), await sharp(path.join(dir, "bg.png")).resize(VW, VH).png().toBuffer());
      await writeFile(path.join(dir, "content.png"), await sharp(content).resize(VW, VH).png().toBuffer());

      const inputs = ["-loop", "1", "-framerate", "30", "-i", "bg.png", "-loop", "1", "-framerate", "30", "-i", "content.png"];
      if (track) inputs.push("-stream_loop", "-1", "-i", path.join(MUSIC_DIR, `${track.key}.mp3`));
      const hex = (c: string) => "0x" + c.slice(1);
      const at = hommage ? 2.6 : 2.0; // when the words and the photo appear
      const f: string[] = [`[0:v]format=yuv420p,setsar=1[base]`, `[1:v]format=rgba,fade=t=in:st=${at}:d=1.2:alpha=1[ct]`, `[base][ct]overlay=0:0[v2]`];
      let last = "v2";
      if (!hommage) {
        // the cloth: two panels part from the middle, with a gold seam, in the template's own colour
        f.push(`color=c=${hex(bg)}:s=${VW / 2}x${VH}:r=30,drawbox=x=${VW / 2 - 4}:y=0:w=4:h=ih:color=${hex(accent)}:t=fill[cl]`);
        f.push(`color=c=${hex(bg)}:s=${VW / 2}x${VH}:r=30,drawbox=x=0:y=0:w=4:h=ih:color=${hex(accent)}:t=fill[cr]`);
        f.push(`[${last}][cl]overlay=x='-w*pow(min(1,max(0,(t-0.6)/1.1)),2)':y=0:enable='lt(t,1.9)'[v3]`);
        f.push(`[v3][cr]overlay=x='W/2+w*pow(min(1,max(0,(t-0.6)/1.1)),2)':y=0:enable='lt(t,1.9)'[v4]`);
        last = "v4";
      } else {
        f.push(`[${last}]fade=t=in:st=0:d=2.4[v3]`);
        last = "v3";
      }
      f.push(`[${last}]fade=t=out:st=${SECONDS - 1}:d=1[v]`);
      const maps = ["-map", "[v]"];
      if (track) {
        f.push(`[2:a]atrim=0:${SECONDS},asetpts=PTS-STARTPTS,volume=${Math.min(0.9, track.volume + 0.2)},afade=t=in:st=0:d=1,afade=t=out:st=${SECONDS - 1.8}:d=1.8[a]`);
        maps.push("-map", "[a]");
      }
      await ffmpeg(["-y", "-loglevel", "error", "-threads", "2", ...inputs, "-filter_complex", f.join(";"), ...maps, "-t", String(SECONDS), "-r", "30",
        "-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage", "-crf", "27", "-pix_fmt", "yuv420p", "-profile:v", "high", "-movflags", "+faststart",
        ...(track ? ["-c:a", "aac", "-b:a", "96k"] : ["-an"]), "out.mp4"], dir);
      return await readFile(path.join(dir, "out.mp4"));
    } finally {
      await rm(dir, { recursive: true, force: true });
    }
  }
}
