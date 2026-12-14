"""
Per-platform browsing filter for book content ratings.

Client decision (2026-12-11): the iOS app doesn't list E (Explicit) or X
(Extreme) books. Apple's App Store rules (guideline 1.1.4) don't allow
explicit sexual content, written or visual, at any age rating. Android, Expo
web and the Vite site keep the full library. Android was left unfiltered on
purpose; to filter it later, add 'expo_android' below -- no app update needed.

"Kindle-style": the filter only covers discovery (library, search, featured,
author pages, filter options, and opening/adding a book you don't own). A book
already on the reader's shelf -- added on the website, Android or the web app
-- stays readable everywhere, iOS included.

Platform comes from the X-Client-Platform header every client sends
(Expo: utils/session.js CLIENT_PLATFORM, e.g. 'expo_ios'; Vite: 'vite').
"""

PLATFORM_HIDDEN_RATINGS = {
    'expo_ios': ['E', 'X'],
}


def get_client_platform(request):
    return request.headers.get('X-Client-Platform', 'unknown') if request is not None else 'unknown'


def hidden_ratings_for(request):
    """Content rating codes this request's platform doesn't browse."""
    return PLATFORM_HIDDEN_RATINGS.get(get_client_platform(request), [])


def exclude_hidden_ratings(queryset, request, field='content_rating__code'):
    """Drops books (or rows pointing at books, via `field`) the platform hides."""
    hidden = hidden_ratings_for(request)
    if not hidden:
        return queryset
    return queryset.exclude(**{f'{field}__in': hidden})


def platform_hides_book(request, book):
    """True when this platform doesn't list this book's content rating."""
    hidden = hidden_ratings_for(request)
    return bool(hidden) and bool(book.content_rating_id) and book.content_rating.code in hidden
