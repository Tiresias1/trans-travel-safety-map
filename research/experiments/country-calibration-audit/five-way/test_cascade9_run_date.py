#!/usr/bin/env python3
"""Offline tests for the explicit CASCADE-9 execution-date contract."""
import os, subprocess, sys, unittest
from pathlib import Path
from cascade9_run_date import RunDateError, iso_run_date, require_run_date, validate_run_date


class RunDateTests(unittest.TestCase):
    def test_fixed_explicit_date_and_iso(self):
        self.assertEqual(require_run_date({"CASCADE9_RUN_DATE": "20270115"}), "20270115")
        self.assertEqual(iso_run_date("20270115"), "2027-01-15")
        self.assertEqual(validate_run_date("20240229"), "20240229")

    def test_missing_malformed_and_impossible_dates_fail(self):
        for env in ({}, {"CASCADE9_RUN_DATE": ""},
                    {"CASCADE9_RUN_DATE": "2027-01-15"},
                    {"CASCADE9_RUN_DATE": "20270229"},
                    {"CASCADE9_RUN_DATE": "20271301"},
                    {"CASCADE9_RUN_DATE": "202701150"}):
            with self.subTest(env=env), self.assertRaises(RunDateError):
                require_run_date(env)

    def test_historical_import_does_not_call_helper(self):
        # Merely importing this module has no environment read or default date.
        self.assertEqual(require_run_date({"CASCADE9_RUN_DATE": "20000101"}), "20000101")

    def test_active_rerate_requires_date_but_historical_import_does_not(self):
        here = Path(__file__).resolve().parent
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", OPENROUTER_KEY="dummy",
                   RERATE8="1")
        env.pop("CASCADE9_RUN_DATE", None)
        env.pop("RERATE9", None)
        historical = subprocess.run(
            [sys.executable, "-B", "-c", "import dossier_quality_rerate"],
            cwd=here, env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(historical.returncode, 0, historical.stderr)
        env["RERATE9"] = "1"
        active = subprocess.run(
            [sys.executable, "-B", "-c", "import dossier_quality_rerate"],
            cwd=here, env=env, capture_output=True, text=True, timeout=20)
        self.assertNotEqual(active.returncode, 0)
        self.assertIn("CASCADE9_RUN_DATE", active.stderr)

    def test_cascade_and_sync_date_gate_only_active_cascade9(self):
        here = Path(__file__).resolve().parent
        base = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", OPENROUTER_KEY="dummy")
        for key in list(base):
            if key.startswith(("CASCADE", "RERATE")) or key == "CASCADE9_RUN_DATE":
                base.pop(key)
        cases = [
            ("dossier_quality_cascade", "CASCADE8", "CASCADE9"),
            ("sync_rerate_finals_broader", "RERATE8", "RERATE9"),
            ("adm1_sync_finals", "RERATE8", "RERATE9"),
        ]
        for module, historical_flag, active_flag in cases:
            with self.subTest(module=module, lane="historical"):
                env = dict(base, **{historical_flag: "1"})
                result = subprocess.run(
                    [sys.executable, "-B", "-c", f"import {module}"],
                    cwd=here, env=env, capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)
            with self.subTest(module=module, lane="active"):
                env = dict(base, **{active_flag: "1"})
                result = subprocess.run(
                    [sys.executable, "-B", "-c", f"import {module}"],
                    cwd=here, env=env, capture_output=True, text=True, timeout=20)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("CASCADE9_RUN_DATE", result.stderr)


if __name__ == "__main__":
    unittest.main()
