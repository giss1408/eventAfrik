import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "../../org.css";
import { logoutAction } from "@/app/auth-actions";
import { OrgShell } from "@/components/org/ui";
import { getMe, requireSession } from "@/lib/org";

export const metadata: Metadata = { title: { default: "Mon espace", template: "%s · eventAfrik" } };

export default async function AppLayout({ children }: { children: ReactNode }) {
  const c = await requireSession(true); // the password-change page itself is allowed while a change is pending
  const me = c.mcp ? null : await getMe();
  return (
    <OrgShell>
      <header className="topbar">
        <div className="topbar-in">
          <Link href="/app" className="wordmark">eventAfrik</Link>
          {me && (
            <nav className="topnav" aria-label="Navigation principale">
              <Link href="/app">Mes événements</Link>
              <Link href="/app/prestataires">Prestataires</Link>
              <Link href="/app/prestataire">{me.vendor_slug ? "Mon activité" : "Espace prestataire"}</Link>
              <Link href="/app/profil">{me.display_name}</Link>
            </nav>
          )}
          <form action={logoutAction}><button className="btn btn-ghost btn-sm">Se déconnecter</button></form>
        </div>
        <span className="band-mini band-full" aria-hidden="true" />
      </header>
      <main className="page">{children}</main>
    </OrgShell>
  );
}
