from __future__ import annotations

import unittest

from core.quality_gate import score_linkedin_post, score_video_package, upgrade_linkedin_post, upgrade_video_package


class QualityGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.brand = {"brand_name": "Velrix AI", "cta_policy": {"keyword": "ANALİZ", "contact_url": "https://velrix-ai.tech"}}

    def test_video_upgrade_adds_quality_metadata(self) -> None:
        package = {
            "title": "Operasyon akışında kaybolan süre",
            "caption": "WhatsApp, Excel ve onay beklemek işleri yavaşlatıyor.",
            "hashtags": ["VelrixAI", "Sanayi", "Otomasyon"],
            "scenes": [
                {"headline": "Excel yine işi bozdu", "subtext": "Yavaş akış", "voiceover": "Yavaş akış"},
                {"headline": "Sorun kapasite değil", "subtext": "Sorun akış", "voiceover": "Sorun akış"},
                {"headline": "Yoruma ANALİZ yaz", "subtext": "1 dakikalık süreç analizi al", "voiceover": "Yoruma ANALİZ yaz, birlikte bakalım."},
            ],
        }

        upgraded = upgrade_video_package(package, brand_memory=self.brand, platform="instagram", strategy={"pillar": "Operasyon", "hook_formula": "pattern_interrupt"})
        scored = score_video_package(upgraded, self.brand)

        self.assertIn("quality_gate", upgraded)
        self.assertGreaterEqual(scored["score"], 50)
        self.assertGreaterEqual(len(upgraded["hashtags"]), 4)
        self.assertLessEqual(len(upgraded["hashtags"]), 5)
        self.assertTrue(upgraded["caption"].endswith("https://velrix-ai.tech") or "Yoruma ANALİZ yaz." in upgraded["caption"])

    def test_linkedin_upgrade_appends_cta(self) -> None:
        package = {
            "text": "Kısa bir test postu",
            "hashtags": ["#VelrixAI"],
            "topic": "Operasyon",
        }

        upgraded = upgrade_linkedin_post(package, brand_memory=self.brand, strategy={"pillar": "Operasyon"})
        scored = score_linkedin_post(upgraded, self.brand)

        self.assertIn("Yoruma ANALİZ yaz", upgraded["text"])
        self.assertIn("quality_gate", upgraded)
        self.assertGreaterEqual(scored["score"], 50)


if __name__ == "__main__":
    unittest.main()
