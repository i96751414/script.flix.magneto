import gc
import json
import weakref

import pytest

from lib.parsers import HTMLParser, JSONParser, XMLParser, create_xml_tree

HTML = b"""<html><head><meta charset="utf-8"></head><body>
<div class="next"><a href="/page/2">next</a></div>
<table><tbody>
  <tr><td><a class="t" href="/t/1">Movie A 1080p</a><span>tail-a</span>after-a</td><td>10</td></tr>
  <tr><td><a class="t" href="/t/2">Movie B 720p</a><span>tail-b</span>after-b</td><td>5</td></tr>
</tbody></table>
</body></html>"""

XML = b"""<?xml version="1.0"?>
<rss><channel>
  <item><title>Item 1</title><enclosure url="magnet:1" length="100"/></item>
  <item><title>Item 2</title><enclosure url="magnet:2" length="200"/></item>
</channel></rss>"""

JSON = json.dumps({
    "status": "ok",
    "data": {"movies": [
        {"title": "M1", "torrents": [{"hash": "h1", "seeds": 3}, {"hash": "h2", "seeds": 4}]},
        {"title": "M2", "torrents": [{"hash": "h3", "seeds": 5}]},
    ]},
    "1bad key!": "x",
}).encode()


def test_html_rows_text_and_attributes():
    results = HTMLParser(HTML).parse_results(".//tbody/tr", {
        "title": "td[1]/a/text()", "url": "td[1]/a/@href", "seeds": "td[2]/text()"})
    assert results == [
        {"title": "Movie A 1080p", "url": "/t/1", "seeds": "10"},
        {"title": "Movie B 720p", "url": "/t/2", "seeds": "5"},
    ]


def test_html_tail():
    results = HTMLParser(HTML).parse_results(".//tbody/tr", {"tail": "td[1]/span/tail()"})
    assert [r["tail"] for r in results] == ["after-a", "after-b"]


def test_html_predicates():
    assert HTMLParser(HTML).get_element(".//a[@class='t']/text()") == "Movie A 1080p"
    assert HTMLParser(HTML).get_element(".//div[@class='next']/a/@href") == "/page/2"


def test_parent_navigation():
    # "<path>/../<path>": find the first path, go to its parent and continue from there
    assert HTMLParser(HTML).get_element(".//span/../a/@href") == "/t/1"
    results = HTMLParser(HTML).parse_results(".//tbody/tr", {"seeds": "td/a/../../td[2]/text()"})
    assert [r["seeds"] for r in results] == ["10", "5"]


@pytest.mark.parametrize("name", ["data-magnet", "xlink:href", "data.x", "data_x"])
def test_html_attribute_names(name):
    parser = HTMLParser('<html><p><a {}="value">x</a></p></html>'.format(name))
    assert parser.get_element(".//a/@" + name) == "value"


def test_xml_namespaced_attribute():
    parser = XMLParser('<r xmlns:x="http://www.w3.org/1999/xlink"><a x:href="value"/></r>')
    assert parser.get_element("./a/@{http://www.w3.org/1999/xlink}href") == "value"


def test_attribute_suffix_inside_predicate_is_not_an_attribute_path():
    parser = HTMLParser('<html><p><a href="/@data-x">text</a></p></html>')
    assert parser.get_element(".//a[@href='/@data-x']/text()") == "text"
    with pytest.raises(ValueError):
        parser.get_element(".//a[@href='/@data-x']")


def test_incomplete_rows_are_skipped_with_a_warning(caplog):
    results = HTMLParser(HTML.replace(b'href="/t/1"', b"")).parse_results(".//tbody/tr", {"url": "td[1]/a/@href"})
    assert results == [{"url": "/t/2"}]
    assert "Skipped 1 of 2 rows" in caplog.text


def test_skipped_rows_do_not_keep_the_page_in_memory(monkeypatch):
    monkeypatch.setattr("logging.warning", lambda *args: None)  # pytest keeps the logged errors
    gc.disable()
    try:
        parser = HTMLParser(HTML.replace(b'href="/t/1"', b""))
        parser_ref = weakref.ref(parser)
        parser.parse_results(".//tbody/tr", {"url": "td[1]/a/@href"})
        del parser
        assert parser_ref() is None
    finally:
        gc.enable()


def test_rows_error_is_raised_if_every_row_fails():
    with pytest.raises(KeyError):
        HTMLParser(HTML).parse_results(".//tbody/tr", {"url": "td[1]/a/@missing"})
    assert HTMLParser(HTML).parse_results(".//missing", {"url": "td[1]/a/@href"}) == []


def test_unsupported_path_raises():
    with pytest.raises(ValueError):
        HTMLParser(HTML).get_element(".//a")


def test_full_element():
    assert HTMLParser(HTML).get_element(".//tbody/tr/td[2]", full_element=True) == "<td>10</td>"


def test_try_get_element_returns_default():
    parser = HTMLParser(HTML)
    assert parser.try_get_element(".//missing/@href") is None
    assert parser.try_get_element(".//missing/@href", default="x") == "x"


def test_update_result():
    result = {"title": "x"}
    HTMLParser(HTML).update_result({"next": ".//div[@class='next']/a/@href"}, result)
    assert result == {"title": "x", "next": "/page/2"}


def test_xml():
    results = XMLParser(XML).parse_results(".//item", {
        "title": "title/text()", "magnet": "enclosure/@url", "size": "enclosure/@length"})
    assert results == [
        {"title": "Item 1", "magnet": "magnet:1", "size": "100"},
        {"title": "Item 2", "magnet": "magnet:2", "size": "200"},
    ]


def test_json_lists_become_item_elements():
    results = JSONParser(JSON).parse_results(".//torrents/item", {
        "hash": "hash/text()", "seeds": "seeds/text()", "title": "../../title/text()"})
    assert [(r["hash"], r["seeds"]) for r in results] == [("h1", "3"), ("h2", "4"), ("h3", "5")]


def test_json_parent_navigation():
    # torrents/item -> torrents -> movie item, to reach the movie title
    results = JSONParser(JSON).parse_results(".//torrents/item", {"title": "hash/../../../title/text()"})
    assert [r["title"] for r in results] == ["M1", "M1", "M2"]


def test_json_invalid_keys_are_sanitized():
    assert JSONParser(JSON).get_element("./_1badkey/text()") == "x"
    assert JSONParser(JSON).get_element("./status/text()") == "ok"


def test_create_xml_tree_attribute_type():
    root = create_xml_tree({"a": [1]}, attribute_type=True)
    item = root.find("item")
    assert item.attrib == {"key_type": "str", "key": "a", "type": "list"}
    assert item.find("item").text == "1"
