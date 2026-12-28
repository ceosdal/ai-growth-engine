from __future__ import annotations

import unittest

from core import public_readiness


class PublicReadinessTests(unittest.TestCase):
    def test_report_contains_expected_keys(self) -> None:
        report = public_readiness.build_report()
        self.assertIn("brand_name", report)
        self.assertIn("enabled_publishers", report)
        self.assertIn("missing_by_platform", report)
        self.assertIn("defaults_used", report)

    def test_text_report_renders(self) -> None:
        report = public_readiness.build_report()
        text = public_readiness._render_text_report(report)
        self.assertIn("Public readiness report", text)
        self.assertIn("Public defaults", text)


if __name__ == "__main__":
    unittest.main()
