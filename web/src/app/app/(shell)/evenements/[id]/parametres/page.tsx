import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { updateEventAction } from "@/app/app/actions";
import { EventForm } from "@/components/org/EventForm";
import { PhotoUploader } from "@/components/org/PhotoUploader";
import { CAN, getEvent, parseId } from "@/lib/org";

export const metadata: Metadata = { title: "Paramètres" };

export default async function Settings({ params }: { params: Promise<{ id: string }> }) {
  const id = parseId((await params).id);
  const e = await getEvent(id);
  if (!CAN.edit(e.my_role)) notFound();
  return (
    <section className="panel narrow">
      <h2>Paramètres</h2>
      <section className="stack" aria-labelledby="h-photo">
        <h3 id="h-photo">{e.tone === "hommage" ? "Photo de la personne" : "Photo du couple"}</h3>
        <PhotoUploader eventId={id} slug={e.slug} version={e.photo_ver} hommage={e.tone === "hommage"} />
      </section>
      <EventForm action={updateEventAction.bind(null, id)} event={e} />
    </section>
  );
}
