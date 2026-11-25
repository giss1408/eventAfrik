import type { ReactNode } from "react";
import { display, sans } from "@/lib/fonts";

export const Chip = ({ label, cls }: { label: string; cls: string }) => <span className={`chip ${cls}`}>{label}</span>;

export function Tile({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="tile">
      <p className="tile-label">{label}</p>
      <p className="tile-value">{value}</p>
      {hint && <p className="tile-hint">{hint}</p>}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <p className="empty-title">{title}</p>
      {children && <div className="empty-body">{children}</div>}
    </div>
  );
}

/** One look for the organizer's workspace and its sign-in pages: indigo and saffron, one sans family. */
export function OrgShell({ children }: { children: ReactNode }) {
  return <div className={`org ${sans.variable} ${display.variable}`}>{children}</div>;
}
