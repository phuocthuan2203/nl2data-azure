import pytest

from scripts.check_product_firewall_allowlist import coverage


def test_allowlist_reports_missing_and_extra_ips():
    assert coverage(["192.0.2.1", "192.0.2.2"], [("192.0.2.1", "192.0.2.2")]) == (set(), set())
    missing, extra = coverage(["192.0.2.1", "192.0.2.3"], [("192.0.2.1", "192.0.2.2")])
    assert len(missing) == len(extra) == 1
    with pytest.raises(ValueError):
        coverage(["192.0.2.1"], [("192.0.2.1", "192.0.2.20")])
    with pytest.raises(ValueError):
        coverage([], [])
