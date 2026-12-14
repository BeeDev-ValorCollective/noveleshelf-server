"""
Account deletion (Apple Guideline 5.1.1(v): users who can create an account
must be able to delete it in the app).

Deletion ANONYMIZES the user instead of deleting the row. Almost everything
tied to a user is on_delete=CASCADE -- including Transaction (chapter unlocks,
which author payouts are calculated from) and QuillPurchase (Stripe purchase
records needed for tax/refunds). Hard-deleting a reader would erase what
authors are owed and our payment history.

Rules (decided 2026-12-08):
- Readers, admins and moderators: instant, password-confirmed.
- Super admins (User.is_superuser or AdminProfile.is_super_admin): can't
  delete themselves, so there's always at least one admin.
- Authors (paid or free): by request only -- their author business (books,
  readers who bought chapters, earnings owed) has to be wrapped up first. An
  admin runs the deletion afterwards (admin/users/delete-account/).

What anonymize_user() does:
- Replaces email/username with placeholders built from the user id
  (deleted-<id>@deleted.invalid / deleted-<id>) -- ids are unique and never
  reused, and the real email is freed for a future signup.
- Clears name, date of birth, bio, photo; locks the account (inactive,
  unusable password, no staff/superuser) and blacklists every refresh token.
- Removes shelf, reading progress, follows, daily activity, login streak,
  push tokens, notifications and one-time auth tokens; zeroes the wallet.
- Keeps (attached to the anonymous account): transactions, Quill purchases,
  promo/referral records, events, book reviews and chapter comments (those
  now show the placeholder username).
"""
from django.db import transaction
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken


def is_super_admin(user):
    admin_profile = getattr(user, 'admin_profile', None)
    return bool(user.is_superuser or (admin_profile and admin_profile.is_super_admin))


def has_author_profile(user):
    return hasattr(user, 'author_profile') or hasattr(user, 'free_author_profile')


def anonymize_user(user):
    # Imported here to avoid circular imports between apps at module load.
    from booksApp.models import UserBook, UserReadingProgress
    from currencyApp.models import DailyLoginReward
    from notificationApp.models import Notification
    from statsApp.models import DailyActivity
    from userApp.models import (
        UserFollowAuthor, UserPushToken, EmailVerificationToken,
        PasswordResetToken, AuthHandoffToken, UserWallet, UserBlock,
    )

    placeholder = f'deleted-{user.id}'

    with transaction.atomic():
        # ─── Personal data on the user ───
        user.email = f'{placeholder}@deleted.invalid'
        user.first_name = ''
        user.last_name = ''
        user.date_of_birth = None
        user.default_login_role = 'reader'
        user.reactivation_requested_at = None
        user.reactivation_note = ''
        user.is_active = False
        user.is_staff = False
        user.is_superuser = False
        user.set_unusable_password()
        user.save()

        # ─── Profiles ───
        profile = getattr(user, 'profile', None)
        if profile:
            profile.username = placeholder
            profile.first_name = None
            profile.last_name = None
            profile.bio = None
            profile.avatar_url = 'avatars/reader/default.png'
            profile.save()

        admin_profile = getattr(user, 'admin_profile', None)
        if admin_profile:
            admin_profile.admin_username = placeholder
            admin_profile.save()

        moderator_profile = getattr(user, 'moderator_profile', None)
        if moderator_profile:
            moderator_profile.mod_username = placeholder
            moderator_profile.save()

        # Author profiles (admin path only, after the business is wrapped
        # up): keep pen name / author username so existing books still show
        # an author, but clear real names and take the profile offline.
        for author_profile in (
            getattr(user, 'author_profile', None),
            getattr(user, 'free_author_profile', None),
        ):
            if author_profile:
                author_profile.first_name = None
                author_profile.last_name = None
                author_profile.is_active = False
                author_profile.is_publicly_visible = False
                author_profile.save()

        # Hide their books from new readers, same as an author leaving
        # (client decision, Dec 8). Readers who own a book keep their free +
        # unlocked chapters; no new unlocks (booksApp reader_views). Books an
        # admin already hid keep hidden_reason='admin'.
        from booksApp.models import Book
        from django.db.models import Q
        owner_q = Q()
        if hasattr(user, 'author_profile'):
            owner_q |= Q(author_profile=user.author_profile)
        if hasattr(user, 'free_author_profile'):
            owner_q |= Q(free_author_profile=user.free_author_profile)
        if owner_q:
            Book.objects.filter(owner_q, is_visible=True).update(
                is_visible=False,
                hidden_reason='author_left',
            )

        # ─── Activity + per-user data ───
        UserBook.objects.filter(user=user).delete()
        UserReadingProgress.objects.filter(user=user).delete()
        UserFollowAuthor.objects.filter(user=user).delete()
        # Their own block list goes; blocks others made against them stay
        # (harmless, and keep a deleted author's books out of those shelves' lists).
        UserBlock.objects.filter(blocker=user).delete()
        DailyActivity.objects.filter(user=user).delete()
        DailyLoginReward.objects.filter(user=user).delete()
        UserPushToken.objects.filter(user=user).delete()
        Notification.objects.filter(user=user).delete()
        EmailVerificationToken.objects.filter(user=user).delete()
        PasswordResetToken.objects.filter(user=user).delete()
        AuthHandoffToken.objects.filter(user=user).delete()

        UserWallet.objects.filter(user=user).update(
            black_ink_balance=0,
            gold_ink_balance=0,
            quill_balance=0,
        )

        # ─── Log out everywhere ───
        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)

    return user
