import accounts.models
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0003_configurable_max_preferences'),
    ]

    operations = [
        migrations.AddField(
            model_name='course',
            name='preference_deadline',
            field=models.DateTimeField(default=accounts.models.default_preference_deadline),
        ),
    ]
