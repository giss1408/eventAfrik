# Payments

`EVA_PAYMENT_MODE` picks how money moves.

| Mode | Who holds the money | When it counts |
|---|---|---|
| `direct` (current choice) | nobody in the middle: payer's wallet to recipient's wallet | the **recipient** confirms |
| `live` | an aggregator, then eventAfrik until a withdrawal | the aggregator's signed webhook |
| `sandbox` | no money | a test endpoint, never in production |

Why `direct` (decision 2026-11-26): users do not trust a third party with their money.

## Direct flow

1. The recipient registers the number that receives the money (`wallet`). It needs the password again; a funeral needs the lead's and the treasurer's signature.
2. The payer picks an operator and sees amount, number, the holder's name and a reference `EA-XXXXXXXX` (page `/p/<ref>`).
3. She pays in her operator app, comes back and declares it, with the transaction number if she wants. Status `declared`: **nothing is credited**.
4. The recipient sees "X says she sent you N FCFA", checks the wallet, then confirms or says "not found" (`disputed`; the payer can declare again).
5. The payer's page shows "Paiement confirmé" and the receipt. The recipient taps "Remercier sur WhatsApp": a ready message from her own phone.

```
pending -> declared -> succeeded (final)
             ^   \-> disputed -> declared | succeeded
```

Confirming is also allowed from `pending`, `expired` and `disputed`: money the recipient sees has arrived. A `declared` payment never expires.

| Payment | Recipient | Confirms at |
|---|---|---|
| Cagnotte / condolence gift | the family member who owns the number | `/app/evenements/<id>/cagnotte` |
| Vendor invoice | the vendor | `/app/prestataire/factures` |
| Our fees | eventAfrik | admin screen `/equipe` |

## Our fees (direct mode)

No commission can be taken from money we never see, so eventAfrik charges a fee once per event (funerals free), needed to publish, and a vendor
subscription per 30 days, needed to send a quote. **The team sets both prices in the admin screen**; until then everything is free.

### Admin screen: `/equipe` on the web app

Sign in with an `auth` account that has the `platform_admin` role for `eventafrik` (phone or e-mail, password, authenticator code). A super admin
of `auth` creates it (`POST /v1/admin/staff` with `"product":"eventafrik","role":"platform_admin"`); the temporary password must be changed at the
first sign-in. The team session is separate from an organizer's.

| On the screen | API |
|---|---|
| Our prices (FCFA, 0 = free) | `GET` / `PUT /v1/admin/prices` |
| Our receiving numbers | `/v1/admin/wallets` |
| Payments to confirm, "not found", thank-you | `/v1/admin/fees` |

Every change needs password + a new code within the last 5 minutes and is audited (price changes with old and new value). A new price applies to
payments not yet declared; a declared one keeps the amount the payer was asked for. Register a receiving number **before** setting a price.

## Limits (be honest with users)

* **Nothing proves a payment but the recipient's wallet.** We cannot see it. A payer can declare falsely; a recipient can deny having received money. eventAfrik keeps the declarations, transaction numbers, decisions and times, and cannot refund or recover anything.
* **No prefilled payment.** No operator is known to accept number, amount and reference from another app for personal wallets. We offer copy buttons and, in Côte d'Ivoire, a link that opens the operator's USSD menu (`#144#`, `*133#`, `*155#`). Check these codes on real phones; iPhones may not open them. Wave merchant payment links might prefill an amount: not verified, not used.
* The reference often cannot travel with the money (no free-text field): the recipient matches by amount, sender number, time and transaction number. A reused transaction number is flagged.
* **The thank-you is not automatic.** There is no WhatsApp Business API on the platform; the message is prefilled and sent with one tap.
* **No push notification.** The recipient sees what is waiting when she opens the app.
* In direct mode the family sees each donor's phone number, including anonymous donors (hidden from the public only).
* The receiving number is shown to anyone who starts a payment.
* Card payments and USSD giving are off in this mode.
* A funeral's two signatures now protect **which number** receives the money, not each withdrawal.
* Legal: check with a lawyer what eventAfrik owes users as the place where these payments are declared, even without holding funds.
