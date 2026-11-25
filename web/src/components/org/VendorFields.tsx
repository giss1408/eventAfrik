import { VENDOR_CATEGORY } from "@/lib/labels";
import type { Vendor } from "@/lib/org-types";

export function VendorFields({ v, creating }: { v?: Vendor | null; creating?: boolean }) {
  return (
    <>
      <div className="field">
        <label htmlFor="business_name">Nom de votre entreprise</label>
        <input id="business_name" name="business_name" required minLength={2} maxLength={120} defaultValue={v?.business_name} placeholder="Traiteur Chez Mariam" />
      </div>
      <div className="row">
        <div className="field">
          <label htmlFor="category">Votre métier</label>
          <select id="category" name="category" required defaultValue={v?.category ?? ""}>
            <option value="" disabled>Choisir</option>
            {Object.entries(VENDOR_CATEGORY).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="city">Ville</label>
          <input id="city" name="city" required minLength={2} maxLength={80} defaultValue={v?.city} placeholder="Abidjan" />
        </div>
      </div>
      {creating && (
        <div className="field">
          <label htmlFor="country">Pays</label>
          <select id="country" name="country" defaultValue="CI">
            <option value="CI">Côte d&apos;Ivoire</option>
            <option value="CM">Cameroun</option>
            <option value="SN">Sénégal</option>
          </select>
        </div>
      )}
      <div className="field">
        <label htmlFor="contact_phone">Numéro WhatsApp pour les organisateurs</label>
        <input id="contact_phone" name="contact_phone" type="tel" inputMode="tel" required defaultValue={v?.contact_phone} placeholder="07 01 02 03 04" />
        <p className="hint">Les organisateurs vous écrivent sur ce numéro. Il est visible dans l&apos;annuaire une fois votre profil vérifié.</p>
      </div>
      <div className="field">
        <label htmlFor="description">Ce que vous proposez (facultatif)</label>
        <textarea id="description" name="description" rows={4} maxLength={2000} defaultValue={v?.description ?? ""} placeholder="Cuisine ivoirienne pour 50 à 800 personnes, service et vaisselle inclus." />
      </div>
    </>
  );
}
