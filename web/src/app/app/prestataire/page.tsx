import type { Metadata } from "next";
import { createVendorAction, updateVendorAction } from "@/app/app/vendor-actions";
import { ActionForm } from "@/components/org/ActionForm";
import { VendorFields } from "@/components/org/VendorFields";
import { getMyVendor } from "@/lib/org";

export const metadata: Metadata = { title: "Espace prestataire" };

export default async function VendorHome({ searchParams }: { searchParams: Promise<{ cree?: string }> }) {
  const v = await getMyVendor();
  const fresh = (await searchParams).cree === "1";
  if (!v) {
    return (
      <>
        <div className="pagehead"><h1>Espace prestataire</h1></div>
        <section className="panel narrow">
          <h2>Soyez trouvé par les organisateurs</h2>
          <p className="muted">Traiteur, fleuriste, salle, photographe, DJ… Créez votre profil : une fois vérifié par l&apos;équipe eventAfrik, vous apparaissez dans l&apos;annuaire, et vos dates déjà prises ne vous sont plus proposées.</p>
          <ActionForm action={createVendorAction} submit="Créer mon profil"><VendorFields creating /></ActionForm>
        </section>
      </>
    );
  }
  return (
    <>
      {fresh && <p className="msg msg-ok" role="status">Profil créé. Marquez maintenant vos jours indisponibles dans « Mon calendrier ».</p>}
      {v.status === "pending" && (
        <p className="msg msg-info">L&apos;équipe eventAfrik vérifie votre profil. Vous apparaîtrez dans l&apos;annuaire dès qu&apos;il sera validé ; en attendant, vous pouvez déjà remplir votre calendrier.</p>
      )}
      {v.status === "suspended" && <p className="msg msg-error" role="alert">Votre profil est suspendu : il n&apos;apparaît plus dans l&apos;annuaire. Contactez l&apos;équipe eventAfrik.</p>}
      <section className="panel narrow">
        <h2>Mon profil</h2>
        <ActionForm action={updateVendorAction} submit="Enregistrer"><VendorFields v={v} /></ActionForm>
      </section>
    </>
  );
}
