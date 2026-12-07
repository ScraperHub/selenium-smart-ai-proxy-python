"""Compare one direct IP with two proxied IPs. They must all differ."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_driver import close_browser, direct_origin, open_browser, read_origin, token_from_env


def main() -> None:
    token = token_from_env()
    direct = direct_origin()
    driver = None
    relay = None
    try:
        driver, relay = open_browser(token)
        first = read_origin(driver, "https://httpbin.org/ip?n=1")
        second = read_origin(driver, "https://httpbin.org/ip?n=2")
    finally:
        close_browser(driver, relay)

    print(f"direct {direct}")
    print(f"proxied {first}")
    print(f"proxied {second}")
    if len({direct, first, second}) != 3:
        raise SystemExit("expected three different IPs")


if __name__ == "__main__":
    main()
