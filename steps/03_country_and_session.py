"""Check country and session headers on an HTTPS page, then by exit IP."""

import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from proxy_driver import close_browser, open_browser, read_origin, token_from_env


def set_headers(driver, headers: dict[str, str]) -> None:
    driver.execute_cdp_cmd("Network.setExtraHTTPHeaders", {"headers": headers})


def header_blob(driver) -> str:
    driver.get("https://httpbin.org/headers?n=echo")
    return WebDriverWait(driver, 30).until(lambda d: d.find_element(By.TAG_NAME, "body").text)


def country_code(ip: str) -> str:
    with urllib.request.urlopen(f"https://ipwho.is/{ip}", timeout=20) as response:
        payload = json.load(response)
    if not payload.get("success", False):
        raise RuntimeError(f"geo lookup failed for {ip}")
    return str(payload.get("country_code", ""))


def main() -> None:
    token = token_from_env()
    driver = None
    relay = None
    try:
        driver, relay = open_browser(token)
        set_headers(
            driver,
            {
                "CrawlbaseAPI-Country": "DE",
                "CrawlbaseAPI-Session-Id": "selenium-session-a",
                "X-Proxy-Check": "header-echo",
            },
        )
        echo = header_blob(driver)
        lowered = echo.lower()
        print("echo_has_country", "crawlbaseapi-country" in lowered)
        print("echo_has_session", "crawlbaseapi-session-id" in lowered)
        print("echo_has_check", "x-proxy-check" in lowered)

        session_one = read_origin(driver, "https://httpbin.org/ip?n=session-1")
        session_two = read_origin(driver, "https://httpbin.org/ip?n=session-2")
        print("session_ip", session_one)
        print("session_ip", session_two)
        print("country_header_code", country_code(session_one))

        set_headers(driver, {"CrawlbaseAPI-Parameters": "country=DE"})
        germany = read_origin(driver, "https://httpbin.org/ip?n=params-de")
        print("parameters_ip", germany)
        print("parameters_code", country_code(germany))
    finally:
        close_browser(driver, relay)

    print("session_same", session_one == session_two)
    if not germany:
        raise SystemExit("country request did not return an IP")


if __name__ == "__main__":
    main()
