export type Tone = "joyful" | "hommage";

export interface Session {
  id: number;
  label: string;
  starts_at: string;
  ends_at: string | null;
  venue_name: string | null;
  address: string | null;
  lat: number | null;
  lng: number | null;
  maps_url: string | null;
}

export interface PublicEvent {
  slug: string;
  kind: "wedding" | "baptism" | "ceremony" | "funeral" | "corporate";
  tone: Tone;
  title: string;
  host_names: string;
  description: string | null;
  starts_on: string | null;
  death_date: string | null;
  city: string | null;
  country: "CI" | "CM" | "SN";
  status: "published" | "closed";
  card_template: string;
  verified: boolean;
  photo_ver: number;
  music: string | null;
  sessions: Session[];
  cagnotte: { enabled: boolean; goal_xof: number | null; count?: number; total_xof?: number };
  /** `direct`: no third party, the payer sends to the family's own number. */
  payment_options?: { direct?: boolean; operators?: string[] };
}

export interface Invitation {
  guest: { display_name: string; party_size: number; rsvp: "pending" | "yes" | "no" | "maybe"; rsvp_party: number | null; rsvp_session_ids: number[] | null; rsvp_note: string | null };
  event: PublicEvent;
  rsvp_open: boolean;
}

export interface Contributors {
  donors: { name: string; amount_xof: number | null; at: string }[];
  messages: { from: string | null; text: string; at: string }[];
}

export interface ContributionView {
  ref: string;
  status: "pending" | "declared" | "succeeded" | "failed" | "expired" | "disputed";
  direct?: boolean;
  amount_xof: number;
  event: { title: string; host_names: string; kind: PublicEvent["kind"]; tone: Tone };
  created_at: string;
  completed_at: string | null;
  receipt?: { number: string; donor_name: string | null; amount_xof: number; currency: string; paid_at: string };
  pay_url?: string | null;
}
