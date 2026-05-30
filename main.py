from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict

from dotenv import load_dotenv

from adigital_client import ADigitalClient


def main() -> int:
    load_dotenv()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="ADigital portal automation")
    parser.add_argument("--subscriber", required=True, help="Username/phone to search in Subscribers.")
    parser.add_argument("--headless", action="store_true", help="Override PLAYWRIGHT_HEADLESS.")
    args = parser.parse_args()

    url = os.getenv("ADIGITAL_URL", "https://app.adigital.tv/Login").strip()
    email = os.getenv("ADIGITAL_EMAIL", "").strip()
    password = os.getenv("ADIGITAL_PASSWORD", "").strip()
    if not email or not password:
        raise RuntimeError("Missing ADIGITAL_EMAIL / ADIGITAL_PASSWORD in .env")

    headless = os.getenv("PLAYWRIGHT_HEADLESS", "true").strip().lower() in ("1", "true", "yes", "y", "on")
    if args.headless:
        headless = True

    slow_mo_ms = int(os.getenv("PLAYWRIGHT_SLOWMO_MS", "0").strip() or "0")
    # If GUI mode (headless=false), default to a noticeable delay unless user set it.
    if not headless and slow_mo_ms == 0:
        slow_mo_ms = 2000

    client = ADigitalClient(
        url=url,
        email=email,
        password=password,
        headless=headless,
        slow_mo=slow_mo_ms,
    )
    try:
        details: Dict[str, Any] = client.run_for_subscriber(args.subscriber)
        try:
            print(details)
        except UnicodeEncodeError:
            print(str(details).encode("utf-8", errors="replace").decode("utf-8"))
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())

