# SPDX-License-Identifier: AGPL-3.0-only
"""Install the personal Codex agent and its skill. Never touch unrelated files."""

import argparse
import hashlib
import os
import sys
import tempfile
import tomllib
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL = "skills/babeldoc-pdf-translate/"
FILES = [
    SKILL + p
    for p in (
        "scripts/translate.py",
        "scripts/press_text.py",
        "scripts/press.py",
        "references/press.md",
        "agents/openai.yaml",
        "SKILL.md",
        "LICENSE",
    )
] + ["agents/pdf_translator.toml"]
KNOWN = {
    SKILL
    + "SKILL.md": "bf744981dbe58d6b57cb8f301af5857dc8b6e42ab92f17db1ad0e119e1b85827",
    SKILL
    + "agents/openai.yaml": "1d56bc811fb17915a5e881a7b68363bdebfcaab9eb9be9b8a2ddbf7c9b22ea94",
}


# Normalized hashes from the 1.5-line-spacing preview package.
PREVIEW = {
    SKILL
    + "SKILL.md": "a3f0c8cd25b6cb8f0e27f3dfebd52157b7fa543f0fa02936f178fabeb23a9db7",
    SKILL
    + "agents/openai.yaml": "770ef23df24c170fe2bacbd9b5842053ee9085ba45a0aa1edc1cbde9541f34fc",
}


# Release v0.1.0, before SPDX notices. Ignore only line endings and final blank lines.
RELEASE_010 = {
    SKILL
    + "SKILL.md": "e580c77803b9ec03990700d9758bdc423191ab6a2870b7e789a57731ca0cb31d",
    "agents/pdf_translator.toml": "550575f83f7952386e9327f9c9479cb49ce2d2035c617a036699935b9730cd13",
    SKILL
    + "scripts/press.py": "861b06e23b396d0a66c57a677a9a57acd72266cb23c684ccd73dfe8a34084b48",
    SKILL
    + "scripts/press_text.py": "5b249e81ef043cc2f2cf16ba033e0c3eff5b80e75a6ff4f65ffebecdc07c5e9f",
    SKILL
    + "scripts/translate.py": "43d380d3739647bfd9a06613a38ddbcb99efca1e77d8f3ec1bacbd38f995bb33",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def normalize(text):
    # Git and the preview installer differ in line endings and final blank lines.
    return text.replace(b"\r\n", b"\n").rstrip(b"\n")


def equivalent(old, data):
    return old is not None and normalize(old) == normalize(data)


def replace(target, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(delete=False, dir=target.parent) as temp:
        temp.write(data)
    tmp = Path(temp.name)
    try:
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--home",
        type=Path,
        default=Path(os.getenv("CODEX_HOME") or (Path.home() / ".codex")),
    )
    parser.add_argument("--check", action="store_true", help="Read only")
    options = parser.parse_args()
    home = options.home.expanduser().resolve()
    if home == Path.home() or home == Path(home.anchor):
        raise ValueError("请指定 Codex 配置目录")
    role = tomllib.loads((ROOT / FILES[-1]).read_text(encoding="utf8"))
    if (
        role["name"] != "pdf_translator"
        or not role["description"]
        or not role["developer_instructions"]
    ):
        raise ValueError("Agent 配置无效")
    desired = {s: (ROOT / s).read_bytes() for s in FILES}
    changed = []
    for rel, data in desired.items():
        p = home / rel
        if not p.resolve().is_relative_to(home) or p.is_symlink():
            raise ValueError("拒绝写入链接 " + str(p))
        old = p.read_bytes() if p.exists() else None
        if equivalent(old, data):
            continue
        if old is not None and not (
            sha(old) == KNOWN.get(rel)
            or sha(normalize(old)) == RELEASE_010.get(rel)
            or sha(old.replace(b"\r\n", b"\n")) == PREVIEW.get(rel)
        ):
            raise ValueError("已有同名文件且内容无法识别，未覆盖 " + str(p))
        changed.append((rel, p, old))
    print("目标", home, "文件变化", len(changed))
    if options.check or not changed:
        return
    backup = (
        home
        / "skill-backups"
        / ("pdf-translator-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    )
    if not backup.resolve().is_relative_to(home):
        raise ValueError("备份目录不在配置目录中")
    for rel, p, old in changed:
        if old is not None:
            dest = backup / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as fp:
                fp.write(old)
    if backup.exists():
        print("已备份", backup)
    done = []
    try:
        for rel, p, old in changed:
            if (p.read_bytes() if p.exists() else None) != old:
                raise ValueError("安装时目标发生变化 " + str(p))
            replace(p, desired[rel])
            done.append((rel, p, old))
        for rel, data in desired.items():
            if not equivalent((home / rel).read_bytes(), data):
                raise ValueError("校验失败 " + rel)
    except BaseException:
        for rel, p, old in reversed(done):
            if p.is_file() and p.read_bytes() == desired[rel]:
                if old is None:
                    p.unlink()
                else:
                    replace(p, old)
        raise
    print("已安装 pdf_translator 和 $babeldoc-pdf-translate。新对话中可指定该角色。")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8")
    try:
        main()
    except (OSError, ValueError) as e:
        raise SystemExit(str(e))
