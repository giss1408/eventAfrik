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

## Organizer dashboard decisions (2026-11-25)
* Server-side sessions on cookies (backend-for-frontend): the refresh token never reaches JavaScript. Refresh happens in the proxy with a per-token in-memory single flight, so it needs ONE site process. If the site is ever scaled to several instances, put the refresh behind a shared lock (Redis) first, or use sticky routing: two instances refreshing the same token would end the user's session.
* Money actions re-prove the password through `auth`'s step-up endpoint inside the same action; no modal, no separate page, nothing for the user to remember.
* The guest list asks for one box ("one guest per line") instead of a form per guest: the common case is pasting from a spreadsheet. A line that cannot be read is reported by number and never guessed.
* Times are typed in the event's country (CI and SN are UTC, CM is UTC+1; none uses daylight saving time) and sent with an explicit offset.
* **Deploy note (`auth` client address).** `auth` takes the LAST `X-Forwarded-For` entry as the client when `AUTH_TRUSTED_PROXY_HOPS=1`. The site sends the guest's address as the only entry, which matches the current local setting. If the same `auth` also serves mobile apps through Caddy and Cloudflare (2 hops), the site must call `auth` through the public route like any client, or `auth` needs a per-caller rule; otherwise every web login would count as one address and share the login limit.
* Not built: vendor dashboard (profile, availability calendar), team (platform admin) screens, language switch, drag and drop seating, push notifications.

## Vendor dashboard decisions (2026-11-25)
* One account, two hats: a vendor is an organizer with a vendor profile. The top bar shows "Espace prestataire" (or "Mon activité" once she has a profile) next to "Prestataires".
* The calendar form sends only ticked days; the SERVER compares them with what is saved and changes the difference for the displayed month and for days that are not past. A forged form cannot touch another month or rewrite history.
* Availability is "blocked days", not "free days": a vendor is assumed free unless she says otherwise. The directory's "libre le" filter is the API's `available_on`.
* The API gained `GET /v1/vendor/me/blocked-dates` so a vendor can fill her calendar before the team has verified her (the public availability route only serves verified vendors).
* The contact is a WhatsApp link built on the site with a ready message; the vendor's number is shown to signed-in organizers only through that link, and only after verification.
* Not built: quotes and invoices (PDF, WhatsApp, payment link), orders and deposits, client history and reviews, sync with Google Calendar or iCal, vendor search by name, pagination beyond 30 results.

## Quotes and invoices decisions (2026-11-25)
* One link per deal: the quote's secret link becomes the invoice page once accepted (no second link to lose). The token is stored hashed (lookup) and encrypted (so the vendor can re-share it), 128 bits, like an invitation's.
* The quote is immutable after sending; the invoice reuses its lines (no copy to drift). Withdrawing is the only way back to editing, and it kills the old link.
* The client never types an amount: she picks "acompte" or "tout régler" and the server computes it. An overpayment (two phones paying at once) is not credited and is flagged for a human.
* Vendor payouts are NOT built: the vendor sees what was collected online, net of the 8 % commission, as "encaissé en ligne"; paying it out to her wallet will reuse the manual, double-checked payout the cagnotte uses (platform team, authenticator code, audit).
* PDF: the page itself prints to PDF (`@media print` keeps only the document). A server-generated PDF to attach to WhatsApp can wait for the first vendor who asks.
* Not built: credit notes and refunds, recurring invoices, several deposits schedules, quotes in other currencies, attaching files, vendor payouts, a quote linked to an organizer's event (the client is just a name and a number for now), e-mail sending.
* Legal: Côte d'Ivoire invoicing rules (mandatory mentions such as the vendor's tax number, RCCM, and certified invoicing for VAT payers) are NOT handled; the document is a commercial quote and receipt of payment, to be checked with the owner's accountant before vendors rely on it as a tax invoice.

## Animated cards decisions (2026-11-25)
* The card is HTML and CSS, not video: it personalises per guest (her name), weighs a few hundred KB, and the page behind the opening is already in the HTML, so link previews and crawlers read it and the opening can never trap a visitor.
* Templates are a registry shared by the API rule, the picker, the preview and the Status picture. One tone per template: a funeral never wears a wedding card. The hommage cards use no pattern and no bounce; their one motion (flame, branch) is slow and stops for people who ask for less.
* Customisation is deliberately bounded: a template, a photo, the organizer's words. Free colour pickers would let a card fail contrast or look wrong beside a funeral message.
* The photo is stored in the database (a few hundred KB at most, one per event) and served through the site with a version in the address. Moving to object storage (Cloudflare R2) is for the photo album, where volume and moderation need it.
* Face recognition for photo sorting is NOT planned: it is biometric data, Côte d'Ivoire's data-protection law and the privacy of minors at ceremonies make it risky. If wanted later: opt-in, a guest tags herself.
* Click tracking counts four targets per guest and nothing else (no history, no address, no timing).
* The "verified page" badge is the trust feature against fake death notices and fake fundraisers: it is only ever set by the team, and it is withdrawn when what was checked changes.

## Music, Status video and link preview decisions (2026-11-25)
* **Original music, not licensed music.** Licensing real tracks is a business deal (labels, artists, the collecting societies of CI, CM and SN), not an engineering task. The three loops are synthesised in `make-music.py`, deterministic (seeded), and ours. They are deliberately simple; the aim is to prove the feature and ship it without legal risk. Replacing a file in `web/public/music/` (same name) upgrades it.
* Music never starts by itself: only after the guest's own tap on the card (which is also what browsers require), and it is off by default for every event.
* **Video at 720x1280.** WhatsApp recompresses a Status to about that size; at 1080x1920 the render took 39 s in the container, at 720x1280 with fewer overlays 10 to 17 s. Layers (background, photo and words) are drawn by the same engine as the other pictures, then ffmpeg only moves them: the cloth parting is two coloured panels sliding apart.
* **Container sizing.** The site container went from 384 MB / 0.75 CPU to 1 GB / 1.5 CPU for the render, and its image from 216 MB to 348 MB (ffmpeg). If video demand grows, move rendering to a small separate worker with its own queue instead of growing the site.
* The video route is a GET that costs CPU: it needs the login cookie (SameSite=Lax), is queue-limited and cached, so it cannot be used to burn the server from another site.
* The photo in the link preview goes through `sharp` because the image generator cannot read WebP. The file is user-supplied, so: 400 KB cap, 12-megapixel decode limit, first frame only, re-encoded to JPEG, and any error means "no photo in the preview", never a failed preview.
* Not built: more or longer tracks, per-event upload of the organizer's own music (copyright), a video with the opening animation of every template pixel for pixel (the video shows the cloth and the content, not the CSS art of the candle and the olive branch).
