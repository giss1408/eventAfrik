"use client";

import { useState } from "react";

/** The animated Status video takes a few seconds to prepare: say so, show it working, and save the file when it is ready. */
export function VideoButton({ eventId, slug }: { eventId: number; slug: string }) {
  const [state, setState] = useState<"idle" | "busy" | "done" | "error">("idle");
  const [msg, setMsg] = useState("");

  async function go() {
    setState("busy");
    setMsg("");
    try {
      const r = await fetch(`/app/evenements/${eventId}/statut.mp4`);
      if (!r.ok) throw new Error(await r.text());
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = `statut-${slug}.mp4`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 30_000);
      setState("done");
      setMsg("Vidéo prête : elle est dans vos téléchargements. Publiez-la en statut et collez le lien de la page dans la légende.");
    } catch (e) {
      setState("error");
      setMsg(e instanceof Error && e.message ? e.message.slice(0, 160) : "La vidéo n'a pas pu être préparée. Réessayez.");
    }
  }

  return (
    <span className="videobtn">
      <button type="button" className="btn btn-quiet btn-sm" onClick={go} disabled={state === "busy"}>{state === "busy" ? "Préparation de la vidéo…" : "Vidéo animée pour mon statut"}</button>
      {state === "busy" && <span className="hint" role="status">Cela prend environ 15 secondes.</span>}
      {msg && <span className={state === "error" ? "msg msg-error" : "msg msg-ok"} role={state === "error" ? "alert" : "status"}>{msg}</span>}
    </span>
  );
}
