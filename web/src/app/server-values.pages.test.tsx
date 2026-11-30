import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { FeePanel } from "@/components/direct/FeePanel";
import { Hero } from "@/components/Hero";
import { Programme } from "@/components/Programme";
import { RsvpForm } from "@/components/RsvpForm";
import type { FeeState, TransferStatus } from "@/lib/direct";
import type { Invitation } from "@/lib/types";
import DealPage from "./d/[token]/page";
import Transfer from "./p/[ref]/page";
import Receipt from "./r/[ref]/page";

const api = vi.hoisted(() => ({ getContribution: vi.fn(), getTransfer: vi.fn(), getDeal: vi.fn(), getDealPayment: vi.fn() }));
vi.mock("@/lib/api", () => api);
vi.mock("server-only", () => ({}));
vi.mock("@/lib/fonts", () => ({ display: { variable: "d" }, sans: { variable: "s" }, serif: { variable: "r" } }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh() {} }), redirect: (to: string) => { throw new Error(`redirect ${to}`); }, notFound: () => { throw new Error("not found"); } }));
vi.mock("@/app/actions", () => ({ sandboxSettleAction: async () => {}, rsvpAction: async () => ({}), contributeAction: async () => ({}) }));
vi.mock("@/app/direct-actions", () => ({ declareTransferAction: async () => ({}) }));
vi.mock("@/app/deal-actions", () => ({ acceptDealAction: async () => {}, declineDealAction: async () => {}, payDealAction: async () => {}, sandboxSettleDealAction: async () => {} }));

const html = (node: ReactNode) => renderToStaticMarkup(node).replaceAll("&#x27;", "'");
const SEND = "J'ai envoyé l'argent";

const contribution = (status: string) => ({ ref: "ABC", status, amount_xof: 5000, event: { title: "T", host_names: "H", kind: "wedding", tone: "joyful" }, created_at: "2026-11-30T10:00:00Z", completed_at: null });

const instructions = (status: string) => ({
  ref: "ABC", reference: "EVA-ABC", status: status as TransferStatus, amount_xof: 5000, operator: "wave" as const, to: { number: "+2250701020304", holder: "Awa" }, dial: null, txn_id: null, declared_at: null,
});
const transfer = (status: string) => ({ ...instructions(status), scope: "contribution", event: { title: "T", host_names: "Famille Koné", tone: "joyful", slug: "s" } });

describe("receipt of a contribution", () => {
  const render = async (status: string) => {
    api.getContribution.mockResolvedValue(contribution(status));
    return html(await Receipt({ params: Promise.resolve({ ref: "ABC" }) }));
  };
  it("never calls a status it does not know a failure", async () => {
    const page = await render("under_review");
    expect(page).toContain("Paiement en cours de vérification");
    expect(page).toContain("Ne payez pas une deuxième fois");
    expect(page).not.toContain("n'a pas abouti");
  });
  it("still says a failed payment failed", async () => {
    for (const status of ["failed", "expired"]) expect(await render(status)).toContain("n'a pas abouti");
  });
});

describe("direct payment page", () => {
  const render = async (status: string) => {
    api.getTransfer.mockResolvedValue(transfer(status));
    return html(await Transfer({ params: Promise.resolve({ ref: "ABC" }) }));
  };
  it("does not ask to send money on a status it does not know", async () => {
    const page = await render("under_review");
    expect(page).toContain("Paiement en cours de vérification");
    expect(page).not.toContain(SEND);
    expect(page).not.toContain("Envoyez");
  });
  it("asks to send money only while the server still accepts the declaration", async () => {
    for (const status of ["pending", "disputed", "expired"]) expect(await render(status)).toContain(SEND);
    const failed = await render("failed");
    expect(failed).not.toContain(SEND);
    expect(failed).toContain("n'envoyez pas d'argent");
  });
});

describe("deal page after a payment", () => {
  it("never calls a status it does not know a failure", async () => {
    api.getDeal.mockResolvedValue({
      quote: { number: "D-1", status: "accepted", client_name: "A", subject: "S", event_date: null, valid_until: null, lines: [], subtotal_xof: 0, vat_xof: 0, vat_bps: 0, total_xof: 0, deposit_bps: 0, deposit_xof: 0, notes: null },
      invoice: null, vendor: { business_name: "Traiteur", city: null, contact_phone: "+2250701020304" }, can_accept: false,
    });
    api.getDealPayment.mockResolvedValue({ ref: "ABCDEFGH", status: "under_review", amount_xof: 5000, receipt_number: null, paid_at: null });
    const page = html(await DealPage({ params: Promise.resolve({ token: "t" }), searchParams: Promise.resolve({ p: "ABCDEFGH" }) }));
    expect(page).toContain("Paiement en cours de vérification");
    expect(page).not.toContain("n'a pas abouti");
  });
});

describe("platform fee", () => {
  const panel = (status: string) =>
    html(<FeePanel title="Frais" state={{ due: true, amount_xof: 5000, operators: ["wave"], fee: { ...instructions(status), kind: "event", paid_until: null } } as FeeState} start={async (s) => s} declare={() => async (s) => s} />);
  it("does not ask to send money on a status it does not know", () => {
    expect(panel("under_review")).toContain("Paiement en cours de vérification");
    expect(panel("under_review")).not.toContain(SEND);
    for (const status of ["pending", "disputed", "expired"]) expect(panel(status)).toContain(SEND);
    expect(panel("failed")).not.toContain(SEND);
    expect(panel("failed")).toContain("Payer");
  });
});

describe("invitation with a tone and kind this build does not know", () => {
  const event = {
    slug: "s", kind: "graduation", tone: "celebration", title: "Remise des diplômes", host_names: "Awa", description: null, starts_on: null, death_date: null, city: "Abidjan", country: "CI",
    status: "published", card_template: "indigo", verified: false, photo_ver: 0, music: null, sessions: [], cagnotte: { enabled: true, goal_xof: null },
  } as unknown as Invitation["event"];

  it("renders, in neutral words", () => {
    const page = html(<Hero event={event} />) + html(<Programme event={event} />) +
      html(<RsvpForm token="t" invitation={{ event, rsvp_open: true, guest: { display_name: "A", party_size: 1, rsvp: "pending", rsvp_party: null, rsvp_session_ids: null, rsvp_note: null } }} />);
    expect(page).toContain("Événement");
    expect(page).not.toContain("undefined");
    expect(page).not.toMatch(/décès|des nôtres/);
  });
});
