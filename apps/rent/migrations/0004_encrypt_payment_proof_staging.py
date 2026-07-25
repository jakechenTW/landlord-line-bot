"""Remove pre-release plaintext staging rows, then enforce encrypted storage.

This feature has not shipped. Existing rows can only be development/test leftovers,
so the safe migration policy is deletion rather than requiring a migration key or
silently retaining plaintext.
"""

import django.utils.timezone
from django.db import migrations, models


def delete_legacy_plaintext_staging(apps, schema_editor):
    apps.get_model("rent", "PaymentProofStaging").objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("rent", "0003_paymentproofstaging_alter_paymentreport_options"),
    ]

    operations = [
        migrations.RunPython(
            delete_legacy_plaintext_staging,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.RemoveField(
            model_name="paymentproofstaging",
            name="content",
        ),
        migrations.AddField(
            model_name="paymentproofstaging",
            name="ciphertext",
            field=models.BinaryField(default=b""),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="paymentproofstaging",
            name="expires_at",
            field=models.DateTimeField(default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="paymentproofstaging",
            name="key_version",
            field=models.CharField(default="", max_length=64),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="paymentproofstaging",
            name="next_attempt_at",
            field=models.DateTimeField(default=django.utils.timezone.now),
        ),
        migrations.AddField(
            model_name="paymentproofstaging",
            name="nonce",
            field=models.BinaryField(default=b""),
            preserve_default=False,
        ),
        migrations.AlterModelOptions(
            name="paymentproofstaging",
            options={"ordering": ("next_attempt_at", "created_at", "id")},
        ),
        migrations.AddIndex(
            model_name="paymentproofstaging",
            index=models.Index(
                fields=["next_attempt_at", "expires_at"],
                name="payment_proof_retry_idx",
            ),
        ),
    ]
