import json
import logging
import re
import subprocess
import sys

import jsonschema
import pytest

import provider_test
from conftest import ROOT_PATH, FakeSession, magnet
from lib.scraper import Scraper

KEYWORDS = {"movie": "{title} {year}", "show": "{title}",
            "season": "{title} S{season:02}", "episode": "{title} S{season:02}E{episode:02}"}


def write_providers(tmp_path, providers):
    path = tmp_path / "providers.json"
    path.write_text(json.dumps(providers))
    return str(path)


def provider(name="Example", **kwargs):
    data = {"name": name, "base_url": "https://example.com", "keywords": KEYWORDS,
            "results_parser": {"url": "/s/{query:q+}", "rows": ".//tr",
                               "data": {"title": "td[1]/text()", "magnet": "td[2]/a/@href", "seeds": "td[3]/text()",
                                        "leeches": "td[4]/text()", "size": "td[5]/text()"}}}
    data.update(kwargs)
    return data


PROVIDERS_CATEGORY = re.compile(r'(<category label="30001">).*?(\s*</category>)', re.DOTALL)


def test_settings_xml_matches_generator(tmp_path):
    """Apart from the user's own providers, resources/settings.xml must be what generate-settings produces."""
    generated = provider_test.generate_settings(write_providers(tmp_path, []))
    with open(provider_test.SETTINGS_PATH) as f:
        assert PROVIDERS_CATEGORY.sub(r"\1\2", f.read()).strip() == generated.strip()


def test_staged_settings_xml_lists_no_providers():
    """Local providers are user data: they may be in the working copy, but must never be staged or committed."""
    try:
        staged = subprocess.check_output(["git", "show", ":resources/settings.xml"], cwd=ROOT_PATH,
                                         stderr=subprocess.DEVNULL).decode("utf-8")
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not running from a git checkout")
    assert "<setting" not in PROVIDERS_CATEGORY.search(staged).group()


def test_generate_settings_enabled_count(tmp_path):
    settings = provider_test.generate_settings(
        write_providers(tmp_path, [provider("A Site"), provider("B")]), enabled_count=1)
    assert '<setting id="a.site" type="bool" label="A Site" default="true"/>' in settings
    assert '<setting id="b" type="bool" label="B" default="false"/>' in settings


def verify(tmp_path, providers, caplog):
    providers_path = write_providers(tmp_path, providers)
    settings_path = tmp_path / "settings.xml"
    settings_path.write_text(provider_test.generate_settings(providers_path))
    with caplog.at_level(logging.DEBUG):
        provider_test.verify(providers_path, provider_test.PROVIDERS_SCHEMA_PATH, str(settings_path))
    return [(r.levelno, r.getMessage()) for r in caplog.records if r.levelno >= logging.WARNING]


def test_verify_valid_provider(tmp_path, caplog):
    assert verify(tmp_path, [provider()], caplog) == []


def test_verify_reports_missing_data_and_bad_attributes(tmp_path, caplog):
    bad = provider(attributes={"color": "red", "icon": "provider_icons/missing.png"})
    del bad["results_parser"]["data"]["magnet"]
    messages = verify(tmp_path, [bad], caplog)
    assert (logging.ERROR, "data.magnet not defined for provider Example") in messages
    assert any("attributes.color" in m for _, m in messages)
    assert any("attributes.icon" in m for _, m in messages)


def test_verify_magnet_from_mutate_or_additional_parser_counts(tmp_path, caplog):
    p = provider()
    del p["results_parser"]["data"]["magnet"]
    p["results_parser"]["data"]["hash"] = "td[2]/text()"
    p["results_parser"]["mutate"] = {"magnet": "magnet:?xt=urn:btih:{hash}"}
    assert verify(tmp_path, [p], caplog) == []


def test_verify_schema_errors(tmp_path):
    with pytest.raises(jsonschema.ValidationError):
        provider_test.verify(write_providers(tmp_path, [{"name": "x"}]),
                             provider_test.PROVIDERS_SCHEMA_PATH, provider_test.SETTINGS_PATH)


def test_results_summary():
    summary = provider_test.results_summary(Scraper.from_data(provider("My Site")), [
        {"title": "A", "magnet": magnet(1), "seeds": "1", "leeches": "1", "size": "1 GB"},
        {"title": "B", "magnet": "bad"},
        {"title": "C", "magnet": None},
    ])
    assert summary["id"] == "my.site"
    assert summary["count"] == 3
    assert summary["invalid_magnets"] == 2
    assert summary["missing"] == {"title": 0, "magnet": 1, "seeds": 2, "leeches": 2, "size": 2}
    json.dumps(summary)


def test_read_source_reads_local_files(tmp_path):
    path = tmp_path / "page.html"
    path.write_bytes(b"<html/>")
    assert provider_test.read_source(str(path)) == b"<html/>"


@pytest.mark.parametrize("uri", [
    None, "", "not-a-magnet",
    "magnet:?xt=urn:btih:" + "a" * 32,  # lower case base32 is rejected by b32decode with a ValueError
    "http://[bad",  # ValueError from urlparse
])
def test_malformed_magnets_are_invalid(uri):
    assert not provider_test.is_valid_magnet(uri)


SEARCH_PAGE = """<html><head><meta charset="utf-8"></head><body><table>
<tr><td>Movie 1080p</td><td><a href="{}">m</a></td><td>10</td><td>2</td><td>1 GB</td></tr>
</table></body></html>""".format(magnet(1))


@pytest.fixture
def run_cli(monkeypatch):
    """Runs provider_test.main() against canned pages and returns the session used."""
    root = logging.getLogger()
    handlers, level = root.handlers, root.level

    def run(*args, **kwargs):
        session = FakeSession(kwargs.get("pages"))
        monkeypatch.setattr(provider_test, "default_session", lambda: session)
        monkeypatch.setattr(sys, "argv", ["provider_test.py"] + list(args))
        provider_test.main()
        return session

    yield run
    root.handlers = handlers
    root.setLevel(level)


def test_cli_parse_json(tmp_path, run_cli, capsys):
    # The second provider fails (404): stdout must still be valid JSON, with the error on stderr
    path = write_providers(tmp_path, [provider(), provider("Down", base_url="https://down.example.com")])
    session = run_cli("parse", "query", "-p", path, "--json", "q", pages={"https://example.com/s/q": SEARCH_PAGE})
    out, err = capsys.readouterr()
    (summary,) = json.loads(out)
    assert (summary["id"], summary["count"], summary["invalid_magnets"]) == ("example", 1, 0)
    assert "Failed running scraper Down" in err
    assert set(session.timeouts) == {provider_test.TIMEOUT}


def test_cli_parse_text(tmp_path, run_cli, capsys):
    path = write_providers(tmp_path, [provider()])
    run_cli("parse", "query", "-p", path, "-i", "example", "q", pages={"https://example.com/s/q": SEARCH_PAGE})
    assert "+ Movie 1080p | S:10/L:2 | 1 GB | Example\n" + magnet(1) in capsys.readouterr().out


def test_cli_parse_unknown_provider(tmp_path, run_cli, capsys):
    run_cli("parse", "query", "-p", write_providers(tmp_path, [provider()]), "--json", "-i", "nope", "q")
    out, err = capsys.readouterr()
    assert json.loads(out) == []
    assert "No provider found with id 'nope'" in err


def test_cli_parse_movie_supports_alternative_titles(tmp_path, run_cli, capsys):
    path = write_providers(tmp_path, [provider(keywords=dict(KEYWORDS, movie="{title.us} {year}"))])
    session = run_cli("parse", "movie", "-p", path, "--json", "--title", "Big Buck", "--year", "2008")
    assert session.requested == ["https://example.com/s/Big+Buck+2008"]


def test_cli_fetch(tmp_path, run_cli, capsysbinary):
    pages = {"https://example.com/": b"\x00page\xff"}
    output = tmp_path / "new" / "page.html"
    session = run_cli("fetch", "https://example.com/", "-o", str(output), pages=pages)
    assert session.timeouts == [provider_test.TIMEOUT]
    assert output.read_bytes() == b"\x00page\xff"
    capsysbinary.readouterr()
    run_cli("fetch", "https://example.com/", pages=pages)
    assert capsysbinary.readouterr().out == b"\x00page\xff"


def test_cli_xpath_on_url_and_file(tmp_path, run_cli, capsys):
    path = tmp_path / "page.html"
    path.write_text(SEARCH_PAGE)
    url = "https://example.com/s/q"
    for source, requested in ((str(path), []), (url, [url])):
        session = run_cli("xpath", "--rows", ".//tr", "td[1]/text()", source, pages={url: SEARCH_PAGE})
        assert capsys.readouterr().out == "INFO - Movie 1080p\n"
        assert session.requested == requested
