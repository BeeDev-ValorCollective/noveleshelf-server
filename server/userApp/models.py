from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email is required')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(email, password, **extra_fields)

class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    date_of_birth = models.DateField(null=True, blank=True)
    default_login_role = models.CharField(
        max_length=20,
        choices=[
            ('reader', 'Reader'),
            ('free_author', 'Free Author'),
            ('author', 'Author'),
            ('moderator', 'Moderator'),
            ('admin', 'Admin'),
        ],
        default='reader',
        null=True,
        blank=True
    )
    is_verified = models.BooleanField(default=False)
    verification_grace_ends = models.DateTimeField(null=True, blank=True)
    # Set when a deactivated, unverified user asks to be reactivated from the
    # login screen (auth/request-reactivation/). Cleared when an admin uses
    # "Reactivate and send verification email".
    reactivation_requested_at = models.DateTimeField(null=True, blank=True)
    # Optional note the user sent with their reactivation request (shown in
    # the admin Reactivation Requests panel). Cleared with the request.
    reactivation_note = models.TextField(blank=True, default='')
    # Terms agreements
    free_author_agreed_to_terms = models.BooleanField(default=False)
    free_author_agreed_at = models.DateTimeField(null=True, blank=True)

    paid_author_agreed_to_terms = models.BooleanField(default=False)
    paid_author_agreed_at = models.DateTimeField(null=True, blank=True)

    moderator_agreed_to_terms = models.BooleanField(default=False)
    moderator_agreed_at = models.DateTimeField(null=True, blank=True)

    admin_agreed_to_terms = models.BooleanField(default=False)
    admin_agreed_at = models.DateTimeField(null=True, blank=True)

    # Test/internal account (BeeDev, NES team, app-review demo reader). New
    # statsApp sessions/read events from this user start flagged is_test, and
    # the spending/reading reports leave out their unlocks and reads.
    # Individual session/read rows can still be re-marked in Django admin.
    exclude_from_stats = models.BooleanField(default=False)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = UserManager()

    def __str__(self):
        return self.email

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    username = models.CharField(max_length=50, unique=True, null=True, blank=True)
    first_name = models.CharField(max_length=50, null=True, blank=True)
    last_name = models.CharField(max_length=50, null=True, blank=True)
    avatar_url = models.ImageField(
        upload_to='avatars/reader/', 
        null=True, 
        blank=True,
        default='avatars/reader/default.png'
    )
    bio = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reading_theme = models.CharField(
        max_length=10,
        choices=[
            ('light', 'Light'),
            ('dark', 'Dark'),
            ('sepia', 'Sepia'),
            ('amoled', 'AMOLED Black'),
        ],
        default='dark'
    )
    reading_font_size = models.PositiveSmallIntegerField(default=18)
    # Default order for the reader's shelf in the app. 'recent' matches the
    # shelf endpoint's own order (last read, then added).
    shelf_sort = models.CharField(
        max_length=10,
        choices=[
            ('recent', 'Recently read'),
            ('read_old', 'Least recently read'),
            ('added_new', 'Recently added'),
            ('added_old', 'Oldest added'),
            ('az', 'Title A – Z'),
            ('za', 'Title Z – A'),
        ],
        default='recent'
    )

    def __str__(self):
        return f'{self.user.email} profile'

class UserWallet(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='wallet')
    quill_balance = models.IntegerField(default=0)
    gold_ink_balance = models.IntegerField(default=0)
    black_ink_balance = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.email} wallet'

class AdminProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='admin_profile')
    admin_username = models.CharField(max_length=50, unique=True)
    is_super_admin = models.BooleanField(default=False)
    avatar_url = models.ImageField(
        upload_to='avatars/admin/',
        null=True,
        blank=True,
        default='avatars/admin/default.png'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.admin_username} ({"super " if self.is_super_admin else ""}admin)'
    
class AuthorProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='author_profile')
    author_username = models.CharField(max_length=50, unique=True, null=True, blank=True)
    pen_name = models.CharField(max_length=100, null=True, blank=True)
    first_name = models.CharField(max_length=50, null=True, blank=True)
    last_name = models.CharField(max_length=50, null=True, blank=True)
    show_real_name = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    is_founding_author = models.BooleanField(default=False)
    bio = models.TextField(null=True, blank=True)
    tier = models.IntegerField(default=1)
    free_chapters = models.IntegerField(default=10, null=True, blank=True)
    contract_link = models.URLField(null=True, blank=True)
    is_publicly_visible = models.BooleanField(default=False)
    avatar_url = models.ImageField(
        upload_to='avatars/author/',
        null=True,
        blank=True,
        default='avatars/author/default.png'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.pen_name or self.author_username or self.user.email} (author)'
    
class FreeAuthorProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='free_author_profile')
    author_username = models.CharField(max_length=50, unique=True, null=True, blank=True)
    pen_name = models.CharField(max_length=100, null=True, blank=True)
    first_name = models.CharField(max_length=50, null=True, blank=True)
    last_name = models.CharField(max_length=50, null=True, blank=True)
    show_real_name = models.BooleanField(default=False)
    is_publicly_visible = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    bio = models.TextField(null=True, blank=True)
    avatar_url = models.ImageField(
        upload_to='avatars/free_author/',
        null=True,
        blank=True,
        default='avatars/free_author/default.png'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.pen_name or self.author_username or self.user.email} (free author)'

class ModeratorProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='moderator_profile')
    mod_username = models.CharField(max_length=50, unique=True, null=True, blank=True)
    avatar_url = models.ImageField(
        upload_to='avatars/moderator/',
        null=True,
        blank=True,
        default='avatars/moderator/default.png'
    )
    assigned_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='assigned_moderators'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.mod_username or self.user.email} (moderator)'
    
class AuthorRequest(models.Model):
    REQUEST_TYPES = [
        ('new_author', 'New Author'),
        ('new_genre', 'New Genre'),
        ('tier_review', 'Tier Review'),
        ('contract_addendum', 'Contract Addendum'),
        ('leave_platform', 'Leave Platform'),
        ('rejoin_platform', 'Rejoin Platform'),
        # Author asked to delete their whole account (business wrapped up first).
        ('delete_account', 'Delete Account'),
    ]

    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('approved', 'Approved'),
        ('not_at_this_time', 'Not At This Time'),
        ('cleared', 'Cleared'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='author_requests')
    request_type = models.CharField(max_length=20, choices=REQUEST_TYPES)
    # leave_platform / rejoin_platform: which author profile the request is
    # about. Null on older requests and other types (treated as every author
    # profile the user has).
    author_type = models.CharField(
        max_length=10,
        choices=[('paid', 'Paid author'), ('free', 'Free author'), ('both', 'Both')],
        null=True,
        blank=True,
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    bio = models.TextField(null=True, blank=True)
    genre_interest = models.CharField(max_length=100, null=True, blank=True)
    writing_sample_link = models.URLField(null=True, blank=True)
    admin_notes = models.TextField(null=True, blank=True)
    reader_notes = models.TextField(null=True, blank=True)
    contact_attempted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.email} - {self.request_type} ({self.status})'
    
class EmailVerificationToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='verification_tokens')
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)

    def __str__(self):
        return f'{self.user.email} verification token'

class AuthHandoffToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='auth_handoff_tokens')
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)

    def __str__(self):
        return f'{self.user.email} handoff token'
    
class PasswordResetToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='password_reset_tokens')
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)

    def __str__(self):
        return f'{self.user.email} password reset token'

class UserFollowAuthor(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='following'
    )
    author_profile = models.ForeignKey(
        'AuthorProfile',
        on_delete=models.CASCADE,
        related_name='followers',
        null=True,
        blank=True
    )
    free_author_profile = models.ForeignKey(
        'FreeAuthorProfile',
        on_delete=models.CASCADE,
        related_name='followers',
        null=True,
        blank=True
    )
    followed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'author_profile'],
                condition=models.Q(author_profile__isnull=False),
                name='unique_user_author_follow'
            ),
            models.UniqueConstraint(
                fields=['user', 'free_author_profile'],
                condition=models.Q(free_author_profile__isnull=False),
                name='unique_user_free_author_follow'
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        author_profile__isnull=False,
                        free_author_profile__isnull=True
                    )
                    |
                    models.Q(
                        author_profile__isnull=True,
                        free_author_profile__isnull=False
                    )
                ),
                name='follow_exactly_one_author_type'
            ),
        ]

    def __str__(self):
        if self.author_profile:
            return f'{self.user.email} follows author {self.author_profile}'
        return f'{self.user.email} follows free author {self.free_author_profile}'


class UserBlock(models.Model):
    """
    A reader blocking another user (Apple guideline 1.2 / Google UGC policy).
    Today only authors can be blocked; it's user-level so it covers both of
    an author's profiles (paid + free) and, later, their comments.

    Effect (Expo app only -- Vite doesn't send auth on library requests):
    the blocked user's books and author profiles are left out of the
    blocker's library, search, featured and author lists, and blocking
    unfollows them. Books already on the blocker's shelf stay readable.
    The blocked user is never told. See userApp/blocking.py.
    """
    blocker = models.ForeignKey(User, on_delete=models.CASCADE, related_name='blocks_made')
    blocked = models.ForeignKey(User, on_delete=models.CASCADE, related_name='blocked_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['blocker', 'blocked'], name='unique_user_block'),
        ]

    def __str__(self):
        return f'{self.blocker.email} blocked {self.blocked.email}'

class UserPushToken(models.Model):
    PLATFORM_CHOICES = [
        ('android', 'Android'),
        ('ios', 'iOS'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='push_tokens'
    )

    token = models.CharField(
        max_length=255,
        unique=True
    )

    platform = models.CharField(
        max_length=20,
        choices=PLATFORM_CHOICES,
        null=True,
        blank=True
    )

    is_active = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    def __str__(self):
        return (
            f'{self.user.email} - '
            f'{self.platform or "unknown"}'
        )