import type { Metadata } from "next";
import Link from "next/link";
import { createEventAction } from "@/app/app/actions";
import { EventForm } from "@/components/org/EventForm";

export const metadata: Metadata = { title: "Nouvel événement" };

export default function NewEvent() {
  return (
    <>
      <p><Link href="/app" className="back">← Mes événements</Link></p>
      <div className="pagehead"><h1>Nouvel événement</h1></div>
      <div className="panel narrow"><EventForm action={createEventAction} /></div>
    </>
  );
}
