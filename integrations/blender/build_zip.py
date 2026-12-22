"""Build moonfactory_blender.zip from the add-on sources.

Blender installs an add-on from a zip holding the package
folder. The zip sits beside the folder in this repository,
and the tests fail when it drifts from the sources, so run
this after any add-on edit and commit both.

Run:  python3 integrations/blender/build_zip.py
"""

import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE = HERE / "moonfactory_blender"
ZIP_PATH = HERE / "moonfactory_blender.zip"


def main():
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as archive:
        for source in sorted(PACKAGE.glob("*.py")):
            archive.write(source, f"moonfactory_blender/{source.name}")
    print(f"wrote {ZIP_PATH}")


if __name__ == "__main__":
    main()
