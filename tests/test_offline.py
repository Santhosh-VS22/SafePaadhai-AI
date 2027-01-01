"""Offline mode (PWA) tests: service worker, manifest, queue, serving.

These verify the offline contract without a browser: the service worker
only ever caches GETs, the manifest is installable, both builds wire
the offline module + queue, and the backend serves the PWA files with
correct content types. Simulated/demo data must stay labelled and
queued SOS/reports must never be claimed as sent before sync.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class TestServiceWorker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sw = read("sw.js")

    def test_versioned_caches_and_lifecycle(self):
        self.assertIn("CACHE_VERSION", self.sw)
        self.assertIn('addEventListener("install"', self.sw)
        self.assertIn('addEventListener("activate"', self.sw)
        self.assertIn("caches.delete", self.sw)  # old caches cleaned

    def test_fetch_handler_never_caches_mutations(self):
        self.assertIn('addEventListener("fetch"', self.sw)
        self.assertIn('request.method !== "GET"', self.sw)

    def test_precaches_app_shell(self):
        for asset in ("./index.html", "./OPEN-THIS-APP.html",
                      "./manifest.webmanifest", "./static/app.js",
                      "./static/offline.js"):
            self.assertIn(asset, self.sw)
        # One missing file must not block installation.
        self.assertIn("Promise.allSettled", self.sw)

    def test_navigation_and_api_fallbacks(self):
        self.assertIn('request.mode === "navigate"', self.sw)
        self.assertIn("/api/auth", self.sw)  # auth responses never cached


class TestManifest(unittest.TestCase):
    def test_manifest_valid_and_installable(self):
        manifest = json.loads(read("manifest.webmanifest"))
        self.assertEqual(manifest["name"].split(" —")[0], "SafePaadhai AI")
        self.assertEqual(manifest["short_name"], "SafePaadhai")
        self.assertTrue(manifest["start_url"])
        self.assertEqual(manifest["display"], "standalone")
        self.assertTrue(manifest["theme_color"])
        sizes = {icon["sizes"] for icon in manifest["icons"]}
        self.assertIn("192x192", sizes)
        self.assertIn("512x512", sizes)
        for icon in manifest["icons"]:
            self.assertTrue((ROOT / icon["src"]).is_file(), icon["src"])


class TestBuildWiring(unittest.TestCase):
    def test_standalone_references_manifest_and_offline_module(self):
        html = read("index.html")
        self.assertIn('rel="manifest"', html)
        self.assertIn('name="theme-color"', html)
        self.assertIn("SafeOffline", html)
        self.assertIn("safepaadhai_offline_queue_v1", html)
        self.assertEqual(html, read("OPEN-THIS-APP.html"))

    def test_static_build_references_manifest_and_offline_module(self):
        html = read("static/index.html")
        self.assertIn('rel="manifest"', html)
        self.assertIn('name="theme-color"', html)
        self.assertIn('src="offline.js"', html)

    def test_offline_module_contract(self):
        js = read("static/offline.js")
        # Inlined verbatim into the standalone build.
        self.assertIn(js.strip()[:200], read("index.html"))
        for marker in ("serviceWorker", "beforeinstallprompt",
                       '"online"', '"offline"', "You are offline",
                       "last saved data", "not live",
                       "will sync automatically", "saved on this device"):
            self.assertIn(marker, js)

    def test_full_stack_queues_sos_and_reports(self):
        app = read("static/app.js")
        self.assertIn('SafeOffline.enqueue("sos"', app)
        self.assertIn('SafeOffline.enqueue("report"', app)
        self.assertIn("err.offline", app)
        self.assertIn("syncItem", app)
        self.assertIn("not</b> been sent yet", app)

    def test_geo_map_offline_fallback_both_builds(self):
        for rel in ("index.html", "static/app.js"):
            self.assertIn("you are offline — map tiles unavailable", read(rel))


class TestBackendServing(unittest.TestCase):
    def test_server_serves_pwa_files(self):
        server = read("app/server.py")
        self.assertIn('"sw.js"', server)
        self.assertIn("application/manifest+json", server)
        self.assertIn('"Cache-Control", "no-cache"', server)
        self.assertIn("manifest-src 'self'", server)
        self.assertIn("worker-src 'self'", server)


if __name__ == "__main__":
    unittest.main()
