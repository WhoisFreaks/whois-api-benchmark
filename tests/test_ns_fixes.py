"""Registry nameserver quirks: .dk lists nameservers as 'Hostname' under a 'Nameservers' heading and uses
'DNS' for the domain itself; .uz RDAP pads the list with a 'not.defined' placeholder."""
from wfbench import normalize as n
from wfbench.truth import port43

DK = """# Copyright (c) 2002 - 2026 by Punktum dk A/S

Domain:               example.dk
DNS:                  example.dk
Registered:           2023-11-09
Expires:              2026-11-08
Status:               Active

Nameservers
Hostname:             ns01.one.com
Hostname:             ns02.one.com

# Use option --show-handles to get handle information.
"""


def test_dk_nameservers_come_from_the_hostname_lines():
    assert port43.parse("example.dk", DK).nameservers == {"ns01.one.com", "ns02.one.com"}


def test_dns_line_equal_to_the_domain_is_not_a_nameserver():
    text = "Domain: example.xx\nDNS: example.xx\nCreated: 2020-01-01\n"
    assert port43.parse("example.xx", text).nameservers == frozenset()


def test_dns_line_with_real_hosts_still_counts():
    text = "Domain: example.xx\nDNS: ns1.host.net\nDNS: ns2.host.net\nCreated: 2020-01-01\n"
    assert port43.parse("example.xx", text).nameservers == {"ns1.host.net", "ns2.host.net"}


def test_placeholder_nameservers_are_dropped():
    assert n.nameservers(["byte.dns-parking.com", "not.defined", "pixel.dns-parking.com"]) == {
        "byte.dns-parking.com", "pixel.dns-parking.com"}
