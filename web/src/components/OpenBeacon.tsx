"use client";

import { useEffect } from "react";
import { openAction } from "@/app/actions";

/** Counts one opening per browser session, only once a real browser has drawn the page. */
export function OpenBeacon({ token }: { token: string }) {
  useEffect(() => {
    const k = `opened:${token.slice(0, 8)}`;
    try {
      if (sessionStorage.getItem(k)) return;
      sessionStorage.setItem(k, "1");
    } catch {}
    void openAction(token);
  }, [token]);
  return null;
}
