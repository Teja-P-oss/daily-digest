from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import assemble_digest as assembler
from test_update_website import advance_digest, sample_digest
from update_website import DigestError, Edition, today_in_ist


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.digest = sample_digest()
        self.digest.edition = Edition(
            kind="current", generated_on=today_in_ist(),
            note="Current test edition assembled from independently researched sections.",
        )
        self.write_fragments()

    def tearDown(self):
        self.temporary.cleanup()

    def write_fragments(self):
        payload = self.digest.model_dump(mode="json")
        fragments = {
            "inside.json": {key: payload["papers"][key] for key in ("domain1", "domain2")},
            "outside.json": {key: payload["papers"][key] for key in ("outside1", "outside2")},
            "markets.json": {key: payload[key] for key in ("stocks", "earnings")},
            "news.json": payload["news"],
            "editorial.json": {key: payload[key] for key in ("edition", "takeaways")},
        }
        for name, payload in fragments.items():
            (self.directory / name).write_text(json.dumps(payload))

    def test_sections_merge_without_rewriting_or_publishing(self):
        result = assembler.assemble_digest(self.directory, date(2026, 9, 6))
        self.assertEqual(result, self.digest)
        self.assertEqual(set(path.name for path in self.directory.iterdir()), set(assembler.FRAGMENTS))

    def test_missing_worker_output_stops_assembly(self):
        (self.directory / "markets.json").unlink()
        with self.assertRaisesRegex(DigestError, "Could not read markets.json"):
            assembler.assemble_digest(self.directory, date(2026, 9, 6))

    def test_malformed_worker_output_identifies_the_section(self):
        (self.directory / "outside.json").write_text("{unfinished")
        with self.assertRaisesRegex(DigestError, "Could not read outside.json"):
            assembler.assemble_digest(self.directory, date(2026, 9, 6))

    def test_worker_cannot_override_another_section(self):
        path = self.directory / "inside.json"
        payload = json.loads(path.read_text())
        payload["outside1"] = payload["domain1"]
        path.write_text(json.dumps(payload))
        with self.assertRaisesRegex(DigestError, "inside.json must contain exactly"):
            assembler.assemble_digest(self.directory, date(2026, 9, 6))

    def test_duplicate_links_across_workers_are_rejected(self):
        self.digest.papers.outside1.link = self.digest.papers.domain1.link
        self.write_fragments()
        with self.assertRaisesRegex(DigestError, "reuses a paper URL"):
            assembler.assemble_digest(self.directory, date(2026, 9, 6))

    def test_advance_rules_still_apply_after_merging(self):
        self.digest = advance_digest()
        self.write_fragments()
        tomorrow = today_in_ist() + timedelta(days=1)
        self.assertEqual(assembler.assemble_digest(self.directory, tomorrow), self.digest)
        self.digest.stocks.us[0].change = 1.0
        self.write_fragments()
        with self.assertRaisesRegex(DigestError, "must not invent stock-price changes"):
            assembler.assemble_digest(self.directory, tomorrow)

    def test_failed_validation_preserves_existing_prepared_file(self):
        output = self.directory / "digest.json"
        output.write_text("previous prepared edition")
        self.digest.papers.domain1.method = "too short"
        self.write_fragments()
        with self.assertRaisesRegex(DigestError, "papers.domain1.method"):
            assembler.main(["--date", "2026-09-06", "--work-dir", str(self.directory)])
        self.assertEqual(output.read_text(), "previous prepared edition")

    def test_output_cannot_touch_the_archive(self):
        archive = self.directory / "data"
        with mock.patch.object(assembler, "DATA_DIR", archive):
            with self.assertRaisesRegex(DigestError, "only publish.sh"):
                assembler.main([
                    "--date", "2026-09-06", "--work-dir", str(self.directory),
                    "--output", str(archive / "issue.json"),
                ])
        self.assertFalse(archive.exists())

    def test_output_cannot_overwrite_worker_input(self):
        with self.assertRaisesRegex(DigestError, "must not overwrite a research fragment"):
            assembler.main([
                "--date", "2026-09-06", "--work-dir", str(self.directory),
                "--output", str(self.directory / "inside.json"),
            ])


if __name__ == "__main__":
    unittest.main()
