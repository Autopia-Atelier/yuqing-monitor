import unittest

from collector.config import TikHubConfig
from collector.providers.factory import create_tikhub_provider


class ProviderFactoryTests(unittest.TestCase):
    def test_http_provider_selected(self) -> None:
        cfg = TikHubConfig(base_url="https://api.tikhub.io", token="dummy", provider="http", sdk_enabled=False)
        provider = create_tikhub_provider(cfg)
        self.assertEqual(provider.__class__.__name__, "HttpTikHubProvider")

    def test_sdk_provider_fallback_or_selected(self) -> None:
        cfg = TikHubConfig(base_url="https://api.tikhub.io", token="dummy", provider="sdk", sdk_enabled=True)
        provider = create_tikhub_provider(cfg)
        self.assertIn(provider.__class__.__name__, {"HttpTikHubProvider", "SdkTikHubProvider"})


if __name__ == "__main__":
    unittest.main()

