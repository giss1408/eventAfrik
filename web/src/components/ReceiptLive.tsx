"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** While the operator has not confirmed, ask the server again every few seconds (for ten minutes), then stop. */
export function ReceiptLive({ pending }: { pending: boolean }) {
  const router = useRouter();
  useEffect(() => {
    if (!pending) return;
    const started = Date.now();
    const t = setInterval(() => {
      if (Date.now() - started > 10 * 60_000) return clearInterval(t);
      router.refresh();
    }, 5000);
    return () => clearInterval(t);
  }, [pending, router]);
  return null;
}

export function PrintButton() {
  return <button className="btn btn-primary no-print" onClick={() => window.print()}>Imprimer ou enregistrer en PDF</button>;
}
