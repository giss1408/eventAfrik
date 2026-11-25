import type { Metadata } from "next";
import { ContributeForm } from "@/components/ContributeForm";
import { CardIntro } from "@/components/CardIntro";
import { Footer } from "@/components/Footer";
import { Hero } from "@/components/Hero";
import { MusicPlayer } from "@/components/MusicPlayer";
import { OfflineCache } from "@/components/OfflineCache";
import { OpenBeacon } from "@/components/OpenBeacon";
import { Programme } from "@/components/Programme";
import { RsvpForm } from "@/components/RsvpForm";
import { ToneShell } from "@/components/ToneShell";
import { Wall } from "@/components/Wall";
import { getContributors, getInvitation } from "@/lib/api";
import { headlineDate } from "@/lib/format";

type Props = { params: Promise<{ token: string }> };

// The link preview WhatsApp draws shows the event, never the guest's name.
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { event: e } = await getInvitation((await params).token);
  const when = headlineDate(e);
  const description = e.tone === "hommage" ? "Programme des cérémonies et hommage" : [e.host_names, when].filter(Boolean).join(" · ");
  return { title: e.tone === "hommage" ? `Hommage · ${e.host_names}` : e.title, description, openGraph: { title: e.title, description } };
}

export default async function InvitationPage({ params }: Props) {
  const { token } = await params;
  const inv = await getInvitation(token);
  const { event } = inv;
  const wall = await getContributors(event.slug);
  const open = event.status === "published";
  return (
    <ToneShell tone={event.tone} card={event.card_template}>
      <CardIntro photo={event.photo_ver > 0 ? `/api/photo/${event.slug}?v=${event.photo_ver}` : null} tone={event.tone} template={event.card_template} lead={event.tone === "hommage" ? `${inv.guest.display_name}, la famille vous informe du décès de` : `${inv.guest.display_name}, vous êtes invité(e)`}
        names={event.host_names} when={headlineDate(event)} openLabel={event.tone === "hommage" ? "Entrer" : "Ouvrir mon invitation"} storageKey={`intro:${token.slice(0, 10)}`} />
      {event.music && <MusicPlayer track={event.music} tone={event.tone} />}
      <OfflineCache />
      <OpenBeacon token={token} />
      <Hero event={event} guestName={inv.guest.display_name} closed={!open} token={token} />
      <main>
        <Programme event={event} token={token} />
        <RsvpForm token={token} invitation={inv} />
        {open && event.cagnotte.enabled && <ContributeForm event={event} />}
        <Wall event={event} data={wall} />
      </main>
      <Footer />
    </ToneShell>
  );
}
