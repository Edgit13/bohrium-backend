import html
import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser


SEARCH_ENDPOINT = "https://www.bing.com/search"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

REQUEST_TIMEOUT = 15
MAX_URL_LENGTH = 2048
MAX_RESPONSE_BYTES = 1_000_000
MAX_FETCH_CHARS = 20_000
DEFAULT_FETCH_CHARS = 6_000
MAX_QUERY_LENGTH = 300
DEFAULT_SEARCH_LIMIT = 5
MAX_SEARCH_LIMIT = 10

ALLOWED_CONTENT_TYPES = {
    "text/html",
    "application/xhtml+xml",
    "text/plain",
    "application/json",
    "application/xml",
    "text/xml",
    "text/markdown",
    "text/csv",
}

HTML_CONTENT_TYPES = {"text/html", "application/xhtml+xml"}

BLOCKED_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".home.arpa",
    ".lan",
)


def _ensure_public_ip(address):
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError as error:
        raise ValueError("Некоректна IP-адреса хоста.") from error

    if (
        not ip.is_global
        or ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        raise ValueError(
            "Доступ до локальних, приватних і службових адрес заборонений."
        )


def validate_public_url(url):
    """Validate URL and ensure every resolved address is publicly routable."""

    if not isinstance(url, str) or not url.strip():
        raise ValueError("Некоректний URL.")

    url = url.strip()

    if len(url) > MAX_URL_LENGTH:
        raise ValueError("URL перевищує ліміт довжини.")

    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError as error:
        raise ValueError("Некоректний URL.") from error

    scheme = parsed.scheme.lower()

    if scheme not in ("http", "https"):
        raise ValueError("Дозволені лише http та https URL.")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError(
            "URL з логіном або паролем заборонений."
        )

    host = parsed.hostname

    if not host:
        raise ValueError("URL без хоста.")

    host = host.rstrip(".").lower()

    if host == "localhost" or host.endswith(BLOCKED_HOST_SUFFIXES):
        raise ValueError("Доступ до локальних адрес заборонений.")

    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError as error:
        raise ValueError("Некоректне ім'я хоста.") from error

    try:
        port = parsed.port
    except ValueError as error:
        raise ValueError("Некоректний порт URL.") from error

    default_port = 443 if scheme == "https" else 80

    if port is None:
        port = default_port
    elif port != default_port:
        raise ValueError(
            "Дозволені лише стандартні порти 80 та 443."
        )

    try:
        ipaddress.ip_address(ascii_host)
        is_ip = True
    except ValueError:
        is_ip = False

    if is_ip:
        _ensure_public_ip(ascii_host)
    else:
        if not re.fullmatch(r"[a-z0-9.-]+", ascii_host):
            raise ValueError("Некоректне ім'я хоста.")

        try:
            infos = socket.getaddrinfo(
                ascii_host,
                port,
                type=socket.SOCK_STREAM,
            )
        except socket.gaierror as error:
            raise ValueError(
                f"Не вдалося розпізнати хост: {host}"
            ) from error

        if not infos:
            raise ValueError(f"Не вдалося розпізнати хост: {host}")

        for info in infos:
            _ensure_public_ip(info[4][0])

    netloc = ascii_host

    if parsed.port is not None and parsed.port != default_port:
        netloc = f"{ascii_host}:{port}"

    path = parsed.path or "/"

    return urllib.parse.urlunsplit(
        (scheme, netloc, path, parsed.query, "")
    )


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    max_redirections = 3
    max_repeats = 2

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        validate_public_url(target)
        return super().redirect_request(
            req,
            fp,
            code,
            msg,
            headers,
            target,
        )


class _PageTextParser(HTMLParser):
    BLOCK_TAGS = {
        "article",
        "blockquote",
        "br",
        "div",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "li",
        "main",
        "nav",
        "p",
        "pre",
        "section",
        "table",
        "tr",
    }
    SKIP_TAGS = {"script", "style", "noscript", "svg", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts = []
        self.text_parts = []
        self._in_title = False
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()

        if tag == "title":
            self._in_title = True
        elif tag in self.SKIP_TAGS:
            self._skip_depth += 1
        elif self._skip_depth == 0 and tag in self.BLOCK_TAGS:
            self.text_parts.append("\n")

    def handle_endtag(self, tag):
        tag = tag.lower()

        if tag == "title":
            self._in_title = False
        elif tag in self.SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
        elif self._skip_depth == 0 and tag in self.BLOCK_TAGS:
            self.text_parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title_parts.append(data)
        elif self._skip_depth == 0:
            self.text_parts.append(data)


def _collapse_whitespace(value):
    return " ".join(value.split())


def extract_page_text(html_text):
    parser = _PageTextParser()

    try:
        parser.feed(html_text)
        parser.close()
    except Exception:
        pass

    title = _collapse_whitespace("".join(parser.title_parts))

    lines = []
    for line in "".join(parser.text_parts).splitlines():
        cleaned = re.sub(r"[ \t\r\f\v]+", " ", line).strip()
        if cleaned:
            lines.append(cleaned)

    content = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))

    return title, content


def clean_fragment(value):
    without_tags = re.sub(r"<[^>]+>", " ", value or "")
    return _collapse_whitespace(html.unescape(without_tags))


def parse_bing_rss(xml_text, limit=DEFAULT_SEARCH_LIMIT):
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as error:
        raise RuntimeError(
            f"Не вдалося розібрати результати пошуку: {error}"
        ) from error

    results = []

    for item in root.findall(".//channel/item"):
        title = clean_fragment(item.findtext("title", default=""))
        link = (item.findtext("link", default="") or "").strip()
        snippet = clean_fragment(item.findtext("description", default=""))

        if not title or not link:
            continue

        parsed = urllib.parse.urlsplit(link)

        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue

        results.append({
            "title": title,
            "url": link,
            "snippet": snippet,
        })

        if len(results) >= limit:
            break

    return results


class InternetTool:
    """Web search and safe public webpage reader."""

    def _headers(self):
        return {
            "User-Agent": USER_AGENT,
            "Accept": (
                "text/html, application/xhtml+xml, application/xml;q=0.9, "
                "text/plain;q=0.8, application/json;q=0.7"
            ),
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "identity",
        }

    def _fetch_text(self, url, allowed_types):
        validate_public_url(url)

        opener = urllib.request.build_opener(_SafeRedirectHandler())
        request = urllib.request.Request(url, headers=self._headers())

        try:
            with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
                final_url = response.geturl()
                validate_public_url(final_url)

                status = getattr(response, "status", 200)

                if not 200 <= status < 300:
                    raise RuntimeError(
                        f"Сервер повернув HTTP {status}."
                    )

                content_type = response.headers.get_content_type()
                charset = (
                    response.headers.get_content_charset()
                    or "utf-8"
                )

                if content_type not in allowed_types:
                    raise ValueError(
                        "Непідтримуваний тип вмісту: "
                        f"{content_type or 'невідомий'}."
                    )

                data = response.read(MAX_RESPONSE_BYTES + 1)

        except urllib.error.HTTPError as error:
            raise RuntimeError(
                f"Сервер повернув HTTP {error.code}."
            ) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise RuntimeError(
                f"Не вдалося завантажити сторінку: {error}"
            ) from error

        truncated = len(data) > MAX_RESPONSE_BYTES

        if truncated:
            data = data[:MAX_RESPONSE_BYTES]

        try:
            text = data.decode(charset, errors="replace")
        except LookupError:
            text = data.decode("utf-8", errors="replace")

        return final_url, content_type, text, truncated

    def search(self, query, limit=DEFAULT_SEARCH_LIMIT):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Не вказано пошуковий запит.")

        query = _collapse_whitespace(query)

        if len(query) > MAX_QUERY_LENGTH:
            raise ValueError(
                f"Пошуковий запит перевищує ліміт "
                f"{MAX_QUERY_LENGTH} символів."
            )

        try:
            limit = int(limit)
        except (TypeError, ValueError) as error:
            raise ValueError(
                "Параметр limit має бути цілим числом."
            ) from error

        limit = max(1, min(limit, MAX_SEARCH_LIMIT))

        params = urllib.parse.urlencode({
            "q": query,
            "format": "rss",
            "count": limit,
        })
        url = f"{SEARCH_ENDPOINT}?{params}"

        _, _, xml_text, _ = self._fetch_text(
            url,
            ALLOWED_CONTENT_TYPES,
        )

        results = parse_bing_rss(xml_text, limit=limit)

        return {
            "success": True,
            "query": query,
            "results": results,
        }

    def fetch_url(self, url, max_chars=DEFAULT_FETCH_CHARS):
        if not isinstance(url, str) or not url.strip():
            raise ValueError("Не вказано URL сторінки.")

        try:
            max_chars = int(max_chars)
        except (TypeError, ValueError) as error:
            raise ValueError(
                "Параметр max_chars має бути цілим числом."
            ) from error

        max_chars = max(500, min(max_chars, MAX_FETCH_CHARS))

        final_url, content_type, text, truncated = self._fetch_text(
            url,
            ALLOWED_CONTENT_TYPES,
        )

        if content_type in HTML_CONTENT_TYPES:
            title, content = extract_page_text(text)
        else:
            title = ""
            content = text.strip()

        if len(content) > max_chars:
            content = content[:max_chars]
            truncated = True

        return {
            "success": True,
            "url": final_url,
            "title": title,
            "content_type": content_type,
            "content": content,
            "truncated": truncated,
        }
