from django.db import migrations, models


def forwards_backfill_display_name(apps, schema_editor):
    Company = apps.get_model("accounts", "Company")
    for company in Company.objects.all().iterator():
        if not (company.display_name or "").strip():
            Company.objects.filter(pk=company.pk).update(
                display_name=company.name,
            )


def backwards_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="company",
            name="display_name",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="company",
            name="agent_name",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="company",
            name="profile_locked",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(
            forwards_backfill_display_name,
            backwards_noop,
        ),
    ]
