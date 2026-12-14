# NovelShelf — userApp

Handles all authentication, user profiles, and admin user management.

---

[← Back to Server README](../readme.md)

---

## Endpoints

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| | | | |
| GET | /api/public/authors/ | [Public authors list](#public-authors) | No |
| | | | |
| POST | /api/auth/register/ | [Create User](#register) | No |
| POST | /api/auth/login/ | [Login](#login) | No |
| GET | /api/auth/me/ | [User details](#me) | Yes |
| POST | /api/auth/logout/ | [Logout](#logout) | Yes |
| POST | /api/auth/refresh/ | [Refresh Token](#refresh) | Yes - refresh token in body |
| GET | /api/auth/verify-email/ | [Verify email address](#verify-email) | No |
| POST | /api/auth/resend-verification/ | [Resend verification email](#resend-verification) | Yes |
| POST | /api/auth/request-reactivation/ | [Request account reactivation](#request-reactivation) | No |
| POST | /api/auth/forgot-password/ | [Request password reset](#forgot-password) | No |
| POST | /api/auth/reset-password/ | [Reset password with token](#reset-password) | No |
| | | | |
| PATCH | /api/user/profile/update/ | [Update reader profile](#update-profile) | Yes |
| PATCH | /api/user/default-role/update/ | [Update default login role](#update-default-login-role) | Yes |
| PATCH | /api/user/reading-preferences/ | [Update reading preferences](#update-reading-preferences) | Yes |
| PATCH | /api/user/admin-profile/update/ | [Update admin profile](#update-admin-profile) | Yes |
| PATCH | /api/user/author-profile/update/ | [Update author profile](#update-author-profile-author-side) | Yes |
| PATCH | /api/user/moderator-profile/update/ | [Update moderator profile](#update-moderator-profile) | Yes |
| POST | /api/user/change-password/ | [Change password](#change-password) | Yes |
| POST | /api/user/change-email/ | [Change email](#change-email) | Yes |
| POST | /api/user/free-author/upgrade/ | [Upgrade to free author](#upgrade-to-free-author) | Yes |
| PATCH | /api/user/free-author-profile/update/ | [Update free author profile](#update-free-author-profile) | Yes |
| POST | /api/user/author-request/submit/ | [Submit author request](#submit-author-request) | Yes |
| GET | /api/user/author-request/my-requests/ | [Get my author requests](#get-my-author-requests) | Yes |
| POST | /api/user/delete-account/ | [Delete my account](#delete-my-account) | Yes |
| POST | /api/user/author-exit-request/ | [Author leave / delete request](#author-exit-request) | Yes |
| GET | /api/user/blocks/ | [Blocked authors list](#blocking-authors) | Yes |
| POST | /api/user/blocks/ | [Block an author](#blocking-authors) | Yes |
| DELETE | /api/user/blocks/<user_id>/ | [Unblock](#blocking-authors) | Yes |
| GET | /api/user/author-dashboard/ | [Author dashboard](#author-dashboard) | Yes |
| GET | /api/user/free-author-dashboard/ | [Free author dashboard](#free-author-dashboard) | Yes |
| | | | |
| POST | /api/admin/users/author-upgrade/ | [Upgrade user to author](#upgrade-to-author) | Yes |
| POST | /api/admin/users/admin-upgrade/ | [Upgrade user to admin](#upgrade-to-admin) | Yes |
| POST | /api/admin/users/moderator-upgrade/ | [Upgrade user to moderator](#upgrade-to-moderator) | Yes |
| PATCH | /api/admin/users/author-update/ | [Admin update author](#admin-author-profile-update) | Yes |
| POST | /api/admin/users/deactivate-user/ | [Deactivate user](#deactivate-user) | Yes |
| POST | /api/admin/users/reactivate-user/ | [Reactivate user](#reactivate-user) | Yes |
| GET | /api/admin/users/list/ | [List users](#list-users) | Yes |
| GET | /api/admin/users/author-requests/ | [List all author requests](#list-author-requests) | Yes |
| PATCH | /api/admin/users/author-request/update/ | [Update author request](#update-author-request) | Yes |
| POST | /api/admin/users/author-request/approve/ | [Approve author request](#approve-author-request) | Yes |
| POST | /api/admin/users/deactivate-author/ | [Deactivate author profile](#deactivate-author) | Yes |
| POST | /api/admin/users/reactivate-author/ | [Reactivate author profile](#reactivate-author) | Yes |
| PATCH | /api/admin/users/free-author/update/ | [Admin update free author](#admin-update-free-author) | Yes |
| POST | /api/admin/users/resend-verification/ | [Admin resend verification email](#admin-resend-verification) | Yes |
| POST | /api/admin/users/reactivate-and-verify/ | [Reactivate and send verification email](#reactivate-and-verify) | Yes |
| POST | /api/admin/users/delete-account/ | [Admin delete account](#admin-delete-account) | Yes |

### Follow endpoints (`/api/follow/`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | /api/follow/following/ | [My following list](#my-following) | Yes |
| POST | /api/follow/following/ | [Follow an author](#follow-author) | Yes |
| DELETE | /api/follow/following/<follow_id>/ | [Unfollow an author](#unfollow-author) | Yes |

> Follow endpoints live under their own `/api/follow/` prefix rather than `/api/user/` — note the different base path when wiring frontend calls.

---

## Endpoint Details

### Public authors
#### Headers:
```
None
```
#### Body:
```
None
```
#### Success response 200:
```json
{
    "count": 2,
    "authors": [
        {
            "author_type": "paid",
            "author_username": null,
            "display_name": "Lily Bee",
            "pen_name": "Lily Bee",
            "bio": null,
            "avatar_url": "/media/avatars/author/default.png",
            "tier": 2
        },
        {
            "author_type": "free",
            "author_username": "TestFreeAuthor",
            "display_name": "Free Pen Name",
            "pen_name": "Free Pen Name",
            "bio": "This is my free author bio",
            "avatar_url": "/media/avatars/free_author/default.png",
            "tier": "F2R"
        }
    ]
}
```
#### Query params (optional):
```
?=featured=true    show only featured authors: true
```
#### Notes:
- No auth required — public facing endpoint for Vite website
- Returns paid authors where `is_publicly_visible` is True and account is active
- Returns free authors where `is_publicly_visible` is True and account is active
- Free authors default to `is_publicly_visible = True` on upgrade — they can hide themselves via profile update
- `author_type` field indicates `paid` or `free`
- Free authors always show `tier: "F2R"`
- `display_name` logic:
  - If `show_real_name` is True and `first_name` exists → shows real name
  - If `show_real_name` is False → shows `pen_name`
  - If no `pen_name` → falls back to `author_username`
- Does not expose email, date of birth, contract link or any sensitive data
- TODO: will include book count per author when booksApp is built

---

### Register
#### Headers:
```
Content-Type    application/json
```
#### Body:
```json
{
    "email": "user@example.com",
    "password": "password123",
    "confirm_password": "password123",
    "date_of_birth": "1990-01-01"
}
```
#### Success response 201:
```json
{
    "user": {
        "id": 1,
        "email": "user@example.com",
        "date_of_birth": "1990-01-01",
        "default_login_role": "reader",
        "profile": {
            "username": null,
            "avatar_url": null,
            "bio": null,
            "created_at": "2026-04-08T12:00:00Z"
        },
        "wallet": {
            "quill_balance": 0,
            "gold_ink_balance": 0,
            "black_ink_balance": 0,
            "updated_at": "2026-04-08T12:00:00Z"
        },
        "admin_profile": null,
        "author_profile": null,
        "moderator_profile": null,
        "free_author_profile": null,
        "is_verified": false
    },
    "tokens": {
        "access": "eyJ...",
        "refresh": "eyJ..."
    }
}
```
#### Error response 400:
```json
{
    "email": ["user with this email already exists."],
    "confirm_password": ["Passwords do not match"]
}
```
#### Notes:
- Triggers `new_user_registered` notification to admins on successful registration

---

### Login
#### Headers:
```
Content-Type    application/json
```
#### Body:
```json
{
    "email": "user@example.com",
    "password": "password123"
}
```
#### Success response 200:
```json
{
    "user": {
        "id": 1,
        "email": "user@example.com",
        "date_of_birth": "1990-01-01",
        "default_login_role": "reader",
        "profile": {...},
        "wallet": {...},
        "admin_profile": null,
        "author_profile": null,
        "moderator_profile": null,
        "free_author_profile": null,
        "is_verified": true
    },
    "tokens": {
        "access": "eyJ...",
        "refresh": "eyJ..."
    }
}
```
#### Error Responses:
```json
400: {"error": "Email and password are required"}
401: {"error": "Invalid credentials"}
401: {"error": "Your account was deactivated because your email wasn't verified. Request reactivation and an admin will send you a new verification email.", "code": "unverified_deactivated"}
401: {"error": "Your account has been deactivated. Please contact support."}
```

---

### Logout
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body:
```json
{
    "refresh": "eyJ..."
}
```
#### Success response 200:
```json
{
    "message": "Successfully logged out"
}
```
#### Error Response 400:
```json
{
    "error": "Invalid token"
}
```

---

### Me
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Body:
```
None
```
#### Success response 200:
```json
{
    "id": 1,
    "email": "user@example.com",
    "date_of_birth": "1990-01-01",
    "date_joined": "2026-04-08T12:00:00Z",
    "default_login_role": "reader",
    "profile": {
        "username": null,
        "avatar_url": null,
        "bio": null,
        "created_at": "2026-04-08T12:00:00Z",
        "reading_theme": "dark",
        "reading_font_size": 18,
        "shelf_sort": "recent"
    },
    "wallet": {
        "quill_balance": 0,
        "gold_ink_balance": 0,
        "black_ink_balance": 0,
        "updated_at": "2026-04-08T12:00:00Z"
    },
    "admin_profile": null,
    "author_profile": null,
    "moderator_profile": null,
    "free_author_profile": null,
    "is_verified": true
}
```
#### Error response 401:
```json
{
    "detail": "Authentication credentials were not provided."
}
```
#### Notes:
- Triggers the daily login reward check on every call — see `currencyApp` README for details
- `following_count` is included on the full user object (not shown in the trimmed example above) and reflects live `UserFollowAuthor` count

---

### Refresh
#### Headers:
```
Content-Type    application/json
```
#### Body:
```json
{
    "refresh": "eyJ..."
}
```
#### Success response 200:
```json
{
    "access": "eyJ...",
    "refresh": "eyJ..."
}
```
#### Error response 401:
```json
{
    "detail": "Token is invalid or expired"
}
```
#### Notes:
- Refresh tokens rotate (`ROTATE_REFRESH_TOKENS` + `BLACKLIST_AFTER_ROTATION`): the `refresh` sent in is blacklisted and a new one is returned. Save it, or the next refresh returns 401.

---

### Verify email
#### Headers:
```
None
```
#### Query params:
```
token    the verification token from the email link
```
#### Body:
```
None
```
#### Success response 200:
```json
{
    "message": "Email verified successfully. You now have full access to NovelShelf."
}
```
#### Error responses:
```json
400: {"error": "Token is required"}
400: {"error": "Invalid or expired token"}
400: {"error": "Token has expired. Please request a new verification email."}
```
#### Notes:
- No auth required — user clicks link from email
- Token expires after 7 days (matches the email text and the 7-day grace period; `utils/token_utils.py`)
- Once used token cannot be used again
- Frontend should call this endpoint when user lands on /verify-email?token=xyz
- On success also pays out any pending referral reward (`apply_pending_referral_reward`) and daily login Black Ink held while unverified (`release_pending_login_rewards`)
- What unverified users can do: browse, add books to their shelf, follow authors. Reading chapters and earning/spending currency return 403 `verification_required` (see booksApp / currencyApp READMEs)

---

### Resend verification
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Body
```
None
```
#### Success response 200:
```json
{
    "message": "Verification email sent to user@example.com. Please check your inbox."
}
```
#### Error response 400:
```json
{
    "error": "Your email is already verified"
}
```
#### Notes:
- Auth required — user must be logged in
- Invalidates any existing unused tokens before sending new one
- New token expires after 7 days
- Use this endpoint for the resend button on the verification reminder page

---

### Request reactivation
For users deactivated by the nightly cron for not verifying their email (login returns 401 with `code: "unverified_deactivated"`). Public — the user can't log in.
#### Body:
```json
{
    "email": "user@example.com",
    "note": "optional, max 500 chars"
}
```
#### Success response 200 (always the same):
```json
{"message": "Thanks. If that account needs reactivating, an admin will review your request and send you a new verification email."}
```
#### Notes:
- Only acts when the account exists, is inactive and is unverified: saves the note to `User.reactivation_note` (latest note always kept), sets `User.reactivation_requested_at` and sends the `account_reactivation_requested` notification (bell + email to all admins/moderators, with the note)
- At most one admin notification per account per 24 hours; same response either way, so it can't be used to check whether an email has an account
- Admins handle it with [Reactivate and send verification email](#reactivate-and-verify); `GET /api/admin/users/list/?reactivation_requested=true` lists pending requests

---

### Forgot password
#### Headers:
```
Content-Type     application/json
```
#### Body:
```json
{
    "email": "user@example.com"
}
```
#### Success response 200:
```json
{
    "message": "If an account exists with that email you will receive a password reset link shortly."
}
```
#### Error responses:
```json
400: {"error": "Email is required"}
400: {"error": "Your email address is not verified. Please verify your email before resetting your password."}
500: {"error": "Failed to send reset email. Please try again."}
```
#### Notes:
- No auth required
- Same response whether email exists or not — prevents email enumeration
- Invalidates any existing unused reset tokens before sending new one
- Token expires after 24 hours
- User must have verified email before requesting reset

---

### Reset password
#### Headers:
```
Content-Type     application/json
```
#### Body:
```json
{
    "token": "eyJ...",
    "new_password": "newpassword123",
    "confirm_password": "newpassword123"
}
```
#### Success response 200:
```json
{
    "message": "Password reset successfully. Please log in with your new password."
}
```
#### Error responses:
```json
400: {"error": "Token, new password and confirm password are required"}
400: {"error": "Passwords do not match"}
400: {"error": "Password must be at least 8 characters"}
400: {"error": "Invalid or expired reset token"}
400: {"error": "Reset token has expired. Please request a new password reset."}
```
#### Notes:
- No auth required
- Token comes from the reset email link
- All existing tokens blacklisted on success
- User must log in again after reset
- Frontend extracts token from URL query param and sends in request body

---

### Update Profile
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     multipart/form-data
```
#### Body (form-data, all fields optional):
```
username         new username
bio              bio content
avatar_url       <image file>
```
#### Success response 200:
```json
{
    "message": "Profile updated successfully",
    "profile": {
        "username": "QueenBee",
        "avatar_url": "/media/avatars/reader/default.png",
        "bio": "I am the Owner",
        "created_at": "2026-04-08T16:29:47.299265-04:00"
    }
}
```
#### Error response 400:
```json
{
    "error": "Username already taken"
}
```
#### Notes:
- Uses PATCH not PUT — only send fields you want to change
- Body must be form-data not JSON to support image uploads
- Users can clear their bio by sending an empty string
- Form loads with values from `/me/`; on submit only include changed fields in the request body

---

### Update Admin Profile
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     multipart/form-data
```
#### Body (form-data, all fields optional):
```
admin_username    new username
avatar_url        <image file>
```
#### Success response 200:
```json
{
    "message": "Admin profile updated successfully",
    "admin_profile": {
        "admin_username": "QueenAdmin",
        "is_super_admin": true,
        "avatar_url": "/media/avatars/admin/default.png",
        "created_at": "2026-04-09T12:00:00Z"
    }
}
```
#### Error responses:
```json
403: {"error": "Admin profile not found"}
400: {"error": "Admin username already taken"}
```
#### Notes:
- Only users with an admin profile can access this endpoint
- `is_super_admin` cannot be updated through this endpoint
- Uses PATCH not PUT — only send fields you want to change
- Body must be form-data not JSON to support image uploads
- Pre-populate fields from `/me/` on form load, only send changed fields

---

### Update Author Profile (author side)
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     multipart/form-data
```
#### Body (form-data, all fields optional):
```
author_username    new username
pen_name           new pen name
bio                bio content
show_real_name     true/false
avatar_url         <image file>
```
#### Success response 200:
```json
{
    "message": "Author profile updated successfully",
    "author_profile": {
        "author_username": null,
        "pen_name": "Lily Bee",
        "first_name": "Melissa",
        "last_name": "Payne",
        "show_real_name": false,
        "is_publicly_visible": true,
        "bio": null,
        "tier": 2,
        "contract_link": "https://drive.google.com/drive/folders/example",
        "avatar_url": "/media/avatars/author/default.png",
        "created_at": "2026-04-10T12:34:12.171145-04:00"
    }
}
```
#### Error responses:
```json
403: {"error": "Author profile not found"}
400: {"error": "Author username already taken"}
```
#### Notes:
- Only users with an author profile can access this endpoint
- `tier`, `contract_link`, `first_name`, `last_name` and `is_publicly_visible` cannot be updated through this endpoint — admin only
- Uses PATCH not PUT — only send fields you want to change
- Body must be form-data not JSON to support image uploads
- Pre-populate fields from `/me/` on form load, only send changed fields
- `show_real_name` can be toggled by author or admin
- `first_name` and `last_name` are admin only — silently ignored if sent from author side

---

### Update Moderator Profile
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     multipart/form-data
```
#### Body (form-data, all fields optional):
```
mod_username    new username
avatar_url      <image file>
```
#### Success response 200:
```json
{
    "message": "Moderator profile updated successfully",
    "moderator_profile": {
        "mod_username": "TestModerator",
        "avatar_url": "/media/avatars/moderator/default.png",
        "assigned_by": 1,
        "created_at": "2026-04-09T12:00:00Z"
    }
}
```
#### Error responses:
```json
403: {"error": "Moderator profile not found"}
400: {"error": "Moderator username already taken"}
```
#### Notes:
- Only users with a moderator profile can access this endpoint
- Uses PATCH not PUT — only send fields you want to change
- Body must be form-data not JSON to support image uploads
- Pre-populate fields from `/me/` on form load, only send changed fields

---

### Update Default Login Role
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body:
```json
{
    "default_login_role": "author"
}
```
#### Success response 200:
```json
{
    "message": "Default login role updated to author",
    "default_login_role": "author"
}
```
#### Error responses:
```json
400: {"error": "default_login_role is required"}
400: {"error": "Invalid role. Must be one of: reader, author, moderator, admin"}
403: {"error": "You do not have an author profile"}
403: {"error": "You do not have a moderator profile"}
403: {"error": "You do not have an admin profile"}
403: {"error": "You do not have a free author profile"}
```
#### Notes:
- User can only set a role they actually have a profile for
- Setting to reader is always allowed since every user is a reader
- Once set the login gate will be skipped and user will be routed directly to this role on login
- User can always change back to reader or any other role they have
- Valid roles: reader, free_author, author, moderator, admin

---

### Update reading preferences
`PATCH /api/user/reading-preferences/`
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body (all optional — send only what changed):
```json
{
    "reading_theme": "dark",
    "reading_font_size": 18,
    "shelf_sort": "recent"
}
```
#### Success response 200:
```json
{
    "reading_theme": "dark",
    "reading_font_size": 18,
    "shelf_sort": "recent"
}
```
#### Error response 400:
```json
{"shelf_sort": ["Invalid shelf sort."]}
```
#### Notes:
- Stored on `UserProfile` and returned in the `profile` object of `/me/`, so the settings follow the reader across devices
- `reading_theme`: light, dark (default), sepia, amoled
- `reading_font_size`: 12–32 (default 18)
- `shelf_sort` — the app's default shelf order: `recent` (default, last read then added), `read_old` (least recently read), `added_new`, `added_old`, `az`, `za` (by title). The shelf's own sort button is a one-off and doesn't call this

---

### Change password
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body:
```json
{
    "current_password": "currentpassword",
    "new_password": "newpassword123",
    "confirm_password": "newpassword123"
}
```
#### Success response 200:
```json
{
    "message": "Password changed successfully. Please log in again."
}
```
#### Error responses:
```json
400: {"error": "Current password, new password and confirm password are required"}
400: {"error": "Current password is incorrect"}
400: {"error": "New passwords do not match"}
400: {"error": "New password must be at least 8 characters"}
400: {"error": "New password must be different from current password"}
```
#### Notes:
- All existing tokens are blacklisted on success
- User must log in again after changing password

---

### Change email
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body:
```json
{
    "new_email": "newemail@example.com",
    "password": "yourpassword"
}
```
#### Success response 200:
```json
{
    "message": "Email changed successfully. Please verify your new email address at newemail@example.com. You have been logged out."
}
```
#### Error responses:
```json
400: {"error": "New email and password are required"}
400: {"error": "Password is incorrect"}
400: {"error": "New email must be different from current email"}
400: {"error": "Email already in use"}
```
#### Notes:
- Password confirmation required for security
- `is_verified` resets to False on email change
- Verification email sent to new address automatically
- All existing tokens blacklisted on success
- User must log in again and verify new email
- Grace period resets to 7 days from change date

#### Planned security enhancement:
- On email change a notification email will be sent to the old address with an option to cancel/revert the change in case of unauthorized access

---

### Upgrade to free author
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Body:
```
None
```
#### Success response 201:
```json
{
    "message": "You have been upgraded to free author successfully",
    "is_also_paid_author": false,
    "free_author_profile": {
        "author_username": null,
        "pen_name": null,
        "first_name": null,
        "last_name": null,
        "show_real_name": false,
        "is_publicly_visible": false,
        "is_active": true,
        "bio": null,
        "avatar_url": "/media/avatars/free_author/default.png",
        "created_at": "2026-04-21T12:00:00Z"
    }
}
```
#### Error responses:
```json
403: {"error": "Please verify your email before upgrading to a free author"}
400: {"error": "You already have a free author profile"}
```
#### Notes:
- Email must be verified before upgrading
- Any verified reader can upgrade themselves — no admin approval needed
- `default_login_role` is set to `free_author` unless user already has a paid author profile
- `is_also_paid_author` flag in response tells frontend which confirmation message to show
- Frontend should show confirmation dialog before calling this endpoint:
  - Reader: "As a free author your books will always be free to read. Are you sure?"
  - Paid author: "You already have a paid author profile. Adding a free author profile means two separate author identities. Are you sure?"
- Free author books are always free to read — no currency unlock required
- Triggers `free_author_upgrade` notification to admins on successful upgrade

---

### Update free author profile
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     multipart/form-data
```
#### Body (form-data, all fields optional):
```
author_username    new username
avatar_url         <image file>
```
#### Success response 200:
```json
{
    "message": "Free author profile updated successfully",
    "free_author_profile": {
        "author_username": "TestFreeAuthor",
        "pen_name": "Free Pen Name",
        "first_name": null,
        "last_name": null,
        "show_real_name": false,
        "is_publicly_visible": false,
        "is_active": true,
        "bio": "This is my free author bio",
        "avatar_url": "/media/avatars/free_author/default.png",
        "created_at": "2026-04-21T12:00:00Z"
    }
}
```
#### Error responses:
```json
403: {"error": "Free author profile not found"}
400: {"error": "Author username already taken"}
```
#### Notes:
- Only users with a free author profile can access this endpoint
- Unlike paid author profile, free authors can update their own first and last name
- `show_real_name` can be toggled by the free author
- `is_publicly_visible` and `is_active` are admin only — silently ignored if sent
- Uses PATCH not PUT — only send fields you want to change
- Body must be form-data not JSON to support image uploads
- Pre-populate fields from `/me/` on form load, only send changed fields

---

### Submit author request
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body:
```json
{
    "request_type": "new_author",
    "bio": "I am a passionate writer",
    "genre_interest": "Romance/Romantasy",
    "writing_sample_link": "https://example.com/mywriting"
}
```
#### Success response 201:
```json
{
    "message": "Your request has been submitted successfully. We will be in touch.",
    "request": {
        "id": 1,
        "request_type": "new_author",
        "status": "pending",
        "bio": "I am a passionate writer",
        "genre_interest": "Romance/Romantasy",
        "writing_sample_link": "https://example.com/mywriting",
        "reader_notes": null,
        "created_at": "2026-04-21T12:00:00Z",
        "updated_at": "2026-04-21T12:00:00Z"
    }
}
```
#### Error responses:
```json
403: {"error": "Please verify your email before submitting an author request"}
400: {"error": "request_type is required"}
400: {"error": "Invalid request type. Must be one of: new_author, new_genre, tier_review, contract_addendum, leave_platform, rejoin_platform"}
400: {"error": "You already have a paid author profile. Use author_change request types instead."}
400: {"error": "You must be a paid author to submit this type of request"}
400: {"error": "You don't have an author profile to rejoin."}
400: {"error": "Please choose which author profile you want back: paid, free or both."}
400: {"error": "You already have an active request. Please wait for it to be resolved before submitting a new one."}
```
#### Notes:
- Email must be verified before submitting
- `new_author` request type is for readers and free authors only
- `rejoin_platform` is for paid or free authors who left (profile `is_active=False`). Optional `author_type` (`paid`, `free`, `both`) is required only when both profiles are switched off; otherwise it's set automatically. Stored on the request. Needs admin approval for paid and free authors. Vite shows a "Rejoin as an Author" card on the dashboard for these users (`RejoinAuthorRequest.jsx`)
- All other request types are for paid authors only
- Leaving and deleting go through [author exit request](#author-exit-request), not this endpoint
- Only one active request allowed at a time — pending or in_progress
- `bio`, `genre_interest` and `writing_sample_link` are all optional
- `writing_sample_link` should be a URL to external writing samples
- Triggers `new_author_request` notification to admins on successful submission

---

### Get my author requests
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Body:
```
None
```
#### Success response 200:
```json
{
    "count": 1,
    "requests": [
        {
            "id": 1,
            "request_type": "new_author",
            "status": "pending",
            "bio": "I am a passionate writer",
            "genre_interest": "Romance/Romantasy",
            "writing_sample_link": "https://example.com/mywriting",
            "reader_notes": null,
            "created_at": "2026-04-22T14:00:55.174230-04:00",
            "updated_at": "2026-04-22T14:00:55.174257-04:00"
        }
    ]
}
```
#### Notes:
- Returns all requests for the logged in user ordered by most recent first
- `reader_notes` is populated by admin — visible to the user
- `admin_notes` and `contact_attempted` are not returned — admin only
- Status values: pending, in_progress, approved, not_at_this_time, cleared
- `not_at_this_time` and `cleared` statuses mean the request is closed and a new one can be submitted

---

### Delete my account
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body:
```json
{"password": "password123"}
```
#### Success response 200:
```json
{"message": "Your account has been deleted."}
```
#### Error responses:
```json
400: {"error": "Incorrect password."}
403: {"error": "Super admin accounts can't be deleted. Another super admin must be assigned first."}
400: {"error": "<why author accounts can't be deleted instantly>", "author_request_required": true}
```
#### Notes:
- Required by Apple (5.1.1(v)). Available in Expo Settings and Vite Update Profile (`DeleteAccountSection`)
- Readers, admins and moderators: instant. Super admins: refused. Authors (paid or free): refused with `author_request_required` -- they use [author exit request](#author-exit-request)
- Deletion anonymizes rather than deleting the row (`account_deletion.anonymize_user`), because `Transaction` and `QuillPurchase` cascade from `User` and are needed for payouts/accounting:
  - Email/username become `deleted-<id>@deleted.invalid` / `deleted-<id>`; names, DOB, bio, avatar cleared; admin/mod usernames set to the placeholder
  - Author profiles: real names cleared, `is_active`/`is_publicly_visible` False, pen name kept; their visible books are hidden with `hidden_reason='author_left'` (owners keep unlocked chapters)
  - Deleted: shelf (`UserBook`), reading progress, follows, their own blocks (`UserBlock` as blocker), `DailyActivity`, `DailyLoginReward`, push tokens, notifications, verification/reset/handoff tokens
  - Wallet zeroed; account inactive, not staff/superuser, unusable password, all outstanding tokens blacklisted
  - Kept: transactions, purchases, reviews and comments (no longer show their name)
- Sends a confirmation email to the original address before anonymizing

---

### Blocking authors
Readers block authors from the Expo app (Apple guideline 1.2 / Google UGC policy). Blocks are user-level (`UserBlock`: `blocker`, `blocked`, unique pair), so blocking covers both of an author's profiles and, later, their comments.

- `GET /api/user/blocks/` → `{"blocked": [{"user_id", "names": [pen names], "blocked_at"}]}` (Settings → Blocked Authors)
- `POST /api/user/blocks/` — `{"user_id": 12}` or `{"author_username": "pen"}`. Blocks the account and unfollows both profiles. 400 for yourself or a non-author, 404 if not found. The author isn't told.
- `DELETE /api/user/blocks/<user_id>/` → 204. Doesn't re-follow.

Effect (`userApp/blocking.py`): for **logged-in** requests, the blocked user's books and author profiles are left out of the library list/search, featured, author lists (booksApp + `public/authors/`). The public author detail returns `is_blocked: true` with no bio/books, plus `user_id` for blocking. Books already on the blocker's shelf stay readable. Vite's library doesn't send auth, so it's unaffected (app-only for now). Account deletion removes the deleted user's own blocks. Also in Django admin (User blocks).

---

### Author exit request
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body:
```json
{
    "password": "password123",
    "request_type": "leave_platform",
    "author_type": "paid",
    "note": "optional, max 1000 chars"
}
```
#### Success response 201:
```json
{"message": "Your request to stop being an author has been sent. ...", "request": {...}}
```
#### Error responses:
```json
400: {"error": "Incorrect password."}
400: {"error": "request_type must be leave_platform or delete_account"}
400: {"error": "Only authors can submit this request."}
400: {"error": "Please choose which author profile you are leaving: paid, free or both."}
400: {"error": "You already have this request open. We will be in touch."}
```
#### Notes:
- Password-confirmed. Paid and free authors follow the same rules
- `leave_platform`: stop being an author, keep the reader account. `author_type` is required only when the user has both profiles
- `delete_account`: delete the whole account once the author business is wrapped up. No `author_type`
- Creates an `AuthorRequest` (note stored in `bio`) and sends `new_author_request` to admins. Nothing changes until an admin [approves](#approve-author-request) it

---

### Author dashboard
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Body:
```
None
```
#### Success response 200:
```json
{
    "author_profile": {
        "author_username": null,
        "pen_name": "Lily Bee",
        "first_name": "Melissa",
        "last_name": "Payne",
        "show_real_name": false,
        "is_publicly_visible": true,
        "is_active": true,
        "is_featured": false,
        "bio": null,
        "tier": 2,
        "contract_link": "https://drive.google.com/drive/folders/example",
        "avatar_url": "/media/avatars/author/default.png",
        "created_at": "2026-04-10T12:34:12.171145-04:00",
        "follower_count": 5
    }
}
```
#### Error response 403:
```json
{
    "error": "Author profile not found"
}
```
#### Notes:
- Only users with a paid author profile can access this endpoint
- `follower_count` is private — only visible to the author themselves
- TODO: will include book stats and analytics when booksApp is built

---

### Free author dashboard
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Body:
```
None
```
#### Success response 200:
```json
{
    "free_author_profile": {
        "author_username": "TestFreeAuthor",
        "pen_name": "Free Pen Name",
        "first_name": null,
        "last_name": null,
        "show_real_name": false,
        "is_publicly_visible": true,
        "is_active": true,
        "is_featured": false,
        "bio": "This is my free author bio",
        "avatar_url": "/media/avatars/free_author/default.png",
        "created_at": "2026-04-21T12:00:00Z",
        "follower_count": 3
    }
}
```
#### Error response 403:
```json
{
    "error": "Free author profile not found"
}
```
#### Notes:
- Only users with a free author profile can access this endpoint
- `follower_count` is private — only visible to the author themselves
- TODO: will include book stats and analytics when booksApp is built

---

### My following
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Body:
```
None
```
#### Success response 200:
```json
[
    {
        "follow_id": 1,
        "profile_type": "author",
        "profile_id": 3,
        "author_username": "janedoe",
        "pen_name": "Jane Doe",
        "avatar_url": "/media/avatars/author/default.png",
        "bio": "Author bio here",
        "is_featured": false,
        "followed_at": "2026-06-08T12:00:00Z"
    },
    {
        "follow_id": 2,
        "profile_type": "free_author",
        "profile_id": 7,
        "author_username": "TestFreeAuthor",
        "pen_name": "Free Pen Name",
        "avatar_url": "/media/avatars/free_author/default.png",
        "bio": "This is my free author bio",
        "is_featured": false,
        "followed_at": "2026-06-08T13:00:00Z"
    }
]
```
#### Notes:
- Returns both paid and free authors in one list, distinguished by `profile_type`
- Ordered by most recently followed first

---

### Follow author
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body (exactly one of):
```json
{ "author_profile_id": 3 }
```
```json
{ "free_author_profile_id": 7 }
```
#### Success response 201 (newly followed) or 200 (already following):
```json
{
    "follow_id": 1,
    "profile_type": "author",
    "profile_id": 3,
    "author_username": "janedoe",
    "pen_name": "Jane Doe",
    "avatar_url": "/media/avatars/author/default.png",
    "bio": "Author bio here",
    "is_featured": false,
    "followed_at": "2026-06-08T12:00:00Z"
}
```
#### Error responses:
```json
400: {"detail": "Provide either author_profile_id or free_author_profile_id."}
400: {"detail": "Provide only one of author_profile_id or free_author_profile_id."}
404: Author not found, not publicly visible, or not active
```
#### Notes:
- `profile_id` comes from the `author` block on `booksApp` book list/detail responses — not the user id
- Author must be `is_publicly_visible` and `is_active`
- Following an already-followed author returns 200 with the existing follow record, not an error
- `following_count` on `/me/` increments on success

---

### Unfollow author
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Body:
```
None
```
#### Success response 204:
```
No content
```
#### Notes:
- `follow_id` is the id from the follow list or follow response — not the author profile id
- `following_count` on `/me/` decrements on success

---

### Upgrade to Author
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body:
```json
{
    "user_id": 3,
    "first_name": "Test",
    "last_name": "Author",
    "show_real_name": false
}
```
#### Success response 201:
```json
{
    "message": "user@example.com has been upgraded to author successfully",
    "author_profile": {
        "author_username": null,
        "pen_name": null,
        "first_name": "Test",
        "last_name": "Author",
        "show_real_name": false,
        "is_publicly_visible": false,
        "bio": null,
        "tier": 1,
        "contract_link": null,
        "avatar_url": "/media/avatars/author/default.png",
        "created_at": "2026-04-09T12:00:00Z"
    }
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "user_id is required"}
400: {"error": "User is already an author"}
404: {"error": "User not found"}
```
#### Notes:
- Admin access required
- Author profile is created with tier 1 by default
- `is_publicly_visible` defaults to `false` — admin must explicitly make author public
- Author will need to set their own username and pen name via the author profile update endpoint
- Contract link is set by admin separately via the author management endpoint
- `first_name` and `last_name` are optional at upgrade time — can be set later via admin author update endpoint
- `show_real_name` defaults to false — author or admin can toggle

---

### Admin Author Profile Update
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body (all fields optional except user_id):
```json
{
    "user_id": 2,
    "tier": 2,
    "contract_link": "https://drive.google.com/drive/folders/example",
    "first_name": "Melissa",
    "last_name": "Payne",
    "show_real_name": false,
    "is_publicly_visible": true
}
```
#### Success response 200:
```json
{
    "message": "user@example.com author profile updated successfully",
    "author_profile": {
        "author_username": null,
        "pen_name": "Lily Bee",
        "first_name": "Melissa",
        "last_name": "Payne",
        "show_real_name": false,
        "is_publicly_visible": true,
        "bio": null,
        "tier": 2,
        "contract_link": "https://drive.google.com/drive/folders/example",
        "avatar_url": "/media/avatars/author/default.png",
        "created_at": "2026-04-10T12:34:12.171145-04:00"
    }
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "user_id is required"}
400: {"error": "Tier must be between 1 and 5"}
400: {"error": "Tier must be a number"}
404: {"error": "User not found"}
404: {"error": "User does not have an author profile"}
```
#### Notes:
- Admin access required
- Tier must be between 1 and 5
- Contract link should be a Google Drive folder URL
- `first_name` and `last_name` are admin only
- `is_publicly_visible` controls whether author appears on public authors page
- Author updates their own username, pen name, bio, show_real_name and avatar via the author profile update endpoint
- `is_featured` can be set to feature the author on the platform — payment handled offline

---

### Upgrade to Admin
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body:
```json
{
    "user_id": 2
}
```
#### Success response 201:
```json
{
    "message": "user@example.com has been upgraded to admin successfully",
    "admin_profile": {
        "admin_username": "user@example.com",
        "is_super_admin": false,
        "avatar_url": "/media/avatars/admin/default.png",
        "created_at": "2026-04-09T12:00:00Z"
    }
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "user_id is required"}
400: {"error": "User is already an admin"}
404: {"error": "User not found"}
```
#### Notes:
- Any is_staff user can upgrade others to admin
- Upgraded admin gets `is_staff` set to `True` automatically
- `admin_username` defaults to the user's email — can be updated via admin profile update endpoint
- `is_super_admin` is always `False` for upgraded admins — superadmin is set internally only

---

### Upgrade to Moderator
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body:
```json
{
    "user_id": 5
}
```
#### Success response 201:
```json
{
    "message": "user@example.com has been upgraded to moderator successfully",
    "moderator_profile": {
        "mod_username": null,
        "avatar_url": "/media/avatars/moderator/default.png",
        "assigned_by": 1,
        "created_at": "2026-04-09T12:00:00Z"
    }
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "user_id is required"}
400: {"error": "User is already a moderator"}
404: {"error": "User not found"}
```
#### Notes:
- Any is_staff user can upgrade others to moderator
- `assigned_by` is automatically set to the admin performing the upgrade
- `mod_username` defaults to null — moderator sets it via moderator profile update endpoint

---

### Deactivate User
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body:
```json
{
    "user_id": 2
}
```
#### Success response 200:
```json
{
    "message": "user@example.com has been deactivated successfully"
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "user_id is required"}
400: {"error": "You cannot deactivate your own account"}
404: {"error": "User not found"}
```
#### Notes:
- Any is_staff user can deactivate users
- Deactivated users cannot log in and existing tokens stop working
- All user data is preserved — use reactivate to restore access
- Cannot deactivate your own account

---

### Reactivate User
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body:
```json
{
    "user_id": 2
}
```
#### Success response 200:
```json
{
    "message": "user@example.com has been reactivated successfully"
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "user_id is required"}
404: {"error": "User not found"}
```
#### Notes:
- Any is_staff user can reactivate users
- Restores full account access immediately
- Future enhancement: will trigger a mandatory password reset email on reactivation

---

### List users
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Body:
```
None
```
#### Query params (all optional):
```
role         filter by role: reader, author, free_author, any_author, admin, moderator
is_active    filter by active status: true, false
search       case-insensitive match on email
is_verified  filter by email verification: true, false
reactivation_requested   true = only users with a pending reactivation request
order        newest (default), oldest, az, za — date_joined for newest/oldest, email for az/za
page_size    10, 25, 50, or 100 — anything else falls back to 20
page         page number, defaults to 1
```
#### Success response 200:
```json
{
    "count": 10,
    "page": 1,
    "page_size": 20,
    "total_pages": 1,
    "next": null,
    "previous": null,
    "results": [
        {
            "id": 1,
            "email": "user@example.com",
            "date_of_birth": "1990-01-01",
            "date_joined": "2026-04-22T18:00:55.174230Z",
            "default_login_role": "reader",
            "profile": {...},
            "wallet": {...},
            "admin_profile": null,
            "author_profile": null,
            "moderator_profile": null,
            "free_author_profile": null,
            "is_verified": true
        }
    ]
}
```
#### Error response 403:
```json
{
    "error": "You do not have permission to perform this action"
}
```
#### Notes:
- Admin access required
- Returns all users by default — use query params to filter
- `role=reader` returns users with no author, free author, admin or moderator profile
- `role=author` returns paid authors only
- `role=free_author` returns free authors only
- `role=any_author` returns both paid and free authors
- `is_active=false` returns deactivated users
- Sorting and pagination come from `utils/admin_list.py` (`admin_order`, `admin_paginate`), shared with the author request and admin book lists. `id` is a tie-breaker so rows can't shift between pages
- `search` runs across all users, not just the current page

---

### List author requests
#### Headers:
```
Authorization    Bearer <access_token>
```
#### Body:
```
None
```
#### Query params (all optional):
```
status              filter by status: pending, in_progress, approved, not_at_this_time, cleared
request_type        filter by type: new_author, new_genre, tier_review, contract_addendum, leave_platform, rejoin_platform
contact_attempted   filter by contact status: true, false
order               newest (default), oldest, az, za — created_at for newest/oldest, user email for az/za
page_size           10, 25, 50, or 100 — anything else falls back to 20
page                page number, defaults to 1
```
#### Success response 200:
```json
{
    "count": 1,
    "page": 1,
    "page_size": 20,
    "total_pages": 1,
    "next": null,
    "previous": null,
    "results": [
        {
            "id": 1,
            "user": 5,
            "request_type": "new_author",
            "status": "pending",
            "bio": "I am a passionate writer",
            "genre_interest": "Romance/Romantasy",
            "writing_sample_link": "https://example.com/mywriting",
            "admin_notes": null,
            "reader_notes": null,
            "contact_attempted": false,
            "created_at": "2026-04-22T14:00:55.174230-04:00",
            "updated_at": "2026-04-22T14:00:55.174257-04:00"
        }
    ]
}
```
#### Error response 403:
```json
{"error": "You do not have permission to perform this action"}
```
#### Notes:
- Admin access required
- Returns full request details including admin_notes and contact_attempted
- Results paginated at 20 per page
- Use status=pending to find new requests needing attention

---

### Update author request
#### Headers:
```
Authorization    Bearer <access_token>
Content-Type     application/json
```
#### Body (all fields optional except request_id):
```json
{
    "request_id": 1,
    "status": "in_progress",
    "admin_notes": "Contacted via email, waiting for response",
    "reader_notes": "We have received your request and will be in touch shortly",
    "contact_attempted": true
}
```
#### Success response 200:
```json
{
    "message": "Request updated successfully",
    "request": {
        "id": 1,
        "user": 5,
        "request_type": "new_author",
        "status": "in_progress",
        "bio": "I am a passionate writer",
        "genre_interest": "Romance/Romantasy",
        "writing_sample_link": "https://example.com/mywriting",
        "admin_notes": "Contacted via email, waiting for response",
        "reader_notes": "We have received your request and will be in touch shortly",
        "contact_attempted": true,
        "created_at": "2026-04-22T14:00:55.174230-04:00",
        "updated_at": "2026-04-22T14:12:30.308735-04:00"
    }
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "request_id is required"}
400: {"error": "Invalid status. Must be one of: pending, in_progress, not_at_this_time, cleared"}
400: {"error": "Use the approve-author-request endpoint to approve requests"}
404: {"error": "Request not found"}
```
#### Notes:
- Admin access required
- Cannot set status to approved through this endpoint — use approve-author-request instead
- `reader_notes` are visible to the user — use for communication about their request
- `admin_notes` are internal only — never shown to the user
- `contact_attempted` should be set to true once admin has reached out to the user
- Triggers `author_request_status_change` notification to user when status changes

---

### Approve author request
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body:
```json
{
    "request_id": 1,
    "first_name": "Test",
    "last_name": "Author"
}
```
#### Success response 200:
```json
{
    "message": "user@example.com request has been approved successfully",
    "request": {
        "id": 1,
        "user": 5,
        "request_type": "new_author",
        "status": "approved",
        "bio": "I am a passionate writer",
        "genre_interest": "Romance/Romantasy",
        "writing_sample_link": "https://example.com/mywriting",
        "admin_notes": "Contacted via email, waiting for response",
        "reader_notes": "We have received your request and will be in touch shortly",
        "contact_attempted": true,
        "created_at": "2026-04-22T14:00:55.174230-04:00",
        "updated_at": "2026-04-22T14:12:30.308735-04:00"
    }
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "request_id is required"}
400: {"error": "This request has already been approved"}
400: {"error": "User already has a paid author profile"}
400: {"error": "first_name and last_name are required to approve a new author request"}
404: {"error": "Request not found"}
```
#### Notes:
- Admin access required
- `first_name` and `last_name` required only for `new_author` request type
- Automatically creates `AuthorProfile` for `new_author` requests
- `leave_platform` / `rejoin_platform` apply to the profiles in the request's `author_type` (`paid`, `free`, `both`; null on older requests = every author profile)
- `leave_platform` approval sets the profiles' `is_active` and `is_publicly_visible` to False, resets `default_login_role` to reader if it pointed at a left role, and hides their visible books with `hidden_reason='author_left'`. Books already hidden by an admin keep `hidden_reason='admin'`. Readers who own the books keep free and unlocked chapters; no new unlocks
- `rejoin_platform` approval switches the profiles back on and shows only their `author_left` books again
- `delete_account` approval emails the user, then anonymizes the account (see [delete my account](#delete-my-account)), including hiding their books. Super admins are refused
- Switched-off author profiles lose author access (`userApp/author_access.py`) and their roles are hidden in Vite/Expo role switchers
- Approval email sent to user automatically on approval
- Email subject and message vary based on request type; the rejoin email names the profile type (paid, free or both)
- For other request types (new_genre, tier_review etc.) admin handles changes manually after approval

---

### Deactivate author
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body:
```json
{
    "user_id": 2
}
```
#### Success response 200:
```json
{
    "message": "user@example.com author profile has been deactivated. All books will be hidden from new readers."
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "user_id is required"}
400: {"error": "Author is already deactivated"}
404: {"error": "User not found"}
404: {"error": "User does not have a paid author profile"}
```
#### Notes:
- Admin access required
- Sets `author_profile.is_active` and `is_publicly_visible` to False
- Reader account remains active — user can still log in as a reader
- Confirmation email sent to author automatically
- TODO: will also hide all author books when booksApp is built
- Triggers `author_deactivated` notification to user and admins

---

### Reactivate author
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body:
```json
{
    "user_id": 2
}
```
#### Success response 200:
```json
{
    "message": "user@example.com author profile has been reactivated. Books visibility must be manually updated."
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "user_id is required"}
400: {"error": "Author is already active"}
404: {"error": "User not found"}
404: {"error": "User does not have a paid author profile"}
```
#### Notes:
- Admin access required
- Sets `author_profile.is_active` to True
- `is_publicly_visible` remains False — admin manually sets when ready
- Books remain hidden — admin manually unhides per book as agreed in contract
- Confirmation email sent to author automatically
- TODO: book visibility handling will be added when booksApp is built
- Triggers `author_reactivated` notification to user and admins

---

### Admin update free author
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body (all fields optional except user_id):
```json
{
    "user_id": 2,
    "is_featured": true,
    "is_publicly_visible": true,
    "is_active": true
}
```
#### Success response 200:
```json
{
    "message": "user@example.com free author profile updated successfully",
    "free_author_profile": {
        "author_username": "TestFreeAuthor",
        "pen_name": "Free Pen Name",
        "first_name": null,
        "last_name": null,
        "show_real_name": false,
        "is_publicly_visible": true,
        "is_active": true,
        "is_featured": true,
        "bio": "This is my free author bio",
        "avatar_url": "/media/avatars/free_author/default.png",
        "created_at": "2026-04-21T12:00:00Z"
    }
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "user_id is required"}
404: {"error": "User not found"}
404: {"error": "User does not have a free author profile"}
```
#### Notes:
- Admin access required
- Only manages is_featured, is_publicly_visible and is_active
- Free author manages their own username, pen name, bio and avatar
- is_featured used for featuring authors on the platform — payment handled offline
- is_active=False hides the free author from public listing
- TODO: is_active=False will also hide their books when booksApp is built

---

### Admin resend verification
#### Headers:
```
Content-Type      application/json
Authorization     Bearer <access_token>
```
#### Body:
```json
{
    "user_id": 2
}
```
#### Success response 200:
```json
{
    "message": "Verification email sent to user@example.com"
}
```
#### Error responses:
```json
403: {"error": "You do not have permission to perform this action"}
400: {"error": "user_id is required"}
400: {"error": "User email is already verified"}
404: {"error": "User not found"}
```
#### Notes:
- Admin access required
- Invalidates any existing unused verification tokens before sending new one
- New token expires after 7 days
- Use when a user reports not receiving their verification email or token has expired

---

### Reactivate and send verification email
`POST /api/admin/users/reactivate-and-verify/` — admin only.
#### Body:
```json
{"user_id": 5}
```
#### Success response 200:
```json
{"message": "user@example.com reactivated and a new verification email was sent.", "user": {...}}
```
#### Error responses:
```json
400: {"error": "user_id is required"}
400: {"error": "User email is already verified -- use Reactivate instead"}
403: {"error": "You do not have permission to perform this action"}
404: {"error": "User not found"}
```
#### Notes:
- For users deactivated for not verifying (usually from a [reactivation request](#request-reactivation))
- Sets `is_active=True`, restarts the 7-day `verification_grace_ends` (otherwise the nightly cron would deactivate them again), clears `reactivation_requested_at` and `reactivation_note`, invalidates old verification tokens and sends a new verification email

---

### Admin delete account
`POST /api/admin/users/delete-account/` — admin only. Delete button in Vite User Management.
#### Body:
```json
{"user_id": 5}
```
#### Success response 200:
```json
{"message": "user@example.com has been deleted (anonymized)."}
```
#### Error responses:
```json
400: {"error": "user_id is required"}
400: {"error": "Use Delete account in your own settings instead."}
403: {"error": "Super admin accounts can't be deleted."}
403: {"error": "You do not have permission to perform this action"}
404: {"error": "User not found"}
```
#### Notes:
- Emails the user, then anonymizes the same way as [delete my account](#delete-my-account), including hiding an author's books
- Can't be used on yourself or a super admin

---

## Parking Lot

> Things known to be missing or not yet decided — not blockers for current testing, but worth tracking.

- **Book count on public authors / dashboards** — several endpoints have a TODO to include book stats once `booksApp` querying is wired in here; not yet done.
- **Book visibility cascade on admin deactivate/reactivate author** — the direct `deactivate-author` / `reactivate-author` endpoints don't hide/show books. Leave/rejoin requests and account deletion do.
- **Author who passes away** — client handles case by case (estate addendum); admin hides/shows books from the Books page.
- **Email change security enhancement** — old-address notification with a revert option on email change is planned but not built.
- **Reactivate user mandatory password reset** — planned but not built; reactivating currently restores access immediately with the existing password.
- **Avatar uploads accept non-file values** — all five profile update views read `avatar_url` from `request.data` and save any non-empty value, so a string (e.g. `"[object Object]"` from a bad web FormData) is stored as the avatar path. Reading from `request.FILES` would ignore non-files.

---

[← Back to Server README](../readme.md)