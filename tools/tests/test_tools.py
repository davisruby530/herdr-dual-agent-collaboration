"""工具箱回归测试。并行运行：tools/tests/run.sh；串行：python3 -m unittest discover -s tools/tests"""

import importlib.util
import json
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
REPO = TOOLS.parent
PROJECT_TOOLS = REPO / "templates/project/tools"


def run(script, *args):
    path = PROJECT_TOOLS / script if (PROJECT_TOOLS / script).exists() else TOOLS / script
    return subprocess.run(
        [sys.executable, "-I", str(path), *map(str, args)],
        capture_output=True, text=True,
    )


class TmpDirCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, content):
        p = self.dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        return p


class AuditMultisetTest(TmpDirCase):
    SCRIPT = "audit_multiset_integrity.py"

    def audit(self, raw, valid, excluded=None, *extra):
        args = ["--raw", raw, "--valid", valid, *extra]
        if excluded:
            args += ["--excluded", excluded]
        return run(self.SCRIPT, *args)

    def test_conserved_split_passes(self):
        raw = self.write("raw.txt", "a\nb\nc\n")
        valid = self.write("valid.txt", "a\nb\n")
        excl = self.write("excl.txt", "c\n")
        self.assertEqual(self.audit(raw, valid, excl).returncode, 0)

    def test_duplicate_in_raw_fails(self):
        raw = self.write("raw.txt", "a\na\nb\n")
        valid = self.write("valid.txt", "a\nb\n")
        self.assertEqual(self.audit(raw, valid).returncode, 1)

    def test_duplicate_in_valid_fails(self):
        raw = self.write("raw.txt", "a\nb\n")
        valid = self.write("valid.txt", "a\na\nb\n")
        self.assertEqual(self.audit(raw, valid).returncode, 1)

    def test_records_without_id_fail(self):
        raw = self.write("raw.jsonl", '{"x":1}\n{"x":2}\n')
        valid = self.write("valid.jsonl", '{"x":3}\n')
        r = self.audit(raw, valid)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("缺少", r.stderr)

    def test_empty_key_in_json_object_fails(self):
        raw = self.write("raw.json", {"": "record"})
        valid = self.write("valid.json", {"": "record"})
        r = self.audit(raw, valid, None, "--dict-keys-as-ids")
        self.assertEqual(r.returncode, 1)
        self.assertIn("缺少", r.stderr)

    def test_missing_record_fails(self):
        raw = self.write("raw.txt", "a\nb\n")
        valid = self.write("valid.txt", "a\n")
        self.assertEqual(self.audit(raw, valid).returncode, 1)

    def test_overlap_fails(self):
        raw = self.write("raw.txt", "a\nb\n")
        valid = self.write("valid.txt", "a\nb\n")
        excl = self.write("excl.txt", "b\n")
        self.assertEqual(self.audit(raw, valid, excl).returncode, 1)

    def test_custom_id_key_jsonl_passes(self):
        raw = self.write("raw.jsonl", '{"pid":"p1"}\n{"pid":"p2"}\n')
        valid = self.write("valid.jsonl", '{"pid":"p1"}\n{"pid":"p2"}\n')
        self.assertEqual(run(self.SCRIPT, "--raw", raw, "--valid", valid, "--id-key", "pid").returncode, 0)

    def test_empty_raw_fails_with_reason(self):
        raw = self.write("raw.txt", "")
        valid = self.write("valid.txt", "")
        r = self.audit(raw, valid)
        self.assertEqual(r.returncode, 1)
        self.assertIn("原始", r.stderr)
        self.assertIn("为空", r.stderr)

    def test_empty_raw_json_array_fails(self):
        raw = self.write("raw.json", [])
        valid = self.write("valid.json", [])
        r = self.audit(raw, valid)
        self.assertEqual(r.returncode, 1)
        self.assertIn("原始", r.stderr)
        self.assertIn("为空", r.stderr)

    def test_data_wrapper_conserved_passes(self):
        raw = self.write("raw.json", {"data": [{"id": "a"}, {"id": "b"}, {"id": "c"}]})
        valid = self.write("valid.json", {"data": [{"id": "a"}, {"id": "b"}, {"id": "c"}]})
        r = self.audit(raw, valid)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_data_wrapper_reports_missing_records(self):
        raw = self.write("raw.json", {"data": [{"id": "a"}, {"id": "b"}, {"id": "c"}]})
        valid = self.write("valid.json", {"data": [{"id": "a"}]})
        report = self.dir / "report.json"
        r = run(self.SCRIPT, "--raw", raw, "--valid", valid, "--report", report)
        self.assertEqual(r.returncode, 1)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["status"], "FAILED")
        self.assertEqual(data["counts"]["n_raw"], 3)
        self.assertEqual(data["counts"]["n_valid"], 1)
        self.assertEqual(data["integrity_checks"]["missing_count"], 2)
        self.assertEqual(sorted(data["samples"]["missing_sample"]), ["b", "c"])
        self.assertIn("2", r.stdout)

    def test_unknown_wrapper_structure_fails(self):
        raw = self.write("raw.json", {"records": [{"id": "a"}, {"id": "b"}]})
        valid = self.write("valid.json", {"records": [{"id": "a"}, {"id": "b"}]})
        r = self.audit(raw, valid)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("包装", r.stderr)
        self.assertNotIn("[SUCCESS]", r.stdout)

    def test_unknown_wrapper_with_other_key_fails(self):
        raw = self.write("raw.json", {"items": "nope"})
        valid = self.write("valid.json", {"items": "nope"})
        r = self.audit(raw, valid)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("包装", r.stderr)

    def test_nested_wrapper_items_fails(self):
        raw = self.write(
            "raw.json",
            {"result": {"items": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}},
        )
        valid = self.write("valid.json", {"result": {"items": [{"id": "a"}]}})
        r = self.audit(raw, valid)
        self.assertEqual(r.returncode, 1)
        self.assertIn("包装", r.stderr)
        self.assertIn("result", r.stderr)
        self.assertNotIn("[SUCCESS]", r.stdout)

    def test_nested_wrapper_data_fails(self):
        raw = self.write("raw.json", {"result": {"data": [{"id": "a"}, {"id": "b"}]}})
        valid = self.write("valid.json", {"result": {"data": [{"id": "a"}, {"id": "b"}]}})
        r = self.audit(raw, valid)
        self.assertEqual(r.returncode, 1)
        self.assertIn("包装", r.stderr)
        self.assertIn("result", r.stderr)
        self.assertNotIn("[SUCCESS]", r.stdout)

    def test_deeply_nested_wrapper_fails(self):
        raw = self.write("raw.json", {"result": {"payload": {"items": [{"id": "a"}]}}})
        valid = self.write("valid.json", {"result": {"payload": {"items": [{"id": "a"}]}}})
        r = self.audit(raw, valid)
        self.assertEqual(r.returncode, 1)
        self.assertIn("包装", r.stderr)
        self.assertNotIn("[SUCCESS]", r.stdout)

    def test_nested_wrapper_beside_top_level_wrapper_fails(self):
        raw = self.write(
            "raw.json",
            {"data": [{"id": "a"}], "result": {"items": [{"id": "a"}]}},
        )
        valid = self.write(
            "valid.json",
            {"data": [{"id": "a"}], "result": {"items": [{"id": "a"}]}},
        )
        r = self.audit(raw, valid)
        self.assertEqual(r.returncode, 1)
        self.assertIn("包装", r.stderr)
        self.assertNotIn("[SUCCESS]", r.stdout)

    def test_dict_keys_as_ids_need_the_flag(self):
        records = {"a": {"text": "x", "items": ["q"]}, "b": {"text": "y"}}
        raw = self.write("raw.json", records)
        valid = self.write("valid.json", records)
        r = self.audit(raw, valid)
        self.assertEqual(r.returncode, 1)
        self.assertIn("--dict-keys-as-ids", r.stderr)
        r = self.audit(raw, valid, None, "--dict-keys-as-ids")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        valid = self.write("valid.json", {"a": {"text": "x"}})
        self.assertEqual(self.audit(raw, valid, None, "--dict-keys-as-ids").returncode, 1)

    def test_lost_records_in_unknown_wrappers_fail(self):
        for raw, valid in (
            ({"records": {"a": {}, "b": {}}}, {"records": {"a": {}}}),
            ({"result": {"records": [{"id": 1}, {"id": 2}]}}, {"result": {"records": [{"id": 1}]}}),
            ({"items": [{"id": 1}]}, {"items": [{"id": 1}], "failed": [{"id": 2}]}),
            ({"items": [{"id": 1}]}, {"items": [{"id": 1}], "data": [{"id": 2}]}),
        ):
            with self.subTest(valid=valid):
                r = self.audit(self.write("raw.json", raw), self.write("valid.json", valid))
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertNotIn("[SUCCESS]", r.stdout)

    def test_dict_flag_does_not_accept_wrappers(self):
        raw = self.write("raw.json", {"items": [{"id": 1}, {"id": 2}]})
        valid = self.write("valid.json", {"items": [{"id": 1}]})
        self.assertEqual(self.audit(raw, valid, None, "--dict-keys-as-ids").returncode, 1)

    def test_wrapper_with_plain_metadata_passes(self):
        raw = self.write("raw.json", {"items": [{"id": 1}], "total": 1, "meta": {"source": "x"}})
        self.assertEqual(self.audit(raw, raw).returncode, 0)

    def test_repeated_json_keys_fail(self):
        raw = self.write("raw.json", '{"a": 1, "a": 2}')
        valid = self.write("valid.json", '{"a": 1}')
        r = self.audit(raw, valid, None, "--dict-keys-as-ids")
        self.assertEqual(r.returncode, 1)
        self.assertIn("重复", r.stderr)

    def test_bom_is_not_part_of_the_first_id(self):
        raw = self.write("raw.txt", "\ufeffa\nb\n")
        valid = self.write("valid.txt", "a\nb\n")
        self.assertEqual(self.audit(raw, valid).returncode, 0)

    def test_skipped_comment_lines_are_reported(self):
        raw = self.write("raw.txt", "#1\n#2\na\n")
        valid = self.write("valid.txt", "a\n")
        self.assertIn("2 行", self.audit(raw, valid).stdout)


class VerifyGroundingTest(TmpDirCase):
    SCRIPT = "verify_grounding_assertions.py"
    TEXT = "The quick brown fox jumps over the lazy dog."

    def corpus(self, key="id"):
        return self.write("corpus.json", [{key: "d1", "text": self.TEXT}])

    def test_exact_slice_passes(self):
        ex = self.write("ex.json", [{"id": "d1", "quote": "quick", "start": 4, "end": 9}])
        self.assertEqual(run(self.SCRIPT, self.corpus(), ex).returncode, 0)

    def test_mismatched_slice_fails(self):
        ex = self.write("ex.json", [{"id": "d1", "quote": "quick", "start": 5, "end": 10}])
        self.assertEqual(run(self.SCRIPT, self.corpus(), ex).returncode, 1)

    def test_empty_extractions_fail(self):
        ex = self.write("ex.json", [])
        self.assertEqual(run(self.SCRIPT, self.corpus(), ex).returncode, 1)

    def test_id_field_applies_to_corpus(self):
        ex = self.write("ex.json", [{"doc_id": "d1", "quote": "quick", "start": 4, "end": 9}])
        r = run(self.SCRIPT, self.corpus(key="doc_id"), ex, "--id-field", "doc_id")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_full_span_fails_even_for_short_text(self):
        ex = self.write("ex.json", [{"id": "d1", "quote": self.TEXT, "start": 0, "end": len(self.TEXT)}])
        self.assertEqual(run(self.SCRIPT, self.corpus(), ex).returncode, 1)

    def test_full_span_allowed_with_flag(self):
        ex = self.write("ex.json", [{"id": "d1", "quote": self.TEXT, "start": 0, "end": len(self.TEXT)}])
        self.assertEqual(run(self.SCRIPT, self.corpus(), ex, "--allow-full-span").returncode, 0)

    def test_boolean_coordinates_fail(self):
        ex = self.write("ex.json", [{"id": "d1", "quote": "T", "start": False, "end": True}])
        self.assertEqual(run(self.SCRIPT, self.corpus(), ex).returncode, 1)

    def test_duplicate_id_json_list_fails(self):
        corpus = self.write(
            "corpus.json",
            [
                {"id": "d1", "text": self.TEXT},
                {"id": "d1", "text": "Another text."},
            ],
        )
        ex = self.write("ex.json", [{"id": "d1", "quote": "quick", "start": 4, "end": 9}])
        r = run(self.SCRIPT, corpus, ex)
        self.assertEqual(r.returncode, 1)
        self.assertIn("重复", r.stderr)
        self.assertIn("d1", r.stderr)
        self.assertNotIn("[SUCCESS]", r.stdout)

    def test_duplicate_id_data_wrapper_fails(self):
        corpus = self.write(
            "corpus.json",
            {
                "data": [
                    {"id": "d1", "text": self.TEXT},
                    {"id": "d2", "text": "x"},
                    {"id": "d1", "text": "y"},
                ]
            },
        )
        ex = self.write("ex.json", [{"id": "d2", "quote": "x", "start": 0, "end": 1}])
        r = run(self.SCRIPT, corpus, ex)
        self.assertEqual(r.returncode, 1)
        self.assertIn("重复", r.stderr)
        self.assertIn("d1", r.stderr)
        self.assertNotIn("[SUCCESS]", r.stdout)

    def test_duplicate_id_jsonl_fails(self):
        corpus = self.write(
            "corpus.jsonl",
            '{"id":"d1","text":"abcde"}\n{"id":"d1","text":"vwxyz"}\n',
        )
        ex = self.write("ex.json", [{"id": "d1", "quote": "abc", "start": 0, "end": 3}])
        r = run(self.SCRIPT, corpus, ex)
        self.assertEqual(r.returncode, 1)
        self.assertIn("重复", r.stderr)
        self.assertIn("d1", r.stderr)
        self.assertNotIn("[SUCCESS]", r.stdout)

    def test_duplicate_ids_all_listed(self):
        corpus = self.write(
            "corpus.json",
            [
                {"id": "d1", "text": self.TEXT},
                {"id": "d1", "text": "x"},
                {"id": "d2", "text": "y"},
                {"id": "d2", "text": "z"},
                {"id": "d3", "text": "w"},
            ],
        )
        ex = self.write("ex.json", [{"id": "d3", "quote": "w", "start": 0, "end": 1}])
        r = run(self.SCRIPT, corpus, ex)
        self.assertEqual(r.returncode, 1)
        self.assertIn("d1", r.stderr)
        self.assertIn("d2", r.stderr)
        self.assertNotIn("d3", r.stderr)
        self.assertNotIn("[SUCCESS]", r.stdout)

    def test_unique_ids_data_wrapper_still_passes(self):
        corpus = self.write("corpus.json", {"data": [{"id": "d1", "text": self.TEXT}]})
        ex = self.write("ex.json", [{"id": "d1", "quote": "quick", "start": 4, "end": 9}])
        r = run(self.SCRIPT, corpus, ex)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_unique_ids_jsonl_still_passes(self):
        corpus = self.write("corpus.jsonl", json.dumps({"id": "d1", "text": self.TEXT}) + "\n")
        ex = self.write("ex.json", [{"id": "d1", "quote": "quick", "start": 4, "end": 9}])
        r = run(self.SCRIPT, corpus, ex)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class BuildZipTest(TmpDirCase):
    SCRIPT = "build_distribution_zip.py"

    def test_secrets_are_excluded(self):
        src = self.dir / "pkg"
        self.write("pkg/paper.md", "x")
        self.write("pkg/.env", "TOKEN=1")
        self.write("pkg/.env.local", "TOKEN=2")
        self.write("pkg/keys/server.pem", "k")
        self.write("pkg/.ssh/id_rsa", "k")
        out = self.dir / "out.zip"
        r = run(self.SCRIPT, src, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        with zipfile.ZipFile(out) as zf:
            self.assertEqual(zf.namelist(), ["paper.md"])

    def test_secret_single_file_source_is_refused(self):
        for name in (".env", "server.pem", "id_ed25519"):
            with self.subTest(name=name):
                src = self.write(name, "k")
                out = self.dir / f"{name}.zip"
                r = run(self.SCRIPT, src, out)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertFalse(out.exists())

    def test_plain_named_file_in_secret_dir_is_refused(self):
        for d in (".ssh", ".aws"):
            with self.subTest(dir=d):
                src = self.write(f"home/{d}/config", "k")
                out = self.dir / f"{d}.zip"
                r = run(self.SCRIPT, src, out)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertFalse(out.exists())

    def test_secret_dir_as_source_is_refused(self):
        self.write("home/.ssh/config", "k")
        self.assertEqual(run(self.SCRIPT, self.dir / "home/.ssh", self.dir / "out.zip").returncode, 1)

    def test_symlink_to_secret_is_not_packed(self):
        key = self.write("home/.ssh/id_rsa", "PRIVATE")
        self.write("pkg/paper.md", "x")
        (self.dir / "pkg/notes.txt").symlink_to(key)
        out = self.dir / "out.zip"
        self.assertEqual(run(self.SCRIPT, self.dir / "pkg", out).returncode, 0)
        with zipfile.ZipFile(out) as zf:
            self.assertEqual(zf.namelist(), ["paper.md"])

    def test_symlink_to_outside_file_is_not_packed(self):
        outside = self.write("elsewhere/data.csv", "1")
        self.write("pkg/paper.md", "x")
        (self.dir / "pkg/data.csv").symlink_to(outside)
        out = self.dir / "out.zip"
        self.assertEqual(run(self.SCRIPT, self.dir / "pkg", out).returncode, 0)
        with zipfile.ZipFile(out) as zf:
            self.assertEqual(zf.namelist(), ["paper.md"])

    def test_symlink_inside_source_is_packed(self):
        self.write("pkg/paper.md", "x")
        (self.dir / "pkg/link.md").symlink_to(self.dir / "pkg/paper.md")
        out = self.dir / "out.zip"
        self.assertEqual(run(self.SCRIPT, self.dir / "pkg", out).returncode, 0)
        with zipfile.ZipFile(out) as zf:
            self.assertEqual(sorted(zf.namelist()), ["link.md", "paper.md"])

    def test_plain_single_file_source_is_packed(self):
        src = self.write("paper.md", "x")
        out = self.dir / "out.zip"
        self.assertEqual(run(self.SCRIPT, src, out).returncode, 0)
        with zipfile.ZipFile(out) as zf:
            self.assertEqual(zf.namelist(), ["paper.md"])

    def test_output_same_as_source_is_refused(self):
        src = self.write("报告.txt", "内容")
        self.assertEqual(run(self.SCRIPT, src, src).returncode, 1)
        self.assertEqual(src.read_text(encoding="utf-8"), "内容")

    def test_output_inside_source_is_not_packed(self):
        src = self.dir / "pkg"
        self.write("pkg/paper.md", "x")
        out = src / "dist.zip"
        self.assertEqual(run(self.SCRIPT, src, out).returncode, 0)
        with zipfile.ZipFile(out) as zf:
            self.assertEqual(zf.namelist(), ["paper.md"])


class WaitForVerdictTest(TmpDirCase):
    SCRIPT = REPO / "templates/project/scripts/wait-for-verdict.sh"

    def wait(self, *args):
        return subprocess.run(["bash", str(self.SCRIPT), *map(str, args)], capture_output=True, text=True)

    def test_existing_report_returns_zero(self):
        report = self.write("01-acceptance-round1.md", "> **裁决**：**ACCEPTED**\n")
        r = self.wait(report, 0)
        self.assertEqual(r.returncode, 0)
        self.assertIn("ACCEPTED", r.stdout)

    def test_missing_report_times_out_with_two(self):
        self.assertEqual(self.wait(self.dir / "nope.md", 0).returncode, 2)

    def test_tmp_file_does_not_count(self):
        self.write("01-acceptance-round1.md.tmp", "partial")
        self.assertEqual(self.wait(self.dir / "01-acceptance-round1.md", 0).returncode, 2)

    def test_limit_is_not_exceeded(self):
        start = time.monotonic()
        self.assertEqual(self.wait(self.dir / "nope.md", 1).returncode, 2)
        self.assertLess(time.monotonic() - start, 5)

    def test_leading_zero_is_decimal(self):
        r = subprocess.run(["bash", str(self.SCRIPT), str(self.dir / "nope.md"), "01"], capture_output=True, timeout=10)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.wait(self.dir / "nope.md", "00").returncode, 2)
        report = self.write("有报告.md", "x")
        self.assertEqual(self.wait(report, "08").returncode, 0)

    def test_bad_usage_returns_64(self):
        self.assertEqual(self.wait().returncode, 64)
        self.assertEqual(self.wait(self.dir / "x.md", "abc").returncode, 64)


@unittest.skipUnless(importlib.util.find_spec("docx"), "需要 python-docx")
class BeautifyDocxTest(TmpDirCase):
    def test_headings_and_inline_emphasis(self):
        import docx

        doc = docx.Document()
        doc.add_heading("标题", level=1)
        doc.add_paragraph("一、概况")
        p = doc.add_paragraph("正文")
        p.add_run("重点").bold = True
        p.add_run("斜体").italic = True
        doc.add_table(rows=2, cols=2).cell(1, 0).paragraphs[0].add_run("粗").bold = True
        src, out = self.dir / "原稿.docx", self.dir / "成稿.docx"
        doc.save(str(src))
        r = run("beautify_academic_docx.py", src, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        result = docx.Document(str(out))
        runs = result.paragraphs[2].runs
        self.assertEqual([runs[1].bold, runs[2].italic], [True, True])
        self.assertFalse(runs[0].bold)
        self.assertTrue(result.paragraphs[0].runs[0].bold)
        self.assertTrue(result.tables[0].cell(1, 0).paragraphs[0].runs[0].bold)


if __name__ == "__main__":
    unittest.main()
