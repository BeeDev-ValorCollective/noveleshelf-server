# statsApp/utils.py
import logging
from datetime import timedelta
from django.db import models as db_models
from django.db import transaction
from django.utils import timezone
from .models import DailyActivity, Event, UserSession, ReadEvent

# Child of the 'django' logger, so failures land in the django_file log.
logger = logging.getLogger('django.statsApp')

# A gap longer than this ends a session; the next request starts a new one.
SESSION_IDLE_TIMEOUT = timedelta(minutes=30)
# Don't rewrite last_seen_at more often than this -- /me/ can fire several
# times in a few seconds, and each skipped write is one less UPDATE at scale.
SESSION_TOUCH_INTERVAL = timedelta(seconds=60)

# Every write helper in this file runs inside its own savepoint and swallows
# its own errors: stats logging must never break the request it's attached
# to (a reader should still get their chapter if a stats insert fails).
# The savepoint matters when a caller is already inside transaction.atomic()
# (e.g. redeem_referral_code) -- without it, a swallowed DB error would leave
# the caller's transaction unusable.


def record_daily_activity(user, activity_type, platform='unknown'):
    """
    Safe to call multiple times a day — creates one row per
    (user, activity_type, platform, date) and bumps occurrence_count on
    repeat calls for that same combination.
    """
    try:
        with transaction.atomic():
            today = timezone.localdate()
            activity, created = DailyActivity.objects.get_or_create(
                user=user,
                activity_type=activity_type,
                platform=platform,
                date=today,
                defaults={'occurrence_count': 1},
            )
            if not created:
                DailyActivity.objects.filter(pk=activity.pk).update(
                    occurrence_count=db_models.F('occurrence_count') + 1
                )
            return activity
    except Exception:
        logger.exception('record_daily_activity failed (%s, %s)', activity_type, platform)
        return None


def log_event(user, event_type, platform='unknown', **metadata):
    """
    Fire-and-forget event log. user can be None for anonymous/public actions
    (e.g. an unauthenticated visitor browsing the public library).
    """
    try:
        with transaction.atomic():
            Event.objects.create(
                user=user if user and user.is_authenticated else None,
                event_type=event_type,
                platform=platform,
                metadata=metadata or None,
            )
    except Exception:
        logger.exception('log_event failed (%s)', event_type)


def touch_session(user, platform='unknown', continued_from=None):
    """
    Start or extend the user's session on this platform. Call it from any
    request that means "the user is here" (today: /me/ and chapter_read).

    - Latest session on this platform seen within SESSION_IDLE_TIMEOUT ->
      bump last_seen_at (at most once per SESSION_TOUCH_INTERVAL).
    - Otherwise -> create a new session. A new row == one "login".

    continued_from: the session on another app this one was handed off from
    (see start_handoff_session). Only applied when a new session is created --
    if the user already had an active session on this platform, it's just
    extended and the handoff isn't linked.

    New sessions start with is_test = user.exclude_from_stats.

    The bump is a conditional UPDATE (filtered on last_seen_at) rather than
    a locked read-modify-write, so concurrent requests don't block each
    other. Two truly simultaneous first requests can both create a session;
    that's a rare, harmless duplicate and not worth a lock on every call.
    """
    if not user or not user.is_authenticated:
        return None

    try:
        with transaction.atomic():
            now = timezone.now()
            session = (
                UserSession.objects
                .filter(user=user, platform=platform)
                .order_by('-last_seen_at')
                .only('id', 'last_seen_at')
                .first()
            )

            if session and now - session.last_seen_at <= SESSION_IDLE_TIMEOUT:
                if now - session.last_seen_at >= SESSION_TOUCH_INTERVAL:
                    UserSession.objects.filter(
                        pk=session.pk,
                        last_seen_at__lte=now - SESSION_TOUCH_INTERVAL,
                    ).update(last_seen_at=now)
                return session

            return UserSession.objects.create(
                user=user,
                platform=platform,
                started_at=now,
                last_seen_at=now,
                is_test=user.exclude_from_stats,
                continued_from=continued_from,
            )
    except Exception:
        logger.exception('touch_session failed (%s)', platform)
        return None


def start_handoff_session(user, platform='unknown'):
    """
    Called from exchange_handoff_token: the user was just handed from one app
    to the other (e.g. Expo -> Vite to buy Quills). Starts (or extends) their
    session on the receiving platform, linked to their most recent active
    session on any other platform -- the one that created the handoff token.
    Never raises.
    """
    if not user or not user.is_authenticated:
        return None

    try:
        source = (
            UserSession.objects
            .filter(
                user=user,
                last_seen_at__gte=timezone.now() - SESSION_IDLE_TIMEOUT,
            )
            .exclude(platform=platform)
            .order_by('-last_seen_at')
            .first()
        )
    except Exception:
        logger.exception('start_handoff_session lookup failed (%s)', platform)
        source = None

    return touch_session(user, platform=platform, continued_from=source)


def log_read(user, chapter, platform='unknown', kind='open'):
    """
    Record one ReadEvent. chapter must have book_id loaded (any Chapter
    instance does). kind is 'open' today; 'complete' is reserved for a
    future end-of-chapter signal from the client.
    """
    try:
        with transaction.atomic():
            is_real_user = bool(user and user.is_authenticated)
            ReadEvent.objects.create(
                user=user if is_real_user else None,
                book_id=chapter.book_id,
                chapter=chapter,
                kind=kind,
                platform=platform,
                is_test=user.exclude_from_stats if is_real_user else False,
            )
    except Exception:
        logger.exception('log_read failed (chapter %s, %s)', getattr(chapter, 'id', None), kind)

def get_reading_streak(user):
    """
    Consecutive-day reading streak, derived from DailyActivity 'read' rows
    across all platforms. Counts backward from today (or yesterday, if
    today's chapter hasn't been read yet) until a gap is found.
    """
    dates = set(
        DailyActivity.objects
        .filter(user=user, activity_type='read')
        .values_list('date', flat=True)
    )

    if not dates:
        return 0

    today = timezone.localdate()
    check_date = today if today in dates else today - timedelta(days=1)

    if check_date not in dates:
        return 0

    streak = 0
    while check_date in dates:
        streak += 1
        check_date -= timedelta(days=1)

    return streak