import unittest
from pathlib import Path

from collector.path_manager import resolve_legacy_output_base
from collector.storage import build_output_path


class PathAndStorageTests(unittest.TestCase):
    def test_resolve_legacy_output_base(self) -> None:
        mapped = resolve_legacy_output_base(Path("data/raw"), project="evomap")
        self.assertIn("data", str(mapped))
        self.assertIn("projects", str(mapped))
        self.assertIn("evomap", str(mapped))
        self.assertIn("raw", str(mapped))

    def test_build_output_path_maps_legacy_dir(self) -> None:
        out = build_output_path(Path("data/processed"), project="evomap")
        text = str(out).replace("\\", "/")
        self.assertIn("data/projects/evomap/review/legacy/processed", text)
        self.assertTrue(text.endswith(".jsonl"))


if __name__ == "__main__":
    unittest.main()

