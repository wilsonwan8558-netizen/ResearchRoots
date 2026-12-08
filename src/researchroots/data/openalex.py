"""Small read-only OpenAlex client with replayable, credential-free response cache."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://api.openalex.org/works"
SELECT = "id,doi,title,authorships,publication_date,cited_by_count,abstract_inverted_index,referenced_works,counts_by_year,updated_date"


class RetrievalError(RuntimeError):
    pass


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


class OpenAlexClient:
    def __init__(self, cache_dir, offline=False, refresh=False, api_key=None,
                 retries=3, timeout=30, max_requests=20, interval=1.0,
                 opener=urlopen, sleep=time.sleep, search_scope="title_abstract", match="phrase"):
        if offline and refresh:
            raise ValueError("offline and refresh are mutually exclusive")
        self.cache_dir = Path(cache_dir)
        self.offline, self.refresh = offline, refresh
        self.api_key = api_key if api_key is not None else os.getenv("OPENALEX_API_KEY", "")
        self.retries, self.timeout = retries, timeout
        self.max_requests, self.interval = max_requests, interval
        self.opener, self.sleep = opener, sleep
        self.requests = self.cache_hits = 0
        self.provenance = []
        self.search_scope, self.match = search_scope, match

    def cache_path(self, params):
        url = API + "?" + urlencode(sorted(params.items()))
        return self.cache_dir / (hashlib.sha256(url.encode()).hexdigest()+".json")

    def fetch(self, params):
        url = API + "?" + urlencode(sorted(params.items()))
        path = self.cache_path(params)
        if path.exists() and not self.refresh:
            entry = json.loads(path.read_text(encoding="utf-8"))
            canonical = json.dumps(entry["response"], sort_keys=True, ensure_ascii=False).encode()
            if entry.get("url") != url or entry.get("response_sha256") != hashlib.sha256(canonical).hexdigest():
                raise RetrievalError("cache failed integrity check; refresh online")
            self.cache_hits += 1
            self.provenance.append({k: v for k, v in entry.items() if k != "response"} | {"cache_hit": True, "cache_file":path.name})
            return entry["response"]
        if self.offline:
            raise RetrievalError(f"offline cache miss: {path.name}; run same query/config online first")
        headers = {"User-Agent": "ResearchRoots/0.1 (academic discovery student MVP)"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        for attempt in range(self.retries + 1):
            if self.requests >= self.max_requests:
                raise RetrievalError("network request budget reached; no additional calls made")
            self.sleep(self.interval)
            self.requests += 1
            try:
                with self.opener(Request(url, headers=headers), timeout=self.timeout) as response:
                    body = json.load(response)
                    if not isinstance(body.get("results"), list):
                        raise RetrievalError("OpenAlex response lacks a results list")
                    entry = {"url":url, "fetched_at":datetime.now(timezone.utc).isoformat(),
                             "cursor_access":bool(self.api_key),
                             "source_timed_out":bool(body.get("meta",{}).get("timed_out",False)),
                             "response_sha256":hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
                             "response":body}
                    atomic_json(path, entry)
                    self.provenance.append({k:v for k,v in entry.items() if k != "response"} | {"cache_hit":False,"cache_file":path.name})
                    return body
            except HTTPError as exc:
                exc.close()
                if exc.code not in (429, 500, 502, 503, 504) or attempt == self.retries:
                    raise RetrievalError(f"OpenAlex HTTP {exc.code}; check account/API requirements. No key logged.") from None
                delay = min(60, 2**attempt)
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if retry_after:
                    try:
                        delay = max(0, float(retry_after))
                    except ValueError:
                        try:
                            delay = max(0, (parsedate_to_datetime(retry_after)-datetime.now(timezone.utc)).total_seconds())
                        except (TypeError, ValueError):
                            pass
                    if delay > 60:
                        raise RetrievalError("server requires >60 s retry wait; stop and resume later from cache") from None
                self.sleep(delay)
            except (URLError, TimeoutError, OSError) as exc:
                if attempt == self.retries:
                    raise RetrievalError(f"network failure after {self.requests} requests ({type(exc).__name__}); cached pages retained") from None
                self.sleep(min(60, 2**attempt))
        raise RetrievalError("retry limit reached")

    def pages(self, topic, sort=None, per_page=100):
        """First page works anonymously; cursor continuation requires a verified key.

        Offline replay can consume already-cached cursor pages without credentials.
        """
        query = '"'+topic.strip().strip('"')+'"' if self.match=="phrase" else topic
        field = "search.title_and_abstract" if self.search_scope=="title_abstract" else "search"
        params = {field:query, "per_page":per_page, "select":SELECT, "page":1}
        if sort:
            params["sort"] = sort
        first_cursor = dict(params)
        first_cursor.pop("page")
        first_cursor["cursor"] = "*"
        # OpenAlex returns next_cursor only if cursor pagination was requested.
        # Anonymous users can replay a previously authenticated cache without a key.
        if self.api_key or (self.offline and self.cache_path(first_cursor).exists()):
            params = first_cursor
        cursor_seen = set()
        while True:
            body = self.fetch(params)
            yield body["results"]
            cursor = body.get("meta", {}).get("next_cursor")
            if not body["results"] or not cursor or cursor in cursor_seen:
                return
            cursor_seen.add(cursor)
            allowed = self.provenance[-1].get("cursor_access",bool(self.api_key))
            if not allowed:
                return
            params.pop("page", None)
            params["cursor"] = cursor

    def works(self, topic, sampling="mixed"):
        # Round-robin streams make both longstanding and recent papers eligible,
        # without querying individual paper families or hand-selecting records.
        sorts = [None] if sampling == "relevance" else [None, "cited_by_count:desc", "publication_date:desc"]

        def items(sort):
            for page in self.pages(topic, sort):
                yield from page

        streams = [iter(items(sort)) for sort in sorts]
        while streams:
            for stream in streams[:]:
                try:
                    yield next(stream)
                except StopIteration:
                    streams.remove(stream)
