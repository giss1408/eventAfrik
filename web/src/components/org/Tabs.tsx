"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export function Tabs({ base, tabs }: { base: string; tabs: { href: string; label: string; badge?: string | number }[] }) {
  const path = usePathname();
  return (
    <nav className="tabs" aria-label="Sections de l'événement">
      {tabs.map((t) => {
        const href = base + t.href;
        const active = t.href === "" ? path === base : path.startsWith(href);
        return (
          <Link key={t.href} href={href} aria-current={active ? "page" : undefined} className={active ? "tab tab-on" : "tab"} prefetch={false}>
            {t.label}
            {t.badge !== undefined && t.badge !== 0 && <span className="tab-badge">{t.badge}</span>}
          </Link>
        );
      })}
    </nav>
  );
}
