"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";

const MAX_SIDE = 900;
const LIMIT = 280_000;

const toBlob = (c: HTMLCanvasElement, type: string, q: number) => new Promise<Blob | null>((ok) => c.toBlob(ok, type, q));

/** Shrinks a phone photo (often 4 MB) to a WebP of about 60 to 120 KB before it leaves the phone: the card must open fast on 3G. */
async function shrink(file: File): Promise<Blob> {
  const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
  const c = document.createElement("canvas");
  c.width = Math.round(bmp.width * scale);
  c.height = Math.round(bmp.height * scale);
  c.getContext("2d")!.drawImage(bmp, 0, 0, c.width, c.height);
  for (const q of [0.82, 0.7, 0.55, 0.4]) {
    const b = await toBlob(c, "image/webp", q);
    if (b && b.type === "image/webp" && b.size <= LIMIT) return b;
  }
  for (const q of [0.8, 0.6, 0.45]) {
    const b = await toBlob(c, "image/jpeg", q); // browsers that cannot write WebP
    if (b && b.size <= LIMIT) return b;
  }
  throw new Error("too_heavy");
}

export function PhotoUploader({ eventId, slug, version, hommage }: { eventId: number; slug: string; version: number; hommage: boolean }) {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [ver, setVer] = useState(version);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function send(method: "PUT" | "DELETE", body?: Blob) {
    const r = await fetch(`/app/evenements/${eventId}/photo`, { method, body, headers: body ? { "content-type": body.type } : undefined });
    const data = r.status === 204 ? {} : await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.message ?? "L'envoi a échoué. Réessayez.");
    return data;
  }

  async function pick(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setMsg(null);
    try {
      if (!file.type.startsWith("image/")) throw new Error("Choisissez une photo (JPEG, PNG ou WebP).");
      const small = await shrink(file);
      const d = await send("PUT", small);
      setVer(d.photo_ver);
      setMsg({ ok: true, text: `Photo enregistrée (${Math.round(small.size / 1024)} Ko, ${small.type === "image/webp" ? "WebP" : "JPEG"}). Elle s'affiche sur l'invitation.` });
      router.refresh();
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error && e.message === "too_heavy" ? "Cette photo reste trop lourde. Essayez-en une autre." : e instanceof Error ? e.message : "L'envoi a échoué." });
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  async function remove() {
    setBusy(true);
    setMsg(null);
    try {
      await send("DELETE");
      setVer(0);
      setMsg({ ok: true, text: "Photo retirée." });
      router.refresh();
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : "Impossible de retirer la photo." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <div className="photoslot">
        {ver > 0 ? <img src={`/api/photo/${slug}?v=${ver}`} alt="" width={96} height={96} className="photothumb" /> : <span className="photothumb photoempty" aria-hidden="true">{hommage ? "🕊" : "💍"}</span>}
        <div className="stack">
          <label className="btn btn-quiet btn-sm" htmlFor="photo-input" aria-disabled={busy}>{ver > 0 ? "Changer la photo" : hommage ? "Ajouter la photo de la personne" : "Ajouter la photo du couple"}</label>
          <input ref={input} id="photo-input" type="file" accept="image/*" className="sr-only" disabled={busy} onChange={(e) => void pick(e.target.files?.[0])} />
          {ver > 0 && <button type="button" className="btn btn-danger btn-sm" onClick={remove} disabled={busy}>Retirer la photo</button>}
        </div>
      </div>
      <p className="hint">La photo est réduite automatiquement (moins de 300 Ko) pour que l&apos;invitation s&apos;ouvre vite, même avec peu de réseau.</p>
      {msg && <p className={msg.ok ? "msg msg-ok" : "msg msg-error"} role={msg.ok ? "status" : "alert"}>{msg.text}</p>}
    </div>
  );
}
