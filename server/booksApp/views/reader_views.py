# booksApp/views/reader_views.py
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from django.db import transaction
from django.utils import timezone
from booksApp.models import Book, BookPage, BookReport, Chapter, UserBook, UserReadingProgress
from booksApp.serializers.reader_serializers import (
    UserBookSerializer, ChapterReadSerializer, ChapterLockedSerializer
)
from booksApp.views.public_views import format_book_summary
from userApp.models import UserWallet
from currencyApp.models import Transaction
from statsApp.utils import record_daily_activity, log_event, log_read, touch_session
from booksApp.platform_filters import platform_hides_book
from utils.verification import verification_required_response


# ─── Hidden Books ────────────────────────────────────────────────────────────

HIDDEN_BOOK_UNLOCK_MESSAGE = 'This book is no longer available for new unlocks.'


def reader_can_access_book(user, book, request=None):
    """
    Reader-side access to a book. Same rules for every user -- the reader
    side always treats the requester as a reader (author/admin previews are
    a separate feature, not built yet).

    - Approved + visible: everyone.
    - Approved + hidden (is_visible=False): only readers who already have it
      on their shelf. They keep free and already-unlocked chapters; new
      unlocks are refused (see chapter_read / chapter_unlock).
    - Not approved: nobody.
    - Platform filter (pass request): on a platform that doesn't list the
      book's content rating (iOS app: E/X -- booksApp/platform_filters.py),
      treated like a hidden book: only readers who already have it on their
      shelf. Unlike admin-hidden books, those readers keep full access
      (unlocks included) -- see the chapter_read / chapter_unlock checks,
      which only look at is_visible.
    """
    if book.status != 'approved':
        return False
    if book.is_visible and not platform_hides_book(request, book):
        return True
    return UserBook.objects.filter(user=user, book=book).exists()


# ─── Reading Sequence Assembly ───────────────────────────────────────────────

PAGE_TYPE_LABELS = {
    'dedication': 'Dedication',
    'acknowledgements': 'Acknowledgements',
    'authors_note': "Author's Note",
    'prologue': 'Prologue',
    'next_book_teaser': 'Next Book Teaser',
}

# Fixed reading-order position for each page_type relative to the chapters.
# 'before' pages appear in this order, ahead of chapter 1.
# 'after' pages appear in this order, following the final chapter.
PAGES_BEFORE_CHAPTERS = ['dedication', 'acknowledgements', 'authors_note', 'prologue']
PAGES_AFTER_CHAPTERS = ['next_book_teaser']


def assemble_reading_sequence(book, user):
    """
    Returns the full reading order for a book: published BookPages
    interleaved with published Chapters, per the fixed sequence:
    Dedication -> Acknowledgements -> Author's Note -> Prologue ->
    Chapters (in chapter_number order) -> Next Book Teaser.

    Pages have no unlock mechanic (no is_free/unlock_cost) — they're free
    whenever published, so their content is embedded directly here.
    Chapters stay metadata-only; content is fetched lazily (and possibly
    paywalled) via chapter_read/chapter_unlock.

    Each chapter entry is annotated with this user's is_unlocked/is_read
    progress (read-only lookup — does NOT create or mutate UserReadingProgress,
    unlike chapter_read) so the frontend can compute a resume point without
    triggering read/unlock side effects just by checking status.
    """
    pages_by_type = {
        p.page_type: p
        for p in BookPage.objects.filter(book=book, is_published=True)
    }

    progress_by_chapter_id = {
        p.chapter_id: p
        for p in UserReadingProgress.objects.filter(user=user, book=book)
    }

    sequence = []

    for page_type in PAGES_BEFORE_CHAPTERS:
        page = pages_by_type.get(page_type)
        if page:
            sequence.append({
                'type': 'page',
                'page_type': page.page_type,
                'title': PAGE_TYPE_LABELS.get(page.page_type, page.page_type),
                'content': page.content,
            })

    chapters = Chapter.objects.filter(
        book=book, status='published'
    ).order_by('chapter_number')

    for chapter in chapters:
        progress = progress_by_chapter_id.get(chapter.id)
        sequence.append({
            'type': 'chapter',
            'id': chapter.id,
            'chapter_number': chapter.chapter_number,
            'title': chapter.title,
            'display_title': (
                f'Chapter {chapter.chapter_number}: {chapter.title}'
                if chapter.title else f'Chapter {chapter.chapter_number}'
            ),
            'is_free': chapter.is_free,
            'unlock_cost': chapter.unlock_cost,
            'is_final': chapter.is_final,
            'word_count': chapter.word_count,
            'is_unlocked': bool(progress and progress.is_unlocked),
            'is_read': bool(progress and progress.is_read),
        })

    for page_type in PAGES_AFTER_CHAPTERS:
        page = pages_by_type.get(page_type)
        if page:
            sequence.append({
                'type': 'page',
                'page_type': page.page_type,
                'title': PAGE_TYPE_LABELS.get(page.page_type, page.page_type),
                'content': page.content,
            })

    return sequence


# ─── Library ────────────────────────────────────────────────────────────────

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def my_library(request):
    if request.method == 'GET':
        """List all books in the reader's library with progress."""
        user_books = (
            UserBook.objects
            .filter(user=request.user)
            .select_related(
                'book',
                'book__author_profile',
                'book__free_author_profile',
                'book__content_rating',
            )
            .prefetch_related('book__genres__genre')
            .order_by('-last_read_at', '-started_at')
        )
        serializer = UserBookSerializer(user_books, many=True, context={'request': request})
        return Response(serializer.data)

    # POST — add a book to the reader's library
    book_id = request.data.get('book_id')
    if not book_id:
        return Response({'detail': 'book_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

    book = get_object_or_404(Book, id=book_id, is_visible=True, status='approved')

    # Platforms that don't list this rating (iOS app: E/X) can't add it --
    # same 404 as a hidden book. Add it on the website/Android/web app and it
    # shows on the shelf everywhere.
    if platform_hides_book(request, book):
        return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

    user_book, created = UserBook.objects.get_or_create(user=request.user, book=book)

    if not created:
        return Response({'detail': 'Book is already in your library.'}, status=status.HTTP_200_OK)

    serializer = UserBookSerializer(user_book, context={'request': request})
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def my_library_remove_book(request, book_id):
    """Remove a book from the reader's library."""
    user_book = get_object_or_404(UserBook, user=request.user, book_id=book_id)
    user_book.delete()
    return Response({'detail': 'Book removed from library.'}, status=status.HTTP_204_NO_CONTENT)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_library_book_detail(request, book_id):
    """
    Reader-scoped book detail: same base data as the public detail view,
    plus shelf status, this reader's progress on the book (if any), and
    the full assembled reading_sequence (pages + chapters, in order).
    """
    book = get_object_or_404(
        Book.objects.select_related(
            'content_rating',
            'author_profile',
            'author_profile__user',
            'free_author_profile',
            'free_author_profile__user',
        ).prefetch_related(
            'genres__genre',
            'relationship_tags__tag',
            'keywords__keyword',
        ),
        id=book_id,
    )

    # Hidden books stay readable for readers who already have them shelved;
    # 404 (not 403) for everyone else so a hidden book's existence isn't revealed.
    if not reader_can_access_book(request.user, book, request):
        return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

    chapters = Chapter.objects.filter(
        book=book,
        status='published'
    ).order_by('chapter_number').values(
        'id', 'chapter_number', 'title',
        'is_free', 'is_new', 'is_final', 'word_count',
        'unlock_cost', 'published_at'
    )

    chapters_data = []
    for chapter in chapters:
        chapter['display_title'] = (
            f'Chapter {chapter["chapter_number"]}: {chapter["title"]}'
            if chapter['title']
            else f'Chapter {chapter["chapter_number"]}'
        )
        chapters_data.append(chapter)

    data = format_book_summary(book)
    data['description'] = book.description or ''
    data['description_truncated'] = False
    data['chapters'] = chapters_data
    reading_sequence = assemble_reading_sequence(book, request.user)
    data['reading_sequence'] = reading_sequence

    # resume_index: position of the LAST is_read chapter in the sequence,
    # so the reading screen can land the reader back where they left off
    # rather than jumping ahead to the next unread chapter. 0 (very start,
    # including any lead-in pages) if nothing's been read yet.
    resume_index = 0
    for i, item in enumerate(reading_sequence):
        if item['type'] == 'chapter' and item['is_read']:
            resume_index = i
    data['resume_index'] = resume_index

    # False when the book is hidden: free + already-unlocked chapters still
    # read, but locked chapters can't be unlocked anymore.
    data['unlocks_available'] = book.is_visible

    user_book = UserBook.objects.filter(user=request.user, book=book).first()
    data['in_shelf'] = user_book is not None
    data['progress'] = (
        {
            'completion_percentage': str(user_book.completion_percentage),
            'is_completed': user_book.is_completed,
            'completed_at': user_book.completed_at,
            'last_read_at': user_book.last_read_at,
            'auto_unlock_chapters': user_book.auto_unlock_chapters,
            'auto_unlock_prompted': user_book.auto_unlock_prompted,
        }
        if user_book else None
    )

    return Response(data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def set_auto_unlock_preference(request, book_id):
    """
    Sets this reader's auto-unlock preference for a specific book — asked
    once, the first time they hit a locked chapter in that book. Creates
    the UserBook row if it doesn't exist yet (shouldn't normally happen,
    since reaching a locked chapter implies they're already reading the
    book, but this keeps the endpoint safe to call regardless).

    Body: { "enabled": true }
    """
    book = get_object_or_404(Book, id=book_id)
    enabled = request.data.get('enabled')

    if enabled is None:
        return Response(
            {'error': 'enabled is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    user_book, _ = UserBook.objects.get_or_create(user=request.user, book=book)
    user_book.auto_unlock_chapters = bool(enabled)
    user_book.auto_unlock_prompted = True
    user_book.save(update_fields=['auto_unlock_chapters', 'auto_unlock_prompted'])

    return Response({
        'auto_unlock_chapters': user_book.auto_unlock_chapters,
        'auto_unlock_prompted': user_book.auto_unlock_prompted,
    })


# ─── Chapter Read + Unlock ───────────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def chapter_read(request, chapter_id):
    """
    Returns chapter content if accessible.
    Returns 402 with cost info if chapter needs unlocking.
    Returns 403 (unavailable) if the chapter is locked and the book is hidden.
    """
    chapter = get_object_or_404(
        Chapter.objects.select_related('book'),
        id=chapter_id,
        status='published'
    )

    if not reader_can_access_book(request.user, chapter.book, request):
        return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

    # Reading (free chapters included) requires a verified email.
    if not request.user.is_verified:
        return verification_required_response('read chapters')

    progress = UserReadingProgress.objects.filter(
        user=request.user, chapter=chapter
    ).first()

    if chapter.is_free or (progress and progress.is_unlocked):
        if progress:
            if not progress.is_read:
                progress.is_read = True
                progress.read_at = timezone.now()
                progress.save(update_fields=['is_read', 'read_at'])
            record_daily_activity(request.user, 'read', platform=request.headers.get('X-Client-Platform', 'unknown'))
        else:
            UserReadingProgress.objects.create(
                user=request.user,
                book=chapter.book,
                chapter=chapter,
                is_unlocked=True,
                unlocked_at=timezone.now(),
                unlocked_free=True,
                is_read=True,
                read_at=timezone.now(),
            )
            UserBook.objects.get_or_create(user=request.user, book=chapter.book)
            record_daily_activity(request.user, 'read', platform=request.headers.get('X-Client-Platform', 'unknown'))

        # One ReadEvent per chapter served, and keep the reader's session
        # alive (see statsApp/utils.py). Both never raise.
        read_platform = request.headers.get('X-Client-Platform', 'unknown')
        log_read(request.user, chapter, platform=read_platform)
        touch_session(request.user, platform=read_platform)

        serializer = ChapterReadSerializer(chapter)
        return Response(serializer.data)

    # Locked chapter in a hidden book -- no new unlocks, so don't offer one.
    if not chapter.book.is_visible:
        return Response(
            {'unavailable': True, 'detail': HIDDEN_BOOK_UNLOCK_MESSAGE},
            status=status.HTTP_403_FORBIDDEN
        )

    serializer = ChapterLockedSerializer(chapter)
    return Response(
        {
            'locked': True,
            'chapter': serializer.data,
            'wallet': _wallet_summary(request.user),
        },
        status=status.HTTP_402_PAYMENT_REQUIRED
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def chapter_unlock(request, chapter_id):
    """
    Deducts currency (black_ink → gold_ink → quills) and unlocks chapter.
    Frontend calls this after user confirms, then calls the read endpoint.

    Locked with select_for_update on both the UserReadingProgress row and
    the wallet, inside one atomic block -- without this, two near-simultaneous
    requests (e.g. a double-tap) could both pass the "already unlocked?"
    check before either commits, resulting in a double-charge.
    """
    chapter = get_object_or_404(
        Chapter.objects.select_related('book'),
        id=chapter_id,
        status='published'
    )

    if not reader_can_access_book(request.user, chapter.book, request):
        return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

    # Spending currency requires a verified email.
    if not request.user.is_verified:
        return verification_required_response('unlock chapters')

    if chapter.is_free:
        return Response({'detail': 'This chapter is free — use the read endpoint directly.'}, status=status.HTTP_400_BAD_REQUEST)

    # Hidden books: readers keep what they already have, but nothing new can
    # be unlocked (this also stops auto-unlock, which calls this endpoint).
    if not chapter.book.is_visible:
        return Response(
            {'unavailable': True, 'detail': HIDDEN_BOOK_UNLOCK_MESSAGE},
            status=status.HTTP_403_FORBIDDEN
        )

    cost = chapter.unlock_cost
    if cost <= 0:
        return Response({'detail': 'Invalid unlock cost on this chapter.'}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        progress, _ = UserReadingProgress.objects.select_for_update().get_or_create(
            user=request.user,
            chapter=chapter,
            defaults={'book': chapter.book},
        )

        if progress.is_unlocked:
            return Response({'detail': 'Chapter already unlocked.'}, status=status.HTTP_200_OK)

        wallet, _ = UserWallet.objects.select_for_update().get_or_create(user=request.user)

        remaining = cost
        black_used = gold_used = quill_used = 0

        if wallet.black_ink_balance > 0 and remaining > 0:
            use = min(wallet.black_ink_balance, remaining)
            wallet.black_ink_balance -= use
            black_used = use
            remaining -= use

        if wallet.gold_ink_balance > 0 and remaining > 0:
            use = min(wallet.gold_ink_balance, remaining)
            wallet.gold_ink_balance -= use
            gold_used = use
            remaining -= use

        if wallet.quill_balance > 0 and remaining > 0:
            use = min(wallet.quill_balance, remaining)
            wallet.quill_balance -= use
            quill_used = use
            remaining -= use

        if remaining > 0:
            # Not enough even after blending all three -- nothing's been
            # saved yet, so this just returns without touching the wallet.
            return Response(
                {
                    'detail': 'Insufficient funds.',
                    'wallet': _wallet_summary(request.user),
                    'cost': cost,
                },
                status=status.HTTP_402_PAYMENT_REQUIRED
            )

        wallet.save(update_fields=['black_ink_balance', 'gold_ink_balance', 'quill_balance', 'updated_at'])

        is_mixed = sum(1 for used in (black_used, gold_used, quill_used) if used > 0) > 1
        notes_suffix = ' (mixed currency unlock)' if is_mixed else ''

        if black_used > 0:
            Transaction.objects.create(
                user=request.user,
                transaction_type='chapter_unlock',
                currency_type='black_ink',
                amount=-black_used,
                balance_after=wallet.black_ink_balance,
                notes=f'Unlocked chapter {chapter.chapter_number} of "{chapter.book.title}"{notes_suffix}'
            )
        if gold_used > 0:
            Transaction.objects.create(
                user=request.user,
                transaction_type='chapter_unlock',
                currency_type='gold_ink',
                amount=-gold_used,
                balance_after=wallet.gold_ink_balance,
                notes=f'Unlocked chapter {chapter.chapter_number} of "{chapter.book.title}"{notes_suffix}'
            )
        if quill_used > 0:
            Transaction.objects.create(
                user=request.user,
                transaction_type='chapter_unlock',
                currency_type='quills',
                amount=-quill_used,
                balance_after=wallet.quill_balance,
                notes=f'Unlocked chapter {chapter.chapter_number} of "{chapter.book.title}"{notes_suffix}'
            )

        progress.book = chapter.book
        progress.is_unlocked = True
        progress.unlocked_at = timezone.now()
        progress.black_ink_spent = black_used
        progress.gold_ink_spent = gold_used
        progress.quills_spent = quill_used
        progress.save(update_fields=[
            'book', 'is_unlocked', 'unlocked_at',
            'black_ink_spent', 'gold_ink_spent', 'quills_spent',
        ])

        UserBook.objects.get_or_create(user=request.user, book=chapter.book)

        # TODO: author payout calculation should be triggered from here --
        # this is the point where a chapter purchase becomes real money
        # owed to the author. Not yet built; needs its own design pass
        # (payout rate, founding author bonus stacking, batching/timing).

    return Response({
        'detail': 'Chapter unlocked.',
        'used': {
            'black_ink': black_used,
            'gold_ink': gold_used,
            'quills': quill_used,
        },
        'wallet': {
            'quill_balance': wallet.quill_balance,
            'gold_ink_balance': wallet.gold_ink_balance,
            'black_ink_balance': wallet.black_ink_balance,
        }
    }, status=status.HTTP_200_OK)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def chapter_screenshot(request, chapter_id):
    """
    The app reports a screenshot taken while a chapter was open. Android
    blocks screenshots in the reader (expo-screen-capture), so in practice
    this comes from iOS, which can only detect them. Logged as a statsApp
    Event (event_type 'chapter_screenshot') -- admins review repeat
    offenders in Django admin (Stats → Events, filter by event type).
    Never blocks the reader; always 204 for a real chapter.
    """
    chapter = get_object_or_404(Chapter.objects.select_related('book'), id=chapter_id)
    log_event(
        request.user,
        'chapter_screenshot',
        platform=request.headers.get('X-Client-Platform', 'unknown'),
        chapter_id=chapter.id,
        book_id=chapter.book_id,
        book_title=chapter.book.title,
    )
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def report_book(request, book_id):
    """
    A reader reports a book (Apple 1.2 / Google UGC). Body:
      {"reason": "<BookReport.REASON_CHOICES code>", "note": "optional"}
    One open report per reader per book -- reporting again updates the note.
    Notifies admins/moderators with notification code 'flagged_content';
    reports are reviewed in Django admin (Books → Book reports).
    """
    import threading
    from utils.email_utils import send_notification

    book = get_object_or_404(Book, id=book_id, status='approved')
    reason = request.data.get('reason')
    note = (request.data.get('note') or '').strip()[:1000]

    valid_reasons = dict(BookReport.REASON_CHOICES)
    if reason not in valid_reasons:
        return Response(
            {'error': 'Please choose a reason for your report.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    report = BookReport.objects.filter(book=book, reporter=request.user, status='open').first()
    if report:
        report.reason = reason
        report.note = note or report.note
        report.save()
    else:
        report = BookReport.objects.create(book=book, reporter=request.user, reason=reason, note=note)
        thread = threading.Thread(
            target=send_notification,
            kwargs={
                'notification_code': 'flagged_content',
                'user': request.user,
                'context': {
                    'content_type': 'book',
                    'book_title': book.title,
                    'reason': valid_reasons[reason],
                    'note': note,
                    'report_id': report.id,
                },
            },
        )
        thread.daemon = True
        thread.start()

    return Response(
        {'message': 'Thanks for letting us know. Our team will review this book.'},
        status=status.HTTP_201_CREATED
    )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reader_stats(request):
    from statsApp.utils import get_reading_streak
    from currencyApp.models import DailyLoginReward

    books_read = UserBook.objects.filter(user=request.user, is_completed=True).count()
    reading_streak = get_reading_streak(request.user)

    login_reward = DailyLoginReward.objects.filter(user=request.user).first()
    login_streak = login_reward.current_streak_day if login_reward else 0
    # Black Ink from daily logins held until the user verifies their email.
    pending_login_reward = login_reward.pending_black_ink if login_reward else 0

    return Response({
        'books_read': books_read,
        'reading_streak': reading_streak,
        'login_streak': login_streak,
        'pending_login_reward': pending_login_reward,
    })


# ─── Helper ──────────────────────────────────────────────────────────────────

def _wallet_summary(user):
    try:
        w = user.wallet
        return {
            'quill_balance': w.quill_balance,
            'gold_ink_balance': w.gold_ink_balance,
            'black_ink_balance': w.black_ink_balance,
        }
    except Exception:
        return {'quill_balance': 0, 'gold_ink_balance': 0, 'black_ink_balance': 0}