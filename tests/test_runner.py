import json
import subprocess
from pathlib import Path

import httpx
import pytest

from wfbench import runner
from wfbench.__main__ import main
from wfbench.providers import QuotaExhausted
from wfbench.schema import Record


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "t@t")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "results").mkdir()
    (tmp_path / "results/domains.csv").write_text("domain,suffix,group,source\na.com,com,legacy_gtld,tranco\n")
    (tmp_path / "results/head-to-head-domains.csv").write_text("domain,suffix,group,source\na.com,com,legacy_gtld,tranco\n")
    return tmp_path


def test_run_refuses_without_frozen_hash(repo, capsys):
    assert main(["run", "--test", "head-to-head"], root=repo) == 2
    assert "domain list not frozen" in capsys.readouterr().err


def test_frozen_but_uncommitted_refused(repo):
    runner.freeze_lists(repo)
    with pytest.raises(runner.NotFrozen):
        runner.check_frozen(repo)


def test_frozen_and_committed_ok(repo):
    runner.freeze_lists(repo)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "freeze")
    runner.check_frozen(repo)
    (repo / "results/domains.csv").write_text("domain,suffix,group,source\nb.com,com,legacy_gtld,tranco\n")
    with pytest.raises(runner.NotFrozen):
        runner.check_frozen(repo)


class FakeProvider:
    name = "fake"

    def __init__(self, quota_after=None):
        self.calls = 0
        self.quota_after = quota_after

    async def lookup(self, client, domain, run_id="t"):
        self.calls += 1
        if self.quota_after is not None and self.calls > self.quota_after:
            raise QuotaExhausted("fake")
        return Record(domain=domain, source="fake", status="ok", registrar="r")


def read(path):
    return [Record.from_json(line) for line in path.read_text().splitlines()]


async def test_quota_marks_rest_not_run(tmp_path):
    out = tmp_path / "r.jsonl"
    async with httpx.AsyncClient() as c:
        await runner.run_provider(FakeProvider(quota_after=3), [f"d{i}.com" for i in range(6)], out, c, "t")
    rows = read(out)
    assert [r.status for r in rows] == ["ok"] * 3 + ["not_run"] * 3


async def test_resume_skips_done(tmp_path):
    out = tmp_path / "r.jsonl"
    out.write_text(Record(domain="d0.com", source="fake", status="ok").to_json() + "\n")
    p = FakeProvider()
    async with httpx.AsyncClient() as c:
        await runner.run_provider(p, ["d0.com", "d1.com"], out, c, "t")
    assert p.calls == 1 and [r.domain for r in read(out)] == ["d0.com", "d1.com"]


def test_load_env_and_no_key_in_outputs(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("WHOXY_KEY=secretkey\n# comment\nEMPTY=\n")
    env = runner.load_env(tmp_path / ".env")
    assert env["WHOXY_KEY"] == "secretkey" and "EMPTY" not in env


async def test_jsonl_has_no_key(tmp_path, monkeypatch):
    monkeypatch.setenv("WFBENCH_RAW_DIR", str(tmp_path / "raw"))
    from wfbench.providers import get
    import respx
    with respx.mock:
        respx.get(url__startswith="https://api.whoxy.com/").mock(
            return_value=httpx.Response(200, json={"status": 0, "status_reason": "Invalid API Key"}))
        out = tmp_path / "r.jsonl"
        async with httpx.AsyncClient() as c:
            await runner.run_provider(get("whoxy", key="secretkey", backoff=(0,), rpm=6000), ["x.com"], out, c, "t")
    for f in tmp_path.rglob("*"):
        if f.is_file():
            assert "secretkey" not in f.read_text(errors="ignore")


def test_spread_takes_evenly_spaced_items():
    items = [f"a{i}" for i in range(50)] + [f"b{i}" for i in range(50)]
    picked = runner.spread(items, 4)
    assert len(picked) == 4 and any(p.startswith("a") for p in picked) and any(p.startswith("b") for p in picked)
    assert runner.spread(items, None) == items and runner.spread(items, 500) == items


# --- several free accounts per provider: move to the next key when one runs out -------------------------

from wfbench.providers.base import BaseProvider  # noqa: E402


class KeyedFake(BaseProvider):
    """Each key allows `per_key` lookups, then the vendor says the quota is used up."""
    name = "fake"

    def __init__(self, keys, per_key):
        super().__init__(keys=keys)
        self.per_key, self.used = per_key, {}

    async def lookup(self, client, domain, run_id="adhoc"):
        k = self.key
        self.used[k] = self.used.get(k, 0) + 1
        if self.used[k] > self.per_key:
            raise QuotaExhausted("fake")
        return Record(domain=domain, source="fake", status="ok", registrar="r")


async def test_quota_moves_to_next_key(tmp_path):
    out = tmp_path / "r.jsonl"
    async with httpx.AsyncClient() as c:
        await runner.run_provider(KeyedFake(["k1", "k2", "k3"], per_key=2), [f"d{i}.com" for i in range(7)], out, c, "t")
    assert [r.status for r in read(out)] == ["ok"] * 6 + ["not_run"]


def test_build_reads_numbered_keys():
    from wfbench.providers import build
    env = {"WHOISXML_KEY": "a", "WHOISXML_KEY_2": "b", "WHOISXML_KEY_3": "secret-c",
           "WHOISFREAKS_FREE_KEY": "f", "WHOISFREAKS_FREE_KEY_2": "g", "WHOISJSON_KEY": "j"}
    by = {p.name: p for p in build("B", env)}
    assert by["whoisxml"].keys == ["a", "b", "secret-c"] and by["whoisfreaks"].keys == ["f", "g"]
    assert by["whoisjson"].keys == ["j"] and "secret" not in repr(by["whoisxml"])


def test_build_reads_comma_separated_keys():
    from wfbench.providers import build
    env = {"WHOISXML_KEY": "a, b,c", "WHOISFREAKS_FREE_KEY": "f,g", "IP2WHOIS_KEY": "i,", "WHOISJSON_KEY": "j"}
    by = {p.name: p for p in build("B", env)}
    assert by["whoisxml"].keys == ["a", "b", "c"] and by["whoisfreaks"].keys == ["f", "g"]
    assert by["ip2whois"].keys == ["i"] and by["whoisjson"].keys == ["j"]
