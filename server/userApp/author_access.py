"""
Author profiles are switched off (is_active=False), never deleted, when an
author leaves the platform -- their books, followers and earnings history
point at the profile, and rejoining switches the same profile back on.

An inactive author profile must not grant author access (author dashboard,
book/chapter tools, profile edits, choosing it as the default role). Use
these instead of hasattr(user, 'author_profile') for access checks.
"""


def active_author_profile(user):
    profile = getattr(user, 'author_profile', None)
    return profile if profile and profile.is_active else None


def active_free_author_profile(user):
    profile = getattr(user, 'free_author_profile', None)
    return profile if profile and profile.is_active else None
