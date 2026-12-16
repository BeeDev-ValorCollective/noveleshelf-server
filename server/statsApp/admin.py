# statsApp/admin.py
from django.contrib import admin
import csv

from django import forms
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.template.response import TemplateResponse
from django.utils import timezone

from booksApp.models import Book
from userApp.models import AuthorProfile, FreeAuthorProfile, User
from .models import DailyActivity, Event, UserSession, ReadEvent, ChapterStatsReport
from .periods import period_range, date_range
from .services.spending import GROUP_BY, spending_summary, reading_summary


@admin.register(DailyActivity)
class DailyActivityAdmin(admin.ModelAdmin):
    list_display = ['user', 'activity_type', 'platform', 'date', 'occurrence_count', 'updated_at']
    list_filter = ['activity_type', 'platform', 'date']
    search_fields = ['user__email']
    readonly_fields = ['created_at', 'updated_at']

    # View access is controlled entirely through Django's Group permissions
    # (grant "Can view daily activity" to whichever staff group should see it).
    # Superusers see it automatically since they bypass all permission checks.
    # Add/change/delete stay locked for everyone — this is a read-only log.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ['user', 'event_type', 'platform', 'created_at']
    list_filter = ['event_type', 'platform', 'created_at']
    search_fields = ['user__email', 'event_type']
    readonly_fields = ['user', 'event_type', 'platform', 'metadata', 'created_at']

    # Same pattern as DailyActivityAdmin — group-controlled view access,
    # add/change/delete always locked regardless of group permissions.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class TestFlagActionsMixin:
    """
    "Mark as test" / "Mark as real" bulk actions for the otherwise read-only
    UserSession and ReadEvent admins. Shown to superusers and to staff whose
    group has "Can mark stats data as test or real"
    (statsApp.flag_test_data, defined on UserSession).
    """
    actions = ['mark_as_test', 'mark_as_real']

    def has_flag_test_permission(self, request):
        return request.user.has_perm('statsApp.flag_test_data')

    @admin.action(description='Mark selected as test', permissions=['flag_test'])
    def mark_as_test(self, request, queryset):
        count = queryset.update(is_test=True)
        self.message_user(request, f'Marked {count} as test.')

    @admin.action(description='Mark selected as real', permissions=['flag_test'])
    def mark_as_real(self, request, queryset):
        count = queryset.update(is_test=False)
        self.message_user(request, f'Marked {count} as real.')


@admin.register(UserSession)
class UserSessionAdmin(TestFlagActionsMixin, admin.ModelAdmin):
    list_display = ['user', 'platform', 'started_at', 'last_seen_at', 'is_test', 'continued_from_platform']
    list_filter = ['is_test', 'platform', 'started_at']
    search_fields = ['user__email']
    readonly_fields = ['user', 'platform', 'started_at', 'last_seen_at', 'is_test', 'continued_from']
    # list_select_related avoids a user query per row on large lists.
    list_select_related = ['user', 'continued_from']

    @admin.display(description='Handoff from')
    def continued_from_platform(self, obj):
        # Platform of the session this one was handed off from, if any.
        return obj.continued_from.platform if obj.continued_from else ''

    # Same pattern as DailyActivityAdmin -- read-only log.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReadEvent)
class ReadEventAdmin(TestFlagActionsMixin, admin.ModelAdmin):
    list_display = ['user', 'book', 'chapter', 'kind', 'platform', 'is_test', 'created_at']
    list_filter = ['is_test', 'kind', 'platform', 'created_at']
    search_fields = ['user__email', 'book__title']
    readonly_fields = ['user', 'book', 'chapter', 'kind', 'platform', 'is_test', 'created_at']
    list_select_related = ['user', 'book', 'chapter']

    # Same pattern as DailyActivityAdmin -- read-only log.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False



# ─── Chapter stats report ────────────────────────────────────────────────────
# Interim admin view of statsApp/services/spending.py while we decide what each
# role's screens show. Read-only; CSV export uses the same rows as the page.

SPENDING_METRICS = ['black_ink', 'gold_ink', 'quills', 'paid_unlocks', 'free_unlocks']
READING_METRICS = ['reads', 'readers']
METRIC_LABELS = {
    'black_ink': 'Black Ink spent',
    'gold_ink': 'Gold Ink spent',
    'quills': 'Quills spent',
    'paid_unlocks': 'Paid unlocks',
    'free_unlocks': 'Free unlocks',
    'reads': 'Reads',
    'readers': 'Readers',
}
# Label columns shown for each group_by, built from the row in _label_cells().
LABEL_COLUMNS = {
    None: [],
    'author': ['Author', 'Author type'],
    'book': ['Book'],
    'chapter': ['Book', 'Chapter'],
    'user': ['User'],
    'day': ['Day (UTC)'],
}


def _author_choices():
    choices = [('', 'All authors')]
    for p in AuthorProfile.objects.order_by('pen_name', 'author_username'):
        choices.append((f'paid:{p.pk}', f'{p.pen_name or p.author_username or p.user_id} (author)'))
    for p in FreeAuthorProfile.objects.order_by('pen_name', 'author_username'):
        choices.append((f'free:{p.pk}', f'{p.pen_name or p.author_username or p.user_id} (free author)'))
    return choices


class ChapterStatsReportForm(forms.Form):
    period = forms.ChoiceField(
        choices=[
            ('current_month', 'Current month'),
            ('last_month', 'Last month'),
            ('ytd', 'Year to date'),
            ('lifetime', 'Lifetime'),
            ('custom', 'Custom dates'),
        ],
        initial='current_month',
    )
    date_from = forms.DateField(required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    date_to = forms.DateField(required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    group_by = forms.ChoiceField(
        required=False,
        choices=[('', 'Totals only'), ('author', 'Author'), ('book', 'Book'),
                 ('chapter', 'Chapter'), ('user', 'User'), ('day', 'Day')],
        initial='book',
    )
    author = forms.ChoiceField(required=False)
    book = forms.ModelChoiceField(
        queryset=Book.objects.order_by('title'), required=False, empty_label='All books',
    )
    user_email = forms.EmailField(required=False, label='User email')
    include_test = forms.BooleanField(
        required=False, label='Include test accounts',
        help_text='Users with "exclude from stats" ticked are left out unless this is checked.',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Built per request so new authors show up without a restart.
        self.fields['author'].choices = _author_choices()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('period') == 'custom':
            if not cleaned.get('date_from') and not cleaned.get('date_to'):
                raise forms.ValidationError('Pick at least one date for a custom range.')
            if cleaned.get('date_from') and cleaned.get('date_to') and cleaned['date_from'] > cleaned['date_to']:
                raise forms.ValidationError('"From" must be on or before "To".')

        email = cleaned.get('user_email')
        if email:
            user = User.objects.filter(email__iexact=email).first()
            if not user:
                self.add_error('user_email', 'No user with that email.')
            cleaned['user'] = user
        return cleaned

    def query_args(self):
        """(start, end, group_by, filters) for the spending/reading queries.
        filters includes include_test, which the queries take as a keyword."""
        data = self.cleaned_data
        if data['period'] == 'custom':
            start, end = date_range(data.get('date_from'), data.get('date_to'))
        else:
            start, end = period_range(data['period'])

        filters = {}
        author = data.get('author') or ''
        if author.startswith('paid:'):
            filters['author_profile_id'] = int(author.split(':', 1)[1])
        elif author.startswith('free:'):
            filters['free_author_profile_id'] = int(author.split(':', 1)[1])
        if data.get('book'):
            filters['book_id'] = data['book'].pk
        if data.get('user'):
            filters['user_id'] = data['user'].pk
        filters['include_test'] = bool(data.get('include_test'))

        return start, end, data.get('group_by') or None, filters


def _label_cells(group_by, row):
    if group_by == 'author':
        if row.get('book__author_profile_id'):
            name = row.get('book__author_profile__pen_name') or row.get('book__author_profile__author_username')
            return [name or f"Author #{row['book__author_profile_id']}", 'Author']
        name = row.get('book__free_author_profile__pen_name') or row.get('book__free_author_profile__author_username')
        return [name or f"Free author #{row.get('book__free_author_profile_id')}", 'Free author']
    if group_by == 'book':
        return [row.get('book__title') or f"Book #{row.get('book_id')}"]
    if group_by == 'chapter':
        chapter = f"Ch. {row.get('chapter__chapter_number')}"
        if row.get('chapter__title'):
            chapter += f" — {row['chapter__title']}"
        return [row.get('book__title') or f"Book #{row.get('book_id')}", chapter]
    if group_by == 'user':
        return [row.get('user__email') or f"User #{row.get('user_id')}"]
    if group_by == 'day':
        return [row['day'].isoformat() if row.get('day') else '']
    return []


def _merged_rows(start, end, group_by, filters):
    """
    One row per group with spending and reading side by side. A group can
    appear in only one of the two queries (e.g. a book unlocked this month
    but not read yet), so missing metrics default to 0.
    """
    key_fields = GROUP_BY[group_by]
    merged = {}

    for source, metrics in (
        (spending_summary(start, end, group_by, **filters), SPENDING_METRICS),
        (reading_summary(start, end, group_by, **filters), READING_METRICS),
    ):
        for row in source:
            key = tuple(row.get(f) for f in key_fields)
            entry = merged.setdefault(key, {**{f: row.get(f) for f in key_fields},
                                            **{m: 0 for m in SPENDING_METRICS + READING_METRICS}})
            for m in metrics:
                entry[m] = row[m]

    def sort_key(entry):
        # Chapters by book then chapter number (as a number, so Ch. 2 comes
        # before Ch. 10); days oldest-first; everything else by its label.
        labels = [str(c).lower() for c in _label_cells(group_by, entry)]
        if group_by == 'chapter':
            return [labels[0], entry.get('chapter__chapter_number') or 0]
        return labels

    return [
        {
            'labels': _label_cells(group_by, entry),
            'metrics': [entry[m] for m in SPENDING_METRICS + READING_METRICS],
        }
        for entry in sorted(merged.values(), key=sort_key)
    ]


@admin.register(ChapterStatsReport)
class ChapterStatsReportAdmin(admin.ModelAdmin):
    """
    Replaces the list page with the chapter spending/reading report.
    Visible to superusers and to staff groups granted
    "Can view chapter stats report".
    """
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_permission(request):
            raise PermissionDenied

        form = ChapterStatsReportForm(request.GET or {'period': 'current_month', 'group_by': 'book'})
        context = {
            **self.admin_site.each_context(request),
            'opts': self.model._meta,
            'title': 'Chapter stats report',
            'form': form,
            'now_utc': timezone.now(),
        }

        if form.is_valid():
            start, end, group_by, filters = form.query_args()
            columns = LABEL_COLUMNS[group_by] + [METRIC_LABELS[m] for m in SPENDING_METRICS + READING_METRICS]

            spending_totals = spending_summary(start, end, **filters)
            reading_totals = reading_summary(start, end, **filters)
            totals = [spending_totals[m] for m in SPENDING_METRICS] + [reading_totals[m] for m in READING_METRICS]
            rows = _merged_rows(start, end, group_by, filters) if group_by else []

            if request.GET.get('export') == 'csv':
                return self._csv_response(columns, rows, totals, group_by, form.cleaned_data['period'])

            export_params = request.GET.copy()
            export_params['export'] = 'csv'
            if not request.GET:
                export_params.update({'period': 'current_month', 'group_by': 'book'})

            context.update({
                'export_query': export_params.urlencode(),
                'start': start,
                'end': end,
                'group_by': group_by,
                'columns': columns,
                'label_count': len(LABEL_COLUMNS[group_by]),
                'rows': rows,
                'totals': totals,
            })

        return TemplateResponse(request, 'admin/statsApp/chapter_stats_report.html', context)

    def _csv_response(self, columns, rows, totals, group_by, period):
        filename = f"chapter-stats-{period}-{group_by or 'totals'}-{timezone.now():%Y%m%d}.csv"
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        writer = csv.writer(response)
        writer.writerow(columns)
        for row in rows:
            writer.writerow(row['labels'] + row['metrics'])
        label_count = len(LABEL_COLUMNS[group_by])
        writer.writerow((['Total'] + [''] * (label_count - 1) if label_count else []) + totals)
        return response
