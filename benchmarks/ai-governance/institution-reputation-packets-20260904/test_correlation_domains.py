"""Synthetic domain and pair-link regressions; no corpus or network access."""

import unittest

from correlate_packets import SHARED_HOSTING_SUFFIXES, pair_features, registrable


def packet(claimed_domain: str) -> dict:
    # Keep every other signal empty so the owner's domain determines the link.
    return {
        "entity_key": "",
        "name_keys": [],
        "x_handle": None,
        "registrable_domain": registrable(claimed_domain),
        "official_hosts": [],
        "evidence_hosts": [],
        "incorporation_region": None,
        "operating_regions": [],
        "network": "test",
    }


class CorrelationDomainTests(unittest.TestCase):
    def assert_domain_link(self, left: str, right: str, expected: bool) -> None:
        features = pair_features(packet(left), packet(right))
        self.assertEqual(features["registrable_domain_match"], expected)
        self.assertEqual(features["strong_link"], expected)
        self.assertEqual(features["signals"], ["registrable_domain_match"] if expected else [])

    def test_bare_shared_host_has_no_owner_identity(self) -> None:
        for claim, canonical in (("GitHub.IO.", "github.io"), ("vercel.app", "VERCEL.APP.")):
            with self.subTest(claim=claim):
                self.assertEqual(registrable(claim), "")
            with self.subTest(left=claim, right=canonical):
                self.assert_domain_link(claim, canonical, False)

    def test_all_configured_shared_hosts_have_no_bare_owner(self) -> None:
        for suffix in sorted(SHARED_HOSTING_SUFFIXES):
            with self.subTest(suffix=suffix):
                self.assertEqual(registrable(suffix), "")

    def test_shared_host_tenant_groups_its_subdomains(self) -> None:
        for suffix in ("github.io", "vercel.app"):
            with self.subTest(suffix=suffix):
                owner = f"alpha.{suffix}"
                nested = f"docs.{owner.upper()}."
                self.assertEqual(registrable(nested), owner)
                self.assert_domain_link(nested, owner, True)

    def test_distinct_shared_host_tenants_do_not_link(self) -> None:
        for suffix in ("github.io", "vercel.app"):
            with self.subTest(suffix=suffix):
                left, right = f"alpha.{suffix}", f"beta.{suffix}"
                self.assertEqual(registrable(left), left)
                self.assertEqual(registrable(right), right)
                self.assert_domain_link(left, right, False)
                self.assert_domain_link(suffix, left, False)

    def test_multi_label_public_suffix_preserves_owner_matching(self) -> None:
        self.assertEqual(registrable("WWW.Sample.CO.UK."), "sample.co.uk")
        self.assert_domain_link("WWW.Sample.CO.UK.", "sample.co.uk", True)
        self.assert_domain_link("sample.co.uk", "other.co.uk", False)

    def test_similar_ordinary_domains_are_not_shared_hosts(self) -> None:
        self.assertEqual(registrable("WWW.NotGithub.IO."), "notgithub.io")
        self.assert_domain_link("WWW.NotGithub.IO.", "notgithub.io", True)
        self.assertEqual(registrable("github.io.example.com"), "example.com")
        self.assert_domain_link("github.io.example.com", "example.com", True)
