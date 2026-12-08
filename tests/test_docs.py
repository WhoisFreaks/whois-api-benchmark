from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_docs():
    t = (ROOT / "README.md").read_text() + (ROOT / "METHOD.md").read_text()
    assert "WhoisFreaks" in t and "DomainTools" in t and "who.is" in t and "APILayer" in t
    assert "—" not in t and "–" not in t
    for word in ["scraper", "proxy", "source chain", "proxies"]:
        assert word not in t.lower()
    assert all(ord(c) < 128 for c in t), "keyboard characters only"


def test_licenses():
    assert "MIT License" in (ROOT / "LICENSE").read_text()
    assert "Creative Commons Attribution 4.0" in (ROOT / "results/LICENSE").read_text()


def test_docs_cover_viewdns_slice_and_left_out_tools():
    t = (ROOT / "README.md").read_text() + (ROOT / "METHOD.md").read_text()
    assert "ViewDNS" in t and "250" in t and "trial slice" in t
    assert "SecurityTrails" in t and "IP2Location.io" in t
