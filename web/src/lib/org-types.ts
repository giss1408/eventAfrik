import type { Session } from "./types";

export type Role = "owner" | "lead" | "treasurer" | "member";
export type Kind = "wedding" | "baptism" | "ceremony" | "funeral" | "corporate";

export interface OrgEvent {
  id: number;
  slug: string;
  kind: Kind;
  tone: "joyful" | "hommage";
  title: string;
  host_names: string;
  description: string | null;
  starts_on: string | null;
  death_date: string | null;
  city: string | null;
  country: "CI" | "CM" | "SN";
  status: "draft" | "published" | "closed" | "suspended";
  cagnotte_enabled: boolean;
  cagnotte_goal_xof: number | null;
  show_total_public: boolean;
  public_url: string;
  card_template: string;
  verified: boolean;
  photo_ver: number;
  music: string | null;
  my_role: Role | null;
  sessions?: Session[];
}

export interface GuestRow {
  id: number;
  display_name: string;
  group_label: string | null;
  party_size: number;
  phone: string | null;
  rsvp: "pending" | "yes" | "no" | "maybe";
  rsvp_party: number | null;
  rsvp_note: string | null;
  invited_at: string | null;
  first_opened_at: string | null;
  open_count: number;
  clicks?: Record<string, number>;
  link?: string;
  message?: string;
  whatsapp_link?: string | null;
}

export interface Stats {
  rsvp: Record<"pending" | "yes" | "maybe" | "no", { guests: number; confirmed_people: number; seats_offered: number }>;
  guests: number;
  invited: number;
  opened: number;
  expected_people: number;
  clicks: Record<"rsvp" | "gift" | "map" | "calendar", number>;
  cagnotte?: { contributions: number; gross_xof: number; available_xof: number };
}

export interface Balance {
  contributions: number;
  gross_xof: number;
  fees_xof: number;
  net_xof: number;
  withdrawn_xof: number;
  pending_withdrawals_xof: number;
  available_xof: number;
  goal_xof: number | null;
  signers_required: Role[];
  can_request: boolean;
  direct: boolean;
  direct_xof: number;
}

export interface ContributionRow {
  id: number;
  ref: string;
  status: "pending" | "declared" | "succeeded" | "failed" | "expired" | "disputed";
  amount_xof: number;
  fee_xof: number;
  net_xof: number;
  donor_name: string | null;
  anonymous: boolean;
  donor_phone: string | null;
  message: string | null;
  message_status: "none" | "pending" | "approved" | "hidden";
  created_at: string;
  completed_at: string | null;
}

export interface WithdrawalRow {
  id: number;
  amount_xof: number;
  provider: string;
  wallet: string;
  reason: string | null;
  status: "requested" | "approved" | "paid" | "rejected" | "cancelled";
  created_at: string;
  signed_by_roles: Role[];
  waiting_for_roles: Role[];
}

export interface MemberRow {
  id: number;
  display_name: string;
  role: Role;
  status: "invited" | "active";
  phone: string;
}

export interface Me {
  id: number;
  display_name: string;
  vendor_slug: string | null;
}

export interface Vendor {
  slug: string;
  business_name: string;
  category: string;
  city: string;
  country: "CI" | "CM" | "SN";
  description: string | null;
  contact_phone: string;
  status?: "pending" | "verified" | "suspended";
}

export interface DocLine {
  description: string;
  quantity: number;
  unit_price_xof: number;
  amount_xof: number;
}

export interface QuoteRow {
  id: number;
  number: string;
  status: "draft" | "sent" | "accepted" | "declined" | "expired";
  client_name: string;
  client_phone: string | null;
  client_phone_full?: string | null;
  subject: string;
  event_date: string | null;
  valid_until: string | null;
  vat_bps: number;
  deposit_bps: number;
  notes: string | null;
  subtotal_xof: number;
  vat_xof: number;
  total_xof: number;
  deposit_xof: number;
  sent_at: string | null;
  accepted_at: string | null;
  accepted_name: string | null;
  invoice_id: number | null;
  lines?: DocLine[];
  link?: string;
  message?: string;
  whatsapp_link?: string | null;
}

export interface InvoiceRow {
  id: number;
  number: string;
  quote_number: string;
  quote_id: number;
  status: "open" | "paid";
  fulfillment: "received" | "preparing" | "delivered";
  client_name: string;
  subject: string;
  event_date: string | null;
  total_xof: number;
  deposit_xof: number;
  paid_xof: number;
  remaining_xof: number;
  deposit_paid: boolean;
  created_at: string;
  payments?: { id: number; ref: string; amount_xof: number; fee_xof: number; net_xof: number; kind: string; status: string; online: boolean; note: string | null; created_at: string; completed_at: string | null }[];
  lines?: DocLine[];
  subtotal_xof?: number;
  vat_xof?: number;
  vat_bps?: number;
  link?: string;
}

export interface VendorOverview {
  drafts: number;
  awaiting_answer: number;
  open_invoices: number;
  owed_by_clients_xof: number;
  collected_online_net_xof: number;
  collected_direct_xof: number;
  direct: boolean;
  verified: boolean;
}

/** What the client sees on her link. No internal ids, no phone numbers. */
export interface Deal {
  vendor: { business_name: string; city: string; contact_phone: string; verified: boolean };
  quote: {
    number: string; status: QuoteRow["status"]; client_name: string; subject: string; event_date: string | null; valid_until: string | null; vat_bps: number; deposit_bps: number;
    notes: string | null; subtotal_xof: number; vat_xof: number; total_xof: number; deposit_xof: number; accepted_at: string | null; accepted_name: string | null; sent_at: string | null; lines: DocLine[];
  };
  invoice: null | {
    number: string; status: "open" | "paid"; fulfillment: InvoiceRow["fulfillment"]; fulfillment_at: string | null; total_xof: number; deposit_xof: number; paid_xof: number; remaining_xof: number;
    deposit_due_xof: number; created_at: string; can_pay: boolean; direct?: boolean; operators?: string[]; needs_phone?: boolean; payments: { ref: string; amount_xof: number; kind: string; status: string; at: string }[];
  };
  can_accept: boolean;
}
