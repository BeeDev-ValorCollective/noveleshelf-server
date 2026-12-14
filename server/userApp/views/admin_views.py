from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from ..serializers import AdminProfileSerializer, AuthorProfileSerializer, ModeratorProfileSerializer, UserSerializer, FreeAuthorProfileSerializer, AuthorRequestAdminSerializer, AuthorRequestSerializer
from ..models import AdminProfile, AuthorProfile, ModeratorProfile, FreeAuthorProfile, AuthorRequest, EmailVerificationToken
from utils.email_utils import send_author_approved_email, send_author_deactivated_email, send_author_reactivated_email, send_notification, send_verification_email, send_account_deleted_email
from django.db.models import Q
from utils.admin_list import admin_order, admin_paginate
from django.utils import timezone
from datetime import timedelta
from ..account_deletion import anonymize_user, is_super_admin
from ..author_access import active_author_profile, active_free_author_profile
import threading

User = get_user_model()

def _author_profiles_for(user, author_type):
    """
    Author profiles a leave/rejoin request applies to. author_type is
    'paid', 'free', 'both', or None (older requests) = every author profile
    the user has.
    """
    profiles = []
    if author_type in ('paid', 'both', None) and hasattr(user, 'author_profile'):
        profiles.append(user.author_profile)
    if author_type in ('free', 'both', None) and hasattr(user, 'free_author_profile'):
        profiles.append(user.free_author_profile)
    return profiles


def _books_for_profile(profile):
    """Books owned by a paid (AuthorProfile) or free (FreeAuthorProfile) profile."""
    from booksApp.models import Book
    if isinstance(profile, AuthorProfile):
        return Book.objects.filter(author_profile=profile)
    return Book.objects.filter(free_author_profile=profile)




@api_view(['POST'])
@permission_classes([IsAuthenticated])
def upgrade_to_author(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    user_id = request.data.get('user_id')
    
    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    if hasattr(user, 'author_profile'):
        return Response(
            {'error': 'User is already an author'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    first_name = request.data.get('first_name')
    last_name = request.data.get('last_name')
    show_real_name = request.data.get('show_real_name', False)

    AuthorProfile.objects.create(
        user=user,
        first_name=first_name,
        last_name=last_name,
        show_real_name=show_real_name
    )
    
    return Response({
        'message': f'{user.email} has been upgraded to author successfully',
        'author_profile': AuthorProfileSerializer(user.author_profile).data
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def upgrade_to_admin(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    user_id = request.data.get('user_id')
    
    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    if hasattr(user, 'admin_profile'):
        return Response(
            {'error': 'User is already an admin'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    AdminProfile.objects.create(
        user=user,
        admin_username=user.email,
        is_super_admin=False
    )
    
    user.is_staff = True
    user.save()
    
    return Response({
        'message': f'{user.email} has been upgraded to admin successfully',
        'admin_profile': AdminProfileSerializer(user.admin_profile).data
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def upgrade_to_moderator(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    user_id = request.data.get('user_id')
    
    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    if hasattr(user, 'moderator_profile'):
        return Response(
            {'error': 'User is already a moderator'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    ModeratorProfile.objects.create(
        user=user,
        assigned_by=request.user
    )
    
    return Response({
        'message': f'{user.email} has been upgraded to moderator successfully',
        'moderator_profile': ModeratorProfileSerializer(user.moderator_profile).data
    }, status=status.HTTP_201_CREATED)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def admin_update_author(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    user_id = request.data.get('user_id')
    
    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    if not hasattr(user, 'author_profile'):
        return Response(
            {'error': 'User does not have an author profile'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    author_profile = user.author_profile
    
    tier = request.data.get('tier')
    contract_link = request.data.get('contract_link')
    first_name = request.data.get('first_name')
    last_name = request.data.get('last_name')
    show_real_name = request.data.get('show_real_name')
    is_publicly_visible = request.data.get('is_publicly_visible')

    if tier is not None:
        try:
            tier = int(tier)
            if tier < 1 or tier > 5:
                return Response(
                    {'error': 'Tier must be between 1 and 5'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            author_profile.tier = tier
        except ValueError:
            return Response(
                {'error': 'Tier must be a number'},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    if contract_link is not None:
        author_profile.contract_link = contract_link

    if first_name is not None:
        author_profile.first_name = first_name

    if last_name is not None:
        author_profile.last_name = last_name

    if show_real_name is not None:
        author_profile.show_real_name = show_real_name
    
    if is_publicly_visible is not None:
        author_profile.is_publicly_visible = is_publicly_visible

    is_featured = request.data.get('is_featured')

    if is_featured is not None:
        author_profile.is_featured = is_featured
    
    author_profile.save()
    
    return Response({
        'message': f'{user.email} author profile updated successfully',
        'author_profile': AuthorProfileSerializer(author_profile).data
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def deactivate_user(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    user_id = request.data.get('user_id')
    
    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    if user == request.user:
        return Response(
            {'error': 'You cannot deactivate your own account'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    user.is_active = False
    user.save()
    
    return Response({
        'message': f'{user.email} has been deactivated successfully'
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reactivate_user(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    user_id = request.data.get('user_id')
    
    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    user.is_active = True
    user.save()
    
    return Response({
        'message': f'{user.email} has been reactivated successfully'
    })

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def list_users(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    role = request.query_params.get('role')
    is_active = request.query_params.get('is_active')
    
    users = User.objects.all()
    
    if role == 'author':
        users = users.filter(author_profile__isnull=False)
    elif role == 'free_author':
        users = users.filter(free_author_profile__isnull=False)
    elif role == 'any_author':
        users = users.filter(
            Q(author_profile__isnull=False) | Q(free_author_profile__isnull=False)
        )
    elif role == 'admin':
        users = users.filter(admin_profile__isnull=False)
    elif role == 'moderator':
        users = users.filter(moderator_profile__isnull=False)
    elif role == 'reader':
        users = users.filter(
            author_profile__isnull=True,
            free_author_profile__isnull=True,
            admin_profile__isnull=True,
            moderator_profile__isnull=True
        )
    
    if is_active is not None:
        is_active_bool = is_active.lower() == 'true'
        users = users.filter(is_active=is_active_bool)

    search = request.query_params.get('search', '').strip()
    if search:
        users = users.filter(email__icontains=search)

    is_verified = request.query_params.get('is_verified')
    if is_verified is not None:
        users = users.filter(is_verified=is_verified.lower() == 'true')

    # Users who asked to be reactivated from the login screen and haven't
    # been handled yet (Reactivation Requests panel).
    if request.query_params.get('reactivation_requested', '').lower() == 'true':
        users = users.filter(reactivation_requested_at__isnull=False)

    users = admin_order(request, users, {
        'newest': '-date_joined',
        'oldest': 'date_joined',
        'az': 'email',
        'za': '-email',
    })

    return Response(admin_paginate(request, users, UserSerializer))

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def list_author_requests(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )

    status_filter = request.query_params.get('status')
    request_type = request.query_params.get('request_type')
    contact_attempted = request.query_params.get('contact_attempted')

    requests = AuthorRequest.objects.all()

    if status_filter:
        requests = requests.filter(status=status_filter)

    if request_type:
        requests = requests.filter(request_type=request_type)

    if contact_attempted is not None:
        contact_attempted_bool = contact_attempted.lower() == 'true'
        requests = requests.filter(contact_attempted=contact_attempted_bool)

    requests = admin_order(request, requests, {
        'newest': '-created_at',
        'oldest': 'created_at',
        'az': 'user__email',
        'za': '-user__email',
    })

    return Response(admin_paginate(request, requests, AuthorRequestAdminSerializer))


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def update_author_request(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )

    request_id = request.data.get('request_id')

    if not request_id:
        return Response(
            {'error': 'request_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        author_request = AuthorRequest.objects.get(id=request_id)
    except AuthorRequest.DoesNotExist:
        return Response(
            {'error': 'Request not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    status_value = request.data.get('status')
    admin_notes = request.data.get('admin_notes')
    reader_notes = request.data.get('reader_notes')
    contact_attempted = request.data.get('contact_attempted')

    valid_statuses = ['pending', 'in_progress', 'approved', 'not_at_this_time', 'cleared']

    if status_value:
        if status_value not in valid_statuses:
            return Response(
                {'error': f'Invalid status. Must be one of: {", ".join(valid_statuses)}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        # approved status should use approve_author_request endpoint
        if status_value == 'approved':
            return Response(
                {'error': 'Use the approve-author-request endpoint to approve requests'},
                status=status.HTTP_400_BAD_REQUEST
            )
        author_request.status = status_value

    if admin_notes is not None:
        author_request.admin_notes = admin_notes

    if reader_notes is not None:
        author_request.reader_notes = reader_notes

    if contact_attempted is not None:
        author_request.contact_attempted = contact_attempted

    author_request.save()

    if status_value:
        thread = threading.Thread(
            target=send_notification,
            kwargs={
                'notification_code': 'author_request_status_change',
                'user': author_request.user,
                'context': {'status': status_value, 'reader_notes': reader_notes or ''}
            }
        )
        thread.daemon = True
        thread.start()

    return Response({
        'message': 'Request updated successfully',
        'request': AuthorRequestAdminSerializer(author_request).data
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def approve_author_request(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )

    request_id = request.data.get('request_id')
    first_name = request.data.get('first_name')
    last_name = request.data.get('last_name')

    if not request_id:
        return Response(
            {'error': 'request_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        author_request = AuthorRequest.objects.get(id=request_id)
    except AuthorRequest.DoesNotExist:
        return Response(
            {'error': 'Request not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if author_request.status == 'approved':
        return Response(
            {'error': 'This request has already been approved'},
            status=status.HTTP_400_BAD_REQUEST
        )

    user = author_request.user

    # handle based on request type
    if author_request.request_type == 'new_author':
        if hasattr(user, 'author_profile'):
            return Response(
                {'error': 'User already has a paid author profile'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not first_name or not last_name:
            return Response(
                {'error': 'first_name and last_name are required to approve a new author request'},
                status=status.HTTP_400_BAD_REQUEST
            )

        AuthorProfile.objects.create(
            user=user,
            first_name=first_name,
            last_name=last_name,
        )

    elif author_request.request_type == 'leave_platform':
        # Paid, free or both (author_request.author_type). Same rules for
        # paid and free authors. The profile is switched off, never deleted
        # (books/followers/earnings point at it); the user keeps their
        # reader account. Switched-off profiles lose author access
        # (userApp/author_access.py).
        profiles = _author_profiles_for(user, author_request.author_type)
        for profile in profiles:
            profile.is_active = False
            profile.is_publicly_visible = False
            profile.save()

        # Don't leave them logging in to an author role they no longer have.
        if (
            (user.default_login_role == 'author' and not active_author_profile(user))
            or (user.default_login_role == 'free_author' and not active_free_author_profile(user))
        ):
            user.default_login_role = 'reader'
            user.save(update_fields=['default_login_role'])

        # Their books: whether they're hidden from new readers (and what
        # happens to unlocks/earnings) is pending a client decision, so books
        # are left as they are for now. When hidden for this reason they get
        # Book.hidden_reason='author_left' so rejoining can show them again.
        # Client decision (Dec 8): leaving always hides the books, paid or
        # free. Readers who own a book keep the chapters they've unlocked; no
        # new unlocks (same as admin-hidden, booksApp reader_views). Only
        # visible books are marked author_left -- books an admin already hid
        # keep hidden_reason='admin' so a rejoin doesn't bring them back.
        for profile in profiles:
            _books_for_profile(profile).filter(is_visible=True).update(
                is_visible=False,
                hidden_reason='author_left',
            )

    elif author_request.request_type == 'rejoin_platform':
        profiles = _author_profiles_for(user, author_request.author_type)
        for profile in profiles:
            profile.is_active = True
            profile.is_publicly_visible = True
            profile.save()

        # Show again only the books hidden because they left -- books an
        # admin hid for other reasons stay hidden.
        for profile in profiles:
            _books_for_profile(profile).filter(
                is_visible=False,
                hidden_reason='author_left',
            ).update(is_visible=True, hidden_reason='')

    elif author_request.request_type == 'delete_account':
        # Only approve once their author business is wrapped up.
        if is_super_admin(user):
            return Response(
                {'error': "Super admin accounts can't be deleted."},
                status=status.HTTP_403_FORBIDDEN
            )

        # Email the real address first -- anonymizing replaces it.
        original_email = user.email
        thread = threading.Thread(target=send_account_deleted_email, args=(original_email,))
        thread.daemon = True
        thread.start()

        author_request.status = 'approved'
        author_request.save()
        anonymize_user(user)

        return Response({
            'message': f'{original_email} has been deleted (anonymized).',
            'request': AuthorRequestAdminSerializer(author_request).data
        }, status=status.HTTP_200_OK)

    # mark request as approved
    author_request.status = 'approved'
    author_request.save()

    # send approval email
    thread = threading.Thread(
        target=send_author_approved_email,
        args=(user, author_request.request_type, author_request.author_type),
    )
    thread.daemon = True
    thread.start()

    return Response({
        'message': f'{user.email} request has been approved successfully',
        'request': AuthorRequestAdminSerializer(author_request).data
    }, status=status.HTTP_200_OK)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def deactivate_author(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )

    user_id = request.data.get('user_id')

    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if not hasattr(user, 'author_profile'):
        return Response(
            {'error': 'User does not have a paid author profile'},
            status=status.HTTP_404_NOT_FOUND
        )

    if not user.author_profile.is_active:
        return Response(
            {'error': 'Author is already deactivated'},
            status=status.HTTP_400_BAD_REQUEST
        )

    user.author_profile.is_active = False
    user.author_profile.is_publicly_visible = False
    user.author_profile.save()

    # TODO: update book visibility when booksApp is built
    # deactivate: Book.objects.filter(author_profile=user.author_profile).update(is_visible=False)

    thread = threading.Thread(target=send_author_deactivated_email, args=(user,))
    thread.daemon = True
    thread.start()

    thread2 = threading.Thread(
        target=send_notification,
        kwargs={'notification_code': 'author_deactivated', 'user': user, 'triggered_by': request.user}
    )
    thread2.daemon = True
    thread2.start()

    return Response({
        'message': f'{user.email} author profile has been deactivated. All books will be hidden from new readers.'
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reactivate_author(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )

    user_id = request.data.get('user_id')

    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if not hasattr(user, 'author_profile'):
        return Response(
            {'error': 'User does not have a paid author profile'},
            status=status.HTTP_404_NOT_FOUND
        )

    if user.author_profile.is_active:
        return Response(
            {'error': 'Author is already active'},
            status=status.HTTP_400_BAD_REQUEST
        )

    user.author_profile.is_active = True
    user.author_profile.save()

    # TODO: update book visibility when booksApp is built
    # reactivate: books stay hidden, admin manually unhides per book

    thread = threading.Thread(target=send_author_reactivated_email, args=(user,))
    thread.daemon = True
    thread.start()

    thread2 = threading.Thread(
        target=send_notification,
        kwargs={'notification_code': 'author_reactivated', 'user': user, 'triggered_by': request.user}
    )
    thread2.daemon = True
    thread2.start()

    return Response({
        'message': f'{user.email} author profile has been reactivated. Books visibility must be manually updated.'
    })

@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def admin_update_free_author(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )

    user_id = request.data.get('user_id')

    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if not hasattr(user, 'free_author_profile'):
        return Response(
            {'error': 'User does not have a free author profile'},
            status=status.HTTP_404_NOT_FOUND
        )

    free_author_profile = user.free_author_profile

    is_featured = request.data.get('is_featured')
    is_publicly_visible = request.data.get('is_publicly_visible')
    is_active = request.data.get('is_active')

    if is_featured is not None:
        free_author_profile.is_featured = is_featured

    if is_publicly_visible is not None:
        free_author_profile.is_publicly_visible = is_publicly_visible

    if is_active is not None:
        free_author_profile.is_active = is_active

    free_author_profile.save()

    return Response({
        'message': f'{user.email} free author profile updated successfully',
        'free_author_profile': FreeAuthorProfileSerializer(free_author_profile).data
    })

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def admin_resend_verification(request):
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )

    user_id = request.data.get('user_id')

    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if user.is_verified:
        return Response(
            {'error': 'User email is already verified'},
            status=status.HTTP_400_BAD_REQUEST
        )

    EmailVerificationToken.objects.filter(
        user=user,
        is_used=False
    ).update(is_used=True)

    thread = threading.Thread(target=send_verification_email, args=(user,))
    thread.daemon = True
    thread.start()

    return Response({
        'message': f'Verification email sent to {user.email}'
    })

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reactivate_and_verify(request):
    """
    One admin action for a user deactivated for not verifying their email
    (usually from the Reactivation Requests panel): turn the account back on,
    restart the 7-day verification grace period (otherwise the nightly
    deactivate_unverified_users cron would deactivate them again), clear the
    reactivation request, and send a fresh verification email.
    """
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )

    user_id = request.data.get('user_id')

    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if user.is_verified:
        return Response(
            {'error': 'User email is already verified -- use Reactivate instead'},
            status=status.HTTP_400_BAD_REQUEST
        )

    user.is_active = True
    user.verification_grace_ends = timezone.now() + timedelta(days=7)
    user.reactivation_requested_at = None
    user.reactivation_note = ''
    user.save(update_fields=['is_active', 'verification_grace_ends', 'reactivation_requested_at', 'reactivation_note'])

    EmailVerificationToken.objects.filter(
        user=user,
        is_used=False
    ).update(is_used=True)

    thread = threading.Thread(target=send_verification_email, args=(user,))
    thread.daemon = True
    thread.start()

    return Response({
        'message': f'{user.email} reactivated and a new verification email was sent.',
        'user': UserSerializer(user).data,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def admin_delete_account(request):
    """
    Admin runs account deletion for a user -- mainly authors who asked to
    delete their account (AuthorRequest 'delete_account'), once their author
    business is wrapped up. Same anonymization as self-delete
    (userApp/account_deletion.py). Super admins can't be deleted.
    """
    if not request.user.is_staff:
        return Response(
            {'error': 'You do not have permission to perform this action'},
            status=status.HTTP_403_FORBIDDEN
        )

    user_id = request.data.get('user_id')

    if not user_id:
        return Response(
            {'error': 'user_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if user.id == request.user.id:
        return Response(
            {'error': 'Use Delete account in your own settings instead.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if is_super_admin(user):
        return Response(
            {'error': "Super admin accounts can't be deleted."},
            status=status.HTTP_403_FORBIDDEN
        )

    email = user.email
    anonymize_user(user)

    thread = threading.Thread(target=send_account_deleted_email, args=(email,))
    thread.daemon = True
    thread.start()

    return Response({
        'message': f'{email} has been deleted (anonymized).',
        'user': UserSerializer(user).data,
    })
