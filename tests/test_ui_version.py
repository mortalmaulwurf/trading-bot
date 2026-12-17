import asyncio
import re
import tempfile
import unittest
from pathlib import Path

from dashboard.app import STATIC, UI_VERSION, index, ui_version


class UiVersionTest(unittest.TestCase):
    def test_versioned_scripts_and_styles(self):
        response = asyncio.run(index())
        self.assertEqual(response.headers["cache-control"], "no-store")
        html = response.body.decode()
        self.assertIn(f'name="ui-version" content="{UI_VERSION}"', html)
        resources = re.findall(r'(?:src|href)="([^"]+\.(?:js|css)[^"]*)"', html)
        self.assertTrue(resources)
        for url in resources:
            self.assertTrue(url.endswith("?v=" + UI_VERSION))
            self.assertTrue((STATIC / url.split("?")[0][1:]).is_file())

    def test_same_size_edit_changes_version(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / "app.js"
            script.write_text("1")
            old = ui_version(root)
            script.write_text("2")
            self.assertNotEqual(old, ui_version(root))
