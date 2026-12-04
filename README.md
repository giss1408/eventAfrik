# eventAfrik

Events platform for Côte d'Ivoire, Cameroon and Senegal: weddings, baptisms, funerals (hommage) and corporate events. Concept: `concept.md`.
This repository holds the **Phase 1 backend** (organizers, guests, cagnotte, vendors). It runs on the shared com_regisse platform
(`../platform`): shared Postgres/Redis/Caddy, one database `db_eventafrik`, sign-in through the `auth` service (SSO), `regisse_kit`.

## What Phase 1 does

| Area | What is built |
|---|---|
| Events | wedding, baptism, ceremony, corporate, funeral. A funeral is an *hommage*: its own tone, no fundraising goal shown, no commission, anonymous donations by default |
| Ceremonies | several sessions per event (coutumier, civil, religieux, réception) with an exact GPS pin, Google Maps link, `.ics` calendar |
| Committee | owner, family lead, treasurer, members, seated **by phone number** (no codes to exchange: the seat is theirs when they sign in with that number) |
| Guests | bulk add, de-duplicated by phone, groups, seats offered, **personal invitation link** + ready WhatsApp message (built on the server), RSVP without account or app, open tracking (previews and crawlers do not count), link rotation, Excel export |
| Cagnotte | public contribution (mobile money through an aggregator), public wall and *livre d'or* with moderation, receipts, ledger export for accountants |
| Withdrawals | step-up (password re-proved minutes ago + live session), balance lock, **double signature for funerals (lead AND treasurer)**, paid out by the platform team |
| Vendors | profile, verified by the team before listing, availability calendar, search by category/city/free on a given date |
| Platform team | verify/suspend vendors, suspend/restore an event, pay approved withdrawals (authenticator code required) |

Not in Phase 1 (see `docs/design.md`): USSD, multi-currency, quotes, animated templates, seating plan, photo gallery/AI, logistics workflow for funerals, corporate badges.

## The web app for invitations (`web/`)

Next.js 16 (App Router, TypeScript, no UI library). What a guest opens from WhatsApp, on a phone, with no account and no app install.

| Page | What |
|---|---|
| `/i/<token>` | Personal invitation: greeting by name, programme (maps, calendar), RSVP (who comes, how many, which ceremonies), contribution, wall |
| `/e/<slug>` | The public event page (same without RSVP), for people who did not get a personal link |
| `/r/<ref>` | Receipt: waits for the operator's confirmation, then prints as a clean PDF from the browser |

* **Two tones, nothing shared.** Joyful (indigo cloth band, saffron, Rozha One + Hanken Grotesk) and hommage (paper, slate, olive, Newsreader, slow fade only). Wording lives in `src/lib/format.ts` (`COPY`) and a test forbids festive words in the hommage tone.
* **Light.** About 25 KB of HTML (6 KB gzipped) for an invitation, server-rendered, no images; the programme is kept by a small service worker so it opens without a signal at the ceremony.
* **Private by construction.** The browser never talks to the API: forms are Next server actions that call it over the private network and pass the guest's own address on (so the per-address limit is per guest, not shared). Strict nonce-based CSP, `Referrer-Policy: no-referrer` and `no-store` on invitation and receipt addresses, `noindex` everywhere, link previews never show a guest's name, openings are counted only when a real browser draws the page.
* **Social preview** (`opengraph-image`): names, date, city; 1200x630.

```
cd web && npm ci && npm test && npm run build          # unit tests + production build
cp .env.example .env.local && npm run dev               # needs the API (API_URL) running
SANDBOX_UI=1 make up                                    # on the platform (staging shows a "test payment" button on receipts)
deploy/install-web.sh                                                                           # public route (eventafrik.<DOMAIN>); server steps: platform/docs/staging.md 7b
platform/tests/seed_eventafrik.sh                       # seeds a wedding and a funeral with invitation links; browser journeys: platform/tests/e2e_eventafrik_web.mjs
```

## The organizer dashboard (`web/`, under `/app`)

Where an organizer works: `http://eventafrik.localhost:8080/connexion` (sign up at `/inscription`, activate with the WhatsApp code, then sign in with phone + password; the team's code relay is at `auth`).

| Area | What |
|---|---|
| Mes événements | all her events and committee seats, with guests, answers and money at a glance; two kinds of card (joyful, hommage) |
| New event | one choice first (celebration or funeral/hommage), then only the fields that kind needs |
| Aperçu | checklist before publishing, one-click publish, public link to copy, answers bar, close the event |
| Programme | ceremonies per day with the exact pin pasted from Google Maps; times typed in the event's own country |
| Invités | paste a list from Excel (name; phone; group; seats), a ready WhatsApp message per guest, copy link, new link, answers and openings, filter, Excel export |
| Cagnotte / Dons | balance, contributions, approve condolence messages, withdrawals (password re-entered at each step; funerals need lead and treasurer), Excel export |
| Comité | seat people by phone number and send them the WhatsApp message |

* **Sessions.** Sign-in is at `auth`. The browser holds two httpOnly cookies scoped to `/app` (never readable by scripts); the site renews the login in its proxy, once per burst of requests (`auth` ends a session whose refresh token is used twice). Logout ends the session at `auth`.
* **Money steps.** The password field is part of the form; the server re-proves it at `auth` (a fresh token for the same session), then calls the API, which checks the proof age and that the session is alive.
* **Forms keep what you typed** after an error (React 19 would clear them); passwords and codes are never put back.
* Config: `AUTH_URL` and `API_URL` (private network). `AUTH_TRUSTED_PROXY_HOPS` at `auth` must count the site as the proxy that forwards the guest's address (single value in `X-Forwarded-For`), see `docs/design.md`.

## Vendors on the web (`/app/prestataire`, `/app/prestataires`)

| For | Page | What |
|---|---|---|
| A vendor | `/app/prestataire` | create the profile (trade, city, WhatsApp number, description); status shown (waiting for the team's check, verified, suspended); edit it |
| A vendor | `/app/prestataire/calendrier` | month view: tick the days she is not available, one save per month; past days are locked |
| An organizer | `/app/prestataires` | the directory of verified vendors: filter by trade, city, and **"libre le"** a date; a vendor who blocked that day is hidden |
| An organizer | `/app/prestataires/<slug>` | the vendor's page: description, calendar (blocked days crossed out), one tap to a WhatsApp conversation with the message written |

A vendor is an organizer with a profile (same account, same login). The team verifies or suspends a vendor through the admin API; until verified a vendor is invisible to everyone but herself.

## Quotes and invoices (vendors, `/app/prestataire/devis` and `/factures`; clients, `/d/<token>`)

A vendor drafts a **devis**, sends it to her client on WhatsApp, the client accepts with one click and the **facture** is created; the client pays the deposit and the balance by Mobile Money; the vendor follows the order.

| Step | Who | What |
|---|---|---|
| Draft | vendor | client, subject, lines (description, quantity, unit price), optional VAT 18 %, deposit %, validity date, conditions; live total while typing; the server's total is the one stored |
| Send | vendor | only a **verified** vendor; a secret link and a WhatsApp message written for her; the quote is then locked (withdraw it to change it: the old link dies, sending again makes a new one) |
| Answer | client | no account: reads the document, accepts (one invoice, asking twice returns the same) or declines; a quote past its validity date cannot be accepted |
| Pay | client | the client chooses WHAT to pay (deposit, or everything left); the AMOUNT is always the server's; receipt; the page updates when the operator confirms |
| Follow | vendor | order progress (received, preparing, delivered; forward only) shown on the client's page; cash or other payments recorded by the vendor (never above what is due, no commission) |
| Paper | both | the document page prints to a clean PDF from the browser |

Money rules: totals and deposit are computed on the server (VAT rounded half up, deposit rounded up); numbers `DV-2027-0001` / `FA-2027-0001` run per vendor and year and are never reused; an online payment settles only through the signed webhook, once, for the exact amount (otherwise `disputed`, credited to nobody); money that would take an invoice above its total is `disputed` too; commission 8 % on online payments (`EVA_VENDOR_COMMISSION_BPS`), none on recorded cash; a sent or accepted quote is never deleted.

## Animated cards (invitation and hommage announcement)

The card a guest opens from WhatsApp is a light web page, not a file: about 275 KB with its photo (budget 2 MB), readable on 3G.

| Piece | What |
|---|---|
| Templates | joyful: **Indigo et safran**, **Kenté**, **Wax**, **Ivoire et or**; hommage: **Sobre**, **Bougie** (a candle that flickers), **Branche d'olivier** (drawn slowly). A template belongs to one tone, enforced by the API and the picker |
| Opening | a tap-to-open reveal with the guest's name: the cloth parts (joyful) or a slow fade (hommage); once per visit; Escape or "Passer" skips it; still when the visitor asks for less motion; never hides the page for good (20 s fail-safe) |
| Photo | the couple or the person honoured; the browser shrinks a phone picture to a WebP (about 90 KB, never above 300 KB) before sending; the server sniffs the real type (WebP, JPEG, PNG; never SVG) |
| Preview | `/app/evenements/<id>/apercu`: exactly what guests see, with the opening, on a draft too; pick a template with one tap. Rendered outside the dashboard's shell so no dashboard style leaks in |
| Click tracking | which links guests tapped (itinerary, RSVP, gift fund, calendar), counters only, capped, shown on the overview |
| Status picture | `/app/evenements/<id>/statut.png`: 1080x1920 for the WhatsApp Status or Instagram (a Status cannot hold a link: paste it in the caption) |
| Verified page | the team sets "Page vérifiée par eventAfrik" (`POST /v1/admin/events/{id}/verify`); a funeral needs its family lead AND treasurer to have signed in with their own numbers; changing the names, the title or the death date removes the badge |

**Music.** Three original loops, synthesised from scratch by `web/scripts/make-music.py` (plucked strings, pads, a soft kick and shaker: no sample, no recording, so nothing to license): **Kora** and **Fête** for joyful events, **Recueillement** for a hommage (played much more quietly). Silence is the default. The file is never requested before the guest taps to open the card; it fades in, loops, pauses when the tab is hidden, and a button always cuts it. The organizer listens to a sample before choosing.

**Status video.** `/app/evenements/<id>/statut.mp4` (button on the overview): 12 seconds, 9:16, H.264 720x1280 + AAC, about 1 MB. The cloth parts with its gold seam, the photo and the words fade in, the music plays (a hommage fades in slowly, no curtains). Rendered by ffmpeg in the site container from three image layers; every ffmpeg argument comes from fixed lists, one video renders at a time (three may wait, then "try again in a minute"), a finished video is kept for 15 minutes, and a render is killed after 90 s. About 10 to 17 seconds the first time, instant after.

**Link preview.** The picture WhatsApp draws next to the link now carries the photo (converted from WebP to a small JPEG by `sharp`, with decoder limits; any failure falls back to the plain layout).

Not built: music from real artists (needs licensing agreements: the loops are a start, simple by design), face recognition (deliberately: biometric data).

## Payments

Three modes (`EVA_PAYMENT_MODE`): `direct` (current: wallet to wallet, the recipient confirms, no third party), `live` (aggregator) and `sandbox`. Flow, our fees and the limits: [docs/payments.md](docs/payments.md). The rules above about commission, withdrawals and webhooks apply to `live` and `sandbox`.

## Run it

```
# tests (needs a throwaway Postgres on 5441)
docker run -d --name eventafrik-testdb -p 127.0.0.1:5441:5432 -e POSTGRES_USER=eventafrik -e POSTGRES_PASSWORD=eventafrik -e POSTGRES_DB=eventafrik postgres:17-alpine
cd backend && python3.13 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt "../../platform/kit[sso,fastapi,observability]"
make -C .. test

# on the platform (infra up, auth with the eventafrik product)
cd ../platform/infra && scripts/new-product.sh eventafrik --max-body 1MB && scripts/add-service-key.sh eventafrik
scripts/make-product-env.sh eventafrik ../../eventAfrik/.env.platform --defaults ../../eventAfrik/platform.env.defaults
make -C ../../eventAfrik up      # http://eventafrik-api.localhost:8080/healthz
```

API docs (non-production): `/docs`. All user-facing refusals carry a French `message`; `detail` is the stable code for apps.

## Security model (short)

* Sign-in only at `auth` (phone + password, authenticator code for the team). The API verifies tokens locally (EdDSA, audience `eventafrik`, algorithm pinned); an organizer token only works in the `organizer` app, the team's only in the `admin` app with `totp`.
* Every organizer route goes through a committee seat; a stranger gets 404 (existence is not revealed). Roles decide what a seat may do (`services/access.py`).
* Money: contributions become money **only** through `services/settlement.py` (signed webhook, HMAC-SHA256 over the raw body, constant time; each delivery processed once; amount must match; late payment after expiry still credited; sandbox settlement is impossible in production). Withdrawals need step-up and a live session, lock the event row, and cannot exceed the available balance.
* Phone numbers and wallets are encrypted at rest (AES-GCM) and looked up by keyed hash; invitation tokens are 128-bit, stored hashed and encrypted; receipts are 80-bit references.
* Strict input models (unknown fields refused), CSV exports neutralise spreadsheet formulas, audit log is append-only at database level, production refuses to start on weak or sandbox configuration.
