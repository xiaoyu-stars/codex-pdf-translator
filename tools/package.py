# SPDX-License-Identifier: AGPL-3.0-only
"""Build a deterministic ZIP from a short allowlist and write SHA256SUMS.txt."""

import argparse
import hashlib
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from install import FILES  # noqa: E402

VERSION = "0.1.1"
NAME = f"codex-pdf-translator-v{VERSION}"
CONTENTS = [
    *FILES,
    "install.py",
    "LICENSE",
    "README.md",
    "README.en.md",
    "使用说明.md",
    "CHANGELOG.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "docs/assets/preview.png",
    "docs/workflow.md",
    "examples/README.md",
    "examples/render_demo.py",
    "examples/field-notes/source.pdf",
    "examples/field-notes/phrases.json",
    "examples/field-notes/glossary.csv",
    "examples/field-notes/layout.json",
    "tools/package.py",
    "tests/test_project.py",
]


def package(folder):
    folder.mkdir(exist_ok=True, parents=True)
    target = folder / (NAME + ".zip")
    manifest = folder / "SHA256SUMS.txt"
    if target.exists() or manifest.exists():
        raise FileExistsError("Choose an unused release directory")
    payload = {}
    for rel in sorted(CONTENTS):
        path = ROOT / rel
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Missing or linked file: {rel}")
        data = path.read_bytes()
        if path.suffix not in {".png", ".pdf"}:
            data = data.replace(b"\r\n", b"\n")
        payload[rel] = data
    with ZipFile(target, "x") as archive:
        for rel, data in payload.items():
            entry = ZipInfo(NAME + "/" + rel)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    with manifest.open("x", encoding="ascii", newline="\n") as fh:
        fh.write(f"{digest}  {target.name}\n")
    print(manifest.read_text(encoding="ascii").strip())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "dist")
    package(p.parse_args().out)
