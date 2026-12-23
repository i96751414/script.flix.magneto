import pytest

from lib.utils import CachedCall, InvalidMagnet, Magnet, Title

HASH = "0123456789abcdef0123456789abcdef01234567"


def test_magnet_sha1_hash_is_lowercased():
    m = Magnet.from_string("magnet:?xt=urn:btih:{}&dn=name&tr=a&tr=b".format(HASH.upper()))
    assert m.info_hash == HASH


@pytest.mark.parametrize("base32_hash", ["AERUKZ4JVPG66AJDIVTYTK6N54ASGRLH", "aerukz4jvpg66ajdivtytk6n54asgrlh"])
def test_magnet_base32_hash(base32_hash):
    assert Magnet.from_string("magnet:?xt=urn:btih:" + base32_hash).info_hash == HASH


@pytest.mark.parametrize("uri", [
    "",
    "http://[bad",  # urlparse raises ValueError
    "http://example.com",
    "magnet:?dn=no-xt",
    "magnet:?xt=urn:btih:{0}&xt=urn:btih:{0}".format(HASH),
    "magnet:?xt=urn:btih:tooshort",
    "magnet:?xt=urn:btmh:1220" + "a" * 64,  # v2 hashes are not supported
    "magnet:?xt=urn:btih:{0}&dn=a&dn=b".format(HASH),
])
def test_invalid_magnets(uri):
    with pytest.raises(InvalidMagnet):
        Magnet.from_string(uri)


def test_unknown_parameters():
    uri = "magnet:?xt=urn:btih:{}&foo=bar".format(HASH)
    assert Magnet.from_string(uri).info_hash == HASH
    with pytest.raises(InvalidMagnet):
        Magnet.from_string(uri, ignore_unknown=False)


def test_title_alternative_titles():
    t = Title("Original", {"pt": "Portugues", "auto": "Original"})
    assert t == "Original"
    assert t.pt == "Portugues"
    assert t.us == "Original"
    assert "{title.pt} {title.xx}".format(title=t) == "Portugues Original"


def test_cached_call():
    calls = []
    cached = CachedCall(lambda key: calls.append(key) or key.upper())
    assert cached("a") == "A"
    assert cached("a") == "A"
    assert calls == ["a"]
