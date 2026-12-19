# SPDX-License-Identifier: AGPL-3.0-only
"""BabelDOC two-pass, file-backed bridge for translation by the active Codex session."""
import argparse
from contextlib import contextmanager
import csv
import gc
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from collections import Counter
from importlib.metadata import PackageNotFoundError, version

ENGINE = "0.8.2"
MARK = re.compile(r"\{v\d+\}|<style id='\d+'>|</style>")
NUM = re.compile(r"[0-9]+(?:[.,][0-9]+)*")
HAN = re.compile(r"[\u3400-\u9fff]")
ROOT = Path(os.getenv("LOCALAPPDATA") or (Path.home() / ".cache")) / "Codex" / "babeldoc-pdf-translate" / ENGINE


def ensure_runtime():
    try:
        if version("babeldoc") == ENGINE:
            return
    except PackageNotFoundError:
        pass
    uv = shutil.which("uv")
    py = ROOT / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.exists():
        if not uv:
            raise ValueError("需要 uv，或使用装有 babeldoc==" + ENGINE + " 的 Python。")
        subprocess.run([uv, "venv", "--python", "3.12", str(ROOT)], check=True)
    if Path(sys.executable).absolute() == py.absolute():
        raise ValueError("独立环境中的 BabelDOC 版本不匹配。请在系统 Python 中重试 setup。")
    probe = "import importlib.metadata as m;assert m.version('babeldoc')==" + repr(ENGINE)
    if subprocess.run([str(py), "-c", probe], stderr=subprocess.DEVNULL).returncode:
        if not uv:
            raise ValueError("BabelDOC 尚未安装，需要 uv。")
        subprocess.run([uv, "pip", "install", "--python", str(py), "--only-binary", ":all:",
                        "babeldoc==" + ENGINE], check=True)
    raise SystemExit(subprocess.call([str(py), "-X", "utf8", str(Path(__file__).resolve()), *sys.argv[1:]]))


def setup():
    import asyncio
    from babeldoc.assets import assets
    import tiktoken
    from babeldoc.format.pdf import high_level
    high_level.init()
    assets.get_doclayout_onnx_model_path()
    asyncio.run(assets.download_all_fonts_async())
    tiktoken.get_encoding("o200k_base")
    print("BabelDOC", ENGINE, "ready", sys.executable)


def pairs(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError(f"重复的 JSON 键 {k!r}")
        result[k] = v
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=pairs)


def write(path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


@contextmanager
def staging(job):
    # Windows indexers and PDF libraries may briefly hold a just-written file open.
    tmp = Path(tempfile.mkdtemp(prefix="babeldoc-", dir=job))
    try:
        yield tmp
    finally:
        for delay in (0, 0.15, 0.5, 1.0, 2.0):
            if delay:
                gc.collect()
                time.sleep(delay)
            try:
                shutil.rmtree(tmp)
                break
            except FileNotFoundError:
                if not tmp.exists():
                    break
            except PermissionError:
                continue
        else:
            print(f"WARNING: 临时目录仍被占用，待文件解锁后清理 {tmp}", file=sys.stderr)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pages(spec, n):
    if not spec:
        return list(range(1, n + 1))
    result = set()
    for part in spec.split(","):
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part.strip())
        if not m:
            raise ValueError("页码应为 1,3-6 等格式。")
        a, b = int(m[1]), int(m[2] or m[1])
        if not 1 <= a <= b <= n:
            raise ValueError(f"页码超出 1-{n} 或顺序错误。")
        result.update(range(a, b + 1))
    return sorted(result)


def terms(path, lang):
    glossary = {}
    if not path:
        return glossary
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        if not {"source", "target"} <= set(rows.fieldnames or []):
            raise ValueError("CSV 术语表需要 source,target 两列。")
        for row in rows:
            if (row.get("tgt_lng") or "").strip().lower() not in ("", lang.lower()):
                continue
            s, t = (row[x] or "" for x in ("source", "target"))
            s, t = s.strip(), t.strip()
            if not s or not t or glossary.get(s, t) != t:
                raise ValueError(f"术语表第 {rows.line_num} 行为空或冲突")
            glossary[s] = t
    return glossary


def canonical(text):
    # Some formula IDs can vary between runs. Compare content with local ordinal IDs.
    raw = MARK.findall(text)
    indices = iter(range(len(raw)))
    def local(m):
        i = next(indices)
        if m[0].startswith("{"):
            return "{v" + str(i) + "}"
        return "</style>" if m[0] == "</style>" else f"<style id='{i}'>"
    return MARK.sub(local, text), raw


def run_engine(meta, folder, answers=None, dual=False):
    from babeldoc.format.pdf.high_level import translate, init
    from babeldoc.format.pdf.translation_config import TranslationConfig
    from babeldoc.translator.translator import BaseTranslator, OpenAITranslator

    seen = {}
    lock = threading.Lock()

    class Session(BaseTranslator):
        name, model = "codex-file", "session"
        # Reuse the engine's placeholder syntax only. No network translator is created.
        get_formular_placeholder = OpenAITranslator.get_formular_placeholder
        get_rich_text_left_placeholder = OpenAITranslator.get_rich_text_left_placeholder
        get_rich_text_right_placeholder = OpenAITranslator.get_rich_text_right_placeholder

        def do_llm_translate(self, *args, **kwargs):
            raise NotImplementedError

        def do_translate(self, text, *args, **kwargs):
            src, tokens = canonical(text)
            if not any(c.isalpha() for c in MARK.sub("", src)):
                return text
            with lock:
                seen[src] = seen.get(src, 0) + 1
            if answers is None or src not in answers:
                return text
            it = iter(tokens)
            return MARK.sub(lambda m: next(it), answers[src])

        translate = do_translate

    init()
    cfg = TranslationConfig(
        translator=Session(meta["source_lang"], meta["target_lang"], True),
        lang_in=meta["source_lang"], lang_out=meta["target_lang"],
        input_file=Path(meta["input"]), output_dir=folder, doc_layout_model=None,
        pages=meta["range"], no_dual=not dual, use_rich_pbar=False,
        auto_extract_glossary=False, save_auto_extracted_glossary=False,
        pool_max_workers=1, disable_same_text_fallback=True, min_text_length=1,
        use_alternating_pages_dual=meta["alternating"])
    result = translate(cfg)
    if not result or not result.mono_pdf_path:
        raise ValueError("BabelDOC 未生成译文文件。")
    return seen, result


def prepare(args):
    import pymupdf as fitz
    path = args.pdf.resolve(strict=True)
    if path.suffix.lower() != ".pdf":
        raise ValueError("输入应为 PDF。")
    job = args.job
    if job.exists() and any(job.iterdir()):
        raise ValueError("任务目录已有文件。使用 pending 续译，或为新任务另选目录。")
    with fitz.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("PDF 已加密，请使用获授权的解密副本。")
        selected = pages(args.pages, len(doc))
        sparse = [i for i in selected if len(doc[i-1].get_text().strip()) < 10]
        if len(sparse) == len(selected) and not any(doc[i-1].get_text().strip() for i in selected):
            raise ValueError("所选页面没有文字层。请先对副本进行 OCR，再执行 prepare。")
        if sparse:
            print("文字稀少，需核对扫描页或图版", sparse)
        meta = dict(input=str(path), sha256=digest(path), count=len(doc), sparse=sparse,
                    selected=selected, range=args.pages.replace(" ", "") if args.pages else None,
                    source_lang=args.source_lang, target_lang=args.target_lang, engine=ENGINE,
                    alternating=args.alternating, glossary=terms(args.glossary, args.target_lang))
    job.mkdir(parents=True, exist_ok=True)
    with staging(job) as tmp:
        seen, _ = run_engine(meta, tmp)
    if not seen:
        raise ValueError("未提取到可翻译段落，请检查文字层、所选页码和版面。")
    sources = {f"s{i:04}": s for i, s in enumerate(seen, 1)}
    write(job / "source.json", sources)
    meta.update(source_hash=digest(job / "source.json"), occurrences=list(seen.values()))
    write(job / "job.json", meta)
    write(job / "translations.json", {})
    print(f"已提取 {len(sources)} 个不同文本片段，共 {sum(seen.values())} 处。任务目录 {job}")


def load(job):
    meta = read(job / "job.json")
    if not re.fullmatch("[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*", meta["target_lang"]):
        raise ValueError("任务的目标语言代码无效。")
    if meta["engine"] != ENGINE or digest(job / "source.json") != meta["source_hash"]:
        raise ValueError("引擎版本或源段落发生变化，请重新 prepare 到新目录。")
    src, dst = read(job / "source.json"), read(job / "translations.json")
    if not isinstance(dst, dict) or set(dst) - set(src):
        raise ValueError("translations.json 必须为对象且只能使用已有段落编号。")
    return meta, src, dst


def numbers(text):
    # Equations may contain typographic subscripts/superscripts or full-width digits.
    return NUM.findall(unicodedata.normalize("NFKC", text))


def verify(meta, src, dst):
    errors, warnings = [], []
    for key, text in src.items():
        t = dst.get(key)
        if not isinstance(t, str) or not t.strip():
            errors.append([key, "缺少译文"])
            continue
        if MARK.findall(text) != MARK.findall(t):
            errors.append([key, "公式或格式占位符顺序、内容或数量不匹配"])
        s, v = (MARK.sub("", u) for u in (text, t))
        if Counter(numbers(s)) != Counter(numbers(v)):
            warnings.append([key, "请核对数字", numbers(s), numbers(v)])
        if text == t and len(s.strip()) > 5:
            warnings.append([key, "保留原文，请确认"])
        for term, target in meta["glossary"].items():
            regex = (r"(?<![A-Za-z0-9])" if term[0].isascii() and term[0].isalnum() else "") + re.escape(term)
            if term[-1].isascii() and term[-1].isalnum():
                regex += r"(?![A-Za-z0-9])"
            if re.search(regex, s, re.I) and target.casefold() not in v.casefold():
                warnings.append([key, "术语待核对", term, target])
    return errors, warnings


def pending(job, limit):
    meta, src, dst = load(job)
    todo = {k: v for k, v in src.items() if not str(dst.get(k) or "").strip()}
    batch = dict(list(todo.items())[:limit])
    context = " ".join(batch.values()).casefold()
    matched = {s: t for s, t in meta["glossary"].items() if s.casefold() in context}
    print(json.dumps(dict(target=meta["target_lang"], remaining=len(todo),
                          terms=matched, segments=batch), ensure_ascii=False, indent=2))


def add(job, path, revise):
    meta, src, dst = load(job)
    batch = read(path)
    if not isinstance(batch, dict) or not batch or set(batch) - set(src):
        raise ValueError("批次必须是非空 JSON 对象，仅使用源文本已有的编号。")
    conflicts = [k for k, v in batch.items() if k in dst and dst[k] != v]
    if conflicts and not revise:
        raise ValueError(f"已有译文 {conflicts[:8]}，如确需修订请使用 --revise。")
    errors, warnings = verify(meta, {k: src[k] for k in batch}, batch)
    if errors:
        raise ValueError(str(errors[:8]))
    dst.update(batch)
    write(job / "translations.json", dst)
    print(f"已保存 {len(dst)}/{len(src)} 段，本批提醒 {warnings[:8]}")


def check(job):
    meta, src, dst = load(job)
    errors, warnings = verify(meta, src, dst)
    write(job / "checks.json", dict(errors=errors, warnings=warnings))
    print(f"{len(src)} 段，{len(errors)} 项错误，{len(warnings)} 项提醒。详见 checks.json")
    if errors:
        raise ValueError(str(errors[:8]))
    return meta, src, dst, warnings



def compact(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return "".join(c for c in text if c.isalnum())


def audit(job, meta, mono, dual, warnings, targets):
    import pymupdf as fitz
    report = dict(segments=len(targets), checks=warnings, pages=[], selected=meta["selected"],
                  engine=ENGINE, sparse=meta["sparse"], input_sha256=meta["sha256"])
    selected = set(meta["selected"])
    zh = meta["target_lang"].lower().startswith("zh")
    has_han = 0
    indexed = []
    preview = job / "preview"
    preview.mkdir(exist_ok=True)
    with fitz.open(meta["input"]) as original, fitz.open(mono) as output:
        if len(output) != len(original):
            raise ValueError("页数发生改变，已暂停输出。")
        if dual:
            with fitz.open(dual) as pair:
                if len(pair) != len(original) * (2 if meta["alternating"] else 1):
                    raise ValueError("双语版页数异常。")
                for i, page in enumerate(pair):
                    size = original[i // 2 if meta["alternating"] else i].rect
                    width = size.width * (1 if meta["alternating"] else 2)
                    if abs(page.rect.width - width) > 2 or abs(page.rect.height - size.height) > 2:
                        raise ValueError(f"双语版第 {i+1} 页尺寸异常。")
        for i, page in enumerate(output, 1):
            orig = original[i-1]
            if abs(page.rect.width-orig.rect.width) > 1 or abs(page.rect.height-orig.rect.height) > 1:
                raise ValueError(f"第 {i} 页版面尺寸发生变化。")
            if i not in selected:
                if orig.get_pixmap(matrix=fitz.Matrix(.75, .75)).digest != page.get_pixmap(matrix=fitz.Matrix(.75, .75)).digest:
                    report.setdefault("check_unselected", []).append(i)
                continue
            s, t = orig.get_text(), page.get_text()
            indexed.append(compact(t))
            flags = []
            if s.strip() and not t.strip():
                raise ValueError(f"第 {i} 页的文字层丢失。")
            if MARK.search(t) and not MARK.search(s):
                raise ValueError(f"第 {i} 页仍有公式或格式占位符。")
            if "\ufffd" in t:
                flags.append("含替代字符")
            if len(t.strip()) < 0.1 * len(s.strip()):
                flags.append("可提取文字显著减少")
            if zh and not HAN.search(t) and re.search("[a-zA-Z]{3}", s):
                flags.append("未检测到汉字")
            has_han += len(HAN.findall(t))
            if re.sub(r"\s+", "", s) == re.sub(r"\s+", "", t) and s.strip():
                flags.append("整页文字未变化")
            if len(page.get_image_info()) < len(orig.get_image_info()):
                flags.append("嵌入图片数量减少")
            missing = Counter(numbers(s)) - Counter(numbers(t))
            if missing:
                flags.append("需核对数字或编号")
            leftovers = []
            if zh:
                for line in t.splitlines():
                    if re.search(r"[a-zA-Z]{3,}(?:[ -]+[a-zA-Z]{2,}){2,}", line):
                        leftovers.append(line[:150])
                if leftovers:
                    flags.append("含较长英文片段")
            report["pages"].append(dict(page=i, flags=flags, source_chars=len(s), output_chars=len(t),
                                        missing_numbers=list(missing.elements())[:40], review_text=leftovers[:15]))
            scale = min(120 / 72, 2400 / max(page.rect.width, page.rect.height))
            page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).save(preview / f"{i:04}.png")
    if zh and any(HAN.search(v) for v in targets.values()) and not has_han:
        raise ValueError("译文未写入中文文字层。")
    # PDF text order and ligatures can differ, so keep uncertain matches for human review.
    index = "\n".join(indexed)
    unmatched = []
    for key, t in targets.items():
        pieces = [compact(part) for part in MARK.split(t)]
        if any(len(x) >= 4 and x not in index for x in pieces):
            unmatched.append(key)
    report["review_segments"] = unmatched
    write(job / "qa.json", report)
    if unmatched:
        print("译文未能连续匹配，请核对", unmatched[:20])
    flagged = [row["page"] for row in report["pages"] if row["flags"]]
    print("需复核的页码", flagged, "逐页报告", job / "qa.json", "预览", preview)


def build(args):
    job = args.job
    meta, src, dst, warnings = check(job)
    path = Path(meta["input"])
    if digest(path) != meta["sha256"]:
        raise ValueError("输入文件已变化，请重新 prepare。")
    outputs = {}
    for kind in ("mono", "dual"):
        if args.format in (kind, "both"):
            dest = args.output / (path.stem + "." + meta["target_lang"] + "." + kind + ".pdf")
            if dest.exists():
                raise ValueError(f"文件已存在，改用新的输出目录 {dest}")
            outputs[kind] = dest
    answers = {s: dst[k] for k, s in src.items()}
    with staging(job) as tmp:
        seen, r = run_engine(meta, tmp, answers, "dual" in outputs)
        if seen != dict(zip(src.values(), meta["occurrences"])):
            write(job / "mismatch.json", {"new": list(set(seen) - set(answers)),
                                           "missing": list(set(answers) - set(seen))})
            raise ValueError("两次版面解析结果不同，未写出译文。核对 mismatch.json 后重新准备。")
        mono, dual = r.mono_pdf_path, r.dual_pdf_path if "dual" in outputs else None
        if "dual" in outputs and not dual:
            raise ValueError("缺少双语版。")
        audit(job, meta, mono, dual, warnings, dst)
        args.output.mkdir(parents=True, exist_ok=True)
        for kind, dest in outputs.items():
            with Path(mono if kind == "mono" else dual).open("rb") as f, dest.open("xb") as out:
                shutil.copyfileobj(f, out)
            print(dest)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("setup", help="Install and verify model, fonts and tokenizer")
    for verb in ["prepare", "pending", "add", "check", "build"]:
        p = commands.add_parser(verb)
        p.add_argument("--job", type=Path, required=True)
        if verb == "prepare":
            p.add_argument("pdf", type=Path)
            p.add_argument("--pages", help="1,3-5")
            p.add_argument("--source-lang", default="en")
            p.add_argument("--target-lang", default="zh-CN")
            p.add_argument("--glossary", type=Path)
            p.add_argument("--alternating", action="store_true")
        elif verb == "pending":
            p.add_argument("--limit", type=int, default=24)
        elif verb == "add":
            p.add_argument("batch", type=Path)
            p.add_argument("--revise", action="store_true")
        elif verb == "build":
            p.add_argument("--output", type=Path, required=True)
            p.add_argument("--format", choices=["both", "mono", "dual"], default="both")
    args = parser.parse_args()
    if hasattr(args, "job"):
        args.job = args.job.resolve()
    if args.action == "prepare":
        for lang in (args.source_lang, args.target_lang):
            if not re.fullmatch("[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*", lang):
                raise ValueError("请用语言代码，例如 en 或 zh-CN。")
    if args.action in ("prepare", "build", "setup"):
        ensure_runtime()
        logging.getLogger("httpx").setLevel(logging.ERROR)
    if args.action == "setup":
        setup()
    elif args.action == "prepare":
        prepare(args)
    elif args.action == "pending":
        pending(args.job, args.limit)
    elif args.action == "add":
        add(args.job, args.batch, args.revise)
    elif args.action == "check":
        check(args.job)
    else:
        build(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        raise SystemExit(2)
