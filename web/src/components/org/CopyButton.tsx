"use client";

import { useState } from "react";

export function CopyButton({ text, label = "Copier le lien", className = "btn btn-quiet btn-sm" }: { text: string; label?: string; className?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className={className}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setDone(true);
          setTimeout(() => setDone(false), 2000);
        } catch {
          window.prompt("Copiez ce lien :", text);
        }
      }}
    >
      {done ? "Copié" : label}
    </button>
  );
}
