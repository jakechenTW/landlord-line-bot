from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0002_notificationdelivery_claimed_at_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="notificationdelivery",
            name="first_attempted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
