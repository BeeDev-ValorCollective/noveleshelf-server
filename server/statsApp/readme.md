# Novel eShelf — statsApp

Houses reporting and analytics across the platform — admin-facing stats today, with author and reader stats planned as the same pattern grows. Read-only aggregation lives here; it does not own the underlying data (transactions, books, library entries, etc.), it only reports on it.

---

[← Back to Server README](../readme.md)

---

## Overview

`statsApp` is organized by audience, mirroring the `booksApp` pattern:

| Folder | Audience | Status |
|--------|----------|--------|
| `views/admin_views.py` | Platform admins | ✅ Live |
| `views/author_views.py` | Authors (e.g. earnings, readership) | 🚧 Not built |
| `views/reader_views.py` | Readers (e.g. reading stats) | 🚧 Not built |

URLs follow the same split: `/api/stats/admin/`, with `/api/stats/author/` and `/api/stats/reader/` to be added later.

Models:
- `DailyActivity` — one row per user, activity type (`login`, `read`), platform and day, with an `occurrence_count` (`record_daily_activity()` in `utils.py`). Reading streaks are derived from the `read` rows (`get_reading_streak()`).
- `Event` — a raw event log, one row per action (`log_event()` in `utils.py`); see [Event log vocabulary](#event-log-vocabulary). For low-volume, one-off events — high-volume activity has its own tables below.
- `UserSession` — one row per visit per platform (`touch_session()`); see [Sessions](#sessions).
- `ReadEvent` — one row per chapter served (`log_read()`); see [Read events](#read-events).

All four are read-only in Django admin. The admin endpoints below query `currencyApp.Transaction`. A future analytics feature (site visit / ad-source tracking) is planned to live here as well.

---

## Logging helpers (`utils.py`)

| Helper | Called from | Writes |
|---|---|---|
| `record_daily_activity(user, type, platform)` | `/me/` (`login`), `chapter_read` (`read`) | `DailyActivity` |
| `touch_session(user, platform)` | `/me/`, `chapter_read` | `UserSession` |
| `log_read(user, chapter, platform, kind='open')` | `chapter_read` | `ReadEvent` |
| `log_event(user, event_type, platform, **metadata)` | see vocabulary below | `Event` |

All four run in their own savepoint and never raise — a failure is logged to the `django` log (`django.statsApp` logger) and the request carries on. The savepoint keeps a swallowed DB error from breaking a caller that's already inside `transaction.atomic()`. Platform comes from the `X-Client-Platform` header, which both clients add to every request through their global fetch wrappers (`utils/session.js` in Vite and Expo). A request without it is recorded as `unknown` — and for `touch_session` that would open a separate session, so new clients must send it.

### Sessions
- A session is a run of requests on one platform with no gap over `SESSION_IDLE_TIMEOUT` (30 min). A new `UserSession` row = one "login" — `/me/` itself fires many times per app open, so it isn't counted directly.
- An active session's `last_seen_at` is bumped at most once per `SESSION_TOUCH_INTERVAL` (60s), via a conditional UPDATE (no row lock).
- `started_at` supports peak times/days and DAU/WAU/MAU. `last_seen_at − started_at` is an approximate length: only `/me/` and `chapter_read` touch it, so time spent on one long chapter isn't counted.
- Two simultaneous first requests can create two sessions — rare and accepted rather than locking every call.

### Read events
- One `ReadEvent` (`kind='open'`) each time `chapter_read` serves content (free or unlocked). Nothing is logged for 402/403 responses.
- Expo caches each chapter for the reading session, so one row is one real open.
- `kind='complete'` is reserved for a future end-of-chapter signal from the client — no migration needed.
- Indexed on book/chapter + kind + time for author stats and drop-off; `user` and `chapter` are `SET_NULL` so totals survive deletions.

---

## Event log vocabulary

`Event.event_type` is a free string (see `models.Event`); types logged so far:

| event_type | Logged by | metadata |
|---|---|---|
| `referral_code_redeem` | `currencyApp` `redeem_referral_code` — every attempt | `code`, `success`, `error_code` on failure |
| `chapter_screenshot` | `booksApp` reader `chapters/<id>/screenshot/` — iOS screenshot while a chapter is open | `chapter_id`, `book_id`, `book_title` |

Review in Django admin → Events (filter by event type to spot repeat offenders).

---

## Endpoints

### Admin endpoints (`/api/stats/admin/`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | /api/stats/admin/transactions/ | [Search transaction log](#search-transaction-log) | Yes (admin) |
| GET | /api/stats/admin/transactions/totals/ | [Transaction totals by type](#transaction-totals-by-type) | Yes (admin) |

---

## Endpoint Details

### Search transaction log
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Query Parameters (all optional):
| Param | Type | Notes |
|-------|------|-------|
| `user_id` | int | Filter to one user |
| `transaction_type` | string | One of `Transaction.TRANSACTION_TYPES` |
| `currency_type` | string | `black_ink`, `gold_ink`, or `quills` |
| `date_from` | date (`YYYY-MM-DD`) | Used alone, filters to that single day |
| `date_to` | date (`YYYY-MM-DD`) | Used with `date_from`, filters an inclusive range |
| `page` | int | Standard DRF page number pagination |

#### Example:
```
GET /api/stats/admin/transactions/?transaction_type=admin_gift&date_from=2026-06-17
```
#### Success response 200:
```json
{
    "count": 1,
    "next": null,
    "previous": null,
    "results": [
        {
            "id": 42,
            "user_id": 1,
            "user_email": "melissa@beedev-services.com",
            "transaction_type": "admin_gift",
            "currency_type": "black_ink",
            "amount": 10,
            "balance_after": 18,
            "notes": "Testing gift endpoint (gifted by melissa@beedev-services.com)",
            "created_at": "2026-06-17T14:02:11Z"
        }
    ]
}
```
#### Error responses:
```json
403: {"detail": "Admin access required."}
```
#### Notes:
- Open to any admin account (checked via `hasattr(request.user, 'admin_profile')`), not restricted to super admin
- Paginated at 25 results per page using DRF's `PageNumberPagination` (no global default is configured in `settings.py`, so this is set explicitly in the view)
- Results are ordered newest-first, per `Transaction.Meta.ordering`
- All filters are combinable (e.g. `user_id` + `transaction_type` + date range together)

---

### Transaction totals by type
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Query Parameters (all optional):
| Param | Type | Notes |
|-------|------|-------|
| `date_from` | date (`YYYY-MM-DD`) | Used alone, totals for that single day |
| `date_to` | date (`YYYY-MM-DD`) | Used with `date_from`, totals over an inclusive range |

Omitting both returns all-time totals.

#### Example:
```
GET /api/stats/admin/transactions/totals/
```
#### Success response 200:
```json
{
    "daily_login": { "count": 142, "total_amount": 284 },
    "ad_reward": { "count": 0, "total_amount": 0 },
    "quill_purchase": { "count": 0, "total_amount": 0 },
    "chapter_unlock": { "count": 12, "total_amount": -340 },
    "author_payout": { "count": 0, "total_amount": 0 },
    "admin_adjustment": { "count": 2, "total_amount": 100 },
    "admin_gift": { "count": 1, "total_amount": 10 }
}
```
#### Error responses:
```json
403: {"detail": "Admin access required."}
```
#### Notes:
- Every `transaction_type` from `Transaction.TRANSACTION_TYPES` is always present in the response, with `count: 0, total_amount: 0` if no matching rows exist — the response shape never changes based on data
- `total_amount` is a sum of the signed `amount` field, so spend-type transactions (e.g. `chapter_unlock`) appear as negative totals — this is expected, not a bug
- Date filtering uses the same `date_from`/`date_to` rules as the transaction log endpoint above

---

## Parking Lot

> Things known to be missing or not yet decided — not blockers for current testing, but worth tracking.

- **Author stats** — not designed yet. Likely candidates: earnings over time, most-read chapters, follower counts.
- **Reader stats** — not designed yet. Likely candidates: books in library, chapters read, currency spent.
- **Rollups + retention** — dashboards should read nightly rollups (by hour/day/book), not the raw `ReadEvent`/`UserSession` tables. Raw-row retention is a client decision (recommended: 13 months raw, rollups kept). Not built.
- **Precise session length / chapter completion** — would need a client heartbeat or end-of-chapter call into `touch_session()` / `log_read(kind='complete')`.
- **Site analytics / ad attribution** — separate, larger feature (UTM tracking, landing page visits, signup source attribution) discussed with the client but deliberately deferred. Will likely require its own model(s) and a public (unauthenticated) tracking endpoint, in addition to admin-facing reporting views.
- **Serializer for transaction log** — currently built as a manual dict in the view rather than a DRF serializer. `currencyApp.serializers.TransactionSerializer` now exists and could replace it.

---

[← Back to Server README](../readme.md)