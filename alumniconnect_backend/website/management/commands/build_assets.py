from pathlib import Path

import rcssmin
from calmjs.parse import es5
from calmjs.parse.unparsers.es5 import minify_print
from django.conf import settings
from django.core.management.base import BaseCommand


def scramble_js(text):
    """Minifies a script and renames its inner names, so the served file is hard to read. Page facing names stay."""
    return minify_print(es5(text), obfuscate=True, obfuscate_globals=False)


class Command(BaseCommand):
    help = "Minifies assets_src/css and assets_src/js into static/css and static/js. Scripts are also renamed inside."

    def handle(self, *args, **options):
        base = Path(settings.BASE_DIR)
        jobs = [("css", rcssmin.cssmin), ("js", scramble_js)]
        for folder, minify in jobs:
            source, target = base / "assets_src" / folder, base / "static" / folder
            target.mkdir(parents=True, exist_ok=True)
            for path in sorted(source.glob(f"*.{folder}")):
                text = minify(path.read_text(encoding="utf-8"))
                if folder == "css":
                    text = text.replace("\n", "")
                (target / path.name).write_text(text, encoding="utf-8")
                self.stdout.write(f"{folder}/{path.name}: {len(text):,} bytes")
