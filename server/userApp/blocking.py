"""
Reader blocking helpers (userApp.models.UserBlock).

Blocking only applies to logged-in requests: the Expo app sends the user's
token on library/search/author requests; Vite's public library doesn't, so
Vite isn't filtered (decided 2026-12-14: blocking is app-only for now).
"""
from django.db.models import Q

from .models import UserBlock


def blocked_user_ids(request):
    """IDs of users the requesting user has blocked (empty if logged out)."""
    user = getattr(request, 'user', None) if request is not None else None
    if not user or not user.is_authenticated:
        return []
    return list(UserBlock.objects.filter(blocker=user).values_list('blocked_id', flat=True))


def exclude_blocked_books(books, request):
    """Drops books written by anyone the requesting user blocked."""
    blocked = blocked_user_ids(request)
    if not blocked:
        return books
    return books.exclude(
        Q(author_profile__user_id__in=blocked) | Q(free_author_profile__user_id__in=blocked)
    )


def exclude_blocked_profiles(profiles, request):
    """Drops author profiles (paid or free queryset) of blocked users."""
    blocked = blocked_user_ids(request)
    if not blocked:
        return profiles
    return profiles.exclude(user_id__in=blocked)


def is_blocked(request, user_id):
    """True when the requesting user has blocked user_id."""
    user = getattr(request, 'user', None) if request is not None else None
    if not user or not user.is_authenticated or not user_id:
        return False
    return UserBlock.objects.filter(blocker=user, blocked_id=user_id).exists()
