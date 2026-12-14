from django.db import migrations


# Creates the NotificationType row used by auth/request-reactivation/, so it
# exists automatically on every environment instead of being added by hand in
# Django admin. send_notification() looks types up by `code` and silently
# skips any code that has no active row.
CODE = 'account_reactivation_requested'


def create_type(apps, schema_editor):
    NotificationType = apps.get_model('notificationApp', 'NotificationType')
    NotificationType.objects.get_or_create(
        code=CODE,
        defaults={
            'label': 'Account reactivation requested',
            'description': (
                'A user deactivated for not verifying their email asked to be '
                'reactivated from the login screen.'
            ),
            'recipient_type': 'admin',
            'sends_to_user': False,
            'sends_to_admins': True,
            'is_active': True,
        },
    )


def remove_type(apps, schema_editor):
    NotificationType = apps.get_model('notificationApp', 'NotificationType')
    NotificationType.objects.filter(code=CODE).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('notificationApp', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(create_type, remove_type),
    ]
