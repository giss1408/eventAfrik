import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { ActionForm } from "@/components/org/ActionForm";
import { loginAction } from "@/app/auth-actions";
import { safeNext } from "@/lib/next-path";
import { COOKIE_AT, COOKIE_RT } from "@/lib/auth-core";

export const metadata: Metadata = { title: "Connexion" };
const NOTICES: Record<string, string> = { active: "Votre compte est activé. Connectez-vous avec le mot de passe choisi à l'inscription.", password: "Mot de passe changé. Connectez-vous avec le nouveau." };

export default async function Login({ searchParams }: { searchParams: Promise<{ ok?: string; out?: string; next?: string }> }) {
  const q = await searchParams;
  const jar = await cookies();
  // Arriving from a logout or a password change: the request still carries the cookies that were just cleared, so do not bounce back in.
  if (!q.ok && !q.out && (jar.get(COOKIE_AT) || jar.get(COOKIE_RT))) redirect(safeNext(q.next));
  return (
    <>
      <h1>Connexion</h1>
      <p className="lead">Votre espace organisateur eventAfrik.</p>
      {q.ok && NOTICES[q.ok] && <p className="msg msg-ok" role="status">{NOTICES[q.ok]}</p>}
      <ActionForm action={loginAction.bind(null, safeNext(q.next))} submit="Se connecter">
        <div className="field">
          <label htmlFor="phone">Numéro de téléphone</label>
          <input id="phone" name="phone" type="tel" inputMode="tel" autoComplete="tel" required placeholder="07 01 02 03 04" />
        </div>
        <div className="field">
          <label htmlFor="password">Mot de passe</label>
          <input id="password" name="password" type="password" autoComplete="current-password" required />
        </div>
      </ActionForm>
      <p className="auth-links">
        <Link href="/mot-de-passe">Mot de passe oublié</Link>
        <Link href="/inscription">Créer un compte</Link>
      </p>
    </>
  );
}
