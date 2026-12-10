"""Headless Chrome through Crawlbase Smart AI Proxy.

Chrome drops credentials placed in --proxy-server, and Selenium's BiDi
auth handler did not complete this proxy's challenge. The local relay
adds Proxy-Authorization and tunnels CONNECT. The final script inlines
the same idea so it can be copied on its own.
"""

from __future__ import annotations

import base64
import json
import os
import select
import socket
import ssl
import threading

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

PROXY_HOST = "smartproxy.crawlbase.com"
PROXY_PORT = 8013


class LocalProxy:
    """Local proxy that authenticates to Smart AI Proxy and tunnels CONNECT."""

    def __init__(self, token: str, host: str = PROXY_HOST, port: int = PROXY_PORT) -> None:
        self._token = token
        self._host = host
        self._port = port
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(64)
        self.port = self._server.getsockname()[1]
        self._running = True
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._running = False
        try:
            self._server.close()
        except OSError:
            pass

    def _authorization(self) -> str:
        raw = base64.b64encode(f"{self._token}:".encode("ascii")).decode("ascii")
        return f"Basic {raw}"

    def _accept(self) -> None:
        while self._running:
            try:
                client, _ = self._server.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(client,), daemon=True).start()

    def _handle(self, client: socket.socket) -> None:
        upstream = None
        try:
            client.settimeout(45)
            data = b""
            while b"\r\n\r\n" not in data:
                chunk = client.recv(4096)
                if not chunk:
                    return
                data += chunk
                if len(data) > 65536:
                    return
            head, rest = data.split(b"\r\n\r\n", 1)
            lines = head.decode("iso-8859-1").split("\r\n")
            method, target, _ = lines[0].split(" ", 2)
            upstream = ssl.create_default_context().wrap_socket(
                socket.create_connection((self._host, self._port), timeout=45),
                server_hostname=self._host,
            )
            if method.upper() == "CONNECT":
                upstream.sendall(
                    (
                        f"CONNECT {target} HTTP/1.1\r\n"
                        f"Host: {target}\r\n"
                        f"Proxy-Authorization: {self._authorization()}\r\n"
                        "\r\n"
                    ).encode("ascii")
                )
                reply = b""
                while b"\r\n\r\n" not in reply:
                    chunk = upstream.recv(4096)
                    if not chunk:
                        break
                    reply += chunk
                status = reply.split(b"\r\n", 1)[0]
                if b" 200 " not in status:
                    client.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
                    return
                client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                extra = reply.split(b"\r\n\r\n", 1)[1]
                if extra:
                    client.sendall(extra)
                if rest:
                    upstream.sendall(rest)
            else:
                kept = [line for line in lines if not line.lower().startswith("proxy-authorization:")]
                kept.append(f"Proxy-Authorization: {self._authorization()}")
                upstream.sendall(("\r\n".join(kept) + "\r\n\r\n").encode("iso-8859-1") + rest)
            self._tunnel(client, upstream)
        except OSError:
            pass
        finally:
            for sock in (client, upstream):
                if sock is None:
                    continue
                try:
                    sock.close()
                except OSError:
                    pass

    def _tunnel(self, left: socket.socket, right: socket.socket) -> None:
        left.settimeout(None)
        right.settimeout(None)
        sockets = [left, right]
        try:
            while True:
                readable, _, _ = select.select(sockets, [], [], 60)
                if not readable:
                    return
                for sock in readable:
                    other = right if sock is left else left
                    chunk = sock.recv(65536)
                    if not chunk:
                        return
                    other.sendall(chunk)
        except OSError:
            return


def chrome_options(port: int) -> webdriver.ChromeOptions:
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument(f"--proxy-server=http://127.0.0.1:{port}")
    # The proxy presents a certificate signed by Crawlbase Root CA.
    options.accept_insecure_certs = True
    return options


def token_from_env() -> str:
    token = os.environ.get("CRAWLBASE_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set CRAWLBASE_TOKEN to your normal Crawlbase token.")
    return token


def open_browser(token: str) -> tuple[webdriver.Chrome, LocalProxy]:
    relay = LocalProxy(token)
    try:
        driver = webdriver.Chrome(options=chrome_options(relay.port))
        driver.set_page_load_timeout(60)
        driver.execute_cdp_cmd("Network.enable", {})
        driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": True})
    except Exception:
        relay.close()
        raise
    return driver, relay


def close_browser(driver: webdriver.Chrome | None, relay: LocalProxy | None) -> None:
    try:
        if driver is not None:
            driver.quit()
    finally:
        if relay is not None:
            relay.close()


def read_origin(driver: webdriver.Chrome, url: str) -> str:
    driver.get(url)
    body = WebDriverWait(driver, 30).until(lambda d: d.find_element(By.TAG_NAME, "body").text.strip())
    lowered = body.lower()
    if "err_cert" in lowered or "your connection is not private" in lowered:
        raise RuntimeError("Chrome showed a certificate interstitial")
    if "err_" in lowered and "origin" not in lowered:
        first = body.splitlines()[0] if body else "empty page"
        raise RuntimeError(f"Chrome error page: {first}")
    payload = json.loads(body)
    origin = str(payload["origin"]).split(",")[0].strip()
    if not origin:
        raise RuntimeError("httpbin did not return an IP")
    return origin


def direct_origin() -> str:
    import urllib.request

    with urllib.request.urlopen("https://httpbin.org/ip", timeout=30) as response:
        payload = json.load(response)
    return str(payload["origin"]).split(",")[0].strip()
