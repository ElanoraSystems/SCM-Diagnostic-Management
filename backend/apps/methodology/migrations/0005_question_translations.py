from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("methodology", "0004_programme_config"),
    ]

    operations = [
        migrations.AddField(
            model_name="question",
            name="translations",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
