import type { ReactNode } from "react";
import "../org.css";
import { OrgShell } from "@/components/org/ui";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <OrgShell>
      <main className="auth">
        <div className="auth-brand"><span className="wordmark">eventAfrik</span><span className="band-mini" aria-hidden="true" /></div>
        <div className="auth-card">{children}</div>
      </main>
    </OrgShell>
  );
}
