"use client";

import { useCallback, useEffect, useRef } from "react";

/**
 * React 19 empties a form once its action has run, even when the action answered with an error: a wrong password would also erase the
 * phone number, and a long pasted guest list would be lost. This remembers what was submitted and puts it back, except passwords and codes.
 * `keep` says whether to restore after this answer (not after a success that is meant to clear the form).
 */
export function useFormMemory<T extends { ok?: boolean; error?: string }>(state: T, opts: { clearOnSuccess?: boolean } = {}) {
  const ref = useRef<HTMLFormElement>(null);
  const saved = useRef<[string, string][] | null>(null);

  const remember = useCallback((fd: FormData) => {
    saved.current = [...fd.entries()].filter((e): e is [string, string] => typeof e[1] === "string");
  }, []);

  useEffect(() => {
    const form = ref.current;
    const snap = saved.current;
    if (!form || !snap || (!state.error && !state.ok)) return;
    if (state.ok && opts.clearOnSuccess) return;
    const byName = new Map<string, string[]>();
    for (const [k, v] of snap) byName.set(k, [...(byName.get(k) ?? []), v]);
    for (const el of Array.from(form.elements) as (HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement)[]) {
      if (!el.name || el instanceof HTMLButtonElement) continue;
      if (el instanceof HTMLInputElement && (el.type === "password" || el.type === "hidden" || el.autocomplete === "one-time-code")) continue;
      const vals = byName.get(el.name);
      if (el instanceof HTMLInputElement && (el.type === "checkbox" || el.type === "radio")) el.checked = !!vals?.includes(el.value);
      else if (vals?.length) el.value = vals[0]!;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state]);

  return { ref, remember };
}
