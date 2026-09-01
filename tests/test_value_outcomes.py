from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from autoken.storage import Store


class ValueOutcomeTests(unittest.TestCase):
    def test_preparation_assets_are_not_real_outcomes(self) -> None:
        with TemporaryDirectory() as temporary:
            store = Store(Path(temporary) / "state.db")
            try:
                outcomes = store.value_outcomes()
                self.assertFalse(outcomes["competition"]["actual_started"])
                self.assertEqual(0, outcomes["competition"]["certificates"])
                self.assertFalse(outcomes["income"]["actual_started"])
                self.assertEqual({}, outcomes["income"]["revenue_received"])
            finally:
                store.close()

    def test_verified_results_report_proofs_and_received_money(self) -> None:
        with TemporaryDirectory() as temporary:
            store = Store(Path(temporary) / "state.db")
            try:
                store.record_value_outcome(
                    "competition",
                    "registration",
                    "Example competition",
                    "competition-registration.txt",
                )
                store.record_value_outcome(
                    "competition",
                    "certificate",
                    "Example certificate",
                    "certificate.pdf",
                )
                store.record_value_outcome(
                    "income",
                    "contract",
                    "Example contract",
                    "contract.txt",
                )
                store.record_value_outcome(
                    "income",
                    "revenue",
                    "Example payment",
                    "receipt.txt",
                    amount=Decimal("123.45"),
                    currency="CNY",
                )
                outcomes = store.value_outcomes()
                self.assertTrue(outcomes["competition"]["actual_started"])
                self.assertEqual(1, outcomes["competition"]["certificates"])
                self.assertTrue(outcomes["income"]["actual_started"])
                self.assertEqual({"CNY": "123.45"}, outcomes["income"]["revenue_received"])
            finally:
                store.close()

    def test_money_requires_positive_amount_and_currency(self) -> None:
        with TemporaryDirectory() as temporary:
            store = Store(Path(temporary) / "state.db")
            try:
                with self.assertRaises(ValueError):
                    store.record_value_outcome(
                        "income", "revenue", "Invalid", "proof.txt"
                    )
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
