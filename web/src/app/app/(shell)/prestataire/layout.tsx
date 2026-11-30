import type { ReactNode } from "react";
import { Tabs } from "@/components/org/Tabs";
import { Chip } from "@/components/org/ui";
import { VENDOR_CATEGORY, VENDOR_STATUS } from "@/lib/labels";
import type { FeeState } from "@/lib/direct";
import { getMyVendor, orgPage, requireSession } from "@/lib/org";
import { statusOf } from "@/lib/server-values";

export default async function VendorLayout({ children }: { children: ReactNode }) {
  await requireSession();
  const v = await getMyVendor();
  if (!v) return <>{children}</>;
  const fee = await orgPage<FeeState>("/v1/fees/vendor");
  const [label, cls] = statusOf(VENDOR_STATUS, v.status ?? "pending");
  return (
    <>
      <div className="evhead">
        <div>
          <p className="muted">Espace prestataire · {VENDOR_CATEGORY[v.category] ?? v.category}</p>
          <h1>{v.business_name}</h1>
          <p className="muted">{v.city}</p>
        </div>
        <Chip label={label} cls={cls} />
      </div>
      <Tabs base="/app/prestataire" tabs={[{ href: "", label: "Mon profil" }, { href: "/calendrier", label: "Mon calendrier" }, { href: "/devis", label: "Devis" }, { href: "/factures", label: "Factures" }, ...(fee.amount_xof ? [{ href: "/abonnement", label: "Abonnement" }] : [])]} />
      {children}
    </>
  );
}
