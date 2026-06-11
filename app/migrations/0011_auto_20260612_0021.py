from django.contrib.postgres.operations import UnaccentExtension
from django.db import migrations

class Migration(migrations.Migration):
    dependencies = [
        ('app', '0010_alter_order_payment_method'),
    ]
    operations = [
        UnaccentExtension(),
    ]