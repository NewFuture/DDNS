# -*- coding:utf-8 -*-
"""
Unit tests for ddns.scheduler.cron module
@author: NewFuture
"""

from io import open

from __init__ import patch, unittest

from ddns.scheduler.cron import CronScheduler


class TestCronScheduler(unittest.TestCase):
    """Test CronScheduler functionality"""

    def setUp(self):
        """Set up test fixtures"""
        self.scheduler = CronScheduler()

    @patch("ddns.scheduler._base.datetime")
    @patch("ddns.scheduler._base.version", "test-version")
    def test_install_with_version_and_date(self, mock_datetime):
        """Test install method includes version and date in cron entry"""
        mock_datetime.now.return_value.strftime.return_value = "2025-08-01 14:30:00"

        # Mock the methods to avoid actual system calls
        with patch("ddns.scheduler.cron.try_run") as mock_run:
            with patch.object(self.scheduler, "_update_crontab") as mock_update:
                with patch.object(self.scheduler, "_build_ddns_command") as mock_build:
                    mock_run.return_value = ""
                    mock_update.return_value = True
                    mock_build.return_value = "python3 -m ddns -c test.json"

                    result = self.scheduler.install(5, {"config": ["test.json"]})

                    self.assertTrue(result)
                    mock_update.assert_called_once()

                    # Verify the cron entry contains version and date
                    call_args = mock_update.call_args[0][0]
                    cron_entry = u"\n".join(call_args)  # fmt: skip
                    self.assertIn("# DDNS: auto-update vtest-version installed on 2025-08-01 14:30:00", cron_entry)

    def test_get_status_extracts_comments(self):
        """Test get_status method extracts comments from cron entry"""
        cron_entry = (
            '*/10 * * * * cd "/home/user" && python3 -m ddns -c test.json '
            "# DDNS: auto-update v4.0 installed on 2025-08-01 14:30:00"
        )

        with patch("ddns.scheduler.cron.try_run") as mock_run:

            def mock_command(cmd, **kwargs):
                if cmd == ["crontab", "-l"]:
                    return cron_entry
                elif cmd == ["pgrep", "-f", "cron"]:
                    return "12345"
                return None

            mock_run.side_effect = mock_command

            status = self.scheduler.get_status()

            self.assertEqual(status["scheduler"], "cron")
            self.assertTrue(status["enabled"])
            self.assertEqual(status["interval"], 10)
            self.assertEqual(status["description"], "auto-update v4.0 installed on 2025-08-01 14:30:00")

    def test_get_status_handles_missing_comment_info(self):
        """Test get_status handles cron entries without full comment info gracefully"""
        cron_entry = '*/5 * * * * cd "/home/user" && python3 -m ddns -c test.json # DDNS: auto-update'

        with patch("ddns.scheduler.cron.try_run") as mock_run:

            def mock_command(cmd, **kwargs):
                if cmd == ["crontab", "-l"]:
                    return cron_entry
                elif cmd == ["pgrep", "-f", "cron"]:
                    return None
                return None

            mock_run.side_effect = mock_command

            status = self.scheduler.get_status()

            self.assertEqual(status["scheduler"], "cron")
            self.assertTrue(status["enabled"])
            self.assertEqual(status["interval"], 5)
            self.assertEqual(status["description"], "auto-update")

    def test_version_in_cron_entry(self):
        """Test that install method includes version in cron entry"""
        with patch("ddns.scheduler._base.datetime") as mock_datetime:
            mock_datetime.now.return_value.strftime.return_value = "2025-08-01 14:30:00"

            with patch("ddns.scheduler.cron.try_run") as mock_run:
                with patch.object(self.scheduler, "_update_crontab") as mock_update:
                    with patch.object(self.scheduler, "_build_ddns_command") as mock_build:
                        mock_run.return_value = ""
                        mock_update.return_value = True
                        mock_build.return_value = "python3 -m ddns"

                        # Test that version is included in cron entry
                        with patch("ddns.scheduler._base.version", "test-version"):
                            result = self.scheduler.install(10)

                            self.assertTrue(result)
                            call_args = mock_update.call_args[0][0]
                            cron_entry = u"\n".join(call_args)  # fmt: skip
                            self.assertIn("vtest-version", cron_entry)  # Should include the version

    def test_get_status_with_no_comment(self):
        """Test get_status handles cron entries with no DDNS comment"""
        cron_entry = '*/15 * * * * cd "/home/user" && python3 -m ddns -c test.json'

        with patch("ddns.scheduler.cron.try_run") as mock_run:

            def mock_command(cmd, **kwargs):
                if cmd == ["crontab", "-l"]:
                    return cron_entry
                elif cmd == ["pgrep", "-f", "cron"]:
                    return None
                return None

            mock_run.side_effect = mock_command

            status = self.scheduler.get_status()

            self.assertEqual(status["scheduler"], "cron")
            self.assertEqual(status["enabled"], False)  # False when no DDNS line found
            # When no DDNS line is found, the method still tries to parse the empty line
            # This results in None values for interval, command, and empty string for comments
            self.assertIsNone(status.get("interval"))
            self.assertIsNone(status.get("command"))
            self.assertEqual(status.get("description"), "")

    def test_modify_cron_lines_enable_disable(self):
        """Test _modify_cron_lines method for enable and disable operations"""
        # Test enable operation on commented line
        with patch("ddns.scheduler.cron.try_run") as mock_run:
            with patch.object(self.scheduler, "_update_crontab") as mock_update:
                mock_run.return_value = "# */5 * * * * cd /path && python3 -m ddns # DDNS: auto-update"
                mock_update.return_value = True

                result = self.scheduler.enable()
                self.assertTrue(result)
                mock_update.assert_called_once()
                call_args = mock_update.call_args[0][0]
                cron_entry = u"\n".join(call_args)  # fmt: skip
                self.assertIn("*/5 * * * * cd /path && python3 -m ddns # DDNS: auto-update", cron_entry)

        # Test disable operation on active line
        with patch("ddns.scheduler.cron.try_run") as mock_run:
            with patch.object(self.scheduler, "_update_crontab") as mock_update:
                mock_run.return_value = "*/5 * * * * cd /path && python3 -m ddns # DDNS: auto-update"
                mock_update.return_value = True

                result = self.scheduler.disable()
                self.assertTrue(result)
                mock_update.assert_called_once()
                call_args = mock_update.call_args[0][0]
                cron_entry = u"\n".join(call_args)  # fmt: skip
                self.assertIn("# */5 * * * * cd /path && python3 -m ddns # DDNS: auto-update", cron_entry)

    def test_enable_disable_keep_a_task_already_in_that_state(self):
        """Enabling an active task or disabling a commented one succeeds and changes nothing"""
        active = "*/5 * * * * cd /path && python3 -m ddns # DDNS: auto-update"
        for action, line in ((self.scheduler.enable, active), (self.scheduler.disable, "# " + active)):
            with patch("ddns.scheduler.cron.try_run", return_value="0 1 * * * other\n" + line + "\n"):
                with patch.object(self.scheduler, "_update_crontab", return_value=True) as mock_update:
                    self.assertTrue(action())
                    mock_update.assert_called_once_with(["0 1 * * * other", line])

    def test_modify_cron_lines_uninstall(self):
        """Test _modify_cron_lines method for uninstall operation"""
        with patch("ddns.scheduler.cron.try_run") as mock_run:
            with patch.object(self.scheduler, "_update_crontab") as mock_update:
                mock_run.return_value = "*/5 * * * * cd /path && python3 -m ddns # DDNS: auto-update\nother cron job"
                mock_update.return_value = True

                result = self.scheduler.uninstall()
                self.assertTrue(result)
                mock_update.assert_called_once()
                call_args = mock_update.call_args[0][0]
                cron_entry = u"\n".join(call_args)  # fmt: skip
                self.assertNotIn("DDNS", cron_entry)
                self.assertIn("other cron job", cron_entry)


class TestCronLifecycle(unittest.TestCase):
    """Exercise the real scheduler against a private crontab for each test."""

    def setUp(self):
        self.other_job = u"17 2 * * * backup\n"  # fmt: skip
        self.crontab = self.other_job
        # Intercept both reads and writes before constructing the scheduler.
        listing = patch("ddns.scheduler.cron.try_run", side_effect=self._list_crontab)
        self.addCleanup(listing.stop)
        listing.start()
        writing = patch("ddns.scheduler.cron.subprocess.check_call", side_effect=self._install_crontab)
        self.addCleanup(writing.stop)
        self.write = writing.start()
        self.scheduler = CronScheduler()

    def _list_crontab(self, command, **kwargs):
        self.assertEqual(command, ["crontab", "-l"])
        return self.crontab

    def _install_crontab(self, command):
        self.assertEqual(command[0], "crontab")
        with open(command[1], encoding="utf-8") as stream:
            self.crontab = stream.read()
        return 0

    def test_missing_job_leaves_other_jobs_alone(self):
        self.assertFalse(self.scheduler.is_installed())
        status = self.scheduler.get_status()
        self.assertEqual(status["scheduler"], "cron")
        self.assertFalse(status["installed"])
        self.assertFalse(status["enabled"])
        self.assertFalse(self.scheduler.enable())
        self.assertFalse(self.scheduler.disable())
        self.assertFalse(self.scheduler.uninstall())
        self.assertFalse(self.write.called)

    def test_reinstall_replaces_only_the_disabled_ddns_job(self):
        self.crontab += u"# */5 * * * * old-command # DDNS: old job\n"  # fmt: skip
        self.assertTrue(self.scheduler.is_installed())
        self.assertFalse(self.scheduler.get_status()["enabled"])
        self.assertTrue(self.scheduler.install(10))
        self.assertTrue(self.crontab.startswith(self.other_job))
        self.assertEqual(self.crontab.count("# DDNS:"), 1)
        self.assertNotIn("old-command", self.crontab)
        self.assertEqual(self.scheduler.get_status()["interval"], 10)
        self.assertTrue(self.scheduler.get_status()["enabled"])

    def test_cron_lifecycle(self):
        args = {"dns": "debug", "ipv4": ["test.example.com"], "config": ["config.json"], "ttl": 300}
        self.assertTrue(self.scheduler.install(5, args))
        installed = self.crontab
        self.assertTrue(installed.startswith(self.other_job + "*/5 * * * * "))
        status = self.scheduler.get_status()
        self.assertTrue(status["installed"])
        self.assertTrue(status["enabled"])
        self.assertEqual(status["interval"], 5)
        self.assertIn("-m ddns", status["command"])
        for arg in ("--dns debug", "--ipv4 test.example.com", "--config config.json", "--ttl 300"):
            self.assertIn(arg, status["command"])

        self.assertTrue(self.scheduler.disable())
        self.assertTrue(self.scheduler.is_installed())
        self.assertFalse(self.scheduler.get_status()["enabled"])
        self.assertTrue(self.crontab.startswith(self.other_job + "# */5 "))
        self.assertTrue(self.scheduler.enable())
        self.assertTrue(self.scheduler.get_status()["enabled"])
        self.assertEqual(self.crontab, installed)

        self.assertTrue(self.scheduler.install(5, args))
        self.assertEqual(self.crontab.count("# DDNS:"), 1)
        self.assertTrue(self.scheduler.get_status()["installed"])
        self.assertTrue(self.scheduler.uninstall())
        self.assertFalse(self.scheduler.is_installed())
        self.assertFalse(self.scheduler.get_status()["installed"])
        self.assertEqual(self.crontab, self.other_job)


if __name__ == "__main__":
    unittest.main()
