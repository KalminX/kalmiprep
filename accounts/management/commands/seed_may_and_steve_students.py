from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model

User = get_user_model()


class Command(BaseCommand):
    help = "Seed or reset 30 student accounts for the May and Steve CBT trial"

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-names",
            action="store_true",
            help="Reset first and last names for all 30 accounts",
        )

    def handle(self, *args, **options):
        reset_names = options.get("reset_names", False)
        created_count = 0
        updated_count = 0

        for i in range(1, 31):
            username = f"May_and_Steve_{i}"
            email = f"may_and_steve_{i}@trial.kalmiprep.com"
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": email,
                    "first_name": "",
                    "last_name": "",
                },
            )
            if created:
                user.set_password("MaySteve2026!")
                user.save()
                created_count += 1
            else:
                fields_to_update = []
                if reset_names:
                    user.first_name = ""
                    user.last_name = ""
                    fields_to_update.extend(["first_name", "last_name"])
                if not user.email:
                    user.email = email
                    fields_to_update.append("email")
                if fields_to_update:
                    user.save(update_fields=fields_to_update)
                    updated_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully prepared 30 student accounts (May_and_Steve_1 to May_and_Steve_30). "
                f"New accounts created: {created_count}, Updated: {updated_count}."
            )
        )
