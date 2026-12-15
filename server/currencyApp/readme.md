# Novel eShelf — currencyApp

Handles the platform's virtual currency system: wallet balances, transaction history, the daily login reward, promo and referral codes, Quill purchases through Stripe, founding-author slots, and admin-driven manual currency adjustments.

---

[← Back to Server README](../readme.md)

---

## Overview

Novel eShelf uses three currency types, all tracked on `UserWallet` (defined in `userApp`):

| Currency | Field | How it's earned |
|----------|-------|------------------|
| Black Ink Drops | `black_ink_balance` | Daily login reward, promo codes, referral rewards, admin gifts |
| Gold Ink Drops | `gold_ink_balance` | Watching ads — **not yet built** |
| Quills | `quill_balance` | Stripe Checkout purchase (web only) |

Every change to a wallet balance — earned, spent, or manually adjusted — writes a `Transaction` record. This is the system's full audit trail; there is currently no other way to reconstruct wallet history.

Chapter unlock spend order is always **black_ink → gold_ink → quills** (see `booksApp` README, [Unlock chapter](../booksApp/README.md#unlock-chapter)).

---

## Endpoints

### Admin endpoints (`/api/currency/admin/`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | /api/currency/admin/add/ | [Manually add currency to a user](#manually-add-currency-to-a-user) | Yes (super admin) |
| POST | /api/currency/admin/gift/ | [Gift black ink drops to a user](#gift-black-ink-drops-to-a-user) | Yes (admin) |
| POST | /api/currency/promo/admin/create/ | [Create a promo code](#promo-codes) | Yes (admin) |
| PATCH | /api/currency/promo/admin/&lt;code&gt;/update/ | [Update a promo code](#promo-codes) | Yes (admin) |
| GET | /api/currency/promo/admin/list/ | [List promo codes](#promo-codes) (`?is_active=true\|false`) | Yes (admin) |

### Reader endpoints (`/api/currency/`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | /api/currency/promo/redeem/ | [Redeem a promo code](#promo-codes) | Yes (verified) |
| POST | /api/currency/referral/redeem/ | [Redeem a referral code](#referral-codes) | Yes |
| GET | /api/currency/quills/bundles/ | [List active Quill bundles](#quill-purchases-stripe) | Yes |
| POST | /api/currency/quills/checkout/create/ | [Start a Stripe Checkout session](#quill-purchases-stripe) | Yes (verified) |
| GET | /api/currency/quills/checkout/status/ | [Check whether a purchase completed](#quill-purchases-stripe) | Yes |
| POST | /api/currency/quills/webhook/ | [Stripe webhook](#quill-purchases-stripe) | No (Stripe signature) |

There is no endpoint to trigger the daily login reward directly — it fires automatically as a side effect of the `/me/` request in `userApp`, not through a `currencyApp` URL.

---

## Endpoint Details

### Manually add currency to a user
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body:
```json
{
    "user_id": 1,
    "currency_type": "quills",
    "amount": 50,
    "notes": "Testing chapter unlock flow"
}
```
#### Success response 200:
```json
{
    "detail": "Added 50 quills to melissa@beedev-services.com.",
    "wallet": {
        "quill_balance": 50,
        "gold_ink_balance": 0,
        "black_ink_balance": 8
    }
}
```
#### Error responses:
```json
403: {"detail": "Super admin access required."}
400: {"detail": "user_id, currency_type, and amount are required."}
400: {"detail": "currency_type must be one of: black_ink, gold_ink, quills"}
400: {"detail": "amount must be a positive integer."}
404: User not found
```
#### Notes:
- Restricted to `is_super_admin` accounts only (checked via `request.user.admin_profile.is_super_admin`)
- `notes` is optional — defaults to `"Manual admin credit"`, and the requesting admin's email is always appended automatically
- Writes a `Transaction` with `transaction_type: admin_adjustment`
- Creates the user's `UserWallet` if it doesn't exist yet (`get_or_create`)
- This is a temporary testing tool — Stripe (Quills) and ad-reward (Gold Ink) flows will eventually replace most real-world use of this endpoint, but it stays available afterward for support/customer-service adjustments

---

### Gift black ink drops to a user
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body:
```json
{
    "user_id": 1,
    "amount": 10,
    "notes": "Welcome gift for beta tester"
}
```
#### Success response 200:
```json
{
    "detail": "Gifted 10 black ink drops to melissa@beedev-services.com.",
    "wallet": {
        "quill_balance": 50,
        "gold_ink_balance": 0,
        "black_ink_balance": 18
    }
}
```
#### Error responses:
```json
403: {"detail": "admin access required."}
400: {"detail": "user_id and amount are required."}
400: {"detail": "amount must be a positive integer."}
404: User not found
```
#### Notes:
- Open to any admin account, not just super admin (checked via `hasattr(request.user, 'admin_profile')`) — distinct from `admin/add/`, which remains super-admin-only
- Always credits `black_ink_balance` — there is no `currency_type` field in the request body, since gifts are black ink only by design
- `notes` is optional — defaults to `"Admin gift"`, and the requesting admin's email is always appended automatically
- Writes a `Transaction` with `transaction_type: admin_gift`, kept distinct from `admin_adjustment` so gift activity can be reported on separately from manual corrections
- Creates the user's `UserWallet` if it doesn't exist yet (`get_or_create`)

---

### Promo codes
- **Create** body: `code`, `amount` (required), `currency_type` (default `black_ink`), `expires_at` (ISO 8601, optional), `max_redemptions` (optional, omitted = unlimited). Codes are stored uppercase; duplicates return 400.
- **Update** accepts any of `currency_type`, `amount`, `is_active`, `expires_at`, `max_redemptions`. The code itself and `times_redeemed` can't be changed.
- **Redeem** body: `{"code": "..."}`. Returns `{"amount", "currency_type"}`. Errors: 404 invalid code; 400 inactive, expired, limit reached, already redeemed, or unsupported currency; 403 unverified email.
- One redemption per user per code (`PromoCodeRedemption` unique constraint). Runs under `transaction.atomic()` with the `PromoCode` row locked, so the cap can't be overshot.
- Only `black_ink` codes can be redeemed right now — other currency types are rejected with `unsupported_currency`.
- Writes a `Transaction` with `transaction_type: promo_code`.

### Referral codes
- Every user gets one permanent 8-character `ReferralCode` on account creation (`signals.py`). It's returned on `/me/` as `referral_code`.
- A referee can redeem one code ever (`ReferralRedemption.referee` is OneToOne) — either at registration (`register` calls `redeem_referral_code()` directly) or later through `referral/redeem/`. Self-referral is blocked.
- Both sides get `PlatformSettings.referral_reward_amount` Black Ink (default 25), written as `referral_reward` transactions. If the referee isn't verified yet, the reward waits until `verify_email` calls `apply_pending_referral_reward()`. Response: `{"rewarded_immediately": bool}`.
- Every attempt, success or failure, is logged as a `referral_code_redeem` Event in statsApp.

### Quill purchases (Stripe)
- `quills/checkout/create/` body: `bundle_id`, optional `return_path`. Returns `{"checkout_url"}` (201). Success redirects to `FRONTEND_URL/purchase-complete?session_id=...`, cancel to `FRONTEND_URL/purchase-quills`.
- The wallet is credited only by the webhook on `checkout.session.completed`, via `credit_quill_purchase()`: it adds the bundle's `quills`, writes a `quill_purchase` Transaction, and creates a `QuillPurchase` (status `completed`) linked to it. Idempotent on `stripe_event_id`.
- `quills/checkout/status/?session_id=...` returns `{"completed": bool}` so the purchase-complete page can poll until the webhook lands.
- No other webhook events are handled — refunds are not recorded (see Parking Lot).

---

## How the Daily Login Reward Works

There's no dedicated endpoint for this — it's triggered as a side effect inside the `userApp` `/me/` view on every call, via `process_daily_login_reward(user)` in `currencyApp/views/reward_views.py`.

**Logic:**
1. Look up (or create) the user's `DailyLoginReward` record
2. If `last_reward_date` is already today, do nothing — return `False`
3. Work out the streak day: yesterday's claim continues the streak (`current_streak_day + 1`); a first claim or a missed day resets it to 1
4. Work out the amount from the streak day (see schedule below); the standard amount is `daily_black_ink_reward` from `PlatformSettings` (defaults to `2`)
5. Add that amount to `wallet.black_ink_balance`
6. Update `last_reward_date`, `current_streak_day`, and `total_earned`
7. Write a `Transaction` with `transaction_type: daily_login` (notes include the streak day)
8. Return `True`

**Reward schedule** (constants at the top of `reward_views.py`): a 28-day cycle pays bonuses on days 4 (3), 7 (4), 11 (3), 14 (5), 18 (3), 21 (6), 25 (3), 28 (7) and the standard amount otherwise. Yearly milestones override it: day 91 (25), 182 (50), 273 (75), 365 (100). The pattern repeats after day 365, but `current_streak_day` keeps counting up.

**Unverified users:** the streak still advances, but the Black Ink is added to `DailyLoginReward.pending_black_ink` instead of the wallet (no `Transaction`, not counted in `total_earned`). When the user verifies their email, `verify_email` calls `release_pending_login_rewards(user)`, which credits the whole held amount in one locked transaction (`daily_login`, notes "Daily login rewards earned before email verification"). Ticking `is_verified` by hand in Django admin does **not** release it. Reader stats (`books/reader/stats/`) returns the held amount as `pending_login_reward`.

**Verification gates:** earning or spending currency requires a verified email — `create_quill_checkout` and `redeem_promo_code_view` return 403 `{"verification_required": true, "detail": "Please verify your email to ..."}` (shared helper `utils/verification.py`). Referral rewards were already held until verification. Admin gifts/adjustments are not gated.

**Why it fires on `/me/` instead of login:** mobile app sessions can stay logged in for days without hitting a literal "login" endpoint. Tying the reward to `/me/` (called on every app open / token refresh) ensures readers get credit for showing up daily regardless of platform.

**Changing the reward amount:** edit the single `PlatformSettings` row in Django admin — no code or deploy needed. This only changes the standard (non-bonus) day amount; the bonus schedule is hardcoded. There should only ever be one `PlatformSettings` row (singleton pattern); if none exists, the reward falls back to a hardcoded default of `2`.

---

## Models

### `DailyLoginReward`
One-to-one with `User`, created on account creation (`signals.py`). Tracks `last_reward_date` (used to prevent double-rewarding the same day), `current_streak_day` (shown as the login streak in reader stats), a running `total_earned` lifetime counter (paid rewards only), and `pending_black_ink` (rewards held while unverified).

### `Transaction`
The audit log. Every wallet change — earned or spent — gets a row here.

**`transaction_type` choices:**

| Value | Meaning | Status |
|-------|---------|--------|
| `daily_login` | Daily login black ink reward | ✅ Live |
| `chapter_unlock` | Currency spent unlocking a chapter | ✅ Live (in `booksApp`) |
| `admin_adjustment` | Manual admin-added currency | ✅ Live |
| `ad_reward` | Gold ink earned by watching an ad | 🚧 Not built |
| `quill_purchase` | Quills purchased via Stripe | ✅ Live |
| `author_payout` | Author's earnings payout | 🚧 Not built — payout logic not designed yet |
| `admin_gift` | Admin-gifted black ink drops | ✅ Live |
| `promo_code` | Promo code redemption | ✅ Live |
| `referral_reward` | Referral reward (one row each for referrer and referee) | ✅ Live |

**`currency_type` choices:** `black_ink`, `gold_ink`, `quills`

`amount` is signed — positive for credits, negative for spends (see `chapter_unlock` transactions in `booksApp`, which write negative amounts per currency actually used).

`balance_after` records the wallet balance for that specific currency immediately after the transaction, making it possible to reconstruct historical balances without recalculating from scratch.

### `PlatformSettings`
Singleton model (only one row should ever exist) holding platform-wide tunables: `daily_black_ink_reward` (default 2) and `referral_reward_amount` (default 25). Manage via Django admin.

### `QuillBundle`
A purchasable Quills package, admin-editable. `quills` is the exact amount credited (any bonus is already included); `bonus_percent` and `total_value_cents` are display-only. Inactive bundles are hidden from `quills/bundles/`.

### `QuillPurchase`
One Stripe Checkout purchase. Holds the Stripe session, payment intent and event IDs, `amount_paid_cents`, `currency`, and `status` (`pending`, `completed`, `refunded`), linked 1:1 to the `quill_purchase` Transaction that credited the wallet.

### `PromoCode` / `PromoCodeRedemption`
A redeemable code with `amount`, `currency_type`, `is_active`, optional `expires_at` and `max_redemptions`, and a system-maintained `times_redeemed`. One redemption row per user per code.

### `ReferralCode` / `ReferralRedemption`
One permanent code per user; one redemption per referee. `rewarded_at` stays null until the referee verifies and both sides are paid.

### Founding authors (`FoundingAuthorBonusTier`, `FoundingAuthorDuration`, `FoundingAuthorSlot`, `FoundingAuthorEligibleBook`)
Admin-managed slots that give paid authors a bonus percentage, either for life (`duration.book_count` null) or for a set number of hand-picked books. Shown as a badge on author profiles and books (`FoundingAuthorBadgeSerializer`). Not yet used in any payout math, since payouts aren't built.

---

## Parking Lot

> Things known to be missing or not yet decided — not blockers for current testing, but worth tracking.

- **Gold Ink Drop ad-reward flow** — no ad integration or endpoint yet. `ad_reward` transaction type exists in the model but nothing writes it.
- **Stripe refunds** — the webhook only handles `checkout.session.completed`. Nothing sets `QuillPurchase.status = 'refunded'` or reverses the Quills, so refunds don't show up in purchase totals.
- **Reader transaction history** — `TransactionSerializer` exists, but there's no reader-facing endpoint; the only API access is the admin transaction log in statsApp.
- **Author payout calculation** — business logic for splitting revenue to authors (50% ink-funded unlocks, 30% quill-funded unlocks per earlier discussions) is not designed or built. `author_payout` transaction type exists as a placeholder only.
- **Admin currency add — permission scope** — currently restricted to super admin only. May loosen to "any admin" once Django Groups permissions are in place to control this more granularly per the client/staff group system being built separately.

---

[← Back to Server README](../readme.md)