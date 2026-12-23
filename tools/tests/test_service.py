"""Studio launch checks that do not need a service, assets, or a real tmux session."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from playground import service_check

ROOT = Path(__file__).resolve().parents[2]


class LocalService(unittest.TestCase):
    def test_reject_other_service_or_a_stale_launch(self):
        good = dict(ready=True, studio="EasyEmbodied-Lab", instance="new")
        self.assertEqual(service_check.validate(good, "new"), good)
        for reply in ({"ready": True}, None, {"studio": "EasyEmbodied-Lab"},
                      dict(good, ready=False), dict(good, instance="old")):
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                service_check.validate(reply, "new")

    def test_no_redirects_or_proxies(self):
        with patch.object(service_check, "HTTPConnection") as client:
            conn = client.return_value
            reply = conn.getresponse.return_value.__enter__.return_value
            reply.status = 302
            with self.assertRaisesRegex(ValueError, "302"):
                service_check.health(7861)
            client.assert_called_once_with("127.0.0.1", 7861, timeout=4)
            conn.request.assert_called_once_with("GET", "/api/health")
            conn.close.assert_called_once()
            reply.read.assert_not_called()

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("bash") and shutil.which("realpath"),
                         "The optional Studio launcher targets Linux with Bash and GNU realpath")
    def test_other_checkout_or_data_folder_is_left_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            stub = base / "tmux"
            # A mock session is present. Only an explicit stop of the current copy may signal it.
            stub.write_text("""#!/bin/sh
case "$1" in
  has-session) exit 0 ;;
  show-environment)
    case "$4" in
      EASYEMBODIED_PROJECT) echo "EASYEMBODIED_PROJECT=$MOCK_PROJECT" ;;
      EMBODIED_DATA) echo "EMBODIED_DATA=$MOCK_DATA" ;;
      EASYEMBODIED_INSTANCE) echo "EASYEMBODIED_INSTANCE=0123456789abcdef0123456789abcdef" ;;
    esac ;;
  *) echo "$@" >> "$MOCK_LOG" ;;
esac
""", encoding="utf-8")
            stub.chmod(0o700)
            data = str(base / "my runs")
            log = base / "writes"
            env = dict(PATH=str(base) + os.pathsep + os.defpath, EMBODIED_DATA=data, MOCK_LOG=str(log),
                       MOCK_PROJECT=str(ROOT), MOCK_DATA=data, STUDIO_PORT="7874")

            def run(command, **updates):
                return subprocess.run(["bash", str(ROOT / "studio"), command],
                                      env={**env, **updates}, capture_output=True, text=True, timeout=5)

            for command in ("start", "status", "stop", "restart"):
                for change in (dict(MOCK_DATA="/somewhere"), dict(MOCK_PROJECT="/elsewhere")):
                    with self.subTest(command=command, change=change):
                        result = run(command, **change)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn("Another checkout", result.stderr)
                        self.assertFalse(log.exists())
            self.assertEqual(run("stop").returncode, 0)
            self.assertEqual(log.read_text().strip(), "send-keys -t =easyembodied-lab-7874: C-c")


if __name__ == "__main__":
    unittest.main()
