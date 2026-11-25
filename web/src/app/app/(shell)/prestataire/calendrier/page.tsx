import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { saveCalendarAction } from "@/app/app/vendor-actions";
import { ActionForm } from "@/components/org/ActionForm";
import { MonthCalendar } from "@/components/org/MonthCalendar";
import { monthParam, monthRange, parseMonth } from "@/lib/calendar";
import { getMyVendor, orgPage } from "@/lib/org";

export const metadata: Metadata = { title: "Mon calendrier" };

export default async function VendorCalendar({ searchParams }: { searchParams: Promise<{ m?: string }> }) {
  const v = await getMyVendor();
  if (!v) redirect("/app/prestataire");
  const { y, m } = parseMonth((await searchParams).m);
  const { from, to } = monthRange(y, m);
  const { blocked } = await orgPage<{ blocked: string[] }>(`/v1/vendor/me/blocked-dates?from=${from}&to=${to}`);
  return (
    <section className="panel narrow">
      <h2>Mes jours indisponibles</h2>
      <p className="muted">Cochez les jours où vous êtes déjà pris ou absent. Les organisateurs qui cherchent un prestataire pour leur date ne vous verront pas ces jours-là.</p>
      <ActionForm key={monthParam({ y, m })} action={saveCalendarAction.bind(null, monthParam({ y, m }))} submit="Enregistrer ce mois">
        <MonthCalendar y={y} m={m} blocked={new Set(blocked)} editable basePath="/app/prestataire/calendrier" />
        <p className="hint">Les jours passés ne peuvent plus être modifiés. Changez de mois avec les flèches avant d&apos;enregistrer : seul le mois affiché est enregistré.</p>
      </ActionForm>
    </section>
  );
}
