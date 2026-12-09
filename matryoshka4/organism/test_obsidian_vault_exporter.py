"""
Юнит-тесты для модуля экспорта базы знаний в формат Obsidian Vault
(matryoshka4/organism/obsidian_vault_exporter.py).
"""

import os
import unittest
import zipfile
from pathlib import Path

try:
    from organism.obsidian_vault_exporter import obsidian_vault_exporter
except ModuleNotFoundError:
    from matryoshka4.organism.obsidian_vault_exporter import obsidian_vault_exporter


class TestObsidianVaultExporter(unittest.TestCase):

    def setUp(self):
        self.exporter = obsidian_vault_exporter

    def test_build_vault_structure(self):
        res = self.exporter.build_vault()
        self.assertEqual(res["status"], "OK")
        self.assertGreater(res["files_created"], 30)

        vault_dir = Path(res["vault_dir"])
        self.assertTrue((vault_dir / "00_Оглавление_MOC.md").exists())
        self.assertTrue((vault_dir / "01_Грамматика_и_Синтаксис_Образного_Языка.md").exists())
        self.assertTrue((vault_dir / ".obsidian" / "graph.json").exists())
        self.assertTrue((vault_dir / "01_Тома_Словаря").is_dir())
        self.assertTrue((vault_dir / "02_Классы_Картины_Мира").is_dir())
        self.assertTrue((vault_dir / "03_Словарь_Значков_УПК").is_dir())
        self.assertTrue((vault_dir / "04_Статьи_и_Образные_Тексты").is_dir())

    def test_lexicon_card_contains_svg_and_frontmatter(self):
        jump_file = self.exporter.vault_dir / "03_Словарь_Значков_УПК" / "Перепрыгнуть.md"
        self.assertTrue(jump_file.exists(), "Файл Перепрыгнуть.md должен быть сгенерирован")
        content = jump_file.read_text(encoding="utf-8")
        self.assertIn("---", content)
        self.assertIn("title: \"Перепрыгнуть\"", content)
        self.assertIn("<svg", content)
        self.assertIn("СЛОЙ 1", content)
        self.assertIn("СЛОЙ 2 (ЯДРО)", content)
        self.assertIn("СЛОЙ 3 (ВЕКТОР)", content)
        self.assertIn("СЛОЙ 4 (СРЕДА)", content)
        self.assertIn("⟦🏃↷:Перепрыгнуть⟧", content)

    def test_zip_archive_creation(self):
        zip_path = Path(self.exporter.make_zip_archive())
        self.assertTrue(zip_path.exists())
        self.assertGreater(os.path.getsize(zip_path), 1000)

        with zipfile.ZipFile(zip_path, 'r') as zf:
            namelist = zf.namelist()
            self.assertIn("00_Оглавление_MOC.md", namelist)
            self.assertIn(".obsidian/app.json", namelist)
            self.assertTrue(any("03_Словарь_Значков_УПК" in n for n in namelist))
            self.assertTrue(any("04_Статьи_и_Образные_Тексты" in n for n in namelist))


if __name__ == "__main__":
    unittest.main()
