import json
import tempfile
import unittest
from pathlib import Path

from motion_extraction.ConfigDb import ConfigDb

config = ConfigDb()

class ConfigDbTests(unittest.TestCase):


    def test_constructor_creates_shared_instance(self) -> None:
        first = ConfigDb.get_instance()
        second = ConfigDb.get_instance()
        if first is not second:
            self.fail("ConfigDb.get_instance() did not return the same instance")

        self.assertIs(first, second)
        self.assertIs(first, ConfigDb.get_instance())

    def test_create_update_and_remove_value(self) -> None:
        config = ConfigDb.get_instance()
        config.create_value("input", 0)

        config.update_value("input", 1)
        self.assertEqual(config.values["input"], 1)
        self.assertEqual(config.remove_value("input"), 1)
        self.assertNotIn("input", config.values)

    def test_update_invokes_registered_callbacks(self) -> None:
        config = ConfigDb.get_instance()
        config.create_value("input", 0)
        calls = []
        config.register_callback("input", lambda key, value: calls.append((key, value)))

        config.update_value("input", 2)

        self.assertEqual(calls, [("input", 2)])

    def test_register_callback_validates_and_creates_key(self) -> None:
        config = ConfigDb.get_instance()

        config.register_callback("new", lambda key, value: None)
        self.assertIsNone(config.values["new"])
        with self.assertRaisesRegex(TypeError, "must be callable"):
            config.register_callback("invalid", None)  # type: ignore[arg-type]

    def test_load_and_save_json(self) -> None:
        config = ConfigDb.get_instance()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"input": 1}', encoding="utf-8")

            config.load_from_json(path)
            self.assertEqual(config.values, {"input": 1})
            self.assertEqual(config.file_path, path)

            config.update_value("input", 3)
            config.save_to_json()
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"input": 3})

    def test_load_preserves_registered_keys(self) -> None:
        config = ConfigDb.get_instance()
        config.register_callback("watched", lambda key, value: None)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"input": 1}', encoding="utf-8")

            config.load_from_json(path)

        self.assertEqual(config.values, {"input": 1, "watched": None})

    def test_load_rejects_non_object_json(self) -> None:
        config = ConfigDb.get_instance()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text("[]", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "must contain an object"):
                config.load_from_json(path)

    def test_save_requires_a_path(self) -> None:
        config = ConfigDb.get_instance()

        with self.assertRaisesRegex(ValueError, "No config file path"):
            config.save_to_json()


if __name__ == "__main__":
    unittest.main()
    print("All tests passed.")
