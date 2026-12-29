"""Offline checks. No game, viewer or server processes are started."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ds import play
from tools import timeline


class InsightsTests(unittest.TestCase):
    @patch.object(play.subprocess, "Popen")
    def test_opt_in_preserves_both_launch_routes(self, popen):
        log = Path("path with spaces/run/client.log")
        for menu in (True, False):
            play.launch_game(Path("dummy.exe"), log, menu)
            original = popen.call_args.args[0]
            self.assertNotIn("-tracefile", original)
            play.launch_game(Path("dummy.exe"), log, menu, insights=True)
            command = popen.call_args.args[0]
            self.assertEqual(command, original + " " + play.insights_args(log))
            self.assertIn('-tracefile="' + str(log.resolve().with_suffix(".utrace")) + '"', command)
            self.assertIn("-trace=cpu,frame,bookmark,log,loadtime,net -NetTrace=1", command)

    def test_first_attempt_does_not_borrow_success_from_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            (run / "client.log").write_text(
                "[2026.12.21-23.59.59:800]LogNet: Browse: 127.0.0.1\n"
                "[2026.12.22-00.00.00:150]LogNet: Browse: /Menu\n"
                "[2026.12.22-00.00.01:000]LogNet: Browse: 127.0.0.1\n"
                "[2026.12.22-00.00.02:000]Generating Zones took\n")
            server = run / "events.txt"
            retry = "00:00:01.100 -> JOINED\n00:00:01.300 client began play\n"
            server.write_text(retry)
            self.assertIsNone(timeline.first_join(run))
            server.write_text("23:59:59.900 -> JOINED\n00:00:00.030 joined a split message\n" + retry)
            row = timeline.first_join(run)
            self.assertEqual(row["server joined split message"], 0.130)
            self.assertIsNone(row["server saw begin play"])
            self.assertIsNone(row["client generated zones"])


if __name__ == "__main__":
    unittest.main()
