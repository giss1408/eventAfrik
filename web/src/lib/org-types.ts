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
}

export interface ContributionRow {
  id: number;
  ref: string;
  status: "pending" | "succeeded" | "failed" | "expired" | "disputed";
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
