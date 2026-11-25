"use client";

import { useActionState, type ReactNode } from "react";
import type { FormState } from "@/lib/form-state";
import { useFormMemory } from "@/lib/use-form-memory";

type Action = (prev: FormState, form: FormData) => Promise<FormState>;

/**
 * A form that runs a server action and says what happened: the error in red (read out by screen readers), the success in green,
 * and a "send on WhatsApp" link when the action hands one back. The button is disabled while it works, so nothing is sent twice.
 */
export function ActionForm({ action, children, submit, className = "", reset = false, variant = "primary", bare = false }: {
  action: Action;
  children?: ReactNode;
  submit: string;
  className?: string;
  reset?: boolean;
  variant?: "primary" | "quiet" | "danger";
  bare?: boolean;
}) {
  const [state, run, pending] = useActionState<FormState, FormData>(action, {});
  const { ref, remember } = useFormMemory(state, { clearOnSuccess: reset });
  return (
    <form ref={ref} action={(fd) => { remember(fd); run(fd); }} className={`${bare ? "inline-form" : "stack"} ${className}`}>
      {children}
      {state.error && <p className="msg msg-error" role="alert">{state.error}</p>}
      {state.ok && state.notice && <p className="msg msg-ok" role="status">{state.notice}</p>}
      {state.ok && state.link && <p><a className="btn btn-wa" href={state.link} target="_blank" rel="noopener noreferrer">Envoyer sur WhatsApp</a></p>}
      <button className={`btn btn-${variant}`} disabled={pending}>{pending ? "Un instant…" : submit}</button>
    </form>
  );
}
