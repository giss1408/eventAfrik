# eventAfrik Phase 1 backend: design and decisions (2026-11-25)

Source: `concept.md`. Written after the owner said "just dive in" and "make the best assumptions": every call below is mine, open to correction.

## Intent
Make a wedding or a funeral organisable from a phone, and make the money transparent enough that families trust it. Phase 1 = concept roadmap "MVP": events, guests, mobile-money cagnotte, basic vendors.

## Calls that differ from the concept (and why)
| Concept | Built | Why |
|---|---|---|
| NestJS | FastAPI + SQLAlchemy + Alembic on `regisse_kit` | Platform rule: products import only the kit; scolaris is the reference; one stack to run |
| Own OTP-SMS login | SSO at `auth` (phone + password, WhatsApp wa.me codes) | Platform decision 6c/8: no per-login SMS; one identity across products |
| AWS S3 / CloudFront | none yet (no uploads in Phase 1) | Hetzner + Cloudflare R2 when photos arrive (Phase 2) |
| Vendors as a separate user type | a vendor is an organizer with a vendor profile | One role in `auth`, fewer account paths; the team verifies the profile before it is listed |
| Payment aggregator chosen later | `PaymentProvider` interface + signed webhook + sandbox | The aggregator contract is the owner's decision; nothing else changes when it is chosen |
| Withdrawals "double signature bancaire" (Phase 3) | built now for funerals | A cash box without it is the fraud the concept warns about; cheap to build with the ledger |

## Money rules
Integer FCFA. Commission 2.5% on joyful events, 0 on funerals and corporate (config in `kinds.py`). Balance is derived from the ledger, never stored. Payouts are executed by the platform team (BCEAO/BEAC rules on third-party funds still need legal advice before automating) and recorded with a reference.

## Open questions for the owner
1. Aggregator (Hub2, CinetPay, PayDunya): implement `services/payments.py` adapter + set `EVA_PAYMENT_MODE=live` and the webhook secret. The webhook header is `X-Signature: sha256=<hmac>`; adapt to the provider's scheme.
2. Legal status for holding third-party funds (concept section 7) before real money flows.
3. Web app (Next.js) for invitations and the Flutter organizer app: the API is ready for both; `EVA_PUBLIC_BASE_URL` is where links point (`/e/<slug>`, `/i/<token>`).
4. Production hostnames: `eventafrik-api.regisse.com` follows the platform scheme.

## Web app decisions (2026-11-25)
* Next.js 16, server components + server actions, no UI library, no client-side API calls: the API stays private and CORS stays off.
* Tone is a property of the event, not a theme switch: each tone has its own palette, type, motion and vocabulary (`COPY`).
* The receipt page is the PDF receipt for now (print stylesheet); a server-generated PDF can wait until accountants ask for it.
* Offline: a service worker keeps the last good copy of `/e/*` and `/i/*` pages only (never form posts or payments). Cached invitation pages hold the guest's name on that device only.
* Sandbox: the "test payment" button exists only when `SANDBOX_UI=1`, and the API refuses sandbox settlement in production regardless.
* Not done: organizer web dashboard (organizers use the Flutter app), animated invitation templates, USSD page, multi-language (French only), seating plan page.
