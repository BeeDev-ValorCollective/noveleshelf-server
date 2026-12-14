"""
Shared response for actions that require a verified email.

Rule (decided 2026-12-07): browsing, adding books to a shelf and following
authors are open to unverified users. Reading chapters and anything that
earns or spends currency (unlocks, Quill purchases, promo codes) requires a
verified email. Daily login rewards keep counting while unverified but are
held as pending until verification (see process_daily_login_reward).

Frontends detect `verification_required: true` on a 403 and show a
"verify your email" message with a resend option instead of a generic error.
"""
from rest_framework import status
from rest_framework.response import Response


def verification_required_response(action):
    """action: short phrase that completes 'Please verify your email to ...'"""
    return Response(
        {
            'verification_required': True,
            'detail': f'Please verify your email to {action}.',
        },
        status=status.HTTP_403_FORBIDDEN,
    )
