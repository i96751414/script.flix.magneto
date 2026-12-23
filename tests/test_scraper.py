import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Timer

import pytest

from conftest import FakeResponse, FakeSession, magnet
from lib.scraper import AdditionalParser, ResultsParser, Scraper, ScraperRunner, _run

BASE = "https://example.com"
KEYWORDS = {"movie": "{title} {year}", "show": "{title}",
            "season": "{title} S{season:02}", "episode": "{title} S{season:02}E{episode:02}"}


def page(rows, next_href=None):
    """An HTML search page with one table row per (title, magnet, detail href) tuple."""
    trs = "".join('<tr><td><a href="{2}">{0}</a></td><td><a href="{1}">m</a></td><td>{3}</td></tr>'
                  .format(title, mag, href, i) for i, (title, mag, href) in enumerate(rows))
    nxt = '<a class="next" href="{}">next</a>'.format(next_href) if next_href else ""
    return '<html><head><meta charset="utf-8"></head><body><table>{}</table>{}</body></html>'.format(trs, nxt)


def detail_page(magnet_uri):
    return '<html><head><meta charset="utf-8"></head><a class="m" href="{}">m</a></html>'.format(magnet_uri)


DATA = {"title": "td[1]/a/text()", "magnet": "td[2]/a/@href", "url": "td[1]/a/@href", "seeds": "td[3]/text()"}


def results_parser(session, **kwargs):
    kwargs.setdefault("url", "/search/{query:q+}")
    kwargs.setdefault("rows", ".//tr")
    kwargs.setdefault("data", DATA)
    return ResultsParser(base_url=BASE, session=session, **kwargs)


def test_single_page_and_query_quoting():
    session = FakeSession({BASE + "/search/big+buck": page([("A", magnet(1), "/a")])})
    results = results_parser(session).get_and_parse_results("big buck")
    assert results == [{"title": "A", "magnet": magnet(1), "url": "/a", "seeds": "0"}]


def test_mutate_dict_and_list():
    session = FakeSession({BASE + "/search/q": page([("A", "abc", "/a")])})
    parser = results_parser(session, mutate=[{"magnet": "magnet:?xt=urn:btih:{magnet}"},
                                             {"title": "{title} ({magnet})"}])
    assert parser.get_and_parse_results("q")[0]["title"] == "A (magnet:?xt=urn:btih:abc)"
    parser = results_parser(session, mutate={"size": "{seeds}0 B"})
    assert parser.get_and_parse_results("q")[0]["size"] == "00 B"


def test_xpath_pagination_follows_next_page_up_to_total_pages():
    session = FakeSession({
        BASE + "/search/q": page([("A", magnet(1), "/a")], next_href="/search/q/2"),
        BASE + "/search/q/2": page([("B", magnet(2), "/b")], next_href="/search/q/3"),
        BASE + "/search/q/3": page([("C", magnet(3), "/c")], next_href="/search/q/4"),
    })
    parser = results_parser(session, total_pages=3, next_page_url=".//a[@class='next']/@href")
    assert [r["title"] for r in parser.get_and_parse_results("q")] == ["A", "B", "C"]
    assert session.requested == [BASE + "/search/q", BASE + "/search/q/2", BASE + "/search/q/3"]


def test_static_pagination():
    session = FakeSession({
        BASE + "/search/q": page([("A", magnet(1), "/a")]),
        BASE + "/search/q/p2": page([("B", magnet(2), "/b")]),
        BASE + "/search/q/p3": page([]),
    })
    parser = results_parser(session, total_pages=5, next_page_url_type="static",
                            next_page_url="/search/{query:q+}/p{page}")
    assert [r["title"] for r in parser.get_and_parse_results("q")] == ["A", "B"]
    # Stops on the first empty page
    assert session.requested[-1] == BASE + "/search/q/p3"


def test_pagination_stops_on_already_visited_url():
    session = FakeSession({
        BASE + "/search/q": page([("A", magnet(1), "/a")], next_href="/search/q/2"),
        BASE + "/search/q/2": page([("B", magnet(2), "/b")], next_href="/search/q"),
    })
    parser = results_parser(session, total_pages=10, next_page_url=".//a[@class='next']/@href")
    assert [r["title"] for r in parser.get_and_parse_results("q")] == ["A", "B"]
    assert len(session.requested) == 2


@pytest.mark.parametrize("last_page", [
    None,  # 404
    page([]).replace("<table>", "<table><tr><th>No results</th></tr>"),  # fails to be parsed
])
def test_pagination_keeps_previous_results_on_failure(last_page):
    session = FakeSession({BASE + "/search/q": page([("A", magnet(1), "/a")], next_href="/search/q/2"),
                           BASE + "/search/q/2": last_page})
    parser = results_parser(session, total_pages=3, next_page_url=".//a[@class='next']/@href")
    assert [r["title"] for r in parser.get_and_parse_results("q")] == ["A"]
    assert len(session.requested) == 2


def test_incomplete_rows_are_skipped(caplog):
    rows = page([("A", magnet(1), "/a"), ("", magnet(2), "/b"), ("C", magnet(3), "/c")])
    session = FakeSession({BASE + "/search/q": rows.replace("<table>", "<table><tr><th>Header</th></tr>")})
    # The header has no cells and the title of the second result can't be quoted
    parser = results_parser(session, mutate={"title": "{title:q}"})
    assert [r["title"] for r in parser.get_and_parse_results("q")] == ["A", "C"]
    assert "Skipped 2 of 4 rows (.//tr) from {}/search/q".format(BASE) in caplog.text


@pytest.mark.parametrize("kwargs", [
    {"data": {"title": "td[9]/text()"}},
    {"data": {"title": "td[1]"}},
    {"mutate": {"title": "{unknown}"}},
])
def test_provider_fails_if_every_row_fails(kwargs):
    session = FakeSession({BASE + "/search/q": page([("A", magnet(1), "/a"), ("B", magnet(2), "/b")])})
    with pytest.raises(Exception):
        results_parser(session, **kwargs).get_and_parse_results("q")


def test_first_page_failure_is_raised():
    with pytest.raises(IOError):
        results_parser(FakeSession()).get_and_parse_results("q")


def test_relative_next_page_is_resolved_against_redirected_url():
    session = FakeSession({
        BASE + "/search/q": FakeResponse(BASE + "/results/q", page([("A", magnet(1), "/a")], next_href="2")),
        BASE + "/results/2": page([("B", magnet(2), "/b")]),
    })
    parser = results_parser(session, total_pages=2, next_page_url=".//a[@class='next']/@href")
    assert [r["title"] for r in parser.get_and_parse_results("q")] == ["A", "B"]


def test_invalid_parser_type():
    with pytest.raises(ValueError):
        results_parser(FakeSession(), type="yaml")


def test_additional_parser_updates_each_result():
    session = FakeSession({BASE + "/t/a": detail_page(magnet(9))})
    parser = AdditionalParser("{url}", {"magnet": ".//a[@class='m']/@href"}, base_url=BASE, session=session)
    assert parser.get_and_update_result({"title": "A", "url": "/t/a"}) == [
        {"title": "A", "url": "/t/a", "magnet": magnet(9)}]


def test_additional_parser_with_rows_expands_results():
    session = FakeSession({BASE + "/t/a": page([("A1", magnet(1), "/x"), ("A2", magnet(2), "/y")])})
    parser = AdditionalParser("{url}", {"title": "td[1]/a/text()", "magnet": "td[2]/a/@href"}, rows=".//tr",
                              base_url=BASE, session=session, mutate={"title": "{title}!"})
    results = parser.get_and_update_result({"title": "A", "url": "/t/a", "seeds": "3"})
    assert results == [
        {"title": "A1!", "url": "/t/a", "seeds": "3", "magnet": magnet(1)},
        {"title": "A2!", "url": "/t/a", "seeds": "3", "magnet": magnet(2)},
    ]


def test_additional_parser_skips_incomplete_rows(caplog):
    rows = page([("A1", magnet(1), "/x"), ("", magnet(2), "/y")]).replace(
        "<table>", "<table><tr><th>Header</th></tr>")
    parser = AdditionalParser("{url}", {"title": "td[1]/a/text()", "magnet": "td[2]/a/@href"}, rows=".//tr",
                              base_url=BASE, session=FakeSession({BASE + "/t/a": rows}), mutate={"title": "{title:q}"})
    assert parser.get_and_update_result({"title": "A", "url": "/t/a"}) == [
        {"title": "A1", "url": "/t/a", "magnet": magnet(1)}]
    assert "Skipped 2 of 3 rows (.//tr) from {}/t/a".format(BASE) in caplog.text


def provider_data(**kwargs):
    data = {
        "name": "Example Site",
        "base_url": BASE,
        "results_parser": {"url": "/search/{query:q+}", "rows": ".//tr", "data": DATA},
        "keywords": KEYWORDS,
        "attributes": {"color": "FFFF0000"},
    }
    data.update(kwargs)
    return data


def test_scraper_from_data_id_and_attributes():
    scraper = Scraper.from_data(provider_data())
    assert scraper.name == "Example Site"
    assert scraper.id == "example.site"
    assert scraper.get_attribute("color") == "FFFF0000"
    assert scraper.get_attribute("icon", default=None) is None
    with pytest.raises(ValueError):
        scraper.get_attribute("icon")


def test_get_scrapers_from_file(tmp_path):
    path = tmp_path / "providers.json"
    path.write_text(json.dumps([provider_data(), provider_data(name="Other")]))
    assert [s.id for s in Scraper.get_scrapers(str(path))] == ["example.site", "other"]


@pytest.mark.parametrize("keyword, formats, url", [
    ("movie", {"title": "Big Buck Bunny", "year": 2008}, "/search/Big+Buck+Bunny+2008"),
    ("movie", {"title": "Big Buck Bunny", "year": ""}, "/search/Big+Buck+Bunny"),
    ("episode", {"title": "Friends", "season": 1, "episode": 2}, "/search/Friends+S01E02"),
])
def test_scraper_parse_formats_keywords(keyword, formats, url):
    session = FakeSession({BASE + url: page([("A", magnet(1), "/a")])})
    scraper = Scraper.from_data(provider_data(), session=session)
    assert len(scraper.parse(keyword, formats)) == 1


def test_scraper_failed_additional_parser_drops_only_that_result():
    session = FakeSession({
        BASE + "/search/q": page([("A", magnet(1), "/a"), ("B", magnet(2), "/b")]),
        BASE + "/a": detail_page(magnet(9)),
        # /b is missing -> 404
    })
    scraper = Scraper.from_data(provider_data(additional_parsers=[
        {"url": "{url}", "data": {"magnet": ".//a[@class='m']/@href"}}]), session=session, timeout=7)
    results = scraper.parse_query("q")
    assert session.timeouts == [7, 7, 7]
    assert [(r["title"], r["magnet"]) for r in results] == [("A", magnet(9))]

    with pytest.raises(IOError):
        scraper.parse_query("q", ignore_failed_updates=False)


def test_runner_skips_failing_scrapers():
    session = FakeSession({BASE + "/search/q": page([("A", magnet(1), "/a")])})
    good = Scraper.from_data(provider_data(), session=session)
    bad = Scraper.from_data(provider_data(name="Bad", base_url="https://down.example.com"), session=session)
    seen = []

    class Runner(ScraperRunner):
        def before_result(self, scraper):
            seen.append(scraper.name)

    with Runner([bad, good], num_threads=2) as runner:
        results = list(runner.parse_query("q"))

    assert [(s.name, len(r)) for s, r in results] == [("Example Site", 1)]
    assert seen == ["Bad", "Example Site"]


@pytest.mark.parametrize("num_threads, num_scrapers", [(1, 1), (1, 3), (2, 3), (4, 10)])
def test_runner_does_not_deadlock_with_additional_parsers(num_threads, num_scrapers):
    session = FakeSession({
        BASE + "/search/q": page([(str(i), "", "/{}".format(i)) for i in range(5)]),
    })
    session.pages.update({"{}/{}".format(BASE, i): detail_page(magnet(i)) for i in range(5)})
    scrapers = [Scraper.from_data(provider_data(name=str(n), additional_parsers=[
        {"url": "{url}", "data": {"magnet": ".//a[@class='m']/@href"}}]), session=session)
        for n in range(num_scrapers)]
    deadlocks = []

    with ScraperRunner(scrapers, num_threads=num_threads) as runner:
        def rescue():
            # Add threads to the pool, so a deadlock fails the test instead of hanging it
            deadlocks.append(True)
            runner._pool._max_workers = 100
            for _ in range(50):
                runner._pool.submit(int)

        timer = Timer(3, rescue)
        timer.start()
        results = list(runner.parse_query("q"))
        timer.cancel()

    assert not deadlocks
    assert [s.name for s, _ in results] == [str(n) for n in range(num_scrapers)]
    assert all([r["magnet"] for r in rs] == [magnet(i) for i in range(5)] for _, rs in results)


def test_run_uses_the_pool_and_keeps_order():
    # The barrier is only passed if the 3 tasks run at the same time: 2 on the pool and 1 on the caller
    barrier = Barrier(3, timeout=5)

    def task(n):
        barrier.wait()
        return n * 10

    with ThreadPoolExecutor(2) as pool:
        assert _run(pool, task, [1, 2, 3]) == [10, 20, 30]
