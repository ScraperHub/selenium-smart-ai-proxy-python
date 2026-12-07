"""Fetch one rendered page from the Crawling API. No browser."""

import os
import sys

import requests

TOKEN = os.environ.get("CRAWLBASE_TOKEN", "").strip()
JS_TOKEN = os.environ.get("CRAWLBASE_JS_TOKEN", "").strip()
TARGET = "https://httpbin.org/ip"


def scrub(text: str) -> str:
    cleaned = text
    for secret in (TOKEN, JS_TOKEN):
        if secret:
            cleaned = cleaned.replace(secret, "[token]")
    return cleaned


def call(token: str) -> requests.Response:
    return requests.get(
        "https://api.crawlbase.com/",
        params={"token": token, "url": TARGET, "javascript": "true"},
        timeout=120,
    )


def report(kind: str, response: requests.Response) -> bool:
    body = scrub(response.text).strip()
    print("token_kind", kind)
    print("status", response.status_code)
    print("cb_status", response.headers.get("cb_status", ""))
    print("body", body[:180].replace("\n", " "))
    return response.status_code == 200 and bool(body) and "origin" in body


def main() -> None:
    if not JS_TOKEN and not TOKEN:
        raise SystemExit("Set CRAWLBASE_JS_TOKEN or CRAWLBASE_TOKEN.")
    attempts = []
    if JS_TOKEN:
        attempts.append(("js", JS_TOKEN))
    if TOKEN:
        attempts.append(("normal", TOKEN))
    last_error = ""
    for kind, value in attempts:
        try:
            response = call(value)
        except requests.RequestException as exc:
            last_error = scrub(str(exc))
            print("token_kind", kind)
            print("request_error", last_error[:240])
            continue
        if report(kind, response):
            return
    raise SystemExit("Crawling API did not return a page body")


if __name__ == "__main__":
    main()
