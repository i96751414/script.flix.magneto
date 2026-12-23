import json

import pytest

from conftest import KODI_SETTINGS, FakeSession, magnet
from lib import provider as provider_module
from lib.filters import Unknown
from lib.provider import MagnetoProvider, Result, include_result
from lib.scraper import Scraper

BASE = "https://example.com"
KEYWORDS = {"movie": "{title} {year}", "show": "{title}",
            "season": "{title} S{season:02}", "episode": "{title} S{season:02}E{episode:02}"}


def scraper(name, color=None):
    return Scraper.from_data({
        "name": name, "base_url": BASE, "keywords": KEYWORDS,
        "results_parser": {"url": "/{query}", "rows": ".//r", "data": {}},
        "attributes": {"color": color} if color else {},
    })


def test_result_merges_seeds_and_missing_fields():
    result = Result(scraper("One"), {"title": "Movie 2008", "magnet": magnet(1), "seeds": "10", "leeches": "x"})
    assert result.resolution is Unknown and result.size is None
    result.add_result(scraper("Two", color="FFFF0000"),
                      {"title": "Movie 2008 1080p", "magnet": magnet(1), "seeds": "20", "leeches": "4", "size": "1 GB"})
    assert result.seeds == 15
    assert result.leeches == 4
    assert result.size == "1 GB"
    assert result.resolution.name == "1080p"

    item = result.to_provider_result()
    assert "One" in item.label and "[COLOR FFFF0000]Two[/COLOR]" in item.label
    assert item.label2 == "Movie 2008"
    assert item.url.startswith("plugin://plugin.video.torrest/play_magnet?magnet=magnet%3A")


def test_factor_prefers_seeds_then_resolution():
    low = Result(scraper("S"), {"title": "a 720p", "magnet": magnet(1), "seeds": "10"})
    high = Result(scraper("S"), {"title": "a 1080p", "magnet": magnet(2), "seeds": "10"})
    unknown = Result(scraper("S"), {"title": "a", "magnet": magnet(3)})
    assert high.get_factor() > low.get_factor() > unknown.get_factor() > 0


@pytest.mark.parametrize("settings, fields, included", [
    ({}, {}, True),
    ({"require_size": True}, {}, False),
    ({"require_size": True}, {"size": "1 GB"}, True),
    ({"require_seeds": True}, {"seeds": "0"}, False),
    ({"require_resolution": True, "include_resolution_1080p": False}, {"title": "a 1080p"}, False),
    ({"require_resolution": True, "include_resolution_1080p": True}, {"title": "a 1080p"}, True),
    ({"require_release_type": True, "include_release_cam": False}, {"title": "a HDCAM"}, False),
])
def test_include_result(settings, fields, included):
    data = {"title": "a", "magnet": magnet(1)}
    data.update(fields)
    result = Result(scraper("S"), data)
    assert include_result(result, get_setting=lambda key: settings.get(key, False)) is included


def test_search_skips_invalid_results_deduplicates_and_sorts(tmp_path, monkeypatch):
    page = """<html><head><meta charset="utf-8"></head><body><table>
        <tr><td>Movie 720p</td><td>{m1}</td><td>5</td></tr>
        <tr><td>Movie 1080p</td><td>{m2}</td><td>50</td></tr>
        <tr><td>Invalid</td><td>not-a-magnet</td><td>1</td></tr>
        <tr><td>Malformed</td><td>http://[bad</td><td>1</td></tr>
        <tr><td>Empty magnet</td><td></td><td>1</td></tr>
        <tr><td></td><td>magnet:?xt=urn:btih:9999999999999999999999999999999999999999</td><td>1</td></tr>
        <tr><td>Zero hash</td><td>{m0}</td><td>1</td></tr>
    </table></body></html>"""
    session = FakeSession({
        BASE + "/one/Movie+2008": page.format(m1=magnet(1), m2=magnet(2), m0=magnet(0)).replace("&", "&amp;"),
        # Same info hash as magnet(1), in upper case
        BASE + "/two/Movie+2008": page.format(m1="magnet:?xt=urn:btih:{:040X}".format(1), m2=magnet(3),
                                              m0=magnet(0)).replace("&", "&amp;"),
    })
    providers = [{
        "name": name, "base_url": BASE, "keywords": KEYWORDS,
        "results_parser": {"url": "/{}/{{query:q+}}".format(path), "rows": ".//tr",
                           "data": {"title": "td[1]/text()", "magnet": "td[2]/text()", "seeds": "td[3]/text()"}},
    } for name, path in (("One", "one"), ("Two", "two"))]
    (tmp_path / "resources").mkdir()
    (tmp_path / "resources" / "providers.json").write_bytes(json.dumps(providers).encode())
    monkeypatch.setattr(provider_module, "ADDON_PATH", str(tmp_path))
    monkeypatch.setattr(provider_module, "default_session", lambda: session)
    monkeypatch.setitem(KODI_SETTINGS, "one", True)
    monkeypatch.setitem(KODI_SETTINGS, "two", True)

    results = MagnetoProvider().search_movie(10378, "Movie", {}, year=2008)

    assert [r.label2 for r in results] == ["Movie 1080p", "Movie 1080p", "Movie 720p"]
    # magnet(1) was found by both providers and merged into a single result
    assert sorted(results[-1].label.split(" - ")[-1].split()) == ["One", "Two"]
