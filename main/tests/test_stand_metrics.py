import sys
from pathlib import Path
from subprocess import run

from django.test import SimpleTestCase


class StandMetricsTests(SimpleTestCase):
    def test_alert_exit_codes(self):
        script = Path(__file__).resolve().parents[2] / "tools" / "stand_metrics.py"
        for status, code in [(200, 0), (404, 0), (500, 1), (502, 1), (None, 2)]:
            with self.subTest(status=status):
                data = "private-marker\n"
                if status:
                    data += f"stand_http status={status} seconds=0.010\n"
                result = run([sys.executable, str(script), "--alert-5xx"],
                             input=data, text=True, capture_output=True)
                self.assertEqual(result.returncode, code)
                self.assertNotIn("private-marker", result.stdout + result.stderr)

    def test_counts_only_gateway_records_without_echoing_other_lines(self):
        data = """stand_http status=200 seconds=0.020
stand_http status=429 seconds=0.005
unrelated private-marker
stand_http status=502 seconds=0.200
"""
        script = Path(__file__).resolve().parents[2] / "tools" / "stand_metrics.py"
        summary = run([sys.executable, str(script)], input=data, text=True, capture_output=True)
        self.assertEqual(summary.returncode, 0, summary.stderr)
        self.assertIn("requests=3", summary.stdout)
        self.assertIn("4xx=1", summary.stdout)
        self.assertIn("5xx=1", summary.stdout)
        self.assertIn("mean_ms=75", summary.stdout)
        self.assertIn("max_ms=200", summary.stdout)
        self.assertNotIn("private-marker", summary.stdout)
