import posixpath
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import quote, unquote

import requests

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


class WebDavClient:
    """Minimal WebDAV client for the Nextcloud files endpoint."""

    def __init__(self, server_url, username, password, remote_root="", timeout=30):
        self.username = username
        self.session = requests.Session()
        self.session.auth = (username, password)
        self.timeout = timeout
        base = server_url.rstrip("/")
        self.url_base = f"{base}/remote.php/dav/files/{quote(username)}"
        self.remote_root = remote_root.strip("/")
        self.href_prefix = f"/remote.php/dav/files/{quote(username)}/"
        if self.remote_root:
            self.href_prefix += self.remote_root + "/"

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
        resp = self.session.request(
            "PROPFIND", self._url(path),
            data=PROPFIND_BODY.encode("utf-8"),
            headers={"Depth": "1", "Content-Type": "application/xml; charset=utf-8"},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        items = []
        root = ET.fromstring(resp.content)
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
            items.append(RemoteItem(
                path=rel,
                etag=(etag_el.text or "").strip('"') if etag_el is not None and etag_el.text else "",
                size=int(size_el.text) if size_el is not None and size_el.text and not is_dir else 0,
                mtime=0.0,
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
        resp = self.session.get(self._url(path), timeout=self.timeout)
        resp.raise_for_status()
        return resp.content

    def upload(self, path, data):
        resp = self.session.put(self._url(path), data=data, timeout=self.timeout)
        resp.raise_for_status()

    def delete(self, path):
        resp = self.session.delete(self._url(path), timeout=self.timeout)
        if resp.status_code not in (200, 204, 404):
            resp.raise_for_status()

    def makedirs(self, path):
        segments = [s for s in path.strip("/").split("/") if s]
        current = ""
        for seg in segments:
            current = posixpath.join(current, seg) if current else seg
            resp = self.session.request("MKCOL", self._url(current), timeout=self.timeout)
            if resp.status_code not in (201, 405, 301):
                resp.raise_for_status()
