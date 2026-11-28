import tempfile
import unittest
from pathlib import Path

from app.provider_config import (
    add_provider,
    dumps_toml,
    is_provider_enabled,
    load_raw_config,
    parse_setting_value,
    remove_provider,
    save_raw_config,
)
from update_status import build_status_rows, parse_toml_config

ROOT = Path(__file__).resolve().parent.parent


class DumpsTomlTests(unittest.TestCase):
    def test_round_trips_the_shipped_config(self) -> None:
        data = load_raw_config(ROOT / "config.toml")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.local.toml"
            save_raw_config(path, data)
            self.assertEqual(load_raw_config(path), data)

    def test_round_trips_nested_values_and_quoted_keys(self) -> None:
        data = {
            "glance": {"monitors": [1, 2], "alpha": 0.5, "click_through": False},
            "providers": {
                "work jira": {"kind": "jira", "api_token": 'a"b\\c', "enabled": False},
            },
            "entries": [
                {
                    "provider": "work jira",
                    "label": "jira",
                    "icon": "",
                    "thresholds": {"low": 1, "medium": 3, "high": 5},
                    "requests": [{"jql": ["assignee = currentUser()"]}, {}],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            save_raw_config(path, data)
            self.assertEqual(load_raw_config(path), data)

    def test_writes_providers_as_tables_and_entries_as_table_arrays(self) -> None:
        text = dumps_toml(
            {"providers": {"demo": {"kind": "dummy"}}, "entries": [{"provider": "demo"}]}
        )
        self.assertIn("[providers.demo]", text)
        self.assertIn("[[entries]]", text)


class SettingValueTests(unittest.TestCase):
    def test_existing_strings_are_kept_verbatim(self) -> None:
        self.assertEqual(parse_setting_value("2", "old"), "2")

    def test_existing_non_strings_are_parsed_as_toml(self) -> None:
        self.assertEqual(parse_setting_value("3", 2), 3)
        self.assertEqual(parse_setting_value('["6", "7"]', ["6"]), ["6", "7"])

    def test_existing_non_strings_reject_bad_toml(self) -> None:
        with self.assertRaises(ValueError):
            parse_setting_value("[unclosed", [])

    def test_new_settings_fall_back_to_strings(self) -> None:
        self.assertEqual(parse_setting_value("2", None), 2)
        self.assertEqual(parse_setting_value("you@example.com", None), "you@example.com")


class ProviderTests(unittest.TestCase):
    def test_providers_are_enabled_unless_set_false(self) -> None:
        self.assertTrue(is_provider_enabled({"kind": "dummy"}))
        self.assertTrue(is_provider_enabled({"kind": "dummy", "enabled": True}))
        self.assertFalse(is_provider_enabled({"kind": "dummy", "enabled": False}))

    def test_add_provider_rejects_duplicates_and_bad_names(self) -> None:
        data = {}
        add_provider(data, "todoist", "todoist")
        self.assertEqual(data["providers"], {"todoist": {"kind": "todoist", "enabled": True}})
        with self.assertRaises(ValueError):
            add_provider(data, "todoist", "todoist")
        with self.assertRaises(ValueError):
            add_provider(data, "has space", "todoist")

    def test_remove_provider_drops_its_entries(self) -> None:
        data = {
            "providers": {"a": {"kind": "dummy"}, "b": {"kind": "dummy"}},
            "entries": [{"provider": "a"}, {"provider": "b"}],
        }
        remove_provider(data, "a")
        self.assertEqual(
            data, {"providers": {"b": {"kind": "dummy"}}, "entries": [{"provider": "b"}]}
        )


class UpdaterTests(unittest.TestCase):
    def test_disabled_providers_produce_no_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            status = str(Path(tmp) / "status.json")
            config = parse_toml_config(
                {
                    "providers": {
                        "on": {"kind": "dummy", "output_path": status},
                        "off": {"kind": "dummy", "output_path": status, "enabled": False},
                    },
                    "entries": [
                        {
                            "provider": name,
                            "label": name,
                            "icon": "",
                            "thresholds": {"low": 1, "medium": 2, "high": 3},
                            "requests": [{"key": name, "start": 10}],
                        }
                        for name in ("on", "off")
                    ],
                }
            )
            self.assertEqual(build_status_rows(config), [("on", "", 5, 3)])


if __name__ == "__main__":
    unittest.main()
