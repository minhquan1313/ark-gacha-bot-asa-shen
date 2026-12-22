import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from source.launcher.utils.steam_accounts import (
    launch_steam,
    load_steam_accounts,
    parse_loginusers,
    select_auto_login_account,
    update_allow_auto_login,
)

SAMPLE_LOGINUSERS = """"users"
{
    "111"
    {
        "AccountName"       "alpha"
        "AutoLogin"         "0"
        "Timestamp"         "10"
        "AllowAutoLogin"    "0"
    }
    "222"
    {
        "AccountName"       "beta"
        "AutoLogin"         "1"
        "Timestamp"         "20"
        "AllowAutoLogin"    "0"
    }
}
"""


class SteamAccountsTests(unittest.TestCase):
    def test_parse_loginusers_extracts_accounts(self):
        accounts = parse_loginusers(SAMPLE_LOGINUSERS)

        self.assertEqual(
            [account.account_name for account in accounts], ["alpha", "beta"]
        )
        self.assertFalse(accounts[0].most_recent)
        self.assertTrue(accounts[1].most_recent)
        self.assertEqual(accounts[1].timestamp, 20)

    def test_load_steam_accounts_sorts_most_recent_first(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "loginusers.vdf"
            path.write_text(SAMPLE_LOGINUSERS, encoding="utf-8")

            accounts = load_steam_accounts(path)

        self.assertEqual(
            [account["account_name"] for account in accounts], ["beta", "alpha"]
        )

    def test_update_allow_auto_login_only_touches_target_block(self):
        updated = update_allow_auto_login(SAMPLE_LOGINUSERS, "beta")

        self.assertIn('"AccountName"       "alpha"', updated)
        self.assertIn('"AutoLogin"         "1"', updated)
        self.assertIn('"AllowAutoLogin"    "0"', updated.split('"222"')[0])
        self.assertIn('"AllowAutoLogin"    "1"', updated.split('"222"')[1])

    def test_select_auto_login_account_writes_vdf_and_registry(self):
        """Select an account even when Steam saved its name with trailing whitespace."""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "loginusers.vdf"
            padded = SAMPLE_LOGINUSERS.replace('"beta"', '"beta "')
            path.write_text(padded, encoding="utf-8")
            selected = load_steam_accounts(path)[0]["account_name"]
            self.assertEqual(selected, "beta")

            with patch("source.launcher.utils.steam_accounts.subprocess.run") as run:
                select_auto_login_account(selected, path)

            updated = path.read_text(encoding="utf-8")

        self.assertIn('"AllowAutoLogin"    "1"', updated.split('"222"')[1])
        self.assertIn('"beta "', updated)
        self.assertEqual(run.call_count, 2)
        registry_command = run.call_args_list[0].args[0]
        self.assertIn("AutoLoginUser", registry_command)
        self.assertEqual(registry_command[registry_command.index("/d") + 1], "beta ")
        self.assertIn("RememberPassword", run.call_args_list[1].args[0])

    def test_launch_steam_uses_registered_main_uri(self):
        with patch("source.launcher.utils.steam_accounts.subprocess.Popen") as popen:
            launch_steam()

        popen.assert_called_once_with(["cmd", "/c", "start", "", "steam://open/main"])


if __name__ == "__main__":
    unittest.main()
