from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("jobcards", "0004_telecrmleadsync_period_identity")]

    operations = [
        migrations.DeleteModel(name="TelecrmLeadSync"),
    ]
