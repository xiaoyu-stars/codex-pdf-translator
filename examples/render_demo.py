# SPDX-License-Identifier: AGPL-3.0-only
"""Rebuild the synthetic example using saved text, without calling a translator."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "field-notes"
SCRIPTS = HERE.parent / "skills" / "babeldoc-pdf-translate" / "scripts"


def run(script, *args):
    subprocess.run([sys.executable, "-X", "utf8", SCRIPTS / script, *args], check=True)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, indent=2, ensure_ascii=False)
        out.write("\n")


def main(out):
    run("press.py", "doctor")
    out.mkdir(parents=True, exist_ok=False)
    original = DATA / "source.pdf"
    job = out / "job"
    proof = out / "proof"
    draft = out / "draft"
    result = out / "result"
    run(
        "translate.py",
        "prepare",
        original,
        "--job",
        job,
        "--glossary",
        DATA / "glossary.csv",
    )
    source = load(job / "source.json")
    phrases = load(DATA / "phrases.json")
    if set(source.values()) != set(phrases):
        raise SystemExit(
            "BabelDOC extracted different text. Inspect job/source.json before continuing."
        )
    batch = out / "batch.json"
    save(batch, {key: phrases[text] for key, text in source.items()})
    run("translate.py", "add", batch, "--job", job)
    run("translate.py", "check", "--job", job)
    run("translate.py", "build", "--job", job, "--output", proof, "--format", "mono")
    run("press.py", "draft", original, proof / "source.zh-CN.mono.pdf", "--out", draft)
    plan = load(draft / "plan.json")
    template = load(DATA / "layout.json")
    for key in ("title", "header", "footer", "doi", "body_size", "leading", "pages"):
        plan[key] = template[key]
    reviewed = out / "reviewed.json"
    save(reviewed, plan)
    args = ("render", reviewed, "--out", result)
    run("press.py", *args, "--check-only")
    run("press.py", *args)
    qa = load(result / "qa.json")
    figures = qa["figures"]
    matches = sum(f["result"] == "pixel_match" for f in figures)
    if qa["pages"] != 1 or len(figures) != 3 or matches != 3 or qa["review"]:
        raise SystemExit(
            "Demo needs visual review. Inspect result/qa.json and result/review."
        )
    print(f"{len(source)} segments, {matches}/3 protected regions match. See {result}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("work/field-notes"))
    try:
        main(parser.parse_args().out.resolve())
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
