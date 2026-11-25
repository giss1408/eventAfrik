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

Not in Phase 1 (see `docs/design.md`): USSD, multi-currency, PDF receipts and quotes, animated templates, seating plan, photo gallery/AI, logistics workflow for funerals, corporate badges.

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
