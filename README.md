# Selenium through Crawlbase Smart AI Proxy

Headless Chrome does not accept a username and password in `--proxy-server`. These scripts put the normal Crawlbase token on a local proxy, then point Chrome at that proxy with no credentials in the flag. The relay opens TLS to `smartproxy.crawlbase.com` on port 8013 and sends the token inside that session.

Tested on Windows with Python 3.13.14, Selenium 4.47.0, and Google Chrome 158.0.8127.108.

## Setup

```powershell
cd code
python -m pip install -r requirements.txt
```

Copy [`.env.example`](.env.example) if you want a reminder of the names. The scripts read the process environment. They do not read a `.env` file.

In the current PowerShell window, set the normal token from the Crawlbase dashboard. Do not use the JavaScript token for the proxy scripts.

```powershell
$env:CRAWLBASE_TOKEN = "paste-the-normal-token"
```

`steps/05_crawling_api.py` also accepts the JavaScript token:

```powershell
$env:CRAWLBASE_JS_TOKEN = "paste-the-javascript-token"
```

Leave both values out of git. `.gitignore` in this folder ignores `.env`.

## Run

From the `code` directory:

```powershell
python steps\01_connect.py
python steps\02_prove_rotation.py
python steps\03_country_and_session.py
python steps\04_block_heavy_assets.py
python steps\05_crawling_api.py
python final\selenium_via_smartproxy.py
```

`final/selenium_via_smartproxy.py` is standalone. A reader who copies only that file can run it with `pip install selenium` and `CRAWLBASE_TOKEN`. The step scripts import `proxy_driver.py` from the parent folder.

`01` prints the exit IP. `02` prints your direct IP and two proxied IPs, and exits non-zero if they are not all different. `03` sends `CrawlbaseAPI-Country`, `CrawlbaseAPI-Session-Id`, and `CrawlbaseAPI-Parameters` from Chrome, prints whether an HTTPS echo shows them, and prints the exit country. It does not require the country to change. `04` turns images off and disables remote fonts, then checks that those URLs were not requested. `05` requests the same IP URL from the Crawling API with `javascript=true`.

Chrome stays on `--headless=new`. Each browser script calls `driver.quit()` in a `finally` block.

Copyright (c) 2026 Crawlbase. Licensed under the [MIT License](LICENSE).
