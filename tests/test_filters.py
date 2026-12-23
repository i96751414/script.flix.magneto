import pytest

from lib.filters import AudioCodec, ReleaseType, Resolution, SceneTags, Unknown, VideoCodec


@pytest.mark.parametrize("title, name", [
    ("Movie.2008.1080p.BluRay.x264", "1080p"),
    ("Movie 2008 720p WEB-DL", "720p"),
    ("Movie.2008.2160p.HEVC", "4K"),
    ("Movie 4K", "4K"),
    ("Movie.1440p", "2K"),
    ("Movie DVDRip XviD", "480p"),
    ("Movie_480p_", "480p"),
    ("Movie TVRip", "240p"),
])
def test_resolution(title, name):
    assert Resolution.match(title).name == name


def test_resolution_highest_wins():
    # BluRay maps to 720p, but an explicit 1080p takes precedence
    assert Resolution.match("Movie 1080p BluRay").name == "1080p"


def test_resolution_factor_is_ordered():
    factors = [Resolution.match(t).factor for t in ("a 240p", "a 480p", "a 720p", "a 1080p", "a 1440p", "a 2160p")]
    assert factors == sorted(factors) == list(range(1, 7))


def test_unknown():
    assert Resolution.match("Some Movie") is Unknown
    assert Unknown.factor == 0


@pytest.mark.parametrize("filter_cls, title, name", [
    (ReleaseType, "Movie.2008.WEB-DL.1080p", "WebDL"),
    (ReleaseType, "Movie 2008 WEBRip", "WebDL"),
    (ReleaseType, "Movie 2008 HDCAM", "CAM"),
    (ReleaseType, "Movie 2008 BRRip", "BRRip"),
    (ReleaseType, "Movie 2008 DVDScr", "DVDScreener"),
    (SceneTags, "Movie.2008.PROPER.1080p", "Proper"),
    (VideoCodec, "Movie x265", "H.265"),
    (VideoCodec, "Movie h264", "H.264"),
    (VideoCodec, "Movie.2008.1080p.WEB-DL.DDP5.1.H.264-GROUP", "H.264"),
    (VideoCodec, "Movie 2008 1080p WEB-DL DDP5 1 H 264-GROUP", "H.264"),
    (VideoCodec, "Movie.2008.2160p.WEB-DL.H.265-GROUP", "H.265"),
    (VideoCodec, "Movie_2008_1080p_WEB-DL_H_264_GROUP", "H.264"),
    (VideoCodec, "Movie 264", Unknown.name),
    (AudioCodec, "Movie DTS-HD MA 5.1", "DTS HD MA"),
    (AudioCodec, "Movie AAC", "AAC"),
])
def test_other_filters(filter_cls, title, name):
    assert filter_cls.match(title).name == name
