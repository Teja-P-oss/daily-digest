from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import httpx2
from openai import DefaultHttpxClient, OpenAI

import generate_with_openai as api_generator
import update_website as digest_app


def paragraph(label: str, length: int = 180) -> str:
    return (f"{label} supplies verified context, technical detail, evidence, limitations, and practical implications. " * 8)[:length]


def paper(title: str, field: str, slug: str) -> digest_app.Paper:
    return digest_app.Paper(
        title=title,
        authors="A. Researcher and B. Researcher",
        year="2026",
        venue="Example Conference",
        field=field,
        link=f"https://example.com/papers/{slug}",
        scholar=f"https://scholar.google.com/scholar?q={slug}",
        summary=paragraph("Summary", 120),
        problem=paragraph("Problem"),
        difficulty=paragraph("Difficulty"),
        idea=paragraph("Idea"),
        method=paragraph("Method", 320),
        results=paragraph("Results", 200),
        care=paragraph("Importance", 200),
        learn=["Lesson one is concrete.", "Lesson two is concrete.", "Lesson three is concrete."],
        concepts=["concept one", "concept two", "concept three", "concept four"],
    )


def news(prefix: str) -> list[digest_app.NewsItem]:
    categories = ["Governance", "Science", "Health", "Environment"]
    return [
        digest_app.NewsItem(
            category=category,
            headline=f"{prefix} verified headline number {index}",
            summary=paragraph(f"{prefix} summary {index}", 90),
            why=paragraph(f"{prefix} importance {index}", 70),
            link=f"https://example.com/{prefix.casefold()}/{index}",
        )
        for index, category in enumerate(categories, 1)
    ]


def stocks(prefix: str) -> list[digest_app.Stock]:
    return [
        digest_app.Stock(
            symbol=f"{prefix}{index}",
            price=f"${100 + index}",
            change=float(index),
            reason="Latest completed session with verified market context.",
            thesis="The watchlist thesis is concise, evidence-based, and not a recommendation.",
            risk="Valuation and execution remain material risks.",
        )
        for index in range(1, 4)
    ]


def sample_digest() -> digest_app.Digest:
    return digest_app.Digest(
        news=digest_app.News(india=news("India"), world=news("World")),
        papers=digest_app.Papers(
            domain1=paper("Inside Domain Paper One", "Imaging", "domain-one"),
            domain2=paper("Inside Domain Paper Two", "Semiconductors", "domain-two"),
            outside1=paper("Outside Domain Paper One", "Neuroscience", "outside-one"),
            outside2=paper("Outside Domain Paper Two", "Economics", "outside-two"),
        ),
        stocks=digest_app.Stocks(us=stocks("US"), india=stocks("IN")),
        takeaways=digest_app.Takeaways(
            remember=[f"Remember verified idea {index}." for index in range(1, 6)],
            explore=paragraph("Explore the relationship between the strongest ideas", 180),
        ),
    )


def advance_digest() -> digest_app.Digest:
    digest = sample_digest()
    digest.edition = digest_app.Edition(
        kind="advance",
        generated_on=digest_app.today_in_ist(),
        note="Prepared before travel; live news and future market prices were intentionally unavailable.",
    )
    for stock in [*digest.stocks.us, *digest.stocks.india]:
        stock.price = "Not available — advance edition"
        stock.change = None
        stock.reason = "Advance company study focused on the business model rather than unknowable future prices."
    return digest


class PublishTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temporary.name) / "data"
        self.data_dir.mkdir()
        self.index_path = self.data_dir / "index.json"
        self.index_path.write_text("[]\n", encoding="utf-8")
        self.patch_data = mock.patch.object(digest_app, "DATA_DIR", self.data_dir)
        self.patch_index = mock.patch.object(digest_app, "INDEX_PATH", self.index_path)
        self.patch_data.start()
        self.patch_index.start()

    def tearDown(self) -> None:
        self.patch_index.stop()
        self.patch_data.stop()
        self.temporary.cleanup()

    def fake_search_builder(self) -> None:
        (self.data_dir / "search-index.json").write_text("[]\n", encoding="utf-8")

    def test_publish_and_repeat_repair_keep_one_date(self) -> None:
        edition = date(2026, 9, 5)
        with mock.patch.object(digest_app, "build_search_index", self.fake_search_builder):
            issue_path = digest_app.publish_digest(sample_digest(), edition)
            digest_app.repair_existing_archive(edition)
            digest_app.repair_existing_archive(edition)

        self.assertTrue(issue_path.exists())
        self.assertEqual(json.loads(self.index_path.read_text()), ["2026-09-05"])

    def test_publish_rolls_back_all_archive_files_on_failure(self) -> None:
        edition = date(2026, 9, 5)
        issue_path = self.data_dir / "2026-09-05.json"
        search_path = self.data_dir / "search-index.json"
        issue_path.write_text('{"old": true}\n', encoding="utf-8")
        self.index_path.write_text('["2026-09-05"]\n', encoding="utf-8")
        search_path.write_text('[{"old": true}]\n', encoding="utf-8")
        originals = {path: path.read_bytes() for path in (issue_path, self.index_path, search_path)}

        with mock.patch.object(digest_app, "build_search_index", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                digest_app.publish_digest(sample_digest(), edition)

        self.assertEqual({path: path.read_bytes() for path in originals}, originals)

    def test_duplicate_papers_are_rejected(self) -> None:
        digest = sample_digest()
        digest.papers.domain2.title = digest.papers.domain1.title
        with self.assertRaises(digest_app.DigestError):
            digest_app.validate_digest(digest)

    def test_legacy_digest_without_new_optional_fields_stays_valid(self) -> None:
        digest = sample_digest()
        self.assertIsNone(digest.earnings)
        self.assertEqual(digest.papers.domain1.content_type, "research paper")
        self.assertEqual(digest.papers.outside1.level, "intermediate")
        digest_app.validate_digest(digest, date(2026, 9, 5))

    def test_upcoming_us_earnings_are_validated_without_affecting_stocks(self) -> None:
        edition = date(2026, 9, 5)
        digest = sample_digest()
        digest.earnings = digest_app.Earnings(
            us=[
                digest_app.Earning(
                    symbol="ACME",
                    company="Acme Corporation",
                    report_date=edition + timedelta(days=7),
                    timing="After market close",
                    fiscal_period="Fiscal Q3 2026",
                    why_watch="Revenue growth and margin guidance provide a useful sector signal.",
                    link="https://example.com/investors/acme",
                )
            ]
        )
        digest_app.validate_digest(digest, edition)
        self.assertEqual(len(digest.stocks.us), 3)

    def test_earnings_calendar_rejects_dates_too_far_from_issue(self) -> None:
        edition = date(2026, 9, 5)
        digest = sample_digest()
        digest.earnings = digest_app.Earnings(
            us=[
                digest_app.Earning(
                    symbol="ACME",
                    company="Acme Corporation",
                    report_date=edition + timedelta(days=40),
                    timing="Time not confirmed",
                    fiscal_period="Fiscal Q3 2026",
                    why_watch="Revenue growth and margin guidance provide a useful sector signal.",
                    link="https://example.com/investors/acme",
                )
            ]
        )
        with self.assertRaisesRegex(digest_app.DigestError, "within 21 days"):
            digest_app.validate_digest(digest, edition)

    def test_prepared_json_is_validated_and_published(self) -> None:
        edition = date(2026, 9, 5)
        prepared = Path(self.temporary.name) / "prepared.json"
        prepared.write_text(sample_digest().model_dump_json(), encoding="utf-8")

        with mock.patch.object(digest_app, "build_search_index", self.fake_search_builder):
            result = digest_app.main(
                ["--date", edition.isoformat(), "--input", str(prepared)]
            )

        self.assertEqual(result, 0)
        self.assertTrue((self.data_dir / "2026-09-05.json").exists())
        self.assertEqual(json.loads(self.index_path.read_text()), ["2026-09-05"])

    def test_existing_edition_requires_force_for_external_input(self) -> None:
        edition = date(2026, 9, 5)
        (self.data_dir / "2026-09-05.json").write_text(
            sample_digest().model_dump_json(), encoding="utf-8"
        )
        prepared = Path(self.temporary.name) / "replacement.json"
        prepared.write_text(sample_digest().model_dump_json(), encoding="utf-8")

        with self.assertRaises(digest_app.DigestError):
            digest_app.main(
                ["--date", edition.isoformat(), "--input", str(prepared)]
            )

    def test_force_allows_deliberate_replacement(self) -> None:
        edition = date(2026, 9, 5)
        issue_path = self.data_dir / "2026-09-05.json"
        issue_path.write_text('{"old": true}', encoding="utf-8")
        prepared = Path(self.temporary.name) / "replacement.json"
        prepared.write_text(sample_digest().model_dump_json(), encoding="utf-8")

        with mock.patch.object(digest_app, "build_search_index", self.fake_search_builder):
            result = digest_app.main(
                [
                    "--date",
                    edition.isoformat(),
                    "--input",
                    str(prepared),
                    "--force",
                ]
            )

        self.assertEqual(result, 0)
        self.assertIn("papers", json.loads(issue_path.read_text(encoding="utf-8")))

    def test_invalid_prepared_json_has_readable_error(self) -> None:
        prepared = Path(self.temporary.name) / "invalid.json"
        prepared.write_text('{"news": {}}', encoding="utf-8")

        with self.assertRaisesRegex(digest_app.DigestError, "Prepared digest failed validation"):
            digest_app.load_digest(prepared)

    def test_future_date_requires_advance_metadata(self) -> None:
        future = digest_app.today_in_ist() + timedelta(days=1)
        with self.assertRaisesRegex(digest_app.DigestError, "advance-edition metadata"):
            digest_app.validate_digest(sample_digest(), future)

    def test_advance_edition_rejects_invented_market_change(self) -> None:
        future = digest_app.today_in_ist() + timedelta(days=1)
        digest = advance_digest()
        digest.stocks.us[0].change = 1.5
        with self.assertRaisesRegex(digest_app.DigestError, "must not invent"):
            digest_app.validate_digest(digest, future)

    def test_advance_metadata_cannot_replace_a_current_issue(self) -> None:
        with self.assertRaisesRegex(digest_app.DigestError, "current-edition metadata"):
            digest_app.validate_digest(advance_digest(), digest_app.today_in_ist())

    def test_valid_advance_edition_can_be_published(self) -> None:
        future = digest_app.today_in_ist() + timedelta(days=1)
        digest = advance_digest()
        with mock.patch.object(digest_app, "build_search_index", self.fake_search_builder):
            issue_path = digest_app.publish_digest(digest, future)

        payload = json.loads(issue_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["edition"]["kind"], "advance")
        self.assertIsNone(payload["stocks"]["us"][0]["change"])


class OpenAIRequestTests(unittest.TestCase):
    def test_days_generate_tomorrow_through_requested_horizon(self) -> None:
        today = digest_app.today_in_ist()
        self.assertEqual(
            api_generator.generation_targets(None, 3),
            [today + timedelta(days=1), today + timedelta(days=2), today + timedelta(days=3)],
        )

    def test_future_date_requires_days_mode(self) -> None:
        future = digest_app.today_in_ist() + timedelta(days=1)
        with self.assertRaisesRegex(digest_app.DigestError, "positional number"):
            api_generator.generation_targets(future, None)

    def test_future_days_argument_is_positional_and_capped_at_seven(self) -> None:
        self.assertEqual(api_generator.build_parser().parse_args(["7"]).days, 7)
        expected_error = io.StringIO()
        with redirect_stderr(expected_error), self.assertRaises(SystemExit) as raised:
            api_generator.build_parser().parse_args(["8"])
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("invalid choice", expected_error.getvalue())

    def test_days_mode_marks_every_api_request_as_advance(self) -> None:
        today = digest_app.today_in_ist()
        with tempfile.TemporaryDirectory() as temporary:
            data_dir = Path(temporary)
            with (
                mock.patch.object(api_generator, "DATA_DIR", data_dir),
                mock.patch.dict("os.environ", {"OPENAI_API_KEY": "test"}),
                mock.patch.object(
                    api_generator,
                    "request_digest",
                    side_effect=lambda model, report_date, max_tool_calls, advance, **kwargs: advance_digest(),
                ) as request,
                mock.patch.object(api_generator, "publish_digest", return_value=data_dir / "issue.json") as publish,
            ):
                result = api_generator.main(["2"])

        self.assertEqual(result, 0)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(publish.call_count, 2)
        self.assertEqual(request.call_args_list[0].args[1], today + timedelta(days=1))
        self.assertTrue(request.call_args_list[0].kwargs["advance"])
        self.assertEqual(request.call_args_list[0].args[0], api_generator.DEFAULT_MODEL)
        self.assertEqual(request.call_args_list[0].args[2], api_generator.ADVANCE_MAX_TOOL_CALLS)
        self.assertEqual(
            request.call_args_list[0].kwargs["reasoning_effort"],
            api_generator.ADVANCE_REASONING_EFFORT,
        )

    def test_optimized_response_settings_keep_structured_output(self) -> None:
        captured: dict = {}
        output = sample_digest().model_dump_json()

        def handler(request: httpx2.Request) -> httpx2.Response:
            body = json.loads(request.content)
            captured.update(body)
            return httpx2.Response(
                200,
                json={
                    "id": "resp_test",
                    "object": "response",
                    "created_at": 0,
                    "completed_at": 1,
                    "status": "completed",
                    "error": None,
                    "incomplete_details": None,
                    "instructions": body.get("instructions"),
                    "max_output_tokens": body.get("max_output_tokens"),
                    "model": body["model"],
                    "output": [
                        {
                            "id": "msg_test",
                            "type": "message",
                            "status": "completed",
                            "role": "assistant",
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": output,
                                    "annotations": [],
                                }
                            ],
                        }
                    ],
                    "parallel_tool_calls": True,
                    "previous_response_id": None,
                    "reasoning": body.get("reasoning"),
                    "store": True,
                    "temperature": 1.0,
                    "text": body["text"],
                    "tool_choice": "auto",
                    "tools": body["tools"],
                    "top_p": 1.0,
                    "truncation": "disabled",
                    "usage": None,
                    "metadata": body.get("metadata", {}),
                },
            )

        client = OpenAI(
            api_key="test",
            http_client=DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
        )
        result = api_generator.request_digest(
            "gpt-5.6-terra", date(2026, 9, 6), 8, client=client
        )

        self.assertIsInstance(result, digest_app.Digest)
        self.assertEqual(captured["model"], "gpt-5.6-terra")
        self.assertEqual(captured["reasoning"]["effort"], "medium")
        self.assertEqual(captured["text"]["verbosity"], "medium")
        self.assertEqual(captured["text"]["format"]["type"], "json_schema")
        self.assertEqual(captured["max_output_tokens"], api_generator.DEFAULT_MAX_OUTPUT_TOKENS)
        self.assertEqual(captured["tools"][0]["search_context_size"], "medium")
        self.assertEqual(captured["input"][0]["role"], "developer")
        self.assertIn("# Teja's Daily Digest generation brief", captured["input"][0]["content"][0]["text"])
        self.assertEqual(captured["input"][1]["role"], "user")

    def test_stable_brief_precedes_dynamic_context_for_prompt_caching(self) -> None:
        prompt = api_generator.build_prompt(date(2026, 9, 6))
        self.assertLess(prompt.index("# Teja's Daily Digest generation brief"), prompt.index("Edition-specific context:"))
        self.assertIn("one anchor + one adjacent", prompt)

    def test_default_web_search_budget_is_reduced(self) -> None:
        self.assertIsNone(api_generator.build_parser().parse_args([]).max_tool_calls)
        current = api_generator.generation_profile(
            advance=False,
            model=api_generator.DEFAULT_MODEL,
            advance_model=api_generator.DEFAULT_MODEL,
            reasoning_effort=api_generator.DEFAULT_REASONING_EFFORT,
            advance_reasoning_effort=api_generator.ADVANCE_REASONING_EFFORT,
            max_tool_calls=None,
            max_output_tokens=None,
        )
        advance = api_generator.generation_profile(
            advance=True,
            model=api_generator.DEFAULT_MODEL,
            advance_model=api_generator.DEFAULT_MODEL,
            reasoning_effort=api_generator.DEFAULT_REASONING_EFFORT,
            advance_reasoning_effort=api_generator.ADVANCE_REASONING_EFFORT,
            max_tool_calls=None,
            max_output_tokens=None,
        )
        self.assertEqual(current.max_tool_calls, api_generator.DEFAULT_MAX_TOOL_CALLS)
        self.assertEqual(current.max_output_tokens, api_generator.DEFAULT_MAX_OUTPUT_TOKENS)
        self.assertEqual(advance.model, api_generator.DEFAULT_MODEL)
        self.assertEqual(advance.max_tool_calls, api_generator.ADVANCE_MAX_TOOL_CALLS)
        self.assertEqual(advance.max_output_tokens, api_generator.ADVANCE_MAX_OUTPUT_TOKENS)
        self.assertEqual(advance.reasoning_effort, api_generator.ADVANCE_REASONING_EFFORT)
        self.assertEqual(advance.search_context_size, api_generator.SEARCH_CONTEXT_SIZE)

    def test_cheap_advance_profile_is_explicit(self) -> None:
        profile = api_generator.generation_profile(
            advance=True,
            model=api_generator.DEFAULT_MODEL,
            advance_model=api_generator.DEFAULT_MODEL,
            reasoning_effort=api_generator.DEFAULT_REASONING_EFFORT,
            advance_reasoning_effort=api_generator.ADVANCE_REASONING_EFFORT,
            max_tool_calls=None,
            max_output_tokens=None,
            cheap_advance=True,
        )
        self.assertEqual(profile.model, api_generator.CHEAP_MODEL)
        self.assertEqual(profile.reasoning_effort, api_generator.CHEAP_REASONING_EFFORT)
        self.assertEqual(profile.max_tool_calls, api_generator.CHEAP_MAX_TOOL_CALLS)
        self.assertEqual(profile.max_output_tokens, api_generator.CHEAP_MAX_OUTPUT_TOKENS)
        self.assertEqual(profile.search_context_size, api_generator.CHEAP_SEARCH_CONTEXT_SIZE)
        self.assertEqual(profile.text_verbosity, api_generator.CHEAP_TEXT_VERBOSITY)

    def test_response_token_usage_includes_reasoning_and_cached_input(self) -> None:
        response = SimpleNamespace(
            usage={
                "input_tokens": 1200,
                "input_tokens_details": {"cached_tokens": 900},
                "output_tokens": 2400,
                "output_tokens_details": {"reasoning_tokens": 1500},
                "total_tokens": 3600,
            }
        )
        self.assertEqual(
            api_generator.response_token_usage(response),
            {
                "input_tokens": 1200,
                "cached_input_tokens": 900,
                "output_tokens": 2400,
                "reasoning_tokens": 1500,
                "total_tokens": 3600,
            },
        )


if __name__ == "__main__":
    unittest.main()
