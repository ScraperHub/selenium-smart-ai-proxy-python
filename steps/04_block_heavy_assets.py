"""Stop image and remote-font downloads inside Chrome."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.support.ui import WebDriverWait

from proxy_driver import LocalProxy, chrome_options, close_browser, read_origin, token_from_env

IMAGE_URL = "https://httpbin.org/image/png?block=1"
FONT_URL = "https://example.com/fonts/sample.woff2"


def asset_events(driver) -> list[str]:
    found = []
    for entry in driver.get_log("performance"):
        blob = json.dumps(json.loads(entry["message"])["message"])
        if IMAGE_URL in blob or FONT_URL in blob:
            found.append(blob[:180])
    return found


def main() -> None:
    token = token_from_env()
    relay = LocalProxy(token)
    driver = None
    try:
        options = chrome_options(relay.port)
        options.add_argument("--blink-settings=imagesEnabled=false")
        options.add_argument("--disable-remote-fonts")
        options.set_capability("goog:loggingPrefs", {"performance": "ALL"})
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(60)
        driver.get("https://example.com/")
        driver.execute_script(
            """
            const img = document.createElement('img');
            img.src = arguments[0];
            document.body.appendChild(img);
            const style = document.createElement('style');
            style.textContent = "@font-face { font-family: Probe; src: url('" + arguments[1] + "'); } body { font-family: Probe, serif; }";
            document.head.appendChild(style);
            """,
            IMAGE_URL,
            FONT_URL,
        )
        try:
            events = WebDriverWait(driver, 3).until(lambda d: asset_events(d) or False)
        except TimeoutException:
            events = []
        origin = read_origin(driver, "https://httpbin.org/ip?n=after-block")
    finally:
        close_browser(driver, relay)

    print("asset_requests", len(events))
    print("document", origin)
    if events:
        raise SystemExit("image or font request still left the browser")


if __name__ == "__main__":
    main()
