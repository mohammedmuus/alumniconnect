from django.db import migrations, models


def carry_over(apps, schema_editor):
    SiteSettings = apps.get_model("siteconfig", "SiteSettings")
    BankAccount = apps.get_model("siteconfig", "BankAccount")
    for site in SiteSettings.objects.all():
        if site.bank_account_number:
            BankAccount.objects.create(bank_name=site.bank_name or "Bank", account_name=site.bank_account_name or "Alumni Connect",
                                       account_number=site.bank_account_number, branch=site.bank_branch, swift=site.bank_swift)


def carry_back(apps, schema_editor):
    SiteSettings = apps.get_model("siteconfig", "SiteSettings")
    BankAccount = apps.get_model("siteconfig", "BankAccount")
    first = BankAccount.objects.order_by("order", "pk").first()
    if first:
        SiteSettings.objects.update(bank_name=first.bank_name, bank_account_name=first.account_name, bank_account_number=first.account_number,
                                    bank_branch=first.branch, bank_swift=first.swift)


class Migration(migrations.Migration):

    dependencies = [
        ("siteconfig", "0002_pledges"),
    ]

    operations = [
        migrations.CreateModel(
            name="BankAccount",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("bank_name", models.CharField(max_length=80)),
                ("account_name", models.CharField(max_length=120)),
                ("account_number", models.CharField(max_length=40)),
                ("branch", models.CharField(blank=True, max_length=80)),
                ("swift", models.CharField(blank=True, help_text="For transfers from abroad", max_length=20, verbose_name="SWIFT code")),
                ("currency", models.CharField(choices=[("TZS", "TZS"), ("USD", "USD"), ("EUR", "EUR"), ("GBP", "GBP"), ("KES", "KES")], default="TZS", max_length=3)),
                ("shown", models.BooleanField(default=True, verbose_name="Show to donors")),
                ("order", models.PositiveSmallIntegerField(default=0, help_text="Lower numbers show first")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["order", "pk"]},
        ),
        migrations.RunPython(carry_over, carry_back),
        migrations.RemoveField(model_name="sitesettings", name="bank_name"),
        migrations.RemoveField(model_name="sitesettings", name="bank_account_name"),
        migrations.RemoveField(model_name="sitesettings", name="bank_account_number"),
        migrations.RemoveField(model_name="sitesettings", name="bank_branch"),
        migrations.RemoveField(model_name="sitesettings", name="bank_swift"),
    ]
