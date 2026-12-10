"""Headless Chrome through Crawlbase Smart AI Proxy.

Copy this file on its own. It needs Python, `pip install selenium`, and the
normal token in the CRAWLBASE_TOKEN environment variable. Do not put the
JavaScript token in that variable. The password is blank. Credentials stay
out of --proxy-server.

Chrome's BiDi auth handler received the proxy challenge on this setup and
did not continue the navigation, so a local relay answers the 407 instead.
"""

from __future__ import annotations

import base64
import json
import os
import platform
import select
import socket
import ssl
import threading
import urllib.request

import selenium
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

PROXY_HOST = "smartproxy.crawlbase.com"
PROXY_PORT = 8013


class LocalProxy:
    """Add proxy auth on localhost and tunnel CONNECT to Smart AI Proxy."""

    def __init__(self, token: str) -> None:
        self._token = token
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(64)
        self.port = self._server.getsockname()[1]
        self._running = True
        threading.Thread(target=self._accept, daemon=True).start()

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
                socket.create_connection((PROXY_HOST, PROXY_PORT), timeout=45),
                server_hostname=PROXY_HOST,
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
        try:
            while True:
                readable, _, _ = select.select([left, right], [], [], 60)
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


def read_origin(driver: webdriver.Chrome, url: str) -> str:
    driver.get(url)
    body = WebDriverWait(driver, 30).until(lambda d: d.find_element(By.TAG_NAME, "body").text.strip())
    lowered = body.lower()
    if "your connection is not private" in lowered or ("err_" in lowered and "origin" not in lowered):
        raise RuntimeError("Chrome did not return an IP")
    origin = str(json.loads(body)["origin"]).split(",")[0].strip()
    if not origin:
        raise RuntimeError("httpbin did not return an IP")
    return origin


def direct_origin() -> str:
    with urllib.request.urlopen("https://httpbin.org/ip", timeout=30) as response:
        payload = json.load(response)
    return str(payload["origin"]).split(",")[0].strip()


def main() -> None:
    token = os.environ.get("CRAWLBASE_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set CRAWLBASE_TOKEN to your normal Crawlbase token.")

    direct = direct_origin()
    relay = LocalProxy(token)
    driver = None
    try:
        options = webdriver.ChromeOptions()
        options.add_argument("--headless=new")
        options.add_argument(f"--proxy-server=http://127.0.0.1:{relay.port}")
        options.accept_insecure_certs = True
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(60)
        driver.execute_cdp_cmd("Network.enable", {})
        driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": True})

        print("python", platform.python_version())
        print("selenium", selenium.__version__)
        print("chrome", driver.capabilities.get("browserVersion"))

        first = read_origin(driver, "https://httpbin.org/ip?n=1")
        second = read_origin(driver, "https://httpbin.org/ip?n=2")
        driver.execute_cdp_cmd(
            "Network.setExtraHTTPHeaders",
            {"headers": {"CrawlbaseAPI-Parameters": "country=DE"}},
        )
        country = read_origin(driver, "https://httpbin.org/ip?n=de")
    finally:
        if driver is not None:
            driver.quit()
        relay.close()

    print(f"direct {direct}")
    print(f"proxied {first}")
    print(f"proxied {second}")
    print(f"country DE {country}")
    if len({direct, first, second}) != 3:
        raise SystemExit("expected the direct IP and the two proxied IPs to differ")


if __name__ == "__main__":
    main()
