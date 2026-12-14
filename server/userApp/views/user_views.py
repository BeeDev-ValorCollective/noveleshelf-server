from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from django.contrib.auth import get_user_model
from ..serializers import UserProfileSerializer, AdminProfileSerializer, AuthorProfileSerializer, ModeratorProfileSerializer, FreeAuthorProfileSerializer, AuthorRequestSerializer, FreeAuthorProfileDashboardSerializer, AuthorProfileDashboardSerializer, ReadingPreferencesSerializer
from ..models import UserProfile, AdminProfile, AuthorProfile, ModeratorProfile, FreeAuthorProfile, AuthorRequest, UserFollowAuthor
from utils.email_utils import send_verification_email, send_notification, send_account_deleted_email
from django.utils import timezone
from datetime import timedelta
from ..account_deletion import anonymize_user, is_super_admin, has_author_profile
from ..author_access import active_author_profile, active_free_author_profile
import threading
import re

User = get_user_model()

# ─── Shared Validators ────────────────────────────────────────────────────────

USERNAME_REGEX = re.compile(r'^[a-zA-Z0-9_]+$')

def is_valid_username(value):
    """Returns True if value contains only letters, numbers, and underscores."""
    return bool(USERNAME_REGEX.match(value))

def author_username_is_taken(username, exclude_user=None):
    """Cross-table check — returns True if username exists in either author table."""
    paid_qs = AuthorProfile.objects.filter(author_username=username)
    free_qs = FreeAuthorProfile.objects.filter(author_username=username)
    if exclude_user:
        paid_qs = paid_qs.exclude(user=exclude_user)
        free_qs = free_qs.exclude(user=exclude_user)
    return paid_qs.exists() or free_qs.exists()


def parse_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() == 'true'
    return False


# ─── Views ────────────────────────────────────────────────────────────────────

@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def update_profile(request):
    profile = request.user.profile

    username = request.data.get('username')
    bio = request.data.get('bio')
    avatar = request.data.get('avatar_url')
    first_name = request.data.get('first_name')
    last_name = request.data.get('last_name')

    if username:
        if not is_valid_username(username):
            return Response(
                {'error': 'Username can only contain letters, numbers, and underscores'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if UserProfile.objects.filter(username=username).exclude(user=request.user).exists():
            return Response(
                {'error': 'Username already taken'},
                status=status.HTTP_400_BAD_REQUEST
            )
        profile.username = username

    if first_name is not None:
        profile.first_name = first_name

    if last_name is not None:
        profile.last_name = last_name

    if bio is not None:
        profile.bio = bio

    if avatar:
        profile.avatar_url = avatar

    profile.save()

    return Response({
        'message': 'Profile updated successfully',
        'profile': UserProfileSerializer(profile).data
    })

@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def reading_preferences(request):
    profile = request.user.profile
    serializer = ReadingPreferencesSerializer(profile, data=request.data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)
    return Response(serializer.errors, status=400)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def update_admin_profile(request):
    if not hasattr(request.user, 'admin_profile'):
        return Response(
            {'error': 'Admin profile not found'},
            status=status.HTTP_403_FORBIDDEN
        )

    admin_profile = request.user.admin_profile

    admin_username = request.data.get('admin_username')
    avatar = request.data.get('avatar_url')

    if admin_username:
        if not is_valid_username(admin_username):
            return Response(
                {'error': 'Username can only contain letters, numbers, and underscores'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if AdminProfile.objects.filter(admin_username=admin_username).exclude(user=request.user).exists():
            return Response(
                {'error': 'Admin username already taken'},
                status=status.HTTP_400_BAD_REQUEST
            )
        admin_profile.admin_username = admin_username

    if avatar:
        admin_profile.avatar_url = avatar

    admin_profile.save()

    return Response({
        'message': 'Admin profile updated successfully',
        'admin_profile': AdminProfileSerializer(admin_profile).data
    })


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def update_author_profile(request):
    if not active_author_profile(request.user):
        return Response(
            {'error': 'Author profile not found'},
            status=status.HTTP_403_FORBIDDEN
        )

    author_profile = request.user.author_profile

    author_username = request.data.get('author_username')
    pen_name = request.data.get('pen_name')
    bio = request.data.get('bio')
    avatar = request.data.get('avatar_url')
    show_real_name = request.data.get('show_real_name')

    if author_username:
        if not is_valid_username(author_username):
            return Response(
                {'error': 'Username can only contain letters, numbers, and underscores'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if author_username_is_taken(author_username, exclude_user=request.user):
            return Response(
                {'error': 'Author username already taken'},
                status=status.HTTP_400_BAD_REQUEST
            )
        author_profile.author_username = author_username

    if show_real_name is not None:
        author_profile.show_real_name = parse_bool(show_real_name)

    if pen_name is not None:
        author_profile.pen_name = pen_name

    if bio is not None:
        author_profile.bio = bio

    if avatar:
        author_profile.avatar_url = avatar

    author_profile.save()

    return Response({
        'message': 'Author profile updated successfully',
        'author_profile': AuthorProfileSerializer(author_profile).data
    })


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def update_moderator_profile(request):
    if not hasattr(request.user, 'moderator_profile'):
        return Response(
            {'error': 'Moderator profile not found'},
            status=status.HTTP_403_FORBIDDEN
        )

    moderator_profile = request.user.moderator_profile

    mod_username = request.data.get('mod_username')
    avatar = request.data.get('avatar_url')

    if mod_username:
        if not is_valid_username(mod_username):
            return Response(
                {'error': 'Username can only contain letters, numbers, and underscores'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if ModeratorProfile.objects.filter(mod_username=mod_username).exclude(user=request.user).exists():
            return Response(
                {'error': 'Moderator username already taken'},
                status=status.HTTP_400_BAD_REQUEST
            )
        moderator_profile.mod_username = mod_username

    if avatar:
        moderator_profile.avatar_url = avatar

    moderator_profile.save()

    return Response({
        'message': 'Moderator profile updated successfully',
        'moderator_profile': ModeratorProfileSerializer(moderator_profile).data
    })


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def update_default_role(request):
    role = request.data.get('default_login_role')

    if not role:
        return Response(
            {'error': 'default_login_role is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    valid_roles = ['reader', 'author', 'moderator', 'admin', 'free_author']
    if role not in valid_roles:
        return Response(
            {'error': f'Invalid role. Must be one of: {", ".join(valid_roles)}'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if role == 'free_author' and not active_free_author_profile(request.user):
        return Response(
            {'error': 'You do not have a free author profile'},
            status=status.HTTP_403_FORBIDDEN
        )

    if role == 'author' and not active_author_profile(request.user):
        return Response(
            {'error': 'You do not have an author profile'},
            status=status.HTTP_403_FORBIDDEN
        )

    if role == 'moderator' and not hasattr(request.user, 'moderator_profile'):
        return Response(
            {'error': 'You do not have a moderator profile'},
            status=status.HTTP_403_FORBIDDEN
        )

    if role == 'admin' and not hasattr(request.user, 'admin_profile'):
        return Response(
            {'error': 'You do not have an admin profile'},
            status=status.HTTP_403_FORBIDDEN
        )

    request.user.default_login_role = role
    request.user.save()

    return Response({
        'message': f'Default login role updated to {role}',
        'default_login_role': request.user.default_login_role
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def change_password(request):
    current_password = request.data.get('current_password')
    new_password = request.data.get('new_password')
    confirm_password = request.data.get('confirm_password')

    if not current_password or not new_password or not confirm_password:
        return Response(
            {'error': 'Current password, new password and confirm password are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if not request.user.check_password(current_password):
        return Response(
            {'error': 'Current password is incorrect'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if new_password != confirm_password:
        return Response(
            {'error': 'New passwords do not match'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if len(new_password) < 8:
        return Response(
            {'error': 'New password must be at least 8 characters'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if current_password == new_password:
        return Response(
            {'error': 'New password must be different from current password'},
            status=status.HTTP_400_BAD_REQUEST
        )

    request.user.set_password(new_password)
    request.user.save()

    try:
        tokens = OutstandingToken.objects.filter(user=request.user)
        for token in tokens:
            BlacklistedToken.objects.get_or_create(token=token)
    except Exception as e:
        print(f'Token blacklist error: {e}')

    return Response({
        'message': 'Password changed successfully. Please log in again.'
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def change_email(request):
    new_email = request.data.get('new_email')
    password = request.data.get('password')

    if not new_email or not password:
        return Response(
            {'error': 'New email and password are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if not request.user.check_password(password):
        return Response(
            {'error': 'Password is incorrect'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if new_email == request.user.email:
        return Response(
            {'error': 'New email must be different from current email'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if User.objects.filter(email=new_email).exists():
        return Response(
            {'error': 'Email already in use'},
            status=status.HTTP_400_BAD_REQUEST
        )

    request.user.email = new_email
    request.user.is_verified = False
    request.user.verification_grace_ends = timezone.now() + timedelta(days=7)
    request.user.save()

    try:
        tokens = OutstandingToken.objects.filter(user=request.user)
        for token in tokens:
            BlacklistedToken.objects.get_or_create(token=token)
    except Exception as e:
        print(f'Token blacklist error: {e}')

    thread = threading.Thread(target=send_verification_email, args=(request.user,))
    thread.daemon = True
    thread.start()

    return Response({
        'message': f'Email changed successfully. Please verify your new email address at {new_email}. You have been logged out.'
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def upgrade_to_free_author(request):
    if not request.user.is_verified:
        return Response(
            {'error': 'Please verify your email before upgrading to a free author'},
            status=status.HTTP_403_FORBIDDEN
        )

    if hasattr(request.user, 'free_author_profile'):
        return Response(
            {'error': 'You already have a free author profile'},
            status=status.HTTP_400_BAD_REQUEST
        )

    is_paid_author = hasattr(request.user, 'author_profile')

    FreeAuthorProfile.objects.create(
        user=request.user,
        is_publicly_visible=True
    )

    request.user.free_author_agreed_to_terms = True
    request.user.free_author_agreed_at = timezone.now()

    if not is_paid_author:
        request.user.default_login_role = 'free_author'
        request.user.save()

    thread = threading.Thread(
        target=send_notification,
        kwargs={'notification_code': 'free_author_upgrade', 'user': request.user}
    )
    thread.daemon = True
    thread.start()

    return Response({
        'message': 'You have been upgraded to free author successfully',
        'is_also_paid_author': is_paid_author,
        'free_author_profile': FreeAuthorProfileSerializer(request.user.free_author_profile).data
    }, status=status.HTTP_201_CREATED)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def update_free_author_profile(request):
    if not active_free_author_profile(request.user):
        return Response(
            {'error': 'Free author profile not found'},
            status=status.HTTP_403_FORBIDDEN
        )

    free_author_profile = request.user.free_author_profile

    author_username = request.data.get('author_username')
    pen_name = request.data.get('pen_name')
    first_name = request.data.get('first_name')
    last_name = request.data.get('last_name')
    bio = request.data.get('bio')
    show_real_name = request.data.get('show_real_name')
    avatar = request.data.get('avatar_url')
    is_publicly_visible = request.data.get('is_publicly_visible')

    if is_publicly_visible is not None:
        free_author_profile.is_publicly_visible = parse_bool(is_publicly_visible)

    if author_username:
        if not is_valid_username(author_username):
            return Response(
                {'error': 'Username can only contain letters, numbers, and underscores'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if author_username_is_taken(author_username, exclude_user=request.user):
            return Response(
                {'error': 'Author username already taken'},
                status=status.HTTP_400_BAD_REQUEST
            )
        free_author_profile.author_username = author_username

    if pen_name is not None:
        free_author_profile.pen_name = pen_name

    if first_name is not None:
        free_author_profile.first_name = first_name

    if last_name is not None:
        free_author_profile.last_name = last_name

    if bio is not None:
        free_author_profile.bio = bio

    if show_real_name is not None:
        free_author_profile.show_real_name = parse_bool(show_real_name)

    if avatar:
        free_author_profile.avatar_url = avatar

    free_author_profile.save()

    return Response({
        'message': 'Free author profile updated successfully',
        'free_author_profile': FreeAuthorProfileSerializer(free_author_profile).data
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def submit_author_request(request):
    if not request.user.is_verified:
        return Response(
            {'error': 'Please verify your email before submitting an author request'},
            status=status.HTTP_403_FORBIDDEN
        )

    request_type = request.data.get('request_type')

    if not request_type:
        return Response(
            {'error': 'request_type is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    valid_types = ['new_author', 'new_genre', 'tier_review', 'contract_addendum', 'leave_platform', 'rejoin_platform']
    if request_type not in valid_types:
        return Response(
            {'error': f'Invalid request type. Must be one of: {", ".join(valid_types)}'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if request_type == 'new_author' and hasattr(request.user, 'author_profile'):
        return Response(
            {'error': 'You already have a paid author profile. Use author_change request types instead.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # rejoin_platform is open to paid and free authors who left (checked below).
    if request_type not in ('new_author', 'rejoin_platform') and not hasattr(request.user, 'author_profile'):
        return Response(
            {'error': 'You must be a paid author to submit this type of request'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Rejoin: switch back on an author profile they left (paid, free or both).
    # Needs admin approval for both kinds -- approving reactivates the profile
    # and shows the books hidden when they left (admin_views.approve_author_request).
    author_type = None
    if request_type == 'rejoin_platform':
        paid_profile = getattr(request.user, 'author_profile', None)
        free_profile = getattr(request.user, 'free_author_profile', None)
        left_paid = bool(paid_profile and not paid_profile.is_active)
        left_free = bool(free_profile and not free_profile.is_active)

        if not (left_paid or left_free):
            return Response(
                {'error': "You don't have an author profile to rejoin."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if left_paid and left_free:
            author_type = request.data.get('author_type')
            if author_type not in ('paid', 'free', 'both'):
                return Response(
                    {'error': 'Please choose which author profile you want back: paid, free or both.'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            author_type = 'paid' if left_paid else 'free'

    active_statuses = ['pending', 'in_progress']
    existing_request = AuthorRequest.objects.filter(
        user=request.user,
        status__in=active_statuses
    ).first()

    if existing_request:
        return Response(
            {'error': 'You already have an active request. Please wait for it to be resolved before submitting a new one.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    bio = request.data.get('bio')
    genre_interest = request.data.get('genre_interest')
    writing_sample_link = request.data.get('writing_sample_link')

    if request_type == 'new_author':
        request.user.paid_author_agreed_to_terms = True
        request.user.paid_author_agreed_at = timezone.now()
        request.user.save()

    author_request = AuthorRequest.objects.create(
        user=request.user,
        request_type=request_type,
        author_type=author_type,
        bio=bio,
        genre_interest=genre_interest,
        writing_sample_link=writing_sample_link
    )

    thread = threading.Thread(
        target=send_notification,
        kwargs={'notification_code': 'new_author_request', 'user': request.user, 'context': {'request_type': request_type}}
    )
    thread.daemon = True
    thread.start()

    return Response({
        'message': 'Your request has been submitted successfully. We will be in touch.',
        'request': AuthorRequestSerializer(author_request).data
    }, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_my_author_requests(request):
    requests = AuthorRequest.objects.filter(user=request.user).order_by('-created_at')

    return Response({
        'count': requests.count(),
        'requests': AuthorRequestSerializer(requests, many=True).data
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def author_dashboard(request):
    if not active_author_profile(request.user):
        return Response(
            {'error': 'Author profile not found'},
            status=status.HTTP_403_FORBIDDEN
        )

    return Response({
        'author_profile': AuthorProfileDashboardSerializer(request.user.author_profile).data
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def free_author_dashboard(request):
    if not active_free_author_profile(request.user):
        return Response(
            {'error': 'Free author profile not found'},
            status=status.HTTP_403_FORBIDDEN
        )

    return Response({
        'free_author_profile': FreeAuthorProfileDashboardSerializer(request.user.free_author_profile).data
    })

# ─── Account deletion ────────────────────────────────────────────────────────
# See userApp/account_deletion.py for what deletion does and why it
# anonymizes instead of deleting the row.

AUTHOR_DELETION_REASON = (
    "Author accounts can't be deleted instantly. We first need to wrap up "
    "your author business with us (your books, readers who've purchased your "
    "chapters, and any earnings owed to you). Submit a request and our team "
    "will contact you to finish it."
)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def delete_account(request):
    """
    Instant, password-confirmed deletion for readers, admins and moderators.
    Authors must use author-exit-request/ instead; super admins can't delete.
    """
    password = request.data.get('password') or ''
    user = request.user

    if not password or not user.check_password(password):
        return Response(
            {'error': 'Incorrect password.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if is_super_admin(user):
        return Response(
            {'error': "Super admin accounts can't be deleted. Another super admin must be assigned first."},
            status=status.HTTP_403_FORBIDDEN
        )

    if has_author_profile(user):
        return Response(
            {'error': AUTHOR_DELETION_REASON, 'author_request_required': True},
            status=status.HTTP_403_FORBIDDEN
        )

    # Email the real address first -- anonymizing replaces it.
    original_email = user.email
    anonymize_user(user)

    thread = threading.Thread(target=send_account_deleted_email, args=(original_email,))
    thread.daemon = True
    thread.start()

    return Response({'message': 'Your account has been deleted.'})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def author_exit_request(request):
    """
    Password-confirmed requests for authors (paid or free):
      request_type 'leave_platform' -- stop being an author, keep the reader
                                       account (admin deactivates the author
                                       profile; readers keep what they bought)
      request_type 'delete_account' -- delete the whole account once the
                                       author business is wrapped up (admin
                                       runs admin/users/delete-account/)
    Creates an AuthorRequest (shows in the admin Author Requests list) and
    notifies admins. `note` (optional) is stored in AuthorRequest.bio.
    """
    password = request.data.get('password') or ''
    request_type = request.data.get('request_type')
    note = (request.data.get('note') or '').strip()[:1000]
    user = request.user

    if not password or not user.check_password(password):
        return Response(
            {'error': 'Incorrect password.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if request_type not in ('leave_platform', 'delete_account'):
        return Response(
            {'error': 'request_type must be leave_platform or delete_account'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if not has_author_profile(user):
        return Response(
            {'error': 'Only authors can submit this request.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Which author profile a leave request is about. Only asked when the
    # user has both a paid and a free profile; otherwise it's implied.
    # Delete requests cover the whole account, so no author_type.
    author_type = None
    if request_type == 'leave_platform':
        has_paid = hasattr(user, 'author_profile')
        has_free = hasattr(user, 'free_author_profile')
        if has_paid and has_free:
            author_type = request.data.get('author_type')
            if author_type not in ('paid', 'free', 'both'):
                return Response(
                    {'error': 'Please choose which author profile you are leaving: paid, free or both.'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            author_type = 'paid' if has_paid else 'free'

    if AuthorRequest.objects.filter(
        user=user,
        request_type=request_type,
        status__in=['pending', 'in_progress'],
    ).exists():
        return Response(
            {'error': 'You already have this request open. We will be in touch.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    author_request = AuthorRequest.objects.create(
        user=user,
        request_type=request_type,
        author_type=author_type,
        bio=note or None,
    )

    thread = threading.Thread(
        target=send_notification,
        kwargs={'notification_code': 'new_author_request', 'user': user, 'context': {'request_type': request_type}}
    )
    thread.daemon = True
    thread.start()

    if request_type == 'delete_account':
        message = (
            'Your request to delete your account has been sent. We first need '
            'to wrap up your author business with us (your books, readers who\'ve '
            'purchased your chapters, and any earnings owed to you), so our team '
            'will contact you to finish it.'
        )
    else:
        message = (
            'Your request to stop being an author has been sent. You will keep '
            'your reader account, and our team will contact you to finish it.'
        )

    return Response({
        'message': message,
        'request': AuthorRequestSerializer(author_request).data
    }, status=status.HTTP_201_CREATED)


# ─── Blocking (Apple 1.2 / Google UGC) ───────────────────────────────────────

def _author_names(user):
    """Pen names / usernames of a user's author profiles, for the blocked list."""
    names = []
    for profile in (getattr(user, 'author_profile', None), getattr(user, 'free_author_profile', None)):
        if profile:
            name = profile.pen_name or profile.author_username
            if name and name not in names:
                names.append(name)
    return names


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def blocks(request):
    """
    GET  -- the authors this reader has blocked (Settings → Blocked authors).
    POST -- block an author: {"user_id": 12} or {"author_username": "pen"}.
            Blocks the account behind the author (both pen names) and
            unfollows them. The author isn't told. See userApp/blocking.py.
    """
    from django.db.models import Q
    from ..models import UserBlock

    if request.method == 'GET':
        rows = UserBlock.objects.filter(blocker=request.user).select_related(
            'blocked', 'blocked__author_profile', 'blocked__free_author_profile'
        )
        return Response({
            'blocked': [
                {
                    'user_id': row.blocked_id,
                    'names': _author_names(row.blocked) or ['Author'],
                    'blocked_at': row.created_at,
                }
                for row in rows
            ]
        })

    target = None
    user_id = request.data.get('user_id')
    author_username = (request.data.get('author_username') or '').strip()
    if user_id:
        target = User.objects.filter(id=user_id).first()
    elif author_username:
        profile = (
            AuthorProfile.objects.filter(author_username=author_username).select_related('user').first()
            or FreeAuthorProfile.objects.filter(author_username=author_username).select_related('user').first()
        )
        target = profile.user if profile else None

    if not target:
        return Response({'error': 'Author not found.'}, status=status.HTTP_404_NOT_FOUND)
    if target.id == request.user.id:
        return Response({'error': "You can't block yourself."}, status=status.HTTP_400_BAD_REQUEST)
    # Only authors can be blocked for now (comments will widen this).
    if not (hasattr(target, 'author_profile') or hasattr(target, 'free_author_profile')):
        return Response({'error': 'Only authors can be blocked.'}, status=status.HTTP_400_BAD_REQUEST)

    UserBlock.objects.get_or_create(blocker=request.user, blocked=target)
    UserFollowAuthor.objects.filter(user=request.user).filter(
        Q(author_profile__user=target) | Q(free_author_profile__user=target)
    ).delete()

    return Response({
        'message': "Author blocked. Their books won't appear in your library or search.",
        'user_id': target.id,
    }, status=status.HTTP_201_CREATED)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def unblock(request, user_id):
    """Unblock an author. Doesn't re-follow them."""
    from ..models import UserBlock

    UserBlock.objects.filter(blocker=request.user, blocked_id=user_id).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
