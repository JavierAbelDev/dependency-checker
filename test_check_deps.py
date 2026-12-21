import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from check_deps import candidates, check, main

RELEASES = {
    "broken": [{}], "1.9": [{}], "1.10": [{}], "2.0": [{}],
    "2.1": [{"yanked": True}], "3": [], "4rc1": [{}],
}


def report(*lines, **kwargs):
    return list(check(lines, lookup=lambda *_: RELEASES, **kwargs))


class DependencyTests(unittest.TestCase):
    def test_range_and_pep440_order(self):
        result = report("demo>=1,<2  # compatibility")[0]
        self.assertEqual(result["latest"], "2.0")
        self.assertEqual(result["best_match"], "1.10")
        self.assertEqual(result["status"], "newer-outside-range")

    def test_pre_is_optional(self):
        self.assertEqual(report("demo", include_pre=True)[0]["latest"], "4rc1")

    def test_eligibility(self):
        self.assertEqual(str(candidates({"7": [{"yanked": True}, {}]})[0]), "7")
        with self.assertRaises(ValueError):
            candidates({"2": []})

    def test_marker_comments_and_duplicate_normalization(self):
        lookup = Mock(return_value=RELEASES)
        rows = list(check(["", "# note", 'x; python_version < "2"', "a.b", "A_B[k]>=2"], lookup=lookup))
        lookup.assert_called_once_with("a-b", 8)
        self.assertEqual([r["status"] for r in rows], ["inactive", "unconstrained", "allows-latest"])

    def test_unsupported_lines_do_not_leak_urls(self):
        rows = report("-r file", "x @ https://example.invalid/archive", "x==8")
        self.assertNotIn("example.invalid", str(rows))
        self.assertEqual([r["status"] for r in rows], ["error", "error", "no-match"])

    def test_per_package_failures(self):
        lookup = Mock(side_effect=[TimeoutError(), HTTPError("", 404, "", {}, None), None, RELEASES])
        rows = list(check(["one", "two", "three", "four"], lookup=lookup))
        self.assertEqual([r["status"] for r in rows], ["error"] * 3 + ["unconstrained"])

    @patch("check_deps.urlopen")
    @patch("sys.stderr", new_callable=io.StringIO)
    @patch("sys.stdout", new_callable=io.StringIO)
    def test_cli_json_and_no_clobber(self, stdout, stderr, open_url):
        open_url.return_value.__enter__.return_value = io.StringIO(json.dumps({"releases": RELEASES}))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.txt"
            source.write_text("Demo==1.9", encoding="utf-8")
            dest = source.with_suffix(".json")
            self.assertEqual(main([str(source), "--json", str(dest), "--strict"]), 1)
            self.assertEqual(json.loads(dest.read_text())[0]["best_match"], "1.9")
            self.assertIn("newer-outside-range", stdout.getvalue())
            self.assertEqual(main([str(source), "--json", str(dest)]), 2)
            self.assertEqual(main([str(dest.with_suffix(".missing"))]), 2)
            self.assertEqual(json.loads(dest.read_text())[0]["latest"], "2.0")
