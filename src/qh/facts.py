"""Deterministic fact verification. The model proposes claims with a source URL and an exact quote; this module
re-fetches each URL itself and checks that the quote is really on the page. No model reads page text here, so a hallucinated
source or a paraphrased quote cannot pass and a poisoned page has no path to a model.

Limits that code cannot remove (a later LLM judge covers part of this): a quote on the page is not proof that the CLAIM is what
the page says. Matching is therefore strict about boundaries, numbers, units and negation."""
from __future__ import annotations

import hashlib
import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
import urllib.parse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Callable

MAX_BYTES = 2_000_000
TIMEOUT = 15            # per socket operation
DEADLINE = 30           # wall clock for one whole fetch (slow-drip servers)
MIN_QUOTE_CHARS = 25
MAX_REDIRECTS = 5
MAX_CLAIMS = 20
MAX_EVIDENCE = 4
TEXT_TYPES = ("text/html", "text/plain", "application/xhtml", "application/json", "text/markdown", "text/xml", "application/xml")
USER_AGENT = "qwen-pilot-verifier/0.1 (quote check)"


class FetchError(Exception):
    pass


# --------------------------------------------------------------------------------------------- SSRF guard
_EXTRA_BLOCKED = [ipaddress.ip_network(n) for n in ("192.88.99.0/24", "198.18.0.0/15", "100.64.0.0/10", "fec0::/10", "64:ff9b::/96", "2002::/16")]


def _is_public(ip_text: str) -> bool:
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address = ipaddress.ip_address(ip_text.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    # is_global also rejects carrier-grade NAT (100.64/10, used by overlay networks and cloud metadata), 192.0.0.0/24, site-local, etc.
    return ip.is_global and not ip.is_multicast and not any(ip in n for n in _EXTRA_BLOCKED if n.version == ip.version)


def resolve_public(url: str, allow_private: bool = False) -> tuple[urllib.parse.SplitResult, str]:
    """Validate the URL and return (parts, one vetted IP). The caller must connect to THAT ip (no second DNS lookup)."""
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise FetchError("blocked: malformed URL") from None
    if parts.scheme not in ("http", "https") or not host:
        raise FetchError("blocked: only http(s) URLs")
    if parts.username or parts.password:
        raise FetchError("blocked: credentials in URL")
    try:
        infos = socket.getaddrinfo(host, port or (443 if parts.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise FetchError("fetch failed: name does not resolve") from None
    ips = [str(i[4][0]) for i in infos]
    if not ips:
        raise FetchError("fetch failed: name does not resolve")
    if not allow_private and not all(_is_public(i) for i in ips):
        raise FetchError("blocked: address is not public")
    return parts, ips[0]


def check_url(url: str, allow_private: bool = False) -> tuple[str, list[str]]:
    parts, ip = resolve_public(url, allow_private)
    return parts.hostname or "", [ip]


class _Pinned(http.client.HTTPConnection):
    """Connect to the vetted IP, keep the original Host header (and SNI/cert name for https)."""
    def __init__(self, host, port, ip, tls, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip, self._tls = ip, tls

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        if self._tls:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.host)
        self.sock = sock


def _get_once(url: str, allow_private: bool) -> tuple[int, dict, bytes]:
    parts, ip = resolve_public(url, allow_private)
    tls = parts.scheme == "https"
    port = parts.port or (443 if tls else 80)
    conn = _Pinned(parts.hostname, port, ip, tls, TIMEOUT)
    path = (parts.path or "/") + (("?" + parts.query) if parts.query else "")
    deadline = time.monotonic() + DEADLINE
    try:
        conn.request("GET", path, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain,*/*;q=0.5",
                                           "Accept-Encoding": "identity", "Connection": "close"})
        resp = conn.getresponse()
        headers = {k.lower(): v for k, v in resp.getheaders()}
        if 300 <= resp.status < 400:
            return resp.status, headers, b""
        ctype = headers.get("content-type", "").split(";")[0].strip().lower()
        if resp.status != 200:
            raise FetchError(f"fetch failed: HTTP {resp.status}")
        if ctype and not ctype.startswith(TEXT_TYPES):
            raise FetchError(f"unsupported content type: {ctype}")
        chunks, size = [], 0
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise FetchError("fetch failed: too slow")
            if conn.sock is not None:
                conn.sock.settimeout(min(TIMEOUT, remaining))       # a server that drips bytes cannot outlast the deadline
            chunk = resp.read1(65536)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_BYTES:
                raise FetchError("page too large")
            chunks.append(chunk)
        return resp.status, headers, b"".join(chunks)
    except FetchError:
        raise
    except (OSError, http.client.HTTPException, ssl.SSLError, ValueError, UnicodeError) as e:
        raise FetchError(f"fetch failed: {type(e).__name__}") from None
    finally:
        conn.close()


def fetch(url: str, allow_private: bool = False) -> tuple[str, str]:
    """Return (content type, decoded text). Every redirect hop is re-validated and connects to its own vetted IP."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        status, headers, body = _get_once(current, allow_private)
        if 300 <= status < 400:
            loc = headers.get("location")
            if not loc:
                raise FetchError("fetch failed: redirect without location")
            current = urllib.parse.urljoin(current, loc)
            continue
        ctype = headers.get("content-type", "").split(";")[0].strip().lower()
        m = re.search(r"charset=([\w.-]+)", headers.get("content-type", ""), re.I)
        try:
            return ctype, body.decode(m.group(1) if m else "utf-8", errors="replace")
        except (LookupError, UnicodeError):
            return ctype, body.decode("utf-8", errors="replace")
    raise FetchError("too many redirects")


# --------------------------------------------------------------------------------------------- text matching
class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.depth += 1
        elif tag in ("br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth:
            self.depth -= 1
        elif tag in ("p", "div", "li", "tr", "td", "th"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.depth:
            self.parts.append(data)


_TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
                            "−": "-", " ": " ", "​": ""})


_MD_IMG_LINK = re.compile(r"!?\[((?:[^\[\]\n]|\[[^\[\]\n]{0,50}\]){0,300})\]\((?:[^()\n]|\([^()\n]{0,200}\)){0,600}\)")      # bounded; text excludes bare "[" (one nested [..] level allowed) so a run of "[" fails at once instead of rescanning 300 chars each
_FOOTNOTE = re.compile(r"\[\s*(?:\d{1,4}|[a-z]|citation needed|note \d+|nb \d+|clarification needed|when\?|who\?)\s*\]", re.I)


MAX_TEXT = 3_000_000


def strip_markdown(text: str) -> str:
    """The researcher's page reader returns Markdown (`3\\.3`, **bold**, [text](url "title")); a page's text has none of it."""
    text = text[:MAX_TEXT]
    text = re.sub(r"(?:\|[ \t]*:?-{3,}:?[ \t]*)+\|?", " ", text)     # Markdown table separator row "| --- | --- |"
    text = _MD_IMG_LINK.sub(r"\1", text)
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|<>~$&])", r"\1", text)
    text = re.sub(r"(\*\*|__)([^\n]{1,500}?)\1", r"\2", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)([^*\n]+?)(?<!\s)\*(?![\w*])", r"\1", text)
    return text.replace("`", "")


def normalize(text: str, markdown: bool = False) -> str:
    if markdown:
        text = strip_markdown(text)
    text = html.unescape(text).translate(_TRANSLATE).casefold()
    text = _FOOTNOTE.sub("", text)                         # footnote markers like [12] or [citation needed]
    # keep what carries meaning: digits, separators in numbers, comparison and negation characters
    text = re.sub(r"[^\w%$.,:;/@#+<>=?!'-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def page_text(ctype: str, body: str) -> str:
    if "html" in ctype or body.lstrip()[:200].lower().startswith(("<!doctype html", "<html")):
        p = _Text()
        try:
            p.feed(body)
        except Exception:  # malformed markup: fall back to a tag strip
            return normalize(re.sub(r"<[^>]+>", " ", body))
        return normalize("".join(p.parts))                 # inline tags add no space: "[" "11" "]" is one footnote marker
    return normalize(body, markdown="markdown" in ctype or ctype == "text/plain")


NEGATORS = {"not", "no", "never", "cannot", "without", "neither", "nor", "none", "nobody", "nothing", "hardly", "rarely", "fails", "failed"}
_NEG_CONTRACTION = re.compile(r"\w+n't$")
UNITS = (r"percent|thousand|million|billion|trillion|mbps|gbps|kbps|tbps|mph|kph|celsius|fahrenheit|km|kilomet(?:er|re)s?|miles?|kg|kilograms?|lbs?|pounds?|gb|mb|kb|tb|ghz|mhz|hz|ms|"
         r"usd|eur|gbp|dollars?|euros?")
SCALE = r"(?:%|\s?(?:" + UNITS + r")(?![a-z])|[kmbt]\b)?"       # a unit may be glued to the next cell ("14.50 EUR7.25")
_NUM = re.compile(r"(?<![\d.,])\d{1,40}(?:,\d{3})*(?:\.\d{1,40})*" + SCALE, re.I)
NUMBER_WORDS = {"two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
                "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
                "eighty", "ninety", "hundred", "thousand", "million", "billion", "trillion", "percent", "dozen", "half", "double", "triple",
                "zero", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "once", "twice",
                "hundreds", "thousands", "millions", "billions"}


def numbers(text: str) -> set[str]:
    """Numeric tokens with their scale/unit: '5 million' and '5 billion' are different tokens."""
    out = set()
    for m in _NUM.finditer(text):
        tok = re.sub(r"\s+", " ", m.group(0).replace(",", "")).strip().lower()
        tok = tok.replace(" %", "%").replace(" percent", "%").replace("percent", "%")
        tok = re.sub(r"(\d)\s*([kmbt])$", lambda mo: mo.group(1) + {"k": " thousand", "m": " million", "b": " billion", "t": " trillion"}[mo.group(2)], tok)
        tok = re.sub(r"\s*kilomet(?:er|re)s?$", " km", tok); tok = re.sub(r"\s*miles?$", " mile", tok)
        out.add(tok.rstrip("."))
    return out


def number_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w in NUMBER_WORDS}


def _is_negator(tok: str) -> bool:
    return tok in NEGATORS or bool(_NEG_CONTRACTION.match(tok))


def find_quote(quote: str, page: str) -> str:
    """Return 'ok', 'absent' or 'negation-context'. The match must start and end on a token boundary (so '1,5' does not match
    inside '1,500'), and a negator just before the match that is not part of the quote makes it unsafe."""
    q = normalize(quote, markdown=True)
    if len(q) < MIN_QUOTE_CHARS or sum(ch.isalnum() for ch in q) < 15:
        return "absent"
    start = 0
    verdict = "absent"
    for _ in range(300):                                   # bounds the degenerate case of a quote that occurs everywhere
        i = page.find(q, start)
        if i < 0:
            if verdict == "absent" and _find_ignoring_spaces(q, page):
                return "ok"
            return verdict
        j = i + len(q)
        before_ok = i == 0 or page[i - 1] == " "
        after_ok = j == len(page) or page[j] in " .,;:!?"
        if before_ok and after_ok:
            prev = []
            for t in reversed(page[max(0, i - 80):i].split()[-3:]):    # same sentence only, bounded (no quadratic split)
                if t[-1:] in ".?!":     # that token ended the previous sentence: nothing earlier counts
                    break
                prev.append(t)
            if any(_is_negator(t.strip(".,;:!?")) for t in prev):
                verdict = "negation-context"   # keep looking: another occurrence may be clean
            else:
                return "ok"
        start = i + 1
    return verdict


def _find_ignoring_spaces(q: str, page: str) -> bool:
    """Fallback for text whose cells or inline pieces lost their spacing (a page reader returns "Tide14.50 EUR"): equal after removing
    spaces, and still starting and ending on a word boundary of the real page text, so '1,5' cannot match inside '1,500'."""
    qn = q.replace(" ", "")
    idx = [i for i, ch in enumerate(page) if ch != " "]
    flat = "".join(page[i] for i in idx)
    start = 0
    for _ in range(300):
        k = flat.find(qn, start)
        if k < 0:
            return False
        i, j = idx[k], idx[k + len(qn) - 1] + 1
        if (i == 0 or page[i - 1] == " ") and (j == len(page) or page[j] in " .,;:!?") and numbers(q) == numbers(page[i:j]):
            prev = page[max(0, i - 80):i].split()[-3:]
            clean = True
            for t in reversed(prev):
                if t[-1:] in ".?!":
                    break
                if _is_negator(t.strip(".,;:!?")):
                    clean = False
            if clean:
                return True
        start = k + 1
    return False


def quote_on_page(quote: str, page: str) -> bool:
    return find_quote(quote, page) == "ok"


_IDENT = re.compile(r"(?:\b[A-Za-z]{1,12}-?|\b(?:version|release|model|edition|generation|rev|revision|v)\s?)(\d+(?:\.\d+)*)\b(?!\s?(?:%|" + UNITS + r"))", re.I)


def identifier_numbers(text: str) -> set[str]:
    """Digits that are part of a name or version in the user's question ('CR-12', 'GPT4', 'version 4.1', 'x86'): such a token may appear in a
    claim without being in the quote. A bare figure ('5 users', '2024') or one with a unit is NOT exempt."""
    return {m.group(1) for m in _IDENT.finditer(text) if not re.match(r"^(?:is|are|was|in|of|at|by|to|for|and|or|than|over|under|about)$", m.group(0).strip("- ").rstrip("0123456789. ").lower() or "")}


_URL_ID = re.compile(r"(?:^|/)(rfc|pep|bcp|cve)[-_]?(\d[\d-]{0,12})(?=$|[/.?#_-])", re.I)


def url_identifiers(urls: list[str], claim: str = "") -> set[str]:
    """Numbers of a standard document named by a source's URL (/rfc/rfc2324.html, /pep-0703/, /CVE-2024-1234). They count as support ONLY
    when the claim itself names that document ('RFC 2324 ...'), so a URL can never smuggle in a figure the claim did not already attribute
    to it. Only rfc/pep/bcp/cve at the start of a path segment; never a bare number, never issue/pr/iso-style prefixes."""
    out: set[str] = set()
    for u in urls:
        try:
            path = urllib.parse.urlsplit(u).path
        except ValueError:
            continue
        for m in _URL_ID.finditer(path):
            prefix, num = m.group(1).lower(), m.group(2).strip("-")
            parts = [x for x in num.split("-") if x]
            if not parts:
                continue
            joined = r"[-\s]".join(re.escape(x) for x in parts)                       # "2024-1234" or "2024 1234"
            stripped = re.escape(parts[0].lstrip("0") or "0") if len(parts) == 1 else None   # rfc2324 / pep-0703 vs "PEP 703"
            if re.search(rf"\b{prefix}[-\s]?{joined}\b", claim, re.I) or (stripped and re.search(rf"\b{prefix}[-\s]?0*{stripped}\b", claim, re.I)):
                out |= {x.lstrip("0") or "0" for x in parts} | set(parts)
    return out


def claim_numbers_supported(claim: str, quotes: list[str], context: str = "", urls: list[str] | None = None) -> tuple[bool, set[str]]:
    """Every number (with its unit) and every spelled-out number word in the claim must occur in a verified quote, or in the question
    the user asked (`context`): a product name like 'CR-12' or 'version 4.1' comes from the user, not from the model's memory."""
    have_n: set[str] = set()
    have_w: set[str] = set()
    for q in quotes:
        q = _FOOTNOTE.sub("", strip_markdown(q))        # [2019] or [5] is a footnote/insertion, not support for a figure
        have_n |= numbers(q)
        have_w |= number_words(q)
    have_n |= identifier_numbers(context) | url_identifiers(urls or [], claim)
    missing = {n for n in numbers(claim) if n not in have_n} | {w for w in number_words(claim) if w not in have_w}
    return not missing, missing


# --------------------------------------------------------------------------------------------- ledger
@dataclass
class Evidence:
    url: str
    quote: str
    status: str = "pending"      # verified | quote-not-found | negation-context | quote-too-short | fetch-failed | blocked
    note: str = ""
    retrieved: str = ""
    sha256: str = ""


@dataclass
class Claim:
    claim: str
    evidence: list[Evidence] = field(default_factory=list)
    status: str = "pending"      # corroborated | verified | number-mismatch | not-supported | unverified
    note: str = ""

    def to_json(self) -> dict:
        return asdict(self)


def registered_domain(url: str) -> str:
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    bits = host.split(".")
    return ".".join(bits[-2:]) if len(bits) >= 2 else host


def clean_url(raw: str) -> str:
    """One-line http(s) URL without fragment, or '' (urlsplit silently drops newlines, which would let a URL smuggle text into a report)."""
    raw = raw.strip()
    if not raw or len(raw) > 2000 or any(ord(c) < 33 or ord(c) == 127 for c in raw):
        return ""
    try:
        parts = urllib.parse.urlsplit(raw)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    return parts._replace(fragment="").geturl()


def parse_claims(items: list) -> list[Claim]:
    claims: list[Claim] = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or not isinstance(it.get("claim"), str) or not it["claim"].strip():
            continue
        raw = it.get("evidence")
        ev = []
        for e in (raw if isinstance(raw, list) else [])[:MAX_EVIDENCE]:
            if isinstance(e, dict) and isinstance(e.get("url"), str) and isinstance(e.get("quote"), str):
                url = clean_url(e["url"])
                if url and len(e["quote"]) <= 1500:
                    ev.append(Evidence(url=url, quote=e["quote"].strip()))
        claims.append(Claim(claim=re.sub(r"\s+", " ", it["claim"]).strip()[:500], evidence=ev))
        if len(claims) >= MAX_CLAIMS:
            break
    return claims


def verify_claims(claims: list[Claim], allow_private: bool = False,
                  fetcher: Callable[[str], tuple[str, str]] | None = None, context: str = "") -> list[Claim]:
    cache: dict[str, tuple[str, str, str] | str] = {}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    for c in claims:
        verified_quotes: list[str] = []
        domains: set[str] = set()
        for e in c.evidence:
            e.retrieved = now
            if len(normalize(e.quote, markdown=True)) < MIN_QUOTE_CHARS or sum(ch.isalnum() for ch in e.quote) < 15:
                e.status, e.note = "quote-too-short", f"quote needs at least {MIN_QUOTE_CHARS} characters"
                continue
            if e.url not in cache:
                try:
                    ctype, body = (fetcher or (lambda u: fetch(u, allow_private)))(e.url)
                    cache[e.url] = (page_text(ctype, body), hashlib.sha256(body.encode("utf-8", "replace")).hexdigest()[:16], ctype)
                except FetchError as err:
                    cache[e.url] = str(err)
                except Exception as err:  # noqa: BLE001 - one bad page must never abort a run
                    cache[e.url] = f"fetch failed: {type(err).__name__}"
            got = cache[e.url]
            if isinstance(got, str):
                e.status, e.note = ("blocked" if got.startswith("blocked") else "fetch-failed"), got
                continue
            text, digest, _ = got
            e.sha256 = digest
            verdict = find_quote(e.quote, text)
            if verdict == "ok":
                e.status = "verified"
                verified_quotes.append(e.quote)
                domains.add(registered_domain(e.url))
            elif verdict == "negation-context":
                e.status, e.note = "negation-context", "a negation word precedes this quote on the page; quote the whole sentence"
            else:
                e.status, e.note = "quote-not-found", "the quote is not on the page"
        if not verified_quotes:
            c.status, c.note = "unverified", "no evidence verified"
            continue
        ok, missing = claim_numbers_supported(c.claim, verified_quotes, context, [e.url for e in c.evidence if e.status == "verified"])
        if not ok:
            c.status, c.note = "number-mismatch", "numbers/units not in any verified quote: " + ", ".join(sorted(missing))
        else:
            c.status = "corroborated" if len(domains) >= 2 else "verified"
    return claims


def usable(c: Claim) -> bool:
    return c.status in ("verified", "corroborated")


def to_jsonl(claims: list[Claim]) -> str:
    return "\n".join(json.dumps(c.to_json(), ensure_ascii=False) for c in claims) + ("\n" if claims else "")


def numbered_sources(claims: list[Claim]) -> list[tuple[int, str]]:
    urls: list[str] = []
    for c in claims:
        if usable(c):
            for e in c.evidence:
                if e.status == "verified" and e.url not in urls:
                    urls.append(e.url)
    return list(enumerate(urls, 1))
