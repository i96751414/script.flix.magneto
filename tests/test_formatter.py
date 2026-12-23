# -*- coding: utf-8 -*-
import subprocess
import sys

import pytest

from conftest import ROOT_PATH
from lib.formatter import ExtendedFormatter, sizeof_fmt, strip_accents

f = ExtendedFormatter()


@pytest.mark.parametrize("fmt, value, expected", [
    ("{v!u}", "abc", "ABC"),
    ("{v!l}", "AbC", "abc"),
    ("{v!A}", u"Amélie à", "Amelie a"),
    ("{v!b}", "1500000", "1.50 MB"),
    ("{v:q}", "a b/c", "a%20b%2Fc"),
    ("{v:q+}", "big buck/bunny", "big+buck%2Fbunny"),
    ("{v:q-}", "big buck bunny", "big-buck-bunny"),
    ("{v:02}", 3, "03"),
])
def test_conversions_and_formats(fmt, value, expected):
    assert f.format(fmt, v=value) == expected


@pytest.mark.parametrize("fmt, expected", [
    ("{v:replace('a', 'b')}", "1b2b3"),
    ("{v:replace('a','b').replace('b','B')}", "1B2B3"),
    ("{v:replace('[0-9]', '')}", "aa"),
    ("{v:replace('^[0-9]{{1}}', '')}", "a2a3"),  # braces must be doubled
    ("{v:split('a').get(1)}", "2"),
    ("{v:split('a').get(-1)}", "3"),
    ("{v:split('a', maxsplit=1).get(1)}", "2a3"),
])
def test_functions(fmt, expected):
    assert f.format(fmt, v="1a2a3") == expected


@pytest.mark.parametrize("fmt, expected", [
    (u"{v:replace('é', 'e')}", u"Amelie à"),
    (u"{v:replace('à', '2')}", u"Amélie 2"),
    (u"{v:split('é').get(1)}", u"lie à"),
    (u"{v:replace('\\xe9', 'e')}", u"Amelie à"),
])
def test_functions_with_accents(fmt, expected):
    assert f.format(fmt, v=u"Amélie à") == expected


@pytest.mark.parametrize("fmt", [
    "{v:unknown('a')}",  # not whitelisted
    "{v:replace(x, 'a')}",  # non-constant argument
    "{v:get(-'a')}",  # not a number
    "{v:get(~1)}",  # unsupported operation
    "{v:__class__()}",  # dunder access is not a whitelisted call
])
def test_unsupported_functions_raise_value_error(fmt):
    with pytest.raises(ValueError):
        f.format(fmt, v="abc")


def test_mutate_style_format_with_multiple_fields():
    assert f.format("magnet:?xt=urn:btih:{hash}&dn={title:q}", hash="abc", title="a b") == \
        "magnet:?xt=urn:btih:abc&dn=a%20b"


def test_sizeof_fmt():
    assert sizeof_fmt(999) == "999.00 B"
    assert sizeof_fmt(1000) == "1.00 kB"
    assert sizeof_fmt(1024, divisor=1024.0) == "1.00 kB"


def test_strip_accents():
    assert strip_accents(u"ção") == "cao"


def test_import_prints_nothing():
    # Kodi imports this module on every search
    assert subprocess.check_output([sys.executable, "-c", "import lib.formatter"], cwd=ROOT_PATH) == b""
