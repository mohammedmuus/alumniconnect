from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError

from audit.models import BlockedAddress


class Command(BaseCommand):
    help = "Removes a blocked address, or every blocked address with --all. Use it when staff cannot reach the management area."

    def add_arguments(self, parser):
        parser.add_argument("ip", nargs="?", help="The address to unblock, for example 127.0.0.1")
        parser.add_argument("--all", action="store_true", help="Unblock every address")

    def handle(self, *args, **options):
        if options["all"]:
            qs = BlockedAddress.objects.all()
        elif options["ip"]:
            qs = BlockedAddress.objects.filter(ip=options["ip"])
        else:
            raise CommandError("Give an address, or use --all.")
        count = qs.count()
        qs.delete()
        cache.delete("audit:blocked")
        self.stdout.write(self.style.SUCCESS(f"Unblocked {count} address{'es' if count != 1 else ''}. A running server picks this up within 30 seconds."))
