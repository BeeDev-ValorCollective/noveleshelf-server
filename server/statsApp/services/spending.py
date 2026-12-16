# statsApp/services/spending.py
"""
Shared chapter spending + reading queries. Every audience (admin report,
author stats, reader stats) goes through these two functions, so the numbers
always agree between screens.

Source: booksApp.UserReadingProgress -- one row per (user, chapter) holding
unlocked_at, the black/gold/quills spent on that unlock, and read_at. Not
currencyApp.Transaction: chapter_unlock transactions don't link to a book or
chapter (only the free-text notes do).

Two functions because they filter on different dates -- a chapter unlocked in
November and read in December counts as November spending and a December
read:
    spending_summary() -> unlocked_at  (is_unlocked=True)
    reading_summary()  -> read_at      (is_read=True)

Both take the same arguments:
    start, end   UTC datetimes from statsApp.periods ([start, end); None = open)
    group_by     None for one totals dict, or a key of GROUP_BY for a list
                 of rows (one per author / book / chapter / user / day)
    filters      author_profile_id, free_author_profile_id, book_id,
                 chapter_id, user_id -- any combination
    include_test False (default) leaves out users flagged
                 User.exclude_from_stats. Account-level only: these rows
                 have no per-row test flag (unlike UserSession/ReadEvent).

Free-author books never cost anything, so their spending rows are all zero
and every unlock is a free unlock (made automatically on first read).
"""
from django.db.models import Count, IntegerField, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncDate

from booksApp.models import UserReadingProgress


# Fields returned for each grouping (besides the metrics). 'day' is handled
# separately because it truncates whichever date the function filters on.
GROUP_BY = {
    # A book has either a paid or a free author profile, so both sets come
    # back (the other set is None). author_username is the display fallback
    # when pen_name is blank, same as FollowedAuthorProfileSerializer.
    'author': [
        'book__author_profile_id',
        'book__author_profile__pen_name',
        'book__author_profile__author_username',
        'book__free_author_profile_id',
        'book__free_author_profile__pen_name',
        'book__free_author_profile__author_username',
    ],
    'book': ['book_id', 'book__title'],
    'chapter': ['book_id', 'book__title', 'chapter_id', 'chapter__chapter_number', 'chapter__title'],
    'user': ['user_id', 'user__email'],
    'day': ['day'],
}

FILTER_FIELDS = {
    'author_profile_id': 'book__author_profile_id',
    'free_author_profile_id': 'book__free_author_profile_id',
    'book_id': 'book_id',
    'chapter_id': 'chapter_id',
    'user_id': 'user_id',
}


def _filtered(base, date_field, start, end, filters, include_test=False):
    unknown = set(filters) - set(FILTER_FIELDS)
    if unknown:
        raise ValueError(f'Unknown filter(s): {", ".join(sorted(unknown))}')

    qs = base if include_test else base.exclude(user__exclude_from_stats=True)
    for key, value in filters.items():
        if value is not None:
            qs = qs.filter(**{FILTER_FIELDS[key]: value})

    if start is not None:
        qs = qs.filter(**{f'{date_field}__gte': start})
    if end is not None:
        qs = qs.filter(**{f'{date_field}__lt': end})
    return qs


def _grouped(qs, date_field, group_by, metrics):
    if group_by is None:
        return qs.aggregate(**metrics)

    if group_by not in GROUP_BY:
        raise ValueError(f'Unknown group_by {group_by!r}. Expected one of: {", ".join(GROUP_BY)}')

    if group_by == 'day':
        qs = qs.annotate(day=TruncDate(date_field))

    fields = GROUP_BY[group_by]
    # order_by(*fields) also clears the models' default ordering, which
    # would otherwise be added to GROUP BY and split the groups.
    return list(qs.values(*fields).order_by(*fields).annotate(**metrics))


def _zero_sum(field, **extra):
    return Coalesce(Sum(field, **extra), Value(0), output_field=IntegerField())


def spending_summary(start=None, end=None, group_by=None, include_test=False, **filters):
    """
    Chapter unlocks and what was spent on them, by unlocked_at.

    Metrics per row (or in the totals dict):
        black_ink, gold_ink, quills   currency spent
        paid_unlocks                  unlocks that cost something
        free_unlocks                  free chapters (unlocked on first read)
    """
    qs = _filtered(
        UserReadingProgress.objects.filter(is_unlocked=True),
        'unlocked_at', start, end, filters, include_test,
    )
    metrics = {
        'black_ink': _zero_sum('black_ink_spent'),
        'gold_ink': _zero_sum('gold_ink_spent'),
        'quills': _zero_sum('quills_spent'),
        'paid_unlocks': Count('id', filter=Q(unlocked_free=False)),
        'free_unlocks': Count('id', filter=Q(unlocked_free=True)),
    }
    return _grouped(qs, 'unlocked_at', group_by, metrics)


def reading_summary(start=None, end=None, group_by=None, include_test=False, **filters):
    """
    Chapter reads, by read_at.

    Metrics per row (or in the totals dict):
        reads     unique chapter reads (one per reader per chapter, ever --
                  re-reading doesn't add one; see statsApp.ReadEvent for
                  every open, logged since 2026-12-15)
        readers   distinct readers within that row / the whole result
    """
    qs = _filtered(
        UserReadingProgress.objects.filter(is_read=True),
        'read_at', start, end, filters, include_test,
    )
    metrics = {
        'reads': Count('id'),
        'readers': Count('user', distinct=True),
    }
    return _grouped(qs, 'read_at', group_by, metrics)
