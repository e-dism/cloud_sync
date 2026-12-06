import base64
import email.utils
import posixpath
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import quote, unquote

DAV_NS = "{DAV:}"

PROPFIND_BODY = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:">
  <d:prop>
    <d:getetag/>
    <d:getcontentlength/>
    <d:getlastmodified/>
    <d:resourcetype/>
  </d:prop>
</d:propfind>
"""


@dataclass
class RemoteItem:
    path: str
    etag: str
    size: int
    mtime: float
    is_dir: bool


class WebDavError(Exception):
    def __init__(self, method, url, status, body=b""):
        super().__init__(f"{method} {url} -> HTTP {status}")
        self.method = method
        self.url = url
        self.status = status
        self.body = body


class WebDavClient:
    """Minimal WebDAV client for the Nextcloud files endpoint (stdlib only)."""

    def __init__(self, server_url, username, password, remote_root="", timeout=30):
        self.username = username
        self.timeout = timeout
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        self.auth_header = f"Basic {token}"
        base = server_url.rstrip("/")
        self.url_base = f"{base}/remote.php/dav/files/{quote(username)}"
        self.remote_root = remote_root.strip("/")
        self.href_prefix = f"/remote.php/dav/files/{quote(username)}/"
        if self.remote_root:
            self.href_prefix += self.remote_root + "/"

    def _request(self, method, url, data=None, headers=None):
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", self.auth_header)
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def _check(self, method, url, status, body, expected):
        if status not in expected:
            raise WebDavError(method, url, status, body)

    def _url(self, path):
        path = path.strip("/")
        full = f"{self.url_base}/{self.remote_root}" if self.remote_root else self.url_base
        if path:
            full += "/" + "/".join(quote(seg) for seg in path.split("/"))
        return full

    def _rel(self, href):
        href = unquote(href)
        if href.startswith(self.href_prefix):
            return href[len(self.href_prefix):].strip("/")
        if href.rstrip("/") == self.href_prefix.rstrip("/"):
            return ""
        raise ValueError(f"Unexpected href in PROPFIND response: {href}")

    def list_dir(self, path=""):
        url = self._url(path)
        status, body = self._request(
            "PROPFIND", url, data=PROPFIND_BODY.encode("utf-8"),
            headers={"Depth": "1", "Content-Type": "application/xml; charset=utf-8"},
        )
        self._check("PROPFIND", url, status, body, (207,))
        items = []
        root = ET.fromstring(body)
        for response in root.findall(f"{DAV_NS}response"):
            href_el = response.find(f"{DAV_NS}href")
            if href_el is None or not href_el.text:
                continue
            rel = self._rel(href_el.text)
            if rel == path.strip("/"):
                continue
            prop = response.find(f"{DAV_NS}propstat/{DAV_NS}prop")
            if prop is None:
                continue
            etag_el = prop.find(f"{DAV_NS}getetag")
            size_el = prop.find(f"{DAV_NS}getcontentlength")
            mtime_el = prop.find(f"{DAV_NS}getlastmodified")
            rt_el = prop.find(f"{DAV_NS}resourcetype")
            is_dir = rt_el is not None and rt_el.find(f"{DAV_NS}collection") is not None
            mtime = 0.0
            if mtime_el is not None and mtime_el.text:
                try:
                    mtime = email.utils.parsedate_to_datetime(mtime_el.text).timestamp()
                except (TypeError, ValueError):
                    mtime = 0.0
            items.append(RemoteItem(
                path=rel,
                etag=(etag_el.text or "").strip('"') if etag_el is not None and etag_el.text else "",
                size=int(size_el.text) if size_el is not None and size_el.text and not is_dir else 0,
                mtime=mtime,
                is_dir=is_dir,
            ))
        return items

    def list_tree(self):
        result = {}

        def walk(path):
            for item in self.list_dir(path):
                result[item.path] = item
                if item.is_dir:
                    walk(item.path)

        walk("")
        return result

    def download(self, path):
        url = self._url(path)
        status, body = self._request("GET", url)
        self._check("GET", url, status, body, (200,))
        return body

    def upload(self, path, data):
        url = self._url(path)
        status, body = self._request("PUT", url, data=data)
        self._check("PUT", url, status, body, (200, 201, 204))

    def delete(self, path):
        url = self._url(path)
        status, body = self._request("DELETE", url)
        self._check("DELETE", url, status, body, (200, 204, 404))

    def makedirs(self, path):
        segments = [s for s in path.strip("/").split("/") if s]
        current = ""
        for seg in segments:
            current = posixpath.join(current, seg) if current else seg
            url = self._url(current)
            status, body = self._request("MKCOL", url)
            self._check("MKCOL", url, status, body, (201, 405, 301))
