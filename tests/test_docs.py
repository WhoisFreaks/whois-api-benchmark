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


def test_docs_list_whoxy_and_viewdns_as_not_tested():
    t = (ROOT / "README.md").read_text()
    tested, not_tested = t.split("## Not tested")[0], t.split("## Not tested")[1].split("##")[0]
    for name in ("Whoxy", "ViewDNS"):
        assert f"| {name}" not in tested
        assert name in not_tested
    assert "paid API keys only" in not_tested and "balance of 0" in not_tested
    assert "SecurityTrails" in t and "IP2Location.io" in t
