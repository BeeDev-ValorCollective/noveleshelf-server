from django.db import migrations


# Makes sure the 'flagged_content' NotificationType exists on every
# environment (it was only in db_dumps/seed_notificationApp.sql). Used by
# books/reader/books/<id>/report/ (Report this book). get_or_create, so an
# existing row -- and any admin edits to it -- are left alone.
CODE = 'flagged_content'


def create_type(apps, schema_editor):
    NotificationType = apps.get_model('notificationApp', 'NotificationType')
    NotificationType.objects.get_or_create(
        code=CODE,
        defaults={
            'label': 'Flagged Content',
            'description': 'Triggered when a reader reports a book (later: reviews and comments).',
            'recipient_type': 'admin',
            'sends_to_user': False,
            'sends_to_admins': True,
            'is_active': True,
        },
    )


def noop(apps, schema_editor):
    # Don't delete on reverse -- the row may predate this migration (seed SQL).
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('notificationApp', '0002_account_reactivation_requested_type'),
    ]

    operations = [
        migrations.RunPython(create_type, noop),
    ]
