# statsApp/periods.py
"""
Named reporting periods -> UTC datetime ranges.

Every range is [start, end): start inclusive, end exclusive. Filter with
    field__gte=start, field__lt=end
so a timestamp can never land in two periods or fall between them.

A bound of None means "no bound" -- the query layer skips that filter
(lifetime is (None, None)).

All stats are reported in UTC (settings.TIME_ZONE = 'UTC'), so "this month"
is the same calendar month for every author and reader, wherever they are.
"""
from datetime import datetime, time, timedelta, timezone as dt_timezone

from django.utils import timezone

PERIODS = ('current_month', 'last_month', 'ytd', 'lifetime')


def _month_start(year, month):
    return datetime(year, month, 1, tzinfo=dt_timezone.utc)


def _next_month_start(year, month):
    if month == 12:
        return _month_start(year + 1, 1)
    return _month_start(year, month + 1)


def _previous_month_start(year, month):
    if month == 1:
        return _month_start(year - 1, 12)
    return _month_start(year, month - 1)


def period_range(period, now=None):
    """
    Return (start, end) as UTC-aware datetimes for a named period.

    now defaults to timezone.now(); pass it explicitly in tests.
    Raises ValueError for an unknown period name.
    """
    if period not in PERIODS:
        raise ValueError(f'Unknown period {period!r}. Expected one of: {", ".join(PERIODS)}')

    if period == 'lifetime':
        return None, None

    now = (now or timezone.now()).astimezone(dt_timezone.utc)
    this_month = _month_start(now.year, now.month)

    if period == 'current_month':
        return this_month, _next_month_start(now.year, now.month)

    if period == 'last_month':
        return _previous_month_start(now.year, now.month), this_month

    # ytd: Jan 1 00:00 UTC up to now.
    return datetime(now.year, 1, 1, tzinfo=dt_timezone.utc), now


def date_range(date_from, date_to):
    """
    Return (start, end) for a custom inclusive day range, e.g. the admin
    report's date filter. date_to's whole day is included: end is 00:00 UTC
    on the day after date_to.

    Either argument may be None for an open-ended range. Takes date objects
    (parse query strings before calling). Raises ValueError if date_from is
    after date_to.
    """
    if date_from and date_to and date_from > date_to:
        raise ValueError('date_from must be on or before date_to.')

    start = datetime.combine(date_from, time.min, tzinfo=dt_timezone.utc) if date_from else None
    end = (
        datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=dt_timezone.utc)
        if date_to else None
    )
    return start, end
