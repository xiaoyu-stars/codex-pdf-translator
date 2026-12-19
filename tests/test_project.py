# SPDX-License-Identifier: AGPL-3.0-only
"""Portable tests. These never install into a real Codex profile or call a model."""

import hashlib
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "skills" / "babeldoc-pdf-translate"
sys.path[:0] = [str(ROOT), str(S / "scripts")]
import translate as tr  # noqa: E402

import install  # noqa: E402


class InstallerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "Codex 测试"

    def run_install(self, *args, success=True):
        p = subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                ROOT / "install.py",
                "--home",
                self.home,
                *args,
            ],
            check=False,
            capture_output=True,
            encoding="utf8",
        )
        self.assertEqual(p.returncode == 0, success, p.stderr)
        return p.stdout if success else p.stderr

    def test_read_only_preflight_and_repeat(self):
        self.run_install("--check")
        self.assertFalse(self.home.exists())
        self.run_install()
        files = {
            p.relative_to(self.home).as_posix()
            for p in self.home.rglob("*")
            if p.is_file()
        }
        self.assertEqual(files, set(install.FILES))
        self.assertIn("文件变化 0", self.run_install())
        role = tomllib.loads(
            (self.home / "agents/pdf_translator.toml").read_text("utf8")
        )
        self.assertEqual(role["name"], "pdf_translator")
        self.assertIn("$babeldoc-pdf-translate", role["developer_instructions"])

    def test_installed_skill_carries_the_project_license(self):
        self.run_install()
        license_text = (ROOT / "LICENSE").read_text(encoding="utf8")
        self.assertIn("GNU AFFERO GENERAL PUBLIC LICENSE", license_text)
        self.assertIn("Version 3, 19 November 2007", license_text)
        skill = self.home / install.SKILL
        self.assertEqual((skill / "LICENSE").read_text("utf8"), license_text)
        self.assertIn("license: AGPL-3.0-only", (skill / "SKILL.md").read_text("utf8"))
        for path in [self.home / install.FILES[-1], *(skill / "scripts").glob("*.py")]:
            self.assertTrue(
                path.read_text("utf8").startswith(
                    "# SPDX-License-Identifier: AGPL-3.0-only"
                )
            )

    def test_custom_file_stops_all_writes(self):
        role = self.home / "agents/pdf_translator.toml"
        role.parent.mkdir(parents=True)
        role.write_text("user edits", encoding="utf8")
        self.assertIn("未覆盖", self.run_install(success=False))
        self.assertFalse((self.home / "skills").exists())
        self.assertEqual(role.read_text("utf8"), "user edits")

    def test_mixed_line_endings_and_partial_install(self):
        self.run_install()
        first, last = [self.home / install.FILES[i] for i in (0, -1)]
        crlf = first.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        crlf += b"\r\n"
        first.write_bytes(crlf)
        last.unlink()
        self.assertIn("文件变化 1", self.run_install())
        self.assertEqual(first.read_bytes(), crlf)
        self.assertTrue(last.exists())

    def test_preview_upgrade_keeps_backup(self):
        self.run_install()
        rel = install.SKILL + "agents/openai.yaml"
        target = self.home / rel
        new = target.read_bytes()
        old = new.replace("按默认的".encode(), "按我的".encode())
        self.assertNotEqual(new, old)
        target.write_bytes(old)
        self.run_install("--check")
        self.assertFalse((self.home / "skill-backups").exists())
        self.run_install()
        backups = list((self.home / "skill-backups").glob("*/" + rel))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), old)
        self.assertEqual(target.read_bytes(), new)


class TranslationTests(unittest.TestCase):
    def test_pages(self):
        self.assertEqual(tr.pages("3-5,1,3", 5), [1, 3, 4, 5])
        self.assertEqual(tr.pages(None, 2), [1, 2])
        for spec in ("-1", "0", "4-3", "1,6", "x"):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                tr.pages(spec, 5)

    def test_placeholder_order(self):
        source, tokens = tr.canonical("P <style id='7'>A</style> {v43}")
        self.assertEqual(tokens[-1], "{v43}")
        self.assertEqual(source, "P <style id='0'>A</style> {v2}")
        errors, _ = tr.verify(
            {"glossary": {}}, {"a": source}, {"a": "甲 {v2} <style id='0'>乙</style>"}
        )
        self.assertEqual(len(errors), 1)

    def test_untranslated_and_numeric_warnings(self):
        meta = {"glossary": {"sensor": "传感器"}}
        errors, warnings = tr.verify(
            meta, {"a": "sensor 33.0", "b": "Missing"}, {"a": "仪器 30.0"}
        )
        self.assertEqual(errors[0][0], "b")
        self.assertEqual(len(warnings), 2)

    def test_duplicate_json_and_invalid_glossary(self):
        with self.assertRaises(ValueError):
            tr.pairs([("s1", "first"), ("s1", "second")])
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "terms.csv"
            p.write_text("source,target\nA,甲\nA,乙\n", encoding="utf8")
            with self.assertRaises(ValueError):
                tr.terms(p, "zh-CN")

    def test_persist_resume_and_protect(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            tr.write(job / "source.json", {"s1": "Wind"})
            tr.write(job / "translations.json", {})
            tr.write(
                job / "job.json",
                {
                    "source_hash": tr.digest(job / "source.json"),
                    "engine": tr.ENGINE,
                    "target_lang": "zh-CN",
                    "glossary": {},
                },
            )
            batch = job / "batch.json"
            tr.write(batch, {"s1": "风"})
            tr.add(job, batch, False)
            tr.write(batch, {"s1": "风力"})
            with self.assertRaises(ValueError):
                tr.add(job, batch, False)
            tr.add(job, batch, True)
            self.assertEqual(tr.check(job)[2]["s1"], "风力")
            tr.write(job / "source.json", {"s1": "Other"})
            with self.assertRaises(ValueError):
                tr.load(job)

    def test_example_is_portable(self):
        data = ROOT / "examples/field-notes"
        self.assertEqual(
            hashlib.sha256((data / "source.pdf").read_bytes()).hexdigest(),
            "a309b8fc4df9aeeb822d52f383b32b4497acce9a2b7464df1ceb234483edb36b",
        )
        phrases = tr.read(data / "phrases.json")
        self.assertEqual(len(phrases), 20)
        meta = {"glossary": tr.terms(data / "glossary.csv", "zh-CN")}
        self.assertEqual(tr.verify(meta, {k: k for k in phrases}, phrases), ([], []))
        plan = tr.read(data / "layout.json")
        self.assertTrue({"source", "mono"}.isdisjoint(plan))
        self.assertEqual((plan["body_size"], plan["leading"]), (9.5, 1.5))
        self.assertEqual(sum("clip" in f for f in plan["pages"][0]["frames"]), 3)


if __name__ == "__main__":
    unittest.main()
