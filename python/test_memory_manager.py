import json
import tempfile
import unittest
from pathlib import Path

from memory_manager import MemoryManager


class MemoryManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.memory_file = Path(self.temp_dir.name) / "memory.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_new_creation_and_duplicate_prevention(self):
        manager = MemoryManager(self.memory_file)
        self.assertTrue(manager.extract_and_save("My favourite colour is purple"))
        self.assertFalse(manager.extract_and_save("My favourite colour is purple"))
        self.assertEqual(len(manager.memories), 1)
        self.assertEqual(manager.memories[0]["category"], "preferences")
        self.assertEqual(manager.memories[0]["key"], "favourite_colour")

    def test_memory_update(self):
        manager = MemoryManager(self.memory_file)
        manager.extract_and_save("My favourite colour is purple")
        manager.extract_and_save("My favourite colour is blue")
        self.assertEqual(len(manager.memories), 1)
        self.assertEqual(manager.memories[0]["value"], "blue")

    def test_learning_interests_merge(self):
        manager = MemoryManager(self.memory_file)
        manager.extract_and_save("I am learning Python")
        manager.extract_and_save("I have started learning C++ too")
        item = manager._find_by_key("education", "learning_interests_list")
        self.assertIn("Python", item["value"])
        self.assertIn("C++", item["value"])
        self.assertEqual(len(manager.memories), 1)

    def test_category_and_retrieval(self):
        manager = MemoryManager(self.memory_file)
        manager.remember("I am working on NOVA")
        manager.remember("I study computer science")
        projects = manager.list_category("projects")
        education = manager.list_category("education")
        self.assertEqual(len(projects), 1)
        self.assertEqual(len(education), 1)
        self.assertTrue(manager.relevant("What projects am I working on"))

    def test_delete_and_clear(self):
        manager = MemoryManager(self.memory_file)
        manager.remember("I use VS Code")
        self.assertEqual(manager.forget_matches("VS Code"), 1)
        self.assertEqual(len(manager.memories), 0)
        manager.remember("I prefer Python")
        self.assertEqual(manager.clear(), 1)
        self.assertEqual(len(manager.memories), 0)

    def test_persistence_and_restart(self):
        manager = MemoryManager(self.memory_file)
        manager.remember("I prefer concise explanations")
        restarted = MemoryManager(self.memory_file)
        self.assertEqual(len(restarted.memories), 1)
        self.assertEqual(restarted.memories[0]["value"], "concise explanations")

    def test_corrupted_json_is_preserved(self):
        self.memory_file.write_text("{broken", encoding="utf-8")
        manager = MemoryManager(self.memory_file)
        self.assertEqual(manager.memories, [])
        backups = list(Path(self.temp_dir.name).glob("memory.corrupt.*.json"))
        self.assertEqual(len(backups), 1)

    def test_old_list_migration(self):
        self.memory_file.write_text(json.dumps([
            "My favourite colour is purple",
            "I am learning machine learning",
        ]), encoding="utf-8")
        manager = MemoryManager(self.memory_file)
        self.assertEqual(len(manager.memories), 2)
        backups = list(Path(self.temp_dir.name).glob("memory.pre_migration.*.json"))
        self.assertEqual(len(backups), 1)
        payload = json.loads(self.memory_file.read_text(encoding="utf-8"))
        self.assertEqual(payload["version"], 2)

    def test_sensitive_information_rejected(self):
        manager = MemoryManager(self.memory_file)
        self.assertFalse(manager.remember("My password is secret123"))
        self.assertFalse(manager.remember("My API key is abcdef"))
        self.assertEqual(manager.memories, [])

    def test_memory_limit_enforcement(self):
        manager = MemoryManager(self.memory_file, max_memories=2)
        manager.remember("I prefer Python")
        manager.remember("I prefer Go")
        manager.remember("I prefer Rust")
        self.assertLessEqual(len(manager.memories), 2)

    def test_atomic_save_and_export(self):
        manager = MemoryManager(self.memory_file)
        manager.remember("I use VS Code")
        temp_files = list(Path(self.temp_dir.name).glob(".memory.*.tmp"))
        self.assertEqual(temp_files, [])
        export_file = manager.export(Path(self.temp_dir.name) / "memory_export.json")
        exported = json.loads(export_file.read_text(encoding="utf-8"))
        self.assertEqual(exported["version"], 2)
        self.assertEqual(len(exported["memories"]), 1)

    def test_no_automatic_extraction_from_questions_or_assistant_text(self):
        manager = MemoryManager(self.memory_file)
        self.assertFalse(manager.extract_and_save("What is my favourite colour"))
        self.assertFalse(manager.extract_and_save("You are learning Python"))
        self.assertEqual(manager.memories, [])

    def test_temporary_conversation_clearing_does_not_clear_memory(self):
        manager = MemoryManager(self.memory_file)
        manager.remember("I prefer Python")
        conversation = [{"role": "user", "content": "Hello"}]
        conversation.clear()
        self.assertEqual(conversation, [])
        self.assertEqual(len(manager.memories), 1)


if __name__ == "__main__":
    unittest.main()
