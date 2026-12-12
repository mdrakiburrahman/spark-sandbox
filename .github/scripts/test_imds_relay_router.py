import contextlib
import io
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

import imds_relay_router as router


@contextlib.contextmanager
def serve(handler):
    with HTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


class RelayTests(unittest.TestCase):
    def test_signed_query_and_encoded_request_parameters(self):
        query = "sb-hc-token=SharedAccessSignature%20sr%3Da%252Fb%26sig%3Dx%2BY%3D&x=&x=1"
        for path in ("/relay", "/relay/token/"):
            with patch.object(router, "RELAY_TEMPORARY_SAS_URL", f"https://example.invalid{path}?{query}"):
                req = router._relay_request("https://storage.azure.com/", "a+b")
            self.assertEqual(req.full_url, f"https://example.invalid/relay/token?{query}&resource=https%3A%2F%2Fstorage.azure.com%2F&client_id=a%2Bb")
            self.assertEqual(req.header_items(), [])

    def test_legacy_is_explicit_and_never_used_for_actions_or_invalid_sas(self):
        with patch.multiple(router, RELAY_TEMPORARY_SAS_URL="", RELAY_URL="https://example.invalid/token", RELAY_SENDER_KEY="test-key"):
            with patch.dict("os.environ", GITHUB_ACTIONS="false"):
                req = router._relay_request("storage", None)
                self.assertTrue(req.get_header("Servicebusauthorization").startswith("SharedAccessSignature "))
                with patch.object(router, "RELAY_TEMPORARY_SAS_URL", "https://example.invalid/no-signature"):
                    with self.assertRaises(ValueError):
                        router._relay_request("storage", None)
            with patch.dict("os.environ", GITHUB_ACTIONS="true"):
                with self.assertRaises(ValueError):
                    router._relay_request("storage", None)

    def test_redirect_is_never_followed_or_echoed(self):
        paths = []

        class Redirect(BaseHTTPRequestHandler):
            def do_GET(self):
                paths.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/elsewhere?test-secret")
                self.end_headers()
                self.wfile.write(b"test-secret")

            def log_message(self, *args):
                pass

        with serve(Redirect) as relay, serve(router.Handler) as local, \
                patch.object(router, "_relay_request", return_value=urllib.request.Request(relay + "/signed?test-secret")), \
                patch.object(router, "IDENTITY_HEADER_VALUE", "test-header"), contextlib.redirect_stdout(io.StringIO()) as logs:
            req = urllib.request.Request(local + "/token?resource=test-secret", headers={"X-IDENTITY-HEADER": "test-header"})
            with self.assertRaises(urllib.error.HTTPError) as failed:
                router._RELAY.open(req, timeout=2)
            with failed.exception as resp:
                self.assertEqual(resp.code, 502)
                self.assertNotIn(b"test-secret", resp.read())
        self.assertEqual(paths, ["/signed?test-secret"])
        self.assertNotIn("test-secret", logs.getvalue())
