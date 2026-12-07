"""Open one HTTPS page through Smart AI Proxy and print the exit IP."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_driver import close_browser, open_browser, read_origin, token_from_env


def main() -> None:
    token = token_from_env()
    driver = None
    relay = None
    try:
        driver, relay = open_browser(token)
        origin = read_origin(driver, "https://httpbin.org/ip?n=connect")
        print(origin)
    finally:
        close_browser(driver, relay)


if __name__ == "__main__":
    main()
