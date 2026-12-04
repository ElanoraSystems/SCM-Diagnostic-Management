from django.core.management.base import BaseCommand, CommandError

from apps.methodology.loader import SEED, load_methodology


class Command(BaseCommand):
    help = "Load a methodology version (indicators, gates, bands, legal register) from JSON."

    def add_arguments(self, parser):
        parser.add_argument("--path", default=str(SEED))
        parser.add_argument("--replace", action="store_true", help="Replace the version if it exists")

    def handle(self, *args, path, replace, **options):
        try:
            v = load_methodology(path, replace=replace)
        except ValueError as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS(f"Loaded {v}"))
