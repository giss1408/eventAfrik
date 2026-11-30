import Link from "next/link";
import type { ReactNode } from "react";
import { Tabs } from "@/components/org/Tabs";
import { Chip } from "@/components/org/ui";
import { dateLong } from "@/lib/format";
import { EVENT_STATUS, KIND, ROLE } from "@/lib/labels";
import { CAN, getEvent, parseId, requireSession } from "@/lib/org";
import { label, statusOf } from "@/lib/server-values";

export default async function EventLayout({ children, params }: { children: ReactNode; params: Promise<{ id: string }> }) {
  await requireSession();
  const id = parseId((await params).id);
  const e = await getEvent(id);
  const [words, cls] = statusOf(EVENT_STATUS, e.status);
  const tabs = [
    { href: "", label: "Aperçu" },
    { href: "/programme", label: "Programme" },
    ...(CAN.guests(e.my_role) ? [{ href: "/invites", label: "Invités" }] : []),
    ...(CAN.money(e.my_role) && e.cagnotte_enabled ? [{ href: "/cagnotte", label: e.tone === "hommage" ? "Dons" : "Cagnotte" }] : []),
    { href: "/comite", label: "Comité" },
    ...(CAN.edit(e.my_role) ? [{ href: "/parametres", label: "Paramètres" }] : []),
  ];
  return (
    <>
      <p><Link href="/app" className="back">← Mes événements</Link></p>
      <div className={e.tone === "hommage" ? "evhead evhead-hommage" : "evhead"}>
        <div>
          <p className="muted">{label(KIND, e.kind, "Événement")}{e.my_role && e.my_role !== "owner" ? ` · ${label(ROLE, e.my_role)}` : ""}</p>
          <h1>{e.title}</h1>
          <p className="muted">{[e.host_names, e.starts_on ? dateLong(e.starts_on) : null, e.city].filter(Boolean).join(" · ")}</p>
        </div>
        <Chip label={words} cls={cls} />
      </div>
      {e.status === "suspended" && <p className="msg msg-error" role="alert">Cet événement est suspendu par l&apos;équipe eventAfrik : la page publique est fermée et les retraits sont gelés. Contactez-nous pour en savoir plus.</p>}
      <Tabs base={`/app/evenements/${id}`} tabs={tabs} />
      {children}
    </>
  );
}
