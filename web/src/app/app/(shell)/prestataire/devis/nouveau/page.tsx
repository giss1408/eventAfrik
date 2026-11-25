import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { createQuoteAction } from "@/app/app/doc-actions";
import { QuoteForm } from "@/components/org/QuoteForm";
import { getMyVendor } from "@/lib/org";

export const metadata: Metadata = { title: "Nouveau devis" };

export default async function NewQuote() {
  if (!(await getMyVendor())) redirect("/app/prestataire");
  return (
    <>
      <p><Link href="/app/prestataire/devis" className="back">← Devis</Link></p>
      <section className="panel">
        <h2>Nouveau devis</h2>
        <QuoteForm action={createQuoteAction} />
      </section>
    </>
  );
}
