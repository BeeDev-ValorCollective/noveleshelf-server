# statsApp/models.py
from django.db import models
from django.utils import timezone

from booksApp.models import UserReadingProgress


class DailyActivity(models.Model):
    """
    One row per (user, activity_type, platform, date). The row's mere
    existence means the user did that activity at least once that day, on
    that platform — so "days logged in" is
    DailyActivity.objects.filter(user=u, activity_type='login').count()
    across all platforms, or add platform=... to scope to one client.

    occurrence_count is a same-day tally (e.g. chapters read that day) for
    future metrics that need volume, not just presence — bump it instead of
    creating duplicate rows for the same day/platform.
    """
    ACTIVITY_TYPES = [
        ('login', 'Login'),
        ('read', 'Read'),
    ]

    user = models.ForeignKey('userApp.User', on_delete=models.CASCADE, related_name='daily_activities')
    activity_type = models.CharField(max_length=20, choices=ACTIVITY_TYPES)
    platform = models.CharField(max_length=20, default='unknown')
    date = models.DateField()
    occurrence_count = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'activity_type', 'platform', 'date')
        ordering = ['-date']
        verbose_name = 'Daily Activity'
        verbose_name_plural = 'Daily Activities'
        indexes = [
            models.Index(fields=['user', 'activity_type']),
        ]

    def __str__(self):
        return f'{self.user.email} — {self.activity_type} — {self.platform} — {self.date}'


class Event(models.Model):
    """
    Generic raw event log — one row per user action. Deliberately unopinionated
    about what "matters" yet: log liberally now, decide what's useful once
    there's actual usage data to look at.

    event_type is a free-standing string, not a choices field — new event
    types should be addable from any app without a migration here. Document
    the vocabulary in code comments near each log_event() call site instead.

    platform is likewise a free string ('vite', 'expo_web', 'expo_native',
    etc.) rather than choices, so a new client type never needs a migration.

    metadata holds whatever context is relevant to that event type (book_id,
    search query, filter params, etc.) — keep it small and JSON-serializable.

    user is nullable so anonymous/public actions (e.g. an unauthenticated
    visitor browsing the public library) can still be logged, not skipped.
    """
    user = models.ForeignKey(
        'userApp.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='events',
    )
    event_type = models.CharField(max_length=50)
    platform = models.CharField(max_length=20, default='unknown')
    metadata = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event_type', 'created_at']),
            models.Index(fields=['user', 'event_type']),
            models.Index(fields=['platform']),
        ]

    def __str__(self):
        return f'{self.user.email if self.user else "anon"} — {self.event_type} — {self.platform} — {self.created_at}'

class UserSession(models.Model):
    """
    One row per visit: a run of activity on one platform with no gap longer
    than SESSION_IDLE_TIMEOUT (30 min, statsApp/utils.py). Opened and kept
    alive by touch_session() -- currently called from /me/ and chapter_read.

    Session starts are the "login" metric (/me/ fires many times per app
    open, so it can't be counted directly). started_at gives peak
    times/days and DAU/WAU/MAU; last_seen_at - started_at is an approximate
    session length -- only as precise as the requests that touch it (a
    reader sitting on one long chapter makes no calls until the next one).

    user is SET_NULL so platform-level history survives a user row being
    removed (account deletion anonymizes rather than deletes, but this
    keeps the totals safe either way).
    """
    user = models.ForeignKey(
        'userApp.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sessions',
    )
    platform = models.CharField(max_length=20, default='unknown')
    # default (not auto_now_add) so touch_session() can stamp started_at and
    # last_seen_at with the same instant on a new session.
    started_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)
    # Defaults from User.exclude_from_stats when the row is created; can be
    # re-marked in Django admin ("Mark as test" / "Mark as real" actions).
    is_test = models.BooleanField(default=False)
    # Set when this session started through an app-to-app handoff
    # (exchange_handoff_token) -- points at the session the user came from.
    # Reports count sessions without it as visits ("logins") and sessions
    # with it as handoffs, so one visit across two apps isn't counted twice.
    continued_from = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='continued_by',
    )

    class Meta:
        ordering = ['-started_at']
        verbose_name = 'User Session'
        verbose_name_plural = 'User Sessions'
        # Lets a staff group use the Mark as test / Mark as real admin
        # actions on sessions and read events (superusers always can).
        permissions = [
            ('flag_test_data', 'Can mark stats data as test or real'),
        ]
        indexes = [
            # touch_session(): "latest session for this user on this platform"
            models.Index(fields=['user', 'platform', '-last_seen_at']),
            # platform-wide reporting by time (peak times, DAU/WAU/MAU)
            models.Index(fields=['started_at']),
            models.Index(fields=['is_test', 'started_at']),
            models.Index(fields=['platform', 'started_at']),
        ]

    def __str__(self):
        return f'{self.user.email if self.user else "anon"} — {self.platform} — {self.started_at}'


class ReadEvent(models.Model):
    """
    One row per chapter open (and, later, per chapter completion). Kept out
    of the generic Event table on purpose: author stats and drop-off filter
    by book/chapter, which needs real indexed FKs -- Event's JSON metadata
    can't be indexed well in MySQL and would slow down as volume grows.

    kind:
        'open'     -> chapter content was served (chapter_read). Logged today.
        'complete' -> reader reached the end of the chapter. Reserved for a
                      future client signal -- no migration needed to add it.

    One 'open' per chapter fetch: Expo's useReadingSession caches each
    chapter for the reading session, so a row is one real open, not a
    re-render.
    """
    KIND_CHOICES = [
        ('open', 'Opened'),
        ('complete', 'Completed'),
    ]

    user = models.ForeignKey(
        'userApp.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='read_events',
    )
    book = models.ForeignKey(
        'booksApp.Book',
        on_delete=models.CASCADE,
        related_name='read_events',
    )
    # SET_NULL so book-level totals survive a chapter being deleted.
    chapter = models.ForeignKey(
        'booksApp.Chapter',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='read_events',
    )
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default='open')
    platform = models.CharField(max_length=20, default='unknown')
    # Defaults from User.exclude_from_stats; re-markable in Django admin.
    is_test = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Read Event'
        verbose_name_plural = 'Read Events'
        indexes = [
            models.Index(fields=['book', 'kind', 'created_at']),
            models.Index(fields=['chapter', 'kind', 'created_at']),
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f'{self.user.email if self.user else "anon"} — {self.kind} — chapter {self.chapter_id} — {self.created_at}'


class ChapterStatsReport(UserReadingProgress):
    """
    Proxy (no table) that gives the Django admin chapter spending/reading
    report a sidebar entry and its own "Can view" permission -- grant it to a
    staff group to share the report. The admin replaces the list page with
    the report (statsApp/admin.py, ChapterStatsReportAdmin); the numbers come
    from statsApp/services/spending.py.

    Interim view while we decide what each role's screens show.
    """
    class Meta:
        proxy = True
        verbose_name = 'Chapter stats report'
        verbose_name_plural = 'Chapter stats reports'
