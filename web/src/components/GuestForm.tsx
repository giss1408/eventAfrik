"use client";

import { useActionState, type ReactNode } from "react";
import type { FormState } from "@/lib/form-state";
import { useFormMemory } from "@/lib/use-form-memory";

/** The guest-side twin of the dashboard's ActionForm: shows the answer of the server action and keeps what was typed. */
export function GuestForm({ action, submit, children, primary = true, idempotent = false }: {
  action: (prev: FormState, form: FormData) => Promise<FormState>;
  submit: string;
  children?: ReactNode;
  primary?: boolean;
  idempotent?: boolean;
}) {
  const [state, run, pending] = useActionState<FormState, FormData>(action, {});
  const { ref, remember } = useFormMemory(state);
  return (
    <form ref={ref} action={(fd) => { remember(fd); run(fd); }} className="form">
      {idempotent && <KeyField />}
      {children}
      {state.error && <p className="notice notice-error" role="alert">{state.error}</p>}
      {state.ok && state.notice && <p className="notice notice-ok" role="status">{state.notice}</p>}
      <button className={primary ? "btn btn-primary" : "btn btn-quiet"} disabled={pending}>{pending ? "Un instant…" : submit}</button>
    </form>
  );
}

import { useState } from "react";
/** One key per opened form: a double tap or a retry cannot start two payments. */
function KeyField() {
  const [key] = useState(() => crypto.randomUUID());
  return <input type="hidden" name="key" value={key} />;
}
