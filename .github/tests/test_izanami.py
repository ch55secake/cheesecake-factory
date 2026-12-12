"""Exercise the reusable workflow's actual renderer with a local PR-shaped diff."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class Reports(unittest.TestCase):
    path = "docs/API, v2:100%.md"

    @classmethod
    def setUpClass(cls):
        cls.renderer = subprocess.check_output([
            "yq", "-r", '.jobs.scan.steps[] | select(.id == "render") | .run',
            ".github/workflows/izanami.yml",
        ], text=True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

        def git(*args):
            return subprocess.check_output([
                "git", "-c", "user.name=Test", "-c", "user.email=test@example.org", *args,
            ], cwd=self.root, text=True).strip()

        git("init", "-q")
        doc = self.root / self.path
        doc.parent.mkdir()
        doc.write_text("unchanged\nold\nstable\n")
        (self.root / "src.rs").write_text("fn main() {\n    old();\n}\n")
        git("add", ".")
        git("commit", "-qm", "base")
        self.base = git("rev-parse", "HEAD")
        doc.write_text("unchanged\nnew\nstable\n" + "added\n" * 12)
        (self.root / "src.rs").write_text("fn main() {\n    new();\n}\n")
        git("commit", "-qam", "change")
        self.head = git("rev-parse", "HEAD")

    def render(self, kind, data, **options):
        report = self.root / "report"
        report.write_text(data if kind == "hotspots" else json.dumps(data))
        summary = self.root / "summary"
        summary.unlink(missing_ok=True)
        env = dict(os.environ, GITHUB_SERVER_URL="https://github.com", GITHUB_REPOSITORY="a/b",
                   REPORT=kind, VERSION="v0.9.0", REPORT_PATH=str(report), PR_BASE=self.base,
                   GITHUB_STEP_SUMMARY=str(summary), ARTIFACT_URL="https://github.com/a/b/artifacts/1",
                   ANNOTATE="true", CHECK="false")
        env.update(options)
        output = subprocess.check_output([sys.executable, "-I", "-c", self.renderer],
                                         cwd=self.root, env=env, text=True)
        result = summary.read_text()
        self.assertIn(self.head, result)
        self.assertIn(env["ARTIFACT_URL"], result)
        return result, output.splitlines()

    def test_docs_prioritise_changed_lines_and_escape_untrusted_text(self):
        def finding(line):
            return dict(path=self.path, line=line, kind="missing-path",
                        evidence="a|b`%0A\n::error::fake", suggestion="Fix the link")

        docs = dict(findings=[finding(n) for n in [1, 2, 2, 3]], examples=0,
                    references=4, diagnostics=["partial coverage"])
        summary, commands = self.render("docs", docs, CHECK="true")
        self.assertIn("partial coverage", summary)
        self.assertIn("docs/API%2C%20v2%3A100%25.md#L2", summary)
        self.assertLess(summary.index("#L2"), summary.index("#L1"))
        self.assertIn(r"a\|b", summary)
        self.assertEqual(len(commands), 1)
        self.assertTrue(commands[0].startswith("::error file=docs/API%2C v2%3A100%25.md,line=2,"))
        self.assertIn("%250A", commands[0])
        for config in ({"PR_BASE": ""}, {"ANNOTATE": "false"}):
            summary, commands = self.render("docs", docs, **config)
            self.assertIn("Fix the link", summary)
            self.assertEqual(commands, [])

        docs["findings"] = [finding(n) for n in range(4, 16)]
        summary, commands = self.render("docs", docs)
        self.assertEqual(len(commands), 10)
        self.assertEqual(summary.count("/blob/"), 10)
        self.assertIn("12 findings", summary)

    def test_changed_function_and_transitive_import(self):
        function = dict(path="src.rs", start=1, end=3, name="main", cognitive=50,
                        commits=["a", "b"], active_days=2, priority="high", suggestion="Extract helper")
        summary, commands = self.render("findings", dict(findings=[function], window_days=90))
        self.assertIn("2 edits", summary)
        self.assertTrue(commands[0].startswith("::warning file=src.rs,line=2,"))
        chain = [{"path": "other.rs", "line": 1, "from": "a", "to": "b"},
                 {"path": "src.rs", "line": 2, "from": "b", "to": "c"}]
        rule = dict(rule="boundary", chain=chain, suggestion="Move import")
        summary, commands = self.render("architecture", dict(violations=[rule], graphs={}, partial=False))
        self.assertIn("a → b → c", summary)
        self.assertIn("file=src.rs,line=2,", commands[0])

    def test_measurements_stay_in_the_summary(self):
        loc = dict(path="src.rs", start=1, end=3, name="main")
        group = dict(kind="exact", locations=[dict(loc, path="other.rs"), loc], tokens=71, coupling=[])
        duplicates = dict(groups=[group], repositories=[dict(skipped_files=[], skipped_versions=1)])
        for kind, data, expected in [
            ("complexity", dict(functions=[dict(loc, cognitive=90, cyclomatic=7, nesting=5)]), "Cognitive 90"),
            ("hotspots", "COMMITS  PATH\n     12  src.rs", "12  src.rs"),
            ("duplicates", duplicates, "2 copies"),
        ]:
            summary, commands = self.render(kind, data)
            self.assertIn(expected, summary)
            self.assertEqual(commands, [])
        group["coupling"].append(dict(review=dict(suggestion="Review joint edits"),
                                      all_changed=["a", "b", "c"], shared_days=2))
        summary, commands = self.render("duplicates", duplicates)
        self.assertIn("3 joint edits on 2 days", summary)
        self.assertIn("other.rs#L1", summary)
        self.assertIn("src.rs#L2", summary)
        self.assertIn("file=src.rs,line=2,", commands[0])
        self.assertIn("Review joint edits", commands[0])


if __name__ == "__main__":
    unittest.main()
