import type { Metadata } from "next";
import { ContributeForm } from "@/components/ContributeForm";
import { Footer } from "@/components/Footer";
import { Hero } from "@/components/Hero";
import { OfflineCache } from "@/components/OfflineCache";
import { Programme } from "@/components/Programme";
import { ToneShell } from "@/components/ToneShell";
import { Wall } from "@/components/Wall";
import { getContributors, getEvent } from "@/lib/api";
import { headlineDate } from "@/lib/format";

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const e = await getEvent((await params).slug);
  const when = headlineDate(e);
  return { title: e.title, description: [e.host_names, when, e.city].filter(Boolean).join(" · "), openGraph: { title: e.title, description: [when, e.city].filter(Boolean).join(" · ") } };
}

export default async function EventPage({ params }: Props) {
  const { slug } = await params;
  const [event, wall] = await Promise.all([getEvent(slug), getContributors(slug)]);
  const open = event.status === "published";
  return (
    <ToneShell tone={event.tone}>
      <OfflineCache />
      <Hero event={event} closed={!open} />
      <main>
        <Programme event={event} />
        {open && event.cagnotte.enabled && <ContributeForm event={event} />}
        <Wall event={event} data={wall} />
      </main>
      <Footer />
    </ToneShell>
  );
}
