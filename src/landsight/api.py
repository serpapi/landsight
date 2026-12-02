"""SerpApi calls behind a disk cache: a search is paid for once, and every source's outcome is recorded so a failure is never mistaken for an empty market."""

import hashlib
import json
import re
import time

import serpapi

from .paths import CACHE

DAY = 86400


class Api:
    def __init__(self, api_key):
        self.client = serpapi.Client(api_key=api_key)
        self.calls = 0
        self.cached = 0
        self.board_age = DAY

    def search(self, max_age=DAY, **params):
        key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]
        path = CACHE / f"{params['engine']}-{key}.json"
        if path.exists() and time.time() - path.stat().st_mtime < max_age:
            self.cached += 1
            return json.loads(path.read_text())
        try:
            data = self.client.search(**params).as_dict()
        except (serpapi.HTTPError, serpapi.HTTPConnectionError, serpapi.TimeoutError) as e:
            raise SourceError(f"{params['engine']}: {redact(e)}") from e
        self.calls += 1
        error = data.get("error", "")
        if error and "hasn't returned any results" not in error:
            raise SourceError(f"{params['engine']}: {error}")
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        return data

    def account(self):
        return self.client.account()


def redact(e):
    return re.sub(r"api_key=[^&\s]+", "api_key=…", str(e))


class SourceError(RuntimeError):
    pass
