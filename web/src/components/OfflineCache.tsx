"use client";

import { useEffect } from "react";

/** The programme must stay readable at the ceremony without a signal: a small worker keeps the last version of the pages the guest opened. */
export function OfflineCache() {
  useEffect(() => {
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
  }, []);
  return null;
}
