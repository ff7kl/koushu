import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import storage


class StorageTest(unittest.TestCase):
    def test_save_and_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(storage, "DB_PATH", Path(folder) / "projects.sqlite3"):
                storage.initialize()
                storage.initialize()
                self.assertEqual(len(storage.list_projects()), 1)
                project_id = storage.create_project(" 测试项目 ", " 哪些资料能核实回忆？ ")
                storage.initialize()
                found = next(p for p in storage.list_projects() if p["id"] == project_id)
                self.assertEqual(found["name"], "测试项目")
                self.assertEqual(found["question"], "哪些资料能核实回忆？")
                with self.assertRaises(ValueError):
                    storage.create_project(" ", "问题")
