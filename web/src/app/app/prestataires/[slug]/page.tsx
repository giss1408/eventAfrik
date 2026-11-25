import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { MonthCalendar } from "@/components/org/MonthCalendar";
import { Chip } from "@/components/org/ui";
import { monthRange, parseMonth } from "@/lib/calendar";
import { waLink } from "@/lib/format";
import { VENDOR_CATEGORY } from "@/lib/labels";
import { orgPage, requireSession } from "@/lib/org";
import type { Vendor } from "@/lib/org-types";

export const metadata: Metadata = { title: "Prestataire" };

export default async function VendorPage({ params, searchParams }: { params: Promise<{ slug: string }>; searchParams: Promise<{ m?: string }> }) {
  await requireSession();
  const { slug } = await params;
  if (!/^[A-Za-z0-9_-]{4,24}$/.test(slug)) notFound();
  const { y, m } = parseMonth((await searchParams).m);
  const { from, to } = monthRange(y, m);
  const [v, av] = await Promise.all([orgPage<Vendor>(`/v1/vendors/${slug}`), orgPage<{ unavailable: string[] }>(`/v1/vendors/${slug}/availability?from=${from}&to=${to}`)]);
  const hello = `Bonjour, je vous contacte depuis eventAfrik. Seriez-vous disponible pour mon événement ?`;
  return (
    <>
      <p><Link href="/app/prestataires" className="back">← Prestataires</Link></p>
      <div className="evhead">
        <div>
          <p className="muted">{VENDOR_CATEGORY[v.category] ?? v.category} · {v.city}</p>
          <h1>{v.business_name}</h1>
        </div>
        <Chip label="Vérifié" cls="chip-ok" />
      </div>
      <section className="panel">
        {v.description && <p>{v.description}</p>}
        <div className="actions"><a className="btn btn-wa" href={waLink(v.contact_phone, hello)} target="_blank" rel="noopener noreferrer">Écrire sur WhatsApp</a></div>
      </section>
      <section className="panel narrow">
        <h2>Disponibilités</h2>
        <p className="muted">Les jours barrés sont déjà pris. Confirmez toujours la date avec le prestataire.</p>
        <MonthCalendar y={y} m={m} blocked={new Set(av.unavailable)} basePath={`/app/prestataires/${slug}`} />
      </section>
    </>
  );
}
