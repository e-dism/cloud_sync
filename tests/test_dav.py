import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sync.dav import WebDavClient

PROPFIND_XML = b"""<?xml version="1.0" encoding="utf-8"?>
<d:multistatus xmlns:d="DAV:">
  <d:response>
    <d:href>/remote.php/dav/files/alice/sync/</d:href>
    <d:propstat><d:prop>
      <d:getetag></d:getetag>
      <d:resourcetype><d:collection/></d:resourcetype>
    </d:prop></d:propstat>
  </d:response>
  <d:response>
    <d:href>/remote.php/dav/files/alice/sync/notes.txt</d:href>
    <d:propstat><d:prop>
      <d:getetag>"abc123"</d:getetag>
      <d:getcontentlength>42</d:getcontentlength>
      <d:resourcetype/>
    </d:prop></d:propstat>
  </d:response>
  <d:response>
    <d:href>/remote.php/dav/files/alice/sync/sub%20dir/</d:href>
    <d:propstat><d:prop>
      <d:getetag></d:getetag>
      <d:resourcetype><d:collection/></d:resourcetype>
    </d:prop></d:propstat>
  </d:response>
</d:multistatus>
"""


class FakeResponse:
    def __init__(self, content, status_code=207):
        self.content = content
        self.status_code = status_code

    def raise_for_status(self):
        pass


class FakeSession:
    def __init__(self):
        self.requests = []

    def request(self, method, url, **kwargs):
        self.requests.append((method, url, kwargs))
        return FakeResponse(PROPFIND_XML)


class DavParsingTest(unittest.TestCase):
    def test_list_dir_parses_response(self):
        client = WebDavClient("https://cloud.example.com", "alice", "secret",
                              remote_root="sync")
        client.session = FakeSession()
        items = client.list_dir("")
        by_path = {i.path: i for i in items}
        self.assertIn("notes.txt", by_path)
        self.assertEqual(by_path["notes.txt"].etag, "abc123")
        self.assertEqual(by_path["notes.txt"].size, 42)
        self.assertFalse(by_path["notes.txt"].is_dir)
        self.assertIn("sub dir", by_path)
        self.assertTrue(by_path["sub dir"].is_dir)
        method, url, kwargs = client.session.requests[0]
        self.assertEqual(method, "PROPFIND")
        self.assertEqual(kwargs["headers"]["Depth"], "1")
        self.assertTrue(url.endswith("/remote.php/dav/files/alice/sync"))

    def test_url_quoting(self):
        client = WebDavClient("https://cloud.example.com/", "alice", "secret")
        self.assertEqual(
            client._url("sub dir/omens.txt"),
            "https://cloud.example.com/remote.php/dav/files/alice/sub%20dir/omens.txt",
        )


if __name__ == "__main__":
    unittest.main()
