"""Tests for n8n icon lookup (services.diagram_builder).

`fetch_icon_from_n8n` is mocked out in every other diagram test, so nothing
covered how a catalogue entry is chosen. Two defects lived there:

  * a miss fell back to `data[0]` -- the catalogue's first entry, observed to
    be `Auto-Scaling-group`. SNS and KMS both rendered as an Auto Scaling icon
    with no log line. A wrong icon is harder to notice than a grey box.
  * the first substring hit won, so `S3` matched `S3 on Outposts` instead of
    `Simple Storage Service`.

The fixtures below use the real catalogue's shape and names (315 AWS entries,
`icon_name` + `svg_content`).
"""

import logging
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import tests.helpers  # noqa: F401  -- installs the psycopg stub before services import

from hypothesis import given
from hypothesis import strategies as st

import httpx

from services.diagram_builder import (
    _CATALOG_CACHE,
    _ICON_CACHE,
    _icon_match_score,
    _normalise_icon_name,
    _select_icon_entry,
    fetch_icon_from_n8n,
)

# Names taken verbatim from the live catalogue.
CATALOGUE = [
    {"icon_name": "Auto-Scaling-group.svg", "svg_content": "<svg>asg</svg>"},
    {"icon_name": "AWS Lambda", "svg_content": "<svg>lambda</svg>"},
    {"icon_name": "S3 on Outposts", "svg_content": "<svg>outposts</svg>"},
    {"icon_name": "Simple Storage Service", "svg_content": "<svg>s3</svg>"},
    {"icon_name": "Simple Storage Service Glacier", "svg_content": "<svg>glacier</svg>"},
    {"icon_name": "Simple Notification Service", "svg_content": "<svg>sns</svg>"},
    {"icon_name": "AWS Key Management Service", "svg_content": "<svg>kms</svg>"},
    {"icon_name": "CloudWatch", "svg_content": "<svg>cw</svg>"},
    {"icon_name": "CloudWatch Logs", "svg_content": "<svg>cwlogs</svg>"},
    {"icon_name": "AWS WAF", "svg_content": "<svg>waf</svg>"},
    {"icon_name": "Elastic Load Balancing", "svg_content": "<svg>elb</svg>"},
]


def _name_of(entry):
    return entry["icon_name"] if entry else None


class Normalisation(unittest.TestCase):
    def test_strips_svg_suffix_and_vendor_prefix(self):
        self.assertEqual(_normalise_icon_name("Auto-Scaling-group.svg"), "auto scaling group")
        self.assertEqual(_normalise_icon_name("AWS Lambda"), "lambda")
        self.assertEqual(_normalise_icon_name("Amazon CloudWatch"), "cloudwatch")

    def test_strips_db_engine_and_modifier_prefixes(self):
        self.assertEqual(_normalise_icon_name("CLOUD SQL FOR POSTGRESQL (PRIMARY)"), "cloud sql")
        self.assertEqual(_normalise_icon_name("EXTERNAL CLOUD LOAD BALANCING"), "cloud load balancing")
        self.assertEqual(_normalise_icon_name("MEMORYSTORE FOR REDIS"), "memorystore")
        self.assertEqual(_normalise_icon_name("Azure DNS"), "dns")
        self.assertEqual(_normalise_icon_name("Web Application Firewall"), "web application firewall")
        self.assertEqual(_normalise_icon_name("APPLICATION GATEWAY WAF_V2"), "application gateway waf")
        self.assertEqual(_normalise_icon_name("AZURE BACKUP / RECOVERY SERVICES VAULT"), "backup recovery services vault")

    def test_is_punctuation_and_case_insensitive(self):
        self.assertEqual(_normalise_icon_name("API-Gateway"), _normalise_icon_name("api gateway"))


class Selection(unittest.TestCase):
    def test_expands_abbreviations_the_catalogue_does_not_use(self):
        """The catalogue has no entry containing "SNS" or "KMS" at all."""
        self.assertEqual(
            _name_of(_select_icon_entry(CATALOGUE, "SNS")), "Simple Notification Service"
        )
        self.assertEqual(
            _name_of(_select_icon_entry(CATALOGUE, "KMS")), "AWS Key Management Service"
        )
        self.assertEqual(
            _name_of(_select_icon_entry(CATALOGUE, "Application Load Balancer")),
            "Elastic Load Balancing",
        )
        self.assertEqual(
            _name_of(_select_icon_entry(CATALOGUE, "ALB")),
            "Elastic Load Balancing",
        )

    def test_exact_match_beats_substring_hit(self):
        """`S3` is a substring of `S3 on Outposts`; the wanted entry is not."""
        self.assertEqual(
            _name_of(_select_icon_entry(CATALOGUE, "S3")), "Simple Storage Service"
        )

    def test_prefers_the_shorter_name_on_a_tie(self):
        self.assertEqual(_name_of(_select_icon_entry(CATALOGUE, "CloudWatch")), "CloudWatch")

    def test_vendor_prefix_does_not_prevent_an_exact_match(self):
        self.assertEqual(_name_of(_select_icon_entry(CATALOGUE, "Lambda")), "AWS Lambda")
        self.assertEqual(_name_of(_select_icon_entry(CATALOGUE, "WAF")), "AWS WAF")

    def test_a_miss_returns_none_rather_than_the_first_entry(self):
        """The regression: this used to hand back `Auto-Scaling-group`."""
        self.assertIsNone(_select_icon_entry(CATALOGUE, "Cloud Spanner"))
        self.assertIsNone(_select_icon_entry(CATALOGUE, "BigQuery"))

    def test_a_catalogue_name_buried_in_the_service_name_is_not_a_match(self):
        """Observed against the live catalogue, which holds only AWS icons.

        `Q` is a real entry there, and `"q"` is a substring of `"bigquery"`.
        `AWS-Cloud` normalises to `cloud`, a substring of `cloud spanner`.
        Both produced a confident, wrong icon for a non-AWS service.
        """
        catalogue = CATALOGUE + [
            {"icon_name": "Q", "svg_content": "<svg>q</svg>"},
            {"icon_name": "AWS-Cloud.svg", "svg_content": "<svg>cloud</svg>"},
        ]
        self.assertIsNone(_select_icon_entry(catalogue, "BigQuery"))
        self.assertIsNone(_select_icon_entry(catalogue, "Cloud Spanner"))
        # The same entries must still be reachable when actually asked for.
        self.assertEqual(_name_of(_select_icon_entry(catalogue, "Q")), "Q")

    def test_ignores_non_dict_entries(self):
        self.assertIsNone(_select_icon_entry(["nonsense", 42], "Lambda"))

    @given(st.text(min_size=1, max_size=30))
    def test_never_returns_an_unmatched_entry(self, service_name):
        """Whatever is asked for, the answer is either a real match or None."""
        entry = _select_icon_entry(CATALOGUE, service_name)
        if entry is not None:
            self.assertGreater(_icon_match_score(service_name, entry["icon_name"]), 0)


class WordBoundary(unittest.TestCase):
    def test_word_boundary_scores_above_bare_substring(self):
        boundary = _icon_match_score("gateway", "API Gateway")
        buried = _icon_match_score("ecs", "Secsomething")
        self.assertGreater(boundary, buried)


def _response(status_code=200, payload=None, text=""):
    response = MagicMock()
    response.status_code = status_code
    response.text = text
    response.json = MagicMock(return_value=payload)
    return response


def _client_returning(response):
    client = MagicMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    return client


class FetchFallsBackLoudly(unittest.IsolatedAsyncioTestCase):
    """Every degraded path must say so; a grey icon must never be silent."""

    async def _fetch(self, response, service="Lambda"):
        with patch.dict("os.environ", {"N8N_WEBHOOK_URL": "https://n8n.example/webhook", "DISABLE_ICON_CACHE": "1"}):
            with patch("httpx.AsyncClient", return_value=_client_returning(response)):
                with self.assertLogs("services.diagram_builder", level="WARNING") as logs:
                    svg = await fetch_icon_from_n8n(service)
        return svg, "\n".join(logs.output)

    async def test_non_200_is_logged(self):
        svg, logged = await self._fetch(_response(status_code=503))
        self.assertIn("#cccccc", svg)
        self.assertIn("503", logged)

    async def test_catalogue_miss_is_logged(self):
        """
        @purpose 目錄查無圖示時留下紀錄，但不記節點名稱（NFR4.1）
        @given 目錄中沒有要找的服務
        @step 取得圖示 | 回傳灰底佔位圖
        @step 檢視日誌 | 有供應商與目錄筆數，沒有節點名稱
        @pass 看得出是哪一家的目錄缺圖，且不含圖的內容
        @story US3.6
        """
        svg, logged = await self._fetch(_response(payload=CATALOGUE), service="Cloud Spanner")
        self.assertIn("#cccccc", svg)
        self.assertIn("aws", logged)
        self.assertIn(str(len(CATALOGUE)), logged)
        self.assertNotIn("spanner", logged.lower())

    async def test_matched_entry_without_svg_is_logged(self):
        payload = [{"icon_name": "AWS Lambda"}]
        svg, logged = await self._fetch(_response(payload=payload))
        self.assertIn("#cccccc", svg)
        self.assertIn("SVG", logged)


class FetchSucceeds(unittest.IsolatedAsyncioTestCase):
    async def _fetch(self, response, service):
        with patch.dict("os.environ", {"N8N_WEBHOOK_URL": "https://n8n.example/webhook", "DISABLE_ICON_CACHE": "1"}):
            with patch("httpx.AsyncClient", return_value=_client_returning(response)):
                return await fetch_icon_from_n8n(service)

    async def test_returns_the_matched_svg(self):
        svg = await self._fetch(_response(payload=CATALOGUE), "SNS")
        self.assertEqual(svg, "<svg>sns</svg>")

    async def test_accepts_a_raw_svg_body(self):
        svg = await self._fetch(_response(text="<svg>direct</svg>"), "Lambda")
        self.assertEqual(svg, "<svg>direct</svg>")

    async def test_accepts_a_dict_payload(self):
        svg = await self._fetch(_response(payload={"svg_content": "<svg>d</svg>"}), "Lambda")
        self.assertEqual(svg, "<svg>d</svg>")

    async def test_accepts_a_nested_dict_payload(self):
        svg = await self._fetch(_response(payload={"data": {"svg": "<svg>n</svg>"}}), "Lambda")
        self.assertEqual(svg, "<svg>n</svg>")

    async def test_unset_webhook_url_returns_the_placeholder(self):
        with patch.dict("os.environ", {"N8N_WEBHOOK_URL": "", "DISABLE_ICON_CACHE": "1"}):
            svg = await fetch_icon_from_n8n("Lambda")
        self.assertIn("#cccccc", svg)


class FetchCacheResilience(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        _ICON_CACHE.clear()
        _CATALOG_CACHE.clear()

    def tearDown(self):
        _ICON_CACHE.clear()
        _CATALOG_CACHE.clear()

    async def test_timeout_or_error_fallback_is_not_cached(self):
        """逾時或 5xx 失敗不得將灰底寫入快取，恢復後下一次查詢應能拿到真實 SVG。"""
        failing_client = MagicMock()
        failing_client.post = AsyncMock(side_effect=httpx.ReadTimeout("slow n8n"))
        failing_client.__aenter__ = AsyncMock(return_value=failing_client)
        failing_client.__aexit__ = AsyncMock(return_value=False)

        ok_client = _client_returning(_response(payload=CATALOGUE))

        with patch.dict("os.environ", {"N8N_WEBHOOK_URL": "https://n8n.example/webhook"}, clear=False):
            with patch.dict("os.environ", {"DISABLE_ICON_CACHE": ""}):
                with patch("httpx.AsyncClient", return_value=failing_client):
                    first = await fetch_icon_from_n8n("SNS", provider="AWS")
                self.assertIn("#cccccc", first)

                with patch("httpx.AsyncClient", return_value=ok_client):
                    second = await fetch_icon_from_n8n("SNS", provider="AWS")
                self.assertEqual(second, "<svg>sns</svg>")

    async def test_catalog_cache_reuses_single_fetch_across_services(self):
        """同 provider 多個不同服務共用目錄快取，只打一次 n8n webhook。"""
        client = _client_returning(_response(payload=CATALOGUE))

        with patch.dict("os.environ", {"N8N_WEBHOOK_URL": "https://n8n.example/webhook", "DISABLE_ICON_CACHE": ""}):
            with patch("httpx.AsyncClient", return_value=client):
                sns = await fetch_icon_from_n8n("SNS", provider="AWS")
                kms = await fetch_icon_from_n8n("KMS", provider="AWS")
                alb = await fetch_icon_from_n8n("Application Load Balancer", provider="AWS")

        self.assertEqual(sns, "<svg>sns</svg>")
        self.assertEqual(kms, "<svg>kms</svg>")
        self.assertEqual(alb, "<svg>elb</svg>")
        client.post.assert_called_once()


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    unittest.main()
