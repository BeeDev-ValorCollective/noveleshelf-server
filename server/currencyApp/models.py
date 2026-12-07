from django.conf import settings
from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError


CURRENCY_TYPES = [
    ('black_ink', 'Black Ink Drop'),
    ('gold_ink', 'Gold Ink Drop'),
    ('quills', 'Quills'),
]


class DailyLoginReward(models.Model):
    user = models.OneToOneField(
        'userApp.User',
        on_delete=models.CASCADE,
        related_name='daily_login_reward'
    )
    last_reward_date = models.DateField(null=True, blank=True)
    total_earned = models.IntegerField(default=0)
    current_streak_day = models.PositiveSmallIntegerField(default=0)
    # Black Ink earned from daily logins while the user's email was
    # unverified -- held here, paid out on verification
    # (release_pending_login_rewards). Not included in total_earned until paid.
    pending_black_ink = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.email} daily reward'


class Transaction(models.Model):
    TRANSACTION_TYPES = [
        ('daily_login', 'Daily Login Reward'),
        ('ad_reward', 'Ad Reward'),
        ('quill_purchase', 'Quill Purchase'),
        ('chapter_unlock', 'Chapter Unlock'),
        ('author_payout', 'Author Payout'),
        ('admin_adjustment', 'Admin Adjustment'),
        ('admin_gift', 'Admin Gift'),
        ('promo_code', 'Promo Code Redemption'),
        ('referral_reward', 'Referral Reward'),
    ]

    user = models.ForeignKey(
        'userApp.User',
        on_delete=models.CASCADE,
        related_name='transactions'
    )
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPES)
    currency_type = models.CharField(max_length=10, choices=CURRENCY_TYPES)
    amount = models.IntegerField()
    balance_after = models.IntegerField()
    notes = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.email} — {self.transaction_type} — {self.amount} {self.currency_type}'

class QuillBundle(models.Model):
    """
    A purchasable Quills package, bought via Stripe Checkout. Admin-editable
    so the client can add/retire/reprice bundles without a deploy.

    `quills` is the exact amount credited to the wallet on purchase — any
    bonus is already baked into this number (confirmed against the client's
    pricing sheet: e.g. Reader's Choice's 550 = 500 base + 10% bonus).
    `bonus_percent` and `total_value_cents` are display-only, used to show
    "10% bonus!" messaging on the purchase screen — never used in the
    credit calculation itself.
    """
    name = models.CharField(max_length=100)
    quills = models.PositiveIntegerField()
    price_cents = models.PositiveIntegerField()
    bonus_percent = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        help_text='Display only — the Quills bonus is already baked into the quills field.',
    )
    total_value_cents = models.PositiveIntegerField(
        null=True, blank=True,
        help_text='Display only — the "value" shown on the purchase screen.',
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'quills']
        verbose_name = 'Quill Bundle'
        verbose_name_plural = 'Quill Bundles'

    def __str__(self):
        return f'{self.name} — {self.quills} Quills — ${self.price_cents/100:.2f}'
    
class PlatformSettings(models.Model):
    daily_black_ink_reward = models.IntegerField(default=2)
    referral_reward_amount = models.IntegerField(default=25)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Platform Settings'
        verbose_name_plural = 'Platform Settings'

    def __str__(self):
        return 'Platform Settings'


class PromoCode(models.Model):
    """
    A redeemable code that credits a user's wallet with a currency amount.
    Built for the book-fair giveaway use case — a single code distributed
    widely (social media, printed cards) that each user can only redeem once.

    Only black_ink crediting is implemented in the redemption view for now
    (per client request, to avoid touching purchased/earned Quills or Gold
    Ink logic) — currency_type stays generic so this doesn't need a schema
    change if that scope grows later.

    max_redemptions:
        None  -> unlimited redemptions
        N     -> capped at N total redemptions across all users

    Deactivating a code for a specific user is handled entirely by the
    PromoCodeRedemption unique_together constraint below — there's no
    separate "used" flag per user, since the redemption row itself is
    the record of use.
    """
    code = models.CharField(max_length=32, unique=True, db_index=True)
    currency_type = models.CharField(
        max_length=10, choices=CURRENCY_TYPES, default='black_ink'
    )
    amount = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    max_redemptions = models.PositiveIntegerField(
        null=True, blank=True,
        help_text='Leave blank for unlimited redemptions.',
    )
    times_redeemed = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Promo Code'
        verbose_name_plural = 'Promo Codes'

    def __str__(self):
        return self.code

    def clean(self):
        if self.expires_at and self.expires_at <= timezone.now():
            raise ValidationError('Expiration date must be in the future.')

    def save(self, *args, **kwargs):
        # Normalize casing at the model level (not just in the admin form)
        # so every entry point — admin, shell, a future public API — treats
        # "SAVE10" and "save10" as the same code.
        if self.code:
            self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def is_expired(self):
        return self.expires_at is not None and timezone.now() >= self.expires_at

    def has_redemptions_remaining(self):
        return self.max_redemptions is None or self.times_redeemed < self.max_redemptions


class PromoCodeRedemption(models.Model):
    """
    One redemption of a PromoCode by a user. This row's existence IS the
    "deactivate this code for this user" behavior from the client request —
    a second redemption attempt is blocked by the unique_together constraint,
    no separate per-user flag needed.
    """
    user = models.ForeignKey(
        'userApp.User',
        on_delete=models.CASCADE,
        related_name='promo_redemptions',
    )
    promo_code = models.ForeignKey(
        PromoCode,
        on_delete=models.CASCADE,
        related_name='redemptions',
    )
    redeemed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('user', 'promo_code')]
        ordering = ['-redeemed_at']
        verbose_name = 'Promo Code Redemption'
        verbose_name_plural = 'Promo Code Redemptions'

    def __str__(self):
        return f'{self.user.email} redeemed {self.promo_code.code}'


class ReferralCode(models.Model):
    """
    One permanent, reusable code per user. Auto-generated on account
    creation (see signals.py) and backfilled for existing users via
    a one-time data migration. Never expires, never regenerates --
    the same code can be handed out to any number of friends.
    """
    user = models.OneToOneField(
        'userApp.User',
        on_delete=models.CASCADE,
        related_name='referral_code',
    )
    code = models.CharField(max_length=16, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Referral Code'
        verbose_name_plural = 'Referral Codes'

    def __str__(self):
        return f'{self.code} ({self.user.email})'

    def save(self, *args, **kwargs):
        # Normalize casing at the model level, same as PromoCode --
        # covers admin/shell creation, not just generate_referral_code().
        if self.code:
            self.code = self.code.strip().upper()
        super().save(*args, **kwargs)


class ReferralRedemption(models.Model):
    """
    Records one referee redeeming one referrer's code. `referee` is
    OneToOne, not ForeignKey -- that's what enforces "a reader can only
    ever redeem one referral code, ever," whether at signup or via
    backfill later.

    rewarded_at stays null until the referee's account is verified.
    That's the actual reward-payout trigger, not redemption itself --
    redeeming just records the relationship; verification is what
    pays out Black Ink Drops to both sides.

    No FK back to the Transaction rows this generates -- consistent
    with DailyLoginReward and PromoCodeRedemption, which also don't
    link back to their transactions. (QuillPurchase is the exception,
    and only because it needs to reconcile against a real Stripe
    payment -- not a pattern that applies here.)
    """
    referrer = models.ForeignKey(
        'userApp.User',
        on_delete=models.CASCADE,
        related_name='referrals_given',
    )
    referee = models.OneToOneField(
        'userApp.User',
        on_delete=models.CASCADE,
        related_name='referral_redemption',
    )
    redeemed_at = models.DateTimeField(auto_now_add=True)
    rewarded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-redeemed_at']
        verbose_name = 'Referral Redemption'
        verbose_name_plural = 'Referral Redemptions'

    def __str__(self):
        status = 'rewarded' if self.rewarded_at else 'pending verification'
        return f'{self.referee.email} referred by {self.referrer.email} ({status})'

    def clean(self):
        # Model-level declaration of the self-referral rule, matching the
        # FoundingAuthorSlot/FoundingAuthorEligibleBook convention of
        # putting business-rule validation in clean(). The actual
        # enforcement path is still the check in redeem_referral_code(),
        # since clean() doesn't run automatically on save() -- this is
        # the defense-in-depth copy of that rule.
        if self.referrer_id and self.referee_id and self.referrer_id == self.referee_id:
            raise ValidationError('A user cannot redeem their own referral code.')


class FoundingAuthorBonusTier(models.Model):
    """The bonus percentage options — e.g. 10%, 5%. Admin can add more later."""
    percent = models.DecimalField(max_digits=4, decimal_places=2, unique=True)

    class Meta:
        ordering = ['-percent']
        verbose_name = 'Founding Author Bonus Tier'
        verbose_name_plural = 'Founding Author Bonus Tiers'

    def __str__(self):
        return f'{self.percent}%'


class FoundingAuthorDuration(models.Model):
    """
    The timeframe options — e.g. Lifetime (all books), First 5 Books, First 3 Books.

    book_count is the field business logic should key off of:
        book_count is None  -> lifetime, applies to every book
        book_count = 5      -> applies to the 5 books admin assigns to the slot
        book_count = 3      -> applies to the 3 books admin assigns to the slot

    `label` is display-only. Never branch logic on the label string —
    always check book_count.
    """
    label = models.CharField(max_length=50)
    book_count = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ['book_count']
        verbose_name = 'Founding Author Duration'
        verbose_name_plural = 'Founding Author Durations'

    def __str__(self):
        return self.label


class FoundingAuthorSlot(models.Model):
    """
    A founding-author slot (1-40, expandable). Pre-seeded with the
    correct bonus_tier/duration per the client's breakdown table. Admin
    assigns an AuthorProfile to fill the slot, and can override the
    bonus_tier/duration per-slot if needed (e.g. "make slot #10 lifetime
    instead of first-3-books").

    Free authors are explicitly out of scope — this is a paid-author payout
    concern, so the FK only ever points to AuthorProfile.
    """
    slot_number = models.PositiveSmallIntegerField(unique=True)
    author_profile = models.OneToOneField(
        'userApp.AuthorProfile',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='founding_author_slot',
    )
    bonus_tier = models.ForeignKey(
        FoundingAuthorBonusTier,
        on_delete=models.PROTECT,
        related_name='slots',
    )
    duration = models.ForeignKey(
        FoundingAuthorDuration,
        on_delete=models.PROTECT,
        related_name='slots',
    )
    assigned_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['slot_number']
        verbose_name = 'Founding Author Slot'
        verbose_name_plural = 'Founding Author Slots'

    def __str__(self):
        who = self.author_profile.pen_name or self.author_profile.author_username if self.author_profile else 'Unassigned'
        return f'Slot #{self.slot_number} — {who}'

    def clean(self):
        # An AuthorProfile should only ever fill one slot.
        if self.author_profile_id:
            other = FoundingAuthorSlot.objects.filter(
                author_profile_id=self.author_profile_id
            ).exclude(pk=self.pk)
            if other.exists():
                raise ValidationError(
                    f'{self.author_profile} is already assigned to slot '
                    f'#{other.first().slot_number}.'
                )

    def save(self, *args, **kwargs):
        # Auto-stamp assigned_at the moment an author fills this slot.
        if self.author_profile_id and not self.assigned_at:
            self.assigned_at = timezone.now()
        elif not self.author_profile_id:
            self.assigned_at = None
        super().save(*args, **kwargs)


class FoundingAuthorEligibleBook(models.Model):
    """
    Which specific books count toward a book-limited slot's bonus
    (irrelevant for lifetime slots, where every book counts automatically).

    Admin assigns books by hand — if a book is later unpublished it simply
    stops earning (no special handling needed here), and admin can swap in
    a different book by the same author at any time.
    """
    slot = models.ForeignKey(
        FoundingAuthorSlot,
        on_delete=models.CASCADE,
        related_name='eligible_books',
    )
    book = models.ForeignKey(
        'booksApp.Book',
        on_delete=models.CASCADE,
        related_name='founding_author_eligibility',
    )
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('slot', 'book')]
        verbose_name = 'Founding Author Eligible Book'
        verbose_name_plural = 'Founding Author Eligible Books'

    def __str__(self):
        return f'Slot #{self.slot.slot_number} — {self.book.title}'

    def clean(self):
        # The book should belong to the same author the slot is assigned to.
        # Checked first since a wrong-author book is invalid regardless of
        # whether the slot has room left.
        if self.slot.author_profile_id and self.book.author_profile_id:
            if self.slot.author_profile_id != self.book.author_profile_id:
                raise ValidationError(
                    'This book does not belong to the author assigned to this slot.'
                )

        # Enforce the slot's book_count limit (lifetime slots have no limit).
        limit = self.slot.duration.book_count
        if limit is not None:
            current_count = (
                FoundingAuthorEligibleBook.objects
                .filter(slot=self.slot)
                .exclude(pk=self.pk)
                .count()
            )
            if current_count >= limit:
                raise ValidationError(
                    f'Slot #{self.slot.slot_number} is limited to {limit} book(s) '
                    f'({current_count} already assigned).'
                )

class QuillPurchase(models.Model):
    """
    One Stripe Checkout purchase of a QuillBundle. Linked 1:1 to the
    Transaction that actually credited the wallet, so Transaction stays
    currency/source-agnostic while this model holds everything
    Stripe-specific for reconciliation, support, and refunds.
    """
    user = models.ForeignKey(
        'userApp.User', on_delete=models.CASCADE, related_name='quill_purchases'
    )
    quill_bundle = models.ForeignKey(
        QuillBundle, on_delete=models.PROTECT, related_name='purchases'
    )
    transaction = models.OneToOneField(
        Transaction, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='quill_purchase'
    )
    stripe_checkout_session_id = models.CharField(max_length=255, unique=True, db_index=True)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True)
    stripe_event_id = models.CharField(max_length=255, unique=True, db_index=True)
    amount_paid_cents = models.PositiveIntegerField()
    currency = models.CharField(max_length=10, default='usd')
    status = models.CharField(
        max_length=20,
        choices=[('pending', 'Pending'), ('completed', 'Completed'), ('refunded', 'Refunded')],
        default='pending',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Quill Purchase'
        verbose_name_plural = 'Quill Purchases'

    def __str__(self):
        return f'{self.user.email} — {self.quill_bundle.name} — {self.status}'