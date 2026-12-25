import unittest
from dataclasses import replace

from postfiat_rpc.navcoin import NavInputs, build_packet_and_operations, calculate_nav


class NavIntegerAccountingTests(unittest.TestCase):
    inputs = NavInputs(
        chain_id="postfiat-local",
        issuer="pfissuer-example",
        ap_account="pfap-example",
        asset_code="NAV",
        epoch=1,
        circulating_supply=1,
        mint_amount=1,
        redeem_amount=1,
        cash_micro_usd=20,
        broker_positions_micro_usd=2,
        liabilities_micro_usd=1,
        pending_redemptions_micro_usd=1,
    )

    def test_rejects_bool_and_float_amounts(self) -> None:
        fields = (
            "cash_micro_usd",
            "broker_positions_micro_usd",
            "liabilities_micro_usd",
            "pending_redemptions_micro_usd",
            "circulating_supply",
        )
        accepted = []
        for operation, amounts in (
            (calculate_nav, fields),
            (build_packet_and_operations, fields + ("mint_amount", "redeem_amount")),
        ):
            for field in amounts:
                for value in (True, 1.0):
                    inputs = replace(self.inputs, **{field: value})
                    try:
                        operation(inputs)
                    except ValueError as error:
                        self.assertIn(field, str(error))
                    else:
                        accepted.append(f"{operation.__name__}({field}={value!r})")
        self.assertFalse(accepted, f"{len(accepted)} invalid accepts: {accepted}")

    def test_exact_redemption_above_float_precision(self) -> None:
        claim = 2**54 + 1
        packet = build_packet_and_operations(replace(self.inputs, cash_micro_usd=claim))
        nav = packet["calculation"]["nav_per_unit_micro_usd"]
        self.assertIs(type(nav), int)
        self.assertEqual(nav, claim)
        self.assertEqual(packet["redemption_claim_micro_usd"], claim)
        self.assertEqual(packet["post_redeem_supply"], 0)
