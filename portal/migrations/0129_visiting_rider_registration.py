from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("portal", "0128_communitypost_notice_priority")]
    operations = [
        migrations.CreateModel(
            name="VisitingRiderRegistration",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("barn", models.CharField(max_length=160)),
                ("team_name", models.CharField(max_length=160)),
                ("rider_name", models.CharField(max_length=160)),
                ("iea_number", models.CharField(max_length=40)),
                ("show", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="visiting_registrations", to="portal.show")),
                ("classes", models.ManyToManyField(blank=True, related_name="visiting_registrations", to="portal.showclass")),
            ],
            options={
                "ordering": ["barn", "team_name", "rider_name"],
                "constraints": [models.UniqueConstraint(fields=("show", "iea_number"), name="unique_visiting_show_member")],
            },
        ),
    ]
