import type { Metadata } from "next";
import Link from "next/link";
import { chooseTemplateAction } from "@/app/app/actions";
import { CardIntro } from "@/components/CardIntro";
import { GuestForm } from "@/components/GuestForm";
import { Hero } from "@/components/Hero";
import { MusicPlayer } from "@/components/MusicPlayer";
import { Programme } from "@/components/Programme";
import { ToneShell } from "@/components/ToneShell";
import { headlineDate } from "@/lib/format";
import { getEvent, parseId, requireSession } from "@/lib/org";
import { templateOf, templatesFor } from "@/lib/templates";
import type { PublicEvent } from "@/lib/types";

export const metadata: Metadata = { title: "Aperçu de l'invitation" };

/** What the guests will see, with the chosen template, exactly as they will see it (including the opening). Works on a draft. Outside the dashboard's shell on purpose. */
export default async function Preview({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ t?: string }> }) {
  await requireSession();
  const id = parseId((await params).id);
  const e = await getEvent(id);
  const tone = e.tone;
  const tpl = templateOf((await searchParams).t ?? e.card_template, tone);
  const ev: PublicEvent = {
    slug: e.slug, kind: e.kind, tone, title: e.title, host_names: e.host_names, description: e.description, starts_on: e.starts_on, death_date: e.death_date, city: e.city, country: e.country,
    status: "published", card_template: tpl.key, verified: e.verified, photo_ver: e.photo_ver, music: e.music, sessions: e.sessions ?? [], cagnotte: { enabled: e.cagnotte_enabled, goal_xof: tone === "hommage" ? null : e.cagnotte_goal_xof },
  };
  const sample = "Awa Koné";
  return (
    <>
      <div className="pv-bar" role="region" aria-label="Aperçu">
        <Link href={`/app/evenements/${id}/parametres`} className="pv-back">← Paramètres</Link>
        <nav aria-label="Modèles" className="pv-tabs">
          {templatesFor(tone).map((t) => <Link key={t.key} href={`/app/evenements/${id}/apercu?t=${t.key}`} className={t.key === tpl.key ? "pv-tab pv-on" : "pv-tab"} replace>{t.label}</Link>)}
        </nav>
        {tpl.key !== e.card_template ? (
          <GuestForm action={chooseTemplateAction.bind(null, id, tpl.key)} submit={`Choisir « ${tpl.label} »`} />
        ) : <span className="pv-current">Modèle actuel</span>}
      </div>
      <div className="pv-spacer" aria-hidden="true" />
      <ToneShell tone={tone} card={tpl.key}>
        {e.music && <MusicPlayer track={e.music} tone={tone} />}
        <CardIntro photo={e.photo_ver > 0 ? `/api/photo/${e.slug}?v=${e.photo_ver}` : null} key={tpl.key} tone={tone} template={tpl.key} lead={tone === "hommage" ? `${sample}, la famille vous informe du décès de` : `${sample}, vous êtes invité(e)`} names={e.host_names}
          when={headlineDate(ev)} openLabel={tone === "hommage" ? "Entrer" : "Ouvrir mon invitation"} storageKey={null} />
        <Hero event={ev} guestName={sample} />
        <main><Programme event={ev} /></main>
      </ToneShell>
    </>
  );
}
