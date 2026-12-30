"""``python3 -m backend.project_status`` prüft den Projektstand, mit ``--write`` entsteht das Dokument neu."""
import sys

from . import overview
from .document import TARGET, render


def main(arguments):
    try:
        text = render(overview())
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    if "--write" in arguments:
        TARGET.write_text(text, encoding="utf-8")
        print(f"{TARGET.name} geschrieben.")
    elif not TARGET.is_file() or TARGET.read_text(encoding="utf-8") != text:
        print("docs/projektstand.md ist veraltet. Mit --write neu erzeugen.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
