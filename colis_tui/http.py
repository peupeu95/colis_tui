from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


class HttpError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class HttpClient:
    def __init__(self, timeout: float = 15.0, user_agent: str = DEFAULT_UA):
        self.timeout = timeout
        self.user_agent = user_agent
        self._jar = CookieJar()
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._jar))

    def _open(self, url: str, data: bytes | None, headers: dict[str, str]) -> str:
        req = urllib.request.Request(url, data=data, headers=headers)
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                return resp.read().decode(charset, "replace")
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read()[:400].decode("utf-8", "replace")
            except Exception:
                pass
            raise HttpError(f"HTTP {exc.code} pour {url} {body}".strip(), status=exc.code) from exc
        except urllib.error.URLError as exc:
            raise HttpError(f"connexion impossible ({exc.reason}) pour {url}") from exc
        except TimeoutError as exc:
            raise HttpError(f"délai dépassé pour {url}") from exc

    def get(self, url: str, headers: dict[str, str] | None = None) -> str:
        hdrs = {"User-Agent": self.user_agent, "Accept": "text/html,application/xhtml+xml,application/json,*/*"}
        if headers:
            hdrs.update(headers)
        return self._open(url, None, hdrs)

    def post_form(self, url: str, fields: dict[str, str], headers: dict[str, str] | None = None) -> str:
        hdrs = {
            "User-Agent": self.user_agent,
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "text/html,application/xhtml+xml,*/*",
            "Referer": url,
        }
        if headers:
            hdrs.update(headers)
        data = urllib.parse.urlencode(fields).encode("utf-8")
        return self._open(url, data, hdrs)

    def post_text(self, url: str, body: str, headers: dict[str, str] | None = None) -> str:
        hdrs = {
            "User-Agent": self.user_agent,
            "Content-Type": "text/plain; charset=utf-8",
            "Accept": "application/json",
        }
        if headers:
            hdrs.update(headers)
        return self._open(url, body.encode("utf-8"), hdrs)
