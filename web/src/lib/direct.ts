/** Direct Mobile Money: shapes of the API answers (backend services/direct.py). The money goes wallet to wallet; the recipient confirms. */
export type TransferStatus = "pending" | "declared" | "succeeded" | "disputed" | "expired" | "failed";
export type Operator = "wave" | "orange" | "mtn" | "moov";

export interface Instructions {
  ref: string;
  reference: string;
  status: TransferStatus;
  amount_xof: number;
  operator: Operator;
  to: { number: string; holder: string };
  /** The operator's menu code when we know it (Côte d'Ivoire). It only opens the menu. */
  dial: string | null;
  txn_id: string | null;
  declared_at: string | null;
}

export type PublicTransfer = Instructions &
  ({ scope: "contribution"; event: { title: string; host_names: string; tone: "joyful" | "hommage"; slug: string } } | { scope: "invoice"; invoice: { number: string; vendor: string } });

export interface ThankYou { message: string; whatsapp_link: string }

export interface IncomingTransfer {
  ref: string;
  reference: string;
  status: TransferStatus;
  amount_xof: number;
  operator: Operator;
  to_number: string;
  holder_name: string;
  from_name: string | null;
  from_phone: string | null;
  txn_id: string | null;
  duplicate_txn: boolean;
  declared_at: string | null;
  decided_at: string | null;
  mine: boolean;
  invoice_number?: string;
  thank_you?: ThankYou | null;
}

export interface Wallet {
  id: number;
  operator: Operator;
  number: string;
  holder_name: string;
  status: "proposed" | "active";
  member_name?: string;
  mine?: boolean;
  can_approve?: boolean;
}

export interface FeeState {
  due: boolean;
  amount_xof: number;
  operators: Operator[];
  fee: (Instructions & { kind: "event" | "vendor_month"; paid_until: string | null }) | null;
  paid_until?: string | null;
}

export interface ToConfirm { scope: "event" | "vendor"; id: number; title: string; count: number }

/** "+2250701020304" reads "07 01 02 03 04" in Côte d'Ivoire, which is what the operator's app asks for. */
export function localNumber(e164: string): string {
  const m = /^\+225(\d{10})$/.exec(e164);
  return m ? m[1]!.replace(/(\d{2})(?=\d)/g, "$1 ") : e164;
}

/** A tel: link for a USSD menu: `#` must be encoded or the phone cuts the code. */
export const telHref = (code: string) => `tel:${code.replace(/#/g, "%23")}`;

export interface TeamPrices { event_fee_xof: number; vendor_monthly_fee_xof: number; updated_at: string | null; charged: boolean }

export interface TeamFee {
  ref: string;
  reference: string;
  kind: "event" | "vendor_month";
  subject: string;
  amount_xof: number;
  operator: Operator;
  to_number: string;
  from_phone: string;
  txn_id: string | null;
  declared_at: string | null;
  completed_at: string | null;
  thank_you?: ThankYou | null;
}
