import type { Metadata } from "next";
import Link from "next/link";
import { Chip, Empty } from "@/components/org/ui";
import { isDate } from "@/lib/calendar";
import { dateLong } from "@/lib/format";
import { VENDOR_CATEGORY } from "@/lib/labels";
import { orgPage, requireSession } from "@/lib/org";
import type { Vendor } from "@/lib/org-types";

export const metadata: Metadata = { title: "Prestataires" };
type Q = { categorie?: string; ville?: string; date?: string };

export default async function Directory({ searchParams }: { searchParams: Promise<Q> }) {
  await requireSession();
  const q = await searchParams;
  const category = q.categorie && q.categorie in VENDOR_CATEGORY ? q.categorie : "";
  const city = (q.ville ?? "").trim().slice(0, 80);
  const date = q.date && isDate(q.date) ? q.date : "";
  const qs = new URLSearchParams({ limit: "30" });
  if (category) qs.set("category", category);
  if (city) qs.set("city", city);
  if (date) qs.set("available_on", date);
  const { items } = await orgPage<{ items: Vendor[] }>(`/v1/vendors?${qs}`);
  const searched = !!(category || city || date);
  return (
    <>
      <div className="pagehead">
        <div>
          <h1>Prestataires</h1>
          <p className="muted">Traiteurs, fleuristes, salles, photographes… vérifiés par l&apos;équipe eventAfrik.</p>
        </div>
      </div>
      <form method="get" className="panel searchbar">
        <div className="field">
          <label htmlFor="categorie">Métier</label>
          <select id="categorie" name="categorie" defaultValue={category}>
            <option value="">Tous</option>
            {Object.entries(VENDOR_CATEGORY).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ville">Ville</label>
          <input id="ville" name="ville" defaultValue={city} maxLength={80} placeholder="Abidjan" />
        </div>
        <div className="field">
          <label htmlFor="date">Libre le</label>
          <input id="date" name="date" type="date" defaultValue={date} />
        </div>
        <button className="btn btn-primary">Rechercher</button>
      </form>
      {date && <p className="msg msg-info">Les prestataires affichés sont libres le {dateLong(date)}.</p>}
      {!items.length ? (
        <Empty title={searched ? "Aucun prestataire ne correspond" : "L'annuaire se remplit"}>
          <p>{searched ? "Essayez une autre date, une autre ville, ou tous les métiers." : "Les prestataires apparaissent ici dès que l'équipe eventAfrik a vérifié leur profil."}</p>
        </Empty>
      ) : (
        <ul className="cards">
          {items.map((v) => (
            <li key={v.slug} className="card">
              <Link href={`/app/prestataires/${v.slug}${date ? `?m=${date.slice(0, 7)}` : ""}`} className="card-link">
                <div className="card-top">
                  <Chip label={VENDOR_CATEGORY[v.category] ?? v.category} cls="chip-muted" />
                  <span className="muted">{v.city}</span>
                </div>
                <h2>{v.business_name}</h2>
                {v.description && <p className="muted clamp">{v.description}</p>}
              </Link>
            </li>
          ))}
        </ul>
      )}
      <p className="hint">Vous êtes prestataire ? <Link href="/app/prestataire">Créez votre profil</Link> pour être trouvé par les organisateurs.</p>
    </>
  );
}
