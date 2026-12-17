# Codex PDF Translator

[简体中文](README.md) · [Download](https://github.com/xiaoyu-stars/codex-pdf-translator/releases/latest) · [Demo](examples/README.md) · [Security](SECURITY.md)

Translate an English paper in Codex and export a Chinese reading copy and a side-by-side PDF. The original appears on the left. The Chinese page on the right uses SimSun and Arial at 9.5 pt with 14.25 pt line spacing.

[![An original field note and its Chinese reading copy](docs/assets/preview.png)](docs/assets/preview.png)

The [sample PDF](examples/field-notes/source.pdf) uses synthetic weather data. The demo checks the equation, chart and table against the source rendering at 144 dpi.

## Get started

The full workflow has been tested on Windows with Python 3.12. The installer requires Python 3.11 or later. Install [uv](https://docs.astral.sh/uv/) and make sure Codex is available. Download and unpack the [release ZIP](https://github.com/xiaoyu-stars/codex-pdf-translator/releases/latest) or clone this repository. From the folder containing `install.py`, run the following in PowerShell.

```powershell
python install.py --check
python install.py
$scripts = "skills/babeldoc-pdf-translate/scripts"
python "$scripts/translate.py" setup
python "$scripts/press.py" doctor
```

The installer uses `CODEX_HOME` or `~/.codex`. It leaves `config.toml` alone, backs up recognized older files and stops on unfamiliar local changes. To try a separate installation, pass `--home work/sandbox` to both installer commands. The first setup downloads BabelDOC 0.8.2, model assets and fonts. For Chinese typesetting, use licensed local copies of `simsun.ttc`, `arial.ttf`, `arialbd.ttf` and `ariali.ttf`. You can set `PDF_TRANSLATOR_FONTS` to their directory.

Start a new Codex conversation, attach the paper and use this prompt.

> Use $babeldoc-pdf-translate to translate this paper into Simplified Chinese. Preserve the figures and equations. Deliver the Chinese reading copy and a side-by-side PDF.

You can also request the `pdf_translator` agent when delegation is supported. For selected pages, other target languages, alternating pages or original paper dimensions, request in-place mode. The Chinese reading layout reflows text on A4. It keeps figure labels and bibliography entries in their original language by default. Complex layouts need visual review. Scanned pages may require OCR on a copy first.

## Try it with no translation calls

```powershell
python examples/render_demo.py --out work/demo
```

The demo runs extraction, matches saved translations by source text, builds a proof and applies the reviewed layout for this one sample. Inspect the PDFs, previews and `qa.json` in `work/demo/result/`. Choose a new directory on each run.

## Data handling and dependencies

Codex translates the text in the active session. Normal usage applies and document excerpts reach the model service. No extra translation API key is needed. Keep job folders private. They may contain text, file paths and page images.

[BabelDOC](https://github.com/funstory-ai/BabelDOC), [PyMuPDF](https://github.com/pymupdf/PyMuPDF) and fonts have their own licenses. This project has no separate open-source license yet. See the [workflow](docs/workflow.md) and [contribution guide](CONTRIBUTING.md) for implementation details in Chinese.
