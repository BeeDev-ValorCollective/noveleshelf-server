from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.utils import timezone
from booksApp.models import (
    Book, BookPage, BookGenre, BookRelationshipTag, BookKeyword,
    Chapter, Genre, ContentRating, RelationshipTag, Keyword
)
from booksApp.serializers import (
    BookSerializer, ChapterSerializer,
    ChapterDetailSerializer, BookPageSerializer,
    GenreSerializer, ContentRatingSerializer,
    RelationshipTagSerializer, KeywordSerializer
)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def get_active_author_profile(user, author_type):
    """
    Returns (profile, profile_type) based on author_type passed in request.
    If user only has one profile type, author_type is optional.
    Returns (None, None) if profile not found.
    """
    # Inactive profiles (author left the platform) don't count -- see
    # userApp/author_access.py.
    has_paid = hasattr(user, 'author_profile') and user.author_profile.is_active
    has_free = hasattr(user, 'free_author_profile') and user.free_author_profile.is_active

    if not has_paid and not has_free:
        return None, None

    # Asked for a specific profile that's missing or inactive -- don't fall
    # back to the other one (e.g. left as paid author, still a free author).
    if author_type == 'paid' and not has_paid:
        return None, None
    if author_type == 'free' and not has_free:
        return None, None

    # if user only has one profile type, use it regardless of author_type
    if has_paid and not has_free:
        return user.author_profile, 'paid'
    if has_free and not has_paid:
        return user.free_author_profile, 'free'

    # user has both — author_type is required
    if not author_type:
        return None, 'both'

    if author_type == 'paid':
        return user.author_profile, 'paid'
    elif author_type == 'free':
        return user.free_author_profile, 'free'

    return None, None


def get_book_for_author(book_id, user, author_type):
    """
    Returns book if it belongs to the user's active author profile.
    Returns None if not found or not owned by user.
    """
    profile, profile_type = get_active_author_profile(user, author_type)

    if not profile:
        return None, profile_type

    try:
        if profile_type == 'paid':
            return Book.objects.get(id=book_id, author_profile=profile), profile_type
        else:
            return Book.objects.get(id=book_id, free_author_profile=profile), profile_type
    except Book.DoesNotExist:
        return None, profile_type


def author_type_error_response():
    return Response(
        {'error': 'author_type is required when you have both paid and free author profiles. Must be paid or free.'},
        status=status.HTTP_400_BAD_REQUEST
    )


def not_author_error_response():
    return Response(
        {'error': 'You must be an author to perform this action'},
        status=status.HTTP_403_FORBIDDEN
    )


# ─── Book Management ──────────────────────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def create_book(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    title = request.data.get('title')

    if not title:
        return Response(
            {'error': 'title is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    description = request.data.get('description')
    cover_image = request.data.get('cover_image')
    content_rating_id = request.data.get('content_rating_id')
    free_chapters = request.data.get('free_chapters')

    content_rating = None
    if content_rating_id:
        try:
            content_rating = ContentRating.objects.get(id=content_rating_id, is_active=True)
        except ContentRating.DoesNotExist:
            return Response(
                {'error': 'Content rating not found'},
                status=status.HTTP_404_NOT_FOUND
            )

    if profile_type == 'paid':
        book = Book(
            author_profile=profile,
            title=title,
            description=description,
            content_rating=content_rating,
            status='draft',
            book_tier=profile.tier,  # pull from author profile
            free_chapters=profile.free_chapters if profile.free_chapters is not None else 10,
            cover_image=cover_image if cover_image else 'bookCovers/paid/default.png'
        )
    else:
        book = Book(
            free_author_profile=profile,
            title=title,
            description=description,
            content_rating=content_rating,
            status='approved',
            book_tier=None,  # free author books have no tier
            free_chapters=0,
            cover_image=cover_image if cover_image else 'bookCovers/free/default.png'
        )

    if free_chapters is not None:
        try:
            book.free_chapters = int(free_chapters)
        except ValueError:
            return Response(
                {'error': 'free_chapters must be a number'},
                status=status.HTTP_400_BAD_REQUEST
            )

    book.save()

    return Response({
        'message': f'Book "{book.title}" created successfully',
        'book': BookSerializer(book).data
    }, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def list_my_books(request):
    author_type = request.query_params.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    if profile_type == 'paid':
        books = Book.objects.filter(author_profile=profile).order_by('-created_at')
    else:
        books = Book.objects.filter(free_author_profile=profile).order_by('-created_at')

    status_filter = request.query_params.get('status')
    if status_filter:
        books = books.filter(status=status_filter)

    return Response({
        'count': books.count(),
        'books': BookSerializer(books, many=True).data
    })


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def update_book(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')

    if not book_id:
        return Response(
            {'error': 'book_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if book.status == 'rejected':
        return Response(
            {'error': 'Rejected books cannot be edited'},
            status=status.HTTP_400_BAD_REQUEST
        )

    title = request.data.get('title')
    description = request.data.get('description')
    cover_image = request.data.get('cover_image')
    content_rating_id = request.data.get('content_rating_id')
    free_chapters = request.data.get('free_chapters')

    if title is not None:
        book.title = title

    if description is not None:
        book.description = description

    if cover_image:
        book.cover_image = cover_image

    if content_rating_id is not None:
        try:
            book.content_rating = ContentRating.objects.get(id=content_rating_id, is_active=True)
        except ContentRating.DoesNotExist:
            return Response(
                {'error': 'Content rating not found'},
                status=status.HTTP_404_NOT_FOUND
            )

    if free_chapters is not None:
        try:
            book.free_chapters = int(free_chapters)
        except ValueError:
            return Response(
                {'error': 'free_chapters must be a number'},
                status=status.HTTP_400_BAD_REQUEST
            )

    if book.status == 'pending_approval':
        book.has_pending_changes = True

    book.save()

    return Response({
        'message': f'Book "{book.title}" updated successfully',
        'book': BookSerializer(book).data
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def submit_book(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile or profile_type != 'paid':
        return Response(
            {'error': 'Only paid authors can submit books for approval'},
            status=status.HTTP_403_FORBIDDEN
        )

    book_id = request.data.get('book_id')

    if not book_id:
        return Response(
            {'error': 'book_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if book.status not in ['draft', 'changes_requested']:
        return Response(
            {'error': f'Books with status "{book.status}" cannot be submitted for approval'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book.status = 'pending_approval'
    book.submitted_at = timezone.now()
    book.has_pending_changes = False
    book.save()

    return Response({
        'message': f'Book "{book.title}" submitted for approval successfully',
        'book': BookSerializer(book).data
    })


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_book(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')

    if not book_id:
        return Response(
            {'error': 'book_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if book.chapters.filter(status='published').exists():
        return Response(
            {'error': 'Books with published chapters cannot be deleted'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book_title = book.title
    book.delete()

    return Response({
        'message': f'Book "{book_title}" deleted successfully'
    })


# ─── Genre / Tag / Keyword Management ────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_genre(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')
    genre_id = request.data.get('genre_id')

    if not book_id or not genre_id:
        return Response(
            {'error': 'book_id and genre_id are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        genre = Genre.objects.get(id=genre_id, is_active=True)
    except Genre.DoesNotExist:
        return Response(
            {'error': 'Genre not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if BookGenre.objects.filter(book=book, genre=genre).exists():
        return Response(
            {'error': 'This genre is already added to the book'},
            status=status.HTTP_400_BAD_REQUEST
        )

    BookGenre.objects.create(book=book, genre=genre)

    return Response({
        'message': f'Genre "{genre.name}" added to "{book.title}" successfully',
        'book': BookSerializer(book).data
    })


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def remove_genre(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')
    genre_id = request.data.get('genre_id')

    if not book_id or not genre_id:
        return Response(
            {'error': 'book_id and genre_id are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        book_genre = BookGenre.objects.get(book=book, genre_id=genre_id)
    except BookGenre.DoesNotExist:
        return Response(
            {'error': 'Genre not found on this book'},
            status=status.HTTP_404_NOT_FOUND
        )

    book_genre.delete()

    return Response({
        'message': 'Genre removed successfully',
        'book': BookSerializer(book).data
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_relationship_tag(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')
    tag_id = request.data.get('tag_id')

    if not book_id or not tag_id:
        return Response(
            {'error': 'book_id and tag_id are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        tag = RelationshipTag.objects.get(id=tag_id, is_active=True)
    except RelationshipTag.DoesNotExist:
        return Response(
            {'error': 'Relationship tag not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if BookRelationshipTag.objects.filter(book=book, tag=tag).exists():
        return Response(
            {'error': 'This tag is already added to the book'},
            status=status.HTTP_400_BAD_REQUEST
        )

    BookRelationshipTag.objects.create(book=book, tag=tag)

    return Response({
        'message': f'Tag "{tag.name}" added to "{book.title}" successfully',
        'book': BookSerializer(book).data
    })


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def remove_relationship_tag(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')
    tag_id = request.data.get('tag_id')

    if not book_id or not tag_id:
        return Response(
            {'error': 'book_id and tag_id are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        book_tag = BookRelationshipTag.objects.get(book=book, tag_id=tag_id)
    except BookRelationshipTag.DoesNotExist:
        return Response(
            {'error': 'Tag not found on this book'},
            status=status.HTTP_404_NOT_FOUND
        )

    book_tag.delete()

    return Response({
        'message': 'Tag removed successfully',
        'book': BookSerializer(book).data
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_keyword(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')
    keyword_id = request.data.get('keyword_id')

    if not book_id or not keyword_id:
        return Response(
            {'error': 'book_id and keyword_id are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        keyword = Keyword.objects.get(id=keyword_id, is_active=True)
    except Keyword.DoesNotExist:
        return Response(
            {'error': 'Keyword not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if BookKeyword.objects.filter(book=book, keyword=keyword).exists():
        return Response(
            {'error': 'This keyword is already added to the book'},
            status=status.HTTP_400_BAD_REQUEST
        )

    BookKeyword.objects.create(book=book, keyword=keyword)

    return Response({
        'message': f'Keyword "{keyword.name}" added to "{book.title}" successfully',
        'book': BookSerializer(book).data
    })


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def remove_keyword(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')
    keyword_id = request.data.get('keyword_id')

    if not book_id or not keyword_id:
        return Response(
            {'error': 'book_id and keyword_id are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        book_keyword = BookKeyword.objects.get(book=book, keyword_id=keyword_id)
    except BookKeyword.DoesNotExist:
        return Response(
            {'error': 'Keyword not found on this book'},
            status=status.HTTP_404_NOT_FOUND
        )

    book_keyword.delete()

    return Response({
        'message': 'Keyword removed successfully',
        'book': BookSerializer(book).data
    })

# ─── Chapter Management ───────────────────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_chapter(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')

    if not book_id:
        return Response(
            {'error': 'book_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    # paid author books must be approved before adding chapters
    if profile_type == 'paid' and book.status not in ['approved', 'changes_requested', 'pending_approval']:
        return Response(
            {'error': 'Book must be submitted for approval before adding chapters'},
            status=status.HTTP_400_BAD_REQUEST
        )

    content = request.data.get('content')

    if not content:
        return Response(
            {'error': 'content is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    title = request.data.get('title')
    is_final = request.data.get('is_final', False)

    # check if book is already complete
    if book.is_complete:
        return Response(
            {'error': 'Cannot add chapters to a completed book'},
            status=status.HTTP_400_BAD_REQUEST
        )

    chapter = Chapter(
        book=book,
        title=title if title else None,
        content=content,
        is_final=is_final in [True, 'true', 'True', '1']
    )

    # is_free set by signal based on chapter_number vs free_chapters
    # for free authors all chapters are free
    if profile_type == 'free':
        chapter.is_free = True

    chapter.save()

    return Response({
        'message': f'Chapter {chapter.chapter_number} created successfully',
        'chapter': ChapterDetailSerializer(chapter).data
    }, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def list_my_chapters(request):
    author_type = request.query_params.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.query_params.get('book_id')

    if not book_id:
        return Response(
            {'error': 'book_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    chapters = book.chapters.all()

    status_filter = request.query_params.get('status')
    if status_filter:
        chapters = chapters.filter(status=status_filter)

    return Response({
        'count': chapters.count(),
        'chapters': ChapterDetailSerializer(chapters, many=True).data
    })


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def update_chapter(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    chapter_id = request.data.get('chapter_id')

    if not chapter_id:
        return Response(
            {'error': 'chapter_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        chapter = Chapter.objects.get(id=chapter_id)
    except Chapter.DoesNotExist:
        return Response(
            {'error': 'Chapter not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    # verify chapter belongs to this author
    book, _ = get_book_for_author(chapter.book.id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Chapter not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    title = request.data.get('title')
    content = request.data.get('content')
    is_final = request.data.get('is_final')
    unlock_cost = request.data.get('unlock_cost')

    if title is not None:
        chapter.title = title if title else None

    if content is not None:
        chapter.content = content

    if is_final is not None:
        # once a book is complete is_final cannot be unset
        if book.is_complete and is_final in [False, 'false', 'False', '0']:
            return Response(
                {'error': 'Cannot unmark final chapter once book is marked complete'},
                status=status.HTTP_400_BAD_REQUEST
            )
        chapter.is_final = is_final in [True, 'true', 'True', '1']

    if unlock_cost is not None:
        try:
            chapter.unlock_cost = int(unlock_cost)
        except ValueError:
            return Response(
                {'error': 'unlock_cost must be a number'},
                status=status.HTTP_400_BAD_REQUEST
            )

    chapter.save()

    return Response({
        'message': f'Chapter {chapter.chapter_number} updated successfully',
        'chapter': ChapterDetailSerializer(chapter).data
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def publish_chapter(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    chapter_id = request.data.get('chapter_id')

    if not chapter_id:
        return Response(
            {'error': 'chapter_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        chapter = Chapter.objects.get(id=chapter_id)
    except Chapter.DoesNotExist:
        return Response(
            {'error': 'Chapter not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    book, _ = get_book_for_author(chapter.book.id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Chapter not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    # book must be approved to publish chapters
    if book.status != 'approved':
        return Response(
            {'error': 'Book must be approved before publishing chapters'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if chapter.status == 'published':
        return Response(
            {'error': 'Chapter is already published'},
            status=status.HTTP_400_BAD_REQUEST
        )

    chapter.status = 'published'
    chapter.save()

    return Response({
        'message': f'Chapter {chapter.chapter_number} published successfully',
        'chapter': ChapterDetailSerializer(chapter).data
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def unpublish_chapter(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    chapter_id = request.data.get('chapter_id')

    if not chapter_id:
        return Response(
            {'error': 'chapter_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        chapter = Chapter.objects.get(id=chapter_id)
    except Chapter.DoesNotExist:
        return Response(
            {'error': 'Chapter not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    book, _ = get_book_for_author(chapter.book.id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Chapter not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if chapter.status == 'draft':
        return Response(
            {'error': 'Chapter is already unpublished'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # cannot unpublish if chapter has been unlocked by readers
    from booksApp.models import UserReadingProgress
    if UserReadingProgress.objects.filter(chapter=chapter, is_unlocked=True).exists():
        return Response(
            {'error': 'Cannot unpublish a chapter that has been unlocked by readers'},
            status=status.HTTP_400_BAD_REQUEST
        )

    chapter.status = 'draft'
    chapter.published_at = None
    chapter.save()

    return Response({
        'message': f'Chapter {chapter.chapter_number} unpublished successfully',
        'chapter': ChapterDetailSerializer(chapter).data
    })


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_chapter(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    chapter_id = request.data.get('chapter_id')

    if not chapter_id:
        return Response(
            {'error': 'chapter_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        chapter = Chapter.objects.get(id=chapter_id)
    except Chapter.DoesNotExist:
        return Response(
            {'error': 'Chapter not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    book, _ = get_book_for_author(chapter.book.id, request.user, author_type)

    if not book:
        return Response(
            {'error': 'Chapter not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    # cannot delete published chapters
    if chapter.status == 'published':
        return Response(
            {'error': 'Published chapters cannot be deleted'},
            status=status.HTTP_400_BAD_REQUEST
        )

    chapter_number = chapter.chapter_number
    chapter.delete()

    return Response({
        'message': f'Chapter {chapter_number} deleted successfully'
    })

# ─── Page Management ──────────────────────────────────────────────────────────

VALID_PAGE_TYPES = ['prologue', 'authors_note', 'dedication', 'acknowledgements', 'next_book_teaser']

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_update_book_page(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')
    page_type = request.data.get('page_type')
    content = request.data.get('content')

    if not book_id or not page_type or not content:
        return Response(
            {'error': 'book_id, page_type and content are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if page_type not in VALID_PAGE_TYPES:
        return Response(
            {'error': f'Invalid page_type. Must be one of: {", ".join(VALID_PAGE_TYPES)}'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)
    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    page, created = BookPage.objects.update_or_create(
        book=book,
        page_type=page_type,
        defaults={'content': content}
    )

    page_type_display = dict(BookPage.PAGE_TYPES).get(page_type, page_type).title()

    return Response(
        {
            'message': f'{page_type_display} saved successfully',
            'page': BookPageSerializer(page).data
        },
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def publish_book_page(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')
    page_type = request.data.get('page_type')

    if not book_id or not page_type:
        return Response(
            {'error': 'book_id and page_type are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)
    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        page = BookPage.objects.get(book=book, page_type=page_type)
    except BookPage.DoesNotExist:
        return Response(
            {'error': 'Page not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if page.is_published:
        return Response(
            {'error': 'Page is already published'},
            status=status.HTTP_400_BAD_REQUEST
        )

    page.is_published = True
    page.save()

    page_type_display = dict(BookPage.PAGE_TYPES).get(page_type, page_type).title()

    return Response({
        'message': f'{page_type_display} published successfully',
        'page': BookPageSerializer(page).data
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def unpublish_book_page(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')
    page_type = request.data.get('page_type')

    if not book_id or not page_type:
        return Response(
            {'error': 'book_id and page_type are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)
    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        page = BookPage.objects.get(book=book, page_type=page_type)
    except BookPage.DoesNotExist:
        return Response(
            {'error': 'Page not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    if not page.is_published:
        return Response(
            {'error': 'Page is already unpublished'},
            status=status.HTTP_400_BAD_REQUEST
        )

    page.is_published = False
    page.save()

    page_type_display = dict(BookPage.PAGE_TYPES).get(page_type, page_type).title()

    return Response({
        'message': f'{page_type_display} unpublished successfully',
        'page': BookPageSerializer(page).data
    })


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_book_page(request):
    author_type = request.data.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)

    if profile_type == 'both':
        return author_type_error_response()

    if not profile:
        return not_author_error_response()

    book_id = request.data.get('book_id')
    page_type = request.data.get('page_type')

    if not book_id or not page_type:
        return Response(
            {'error': 'book_id and page_type are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    book, _ = get_book_for_author(book_id, request.user, author_type)
    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        page = BookPage.objects.get(book=book, page_type=page_type)
    except BookPage.DoesNotExist:
        return Response(
            {'error': 'Page not found'},
            status=status.HTTP_404_NOT_FOUND
        )

    page_type_display = dict(BookPage.PAGE_TYPES).get(page_type, page_type).title()
    page.delete()

    return Response({'message': f'{page_type_display} deleted successfully'})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_book(request, book_id):
    author_type = request.query_params.get('author_type')
    profile, profile_type = get_active_author_profile(request.user, author_type)
 
    if profile_type == 'both':
        return author_type_error_response()
 
    if not profile:
        return not_author_error_response()
 
    book, _ = get_book_for_author(book_id, request.user, author_type)
 
    if not book:
        return Response(
            {'error': 'Book not found'},
            status=status.HTTP_404_NOT_FOUND
        )
 
    return Response({'book': BookSerializer(book).data})