"""Shared test helpers.

Tests are fully offline: HTTP goes through FakeSession and the Kodi/Flix modules that
lib/provider.py imports are replaced by light stubs, so everything runs with plain pytest.
"""
import os
import sys
import types

ROOT_PATH = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if ROOT_PATH not in sys.path:
    sys.path.insert(0, ROOT_PATH)

# Settings read by lib/provider.py through flix.kodi. Tests may change these values, but note that
# lib.provider.include_result caches boolean settings for the lifetime of the process.
KODI_SETTINGS = {"enable_bg_dialog": False, "scraper_timeout": 10, "thread_number": 4}


def _install_kodi_stubs():
    if "flix" in sys.modules:
        return

    class ProviderResult(object):
        def __init__(self, label, label2="", icon=None, url=None):
            self.label = label
            self.label2 = label2
            self.icon = icon
            self.url = url

    class Provider(object):
        def register(self):
            pass

    class DialogProgressBG(object):
        def create(self, *args, **kwargs):
            pass

        def update(self, *args, **kwargs):
            pass

        def close(self):
            pass

    kodi = types.ModuleType("flix.kodi")
    kodi.ADDON_PATH = ROOT_PATH
    kodi.ADDON_NAME = "Magneto"
    kodi.get_boolean_setting = lambda key: KODI_SETTINGS.get(key, False)
    kodi.get_int_setting = lambda key: KODI_SETTINGS[key]
    kodi.translate = lambda string_id: str(string_id)
    kodi.set_logger = lambda *args, **kwargs: None

    provider = types.ModuleType("flix.provider")
    provider.Provider = Provider
    provider.ProviderResult = ProviderResult

    flix = types.ModuleType("flix")
    flix.kodi = kodi
    flix.provider = provider

    xbmcgui = types.ModuleType("xbmcgui")
    xbmcgui.DialogProgressBG = DialogProgressBG

    sys.modules.update({"flix": flix, "flix.kodi": kodi, "flix.provider": provider, "xbmcgui": xbmcgui})


_install_kodi_stubs()


class FakeResponse(object):
    def __init__(self, url, content, status_code=200):
        self.url = url
        self.content = content.encode("utf-8") if isinstance(content, str) else content
        self.status_code = status_code
        self.headers = {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise IOError("HTTP {} for {}".format(self.status_code, self.url))

    def close(self):
        pass


class FakeSession(object):
    """Serves canned pages: ``pages`` maps absolute url -> content (str/bytes) or FakeResponse."""

    def __init__(self, pages=None):
        self.pages = dict(pages or {})
        self.requested = []
        self.timeouts = []

    def get(self, url, timeout=None):
        self.requested.append(url)
        self.timeouts.append(timeout)
        page = self.pages.get(url)
        if page is None:
            return FakeResponse(url, "", status_code=404)
        if isinstance(page, FakeResponse):
            return page
        return FakeResponse(url, page)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


def magnet(n):
    """Returns a valid magnet whose info hash is derived from ``n``."""
    return "magnet:?xt=urn:btih:{:040x}&dn=item{}".format(n, n)
