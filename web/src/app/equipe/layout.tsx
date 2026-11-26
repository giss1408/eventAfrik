import type { Metadata } from "next";
import type { ReactNode } from "react";
import "../org.css";
import { OrgShell } from "@/components/org/ui";

export const metadata: Metadata = { title: { default: "Équipe", template: "%s · Équipe eventAfrik" }, robots: { index: false, follow: false } };

export default function TeamLayout({ children }: { children: ReactNode }) {
  return <OrgShell>{children}</OrgShell>;
}
