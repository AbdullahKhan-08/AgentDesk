import django.db.models.deletion
from django.db import migrations, models


def assign_nulls_to_coolbreeze(apps, schema_editor):
    Company = apps.get_model("accounts", "Company")
    Conversation = apps.get_model("support", "Conversation")

    coolbreeze, _ = Company.objects.get_or_create(name="CoolBreeze AC")
    Conversation.objects.filter(company__isnull=True).update(company=coolbreeze)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
        ("support", "0003_add_company_fk"),
    ]

    operations = [
        migrations.RunPython(
            assign_nulls_to_coolbreeze,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="conversation",
            name="company",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="conversations",
                to="accounts.company",
            ),
        ),
    ]
