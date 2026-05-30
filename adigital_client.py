from __future__ import annotations

import re
import time
from typing import Any, Dict, Optional

from playwright.sync_api import Page, sync_playwright


class ADigitalClient:
    def __init__(
        self,
        *,
        url: str,
        email: str,
        password: str,
        headless: bool = True,
        slow_mo: int = 0,
    ):
        self.url = url
        self.email = email
        self.password = password
        self.headless = headless
        self.slow_mo = slow_mo

        self._playwright = None
        self._browser = None
        self.page: Optional[Page] = None

    def close(self) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        finally:
            try:
                if self._playwright is not None:
                    self._playwright.stop()
            finally:
                self._browser = None
                self._playwright = None
                self.page = None

    def _launch(self) -> None:
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(
            headless=self.headless, slow_mo=self.slow_mo
        )
        self.page = self._browser.new_page()
        self.page.set_default_timeout(30000)

    def login(self) -> None:
        self._launch()
        assert self.page is not None
        page = self.page

        page.goto(self.url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)

        # Screenshot indicates Email + Password inputs and a "Login" button.
        def pick_visible(locator_list, *, timeout_ms: int = 30000):
            deadline = time.monotonic() + (timeout_ms / 1000.0)
            last_err = None
            while time.monotonic() < deadline:
                for loc in locator_list:
                    try:
                        if loc.count() == 0:
                            continue
                        candidate = loc.first
                        candidate.wait_for(state="visible", timeout=1500)
                        return candidate
                    except Exception as e:
                        last_err = e
                        continue
                time.sleep(0.5)
            return None

        email_locators = [
            page.locator("input[type='email']"),
            page.locator("input[name*='email' i]"),
            page.locator("input[id*='email' i]"),
            page.locator("input[placeholder*='Email' i]"),
            page.locator("input[placeholder*='Email' i]").first,
            page.locator("input"),
        ]
        pwd_locators = [
            page.locator("input[type='password']"),
            page.locator("input[name*='pass' i]"),
            page.locator("input[id*='pass' i]"),
            page.locator("input[placeholder*='Password' i]"),
            page.locator("input[placeholder*='Password' i]"),
        ]

        email_input = pick_visible(email_locators)
        pwd_input = pick_visible(pwd_locators)

        if email_input is None or pwd_input is None:
            try:
                page.screenshot(path="adigital_login_debug.png", full_page=True)
            except Exception:
                pass
            raise RuntimeError(
                f"Could not locate login inputs. email_input={email_input is not None}, pwd_input={pwd_input is not None}."
            )

        email_input.fill(self.email)
        pwd_input.fill(self.password)

        login_btn = page.get_by_role("button", name=re.compile(r"login", re.I)).first
        if login_btn.count() == 0:
            login_btn = page.locator("button:has-text('Login'), input[type='submit'][value*='Login' i]").first
        login_btn.wait_for(state="visible", timeout=30000)
        login_btn.click()

        # Wait for app to load (dashboard/home).
        page.wait_for_timeout(3000)

    def _get_available_balance_text(self) -> str:
        """
        Your screenshot shows "Available balance" tile with a currency value.
        We parse the page text for a rupee value.
        """
        assert self.page is not None
        page = self.page
        txt = page.locator("body").inner_text(timeout=30000) or ""
        return " ".join(txt.split())

    @staticmethod
    def _extract_rupee_number(text: str) -> Optional[str]:
        # Matches "₹ 501.68" or "Available amount 501.68"
        m = re.search(r"(?:₹\s*|RS\.?\s*)?(\d+(?:\.\d+)?)", text, flags=re.I)
        if not m:
            return None
        return m.group(1)

    def get_available_balance(self) -> Optional[str]:
        txt = self._get_available_balance_text()
        # Prefer the number that is close to "Available"
        up = txt.lower()
        if "available" in up:
            # Take substring around available
            idx = up.find("available")
            win = txt[max(0, idx - 80) : idx + 200]
            num = self._extract_rupee_number(win)
            if num:
                return num
        return self._extract_rupee_number(txt)

    def open_subscribers(self) -> None:
        assert self.page is not None
        page = self.page
        # Click "Subscribers" in top nav.
        btn = page.get_by_role("link", name=re.compile(r"subscribers", re.I)).first
        if btn.count() == 0:
            btn = page.get_by_text(re.compile(r"\bSubscribers\b", re.I)).first
        btn.wait_for(state="visible", timeout=30000)
        btn.click()
        page.wait_for_timeout(3000)

    def search_subscriber(self, query: str) -> None:
        """
        Your screenshot shows a search text box with placeholder like
        'Search Subscribers'. We try by placeholder and then by label.
        """
        assert self.page is not None
        page = self.page

        search_box = (
            page.locator("input[placeholder*='Search' i][placeholder*='Subscribers' i]").first
            or page.locator("input[placeholder*='Search subscribers' i]").first
            or page.locator("input[placeholder*='Search Subscribers' i]").first
            or page.locator("input").first
        )
        search_box.wait_for(state="visible", timeout=30000)
        search_box.click()
        search_box.fill("")
        search_box.type(query, delay=20)
        # DataTables often filters on keyup; Enter is safe.
        search_box.press("Enter")
        page.wait_for_timeout(3000)
        # Portal/table can take a bit longer to fully render filtered rows.
        page.wait_for_timeout(2000)

    def get_subscriber_details(self) -> Dict[str, Any]:
        """
        Extract:
        - customer status
        - customer name
        - renew status

        Since table DOM varies, we extract the page text and use heuristics.
        """
        assert self.page is not None
        page = self.page
        txt = page.locator("body").inner_text(timeout=30000) or ""
        txt_norm = " ".join(txt.split())

        # These keys may differ in the portal; keep broad regex heuristics.
        details: Dict[str, Any] = {"raw": txt_norm[:10000]}

        # Status token
        m_status = re.search(r"\b(Active|Deactive|Deactivate)\b", txt_norm, flags=re.I)
        if m_status:
            details["status"] = m_status.group(1).strip()

        # Customer name (try patterns like "NAME")
        m_name = re.search(r"\bName\b\s*[:\-]?\s*([A-Za-z0-9 _\-]+)", txt_norm, flags=re.I)
        if m_name:
            details["customer_name"] = m_name.group(1).strip()

        # Renew status (try 'Renew' then a token)
        m_renew = re.search(r"\bRenew\b\s*[:\-]?\s*([A-Za-z0-9 _\-]+)", txt_norm, flags=re.I)
        if m_renew:
            details["renew_status"] = m_renew.group(1).strip()

        return details

    def _click_deactive_icon_in_deactive_row(
        self,
        *,
        deactive_cell_relative_xpath: str,
        timeout_ms: int = 30000,
    ) -> bool:
        """
        Find the first table row containing 'Deactive' and click the icon within that row.

        deactive_cell_relative_xpath should be relative to the <tr>, e.g. 'td[8]/span/i'.
        """
        assert self.page is not None
        page = self.page

        rows = page.locator("//*[@id='app']//table//tbody/tr")
        try:
            count = rows.count()
        except Exception:
            count = 0

        deadline = time.monotonic() + (timeout_ms / 1000.0)
        while time.monotonic() < deadline:
            # Re-read rows periodically (table is dynamic).
            try:
                count = rows.count()
            except Exception:
                count = 0
            for i in range(count):
                tr = rows.nth(i)
                try:
                    row_text = (tr.inner_text(timeout=2000) or "").strip()
                except Exception:
                    row_text = ""
                if "deactive" not in row_text.lower():
                    continue
                icon = tr.locator(f"xpath={deactive_cell_relative_xpath}").first
                try:
                    if icon.count() > 0:
                        icon.wait_for(state="attached", timeout=5000)
                        icon.scroll_into_view_if_needed(timeout=15000)
                        icon.click(force=True, timeout=15000)
                        return True
                except Exception:
                    continue
            page.wait_for_timeout(1000)

        return False

    def try_open_renew_if_deactive(
        self, *, do_not_click_complete_renew: bool = True
    ) -> Dict[str, Any]:
        """
        If status is Deactive, renew option is enabled. Then:
        - click deactive icon (provided xpath)
        - open Complete Renew popup
        - keep automation until Complete Renew button is visible (do NOT click it)
        """
        assert self.page is not None
        page = self.page

        # Deactive icon in Subscribers table.
        # We click it without relying on text matching because status may be rendered
        # as a badge/icon and not present in innerText.
        deactive_cell_relative_xpath = "td[8]/span/i"
        complete_renew_xpath = '//*[@id="vsp-container"]/div[3]/div[2]/div/div[2]/div[4]/button[2]'
        deactive_icon_global_xpath = "//*[@id='app']//table//tbody/tr/td[8]/span/i"
        deactive_icon = page.locator(f"xpath={deactive_icon_global_xpath}").first
        if deactive_icon.count() == 0:
            # Fallback to previously-used absolute XPath (tr[1]).
            deactive_icon_xpath = '//*[@id="app"]/div/div[1]/div/div[4]/div/table/tbody/tr[1]/td[8]/span/i'
            deactive_icon = page.locator(f"xpath={deactive_icon_xpath}").first

        if deactive_icon.count() == 0:
            return {}

        deactive_icon.wait_for(state="attached", timeout=15000)
        try:
            deactive_icon.scroll_into_view_if_needed(timeout=15000)
        except Exception:
            pass
        deactive_icon.click(force=True)

        # Give the UI time to render the renew popup.
        page.wait_for_timeout(2000)

        # Wait until Complete Renew button is visible.
        complete_btn = page.locator(f"xpath={complete_renew_xpath}").first
        complete_btn.wait_for(state="visible", timeout=30000)

        try:
            page.screenshot(path="adigital_complete_renew_ready.png", full_page=True)
        except Exception:
            pass

        # Capture popup fields (Start/End date, selected package, total payable, GST).
        popup_fields = self._extract_complete_renew_popup_fields()

        if not do_not_click_complete_renew:
            complete_btn.click(force=True)

        return popup_fields

    def run_for_subscriber(self, query: str) -> Dict[str, Any]:
        self.login()
        balance = self.get_available_balance()
        self.open_subscribers()
        self.search_subscriber(query)
        details = self.get_subscriber_details()

        # Try to open renew popup; the deactive icon click will simply no-op if absent.
        try:
            popup_fields = self.try_open_renew_if_deactive(do_not_click_complete_renew=True)
            details["complete_renew_popup_ready"] = True
            details["complete_renew_popup_fields"] = popup_fields
        except Exception:
            details["complete_renew_popup_ready"] = False
            details["complete_renew_popup_fields"] = {}

        details["available_balance"] = balance
        return details

    def _extract_complete_renew_popup_fields(self) -> Dict[str, Any]:
        """
        Reads the Complete Renew popup (#vsp-container) and extracts the marked fields.
        If parsing fails for some fields, returns what we can and includes raw_text.
        """
        assert self.page is not None
        page = self.page
        container = page.locator("#vsp-container")
        try:
            raw = container.inner_text(timeout=30000) or ""
        except Exception:
            raw = ""

        txt = " ".join(raw.split())

        def find_date(label: str) -> Optional[str]:
            # e.g. Start Date 24-05-2026
            m = re.search(rf"{label}\s*[:\-]?\s*([0-9]{{2}}-[0-9]{{2}}-[0-9]{{4}})", txt, flags=re.I)
            return m.group(1) if m else None

        def find_money_after(token: str) -> Optional[str]:
            # Finds currency-like values after token
            m = re.search(rf"{token}[^0-9₹]*₹?\s*([0-9]+(?:\.[0-9]+)?)", txt, flags=re.I)
            return m.group(1) if m else None

        # Dates are shown as input fields; inner_text may only include labels.
        # Try to read the input values first, then fall back to text parsing.
        start_date = None
        end_date = None

        try:
            start_input = page.locator(
                "xpath=//*[@id='vsp-container']//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),'start date')]/following::input[1]"
            ).first
            start_input.wait_for(state="attached", timeout=5000)
            v = start_input.input_value(timeout=5000) or ""
            if v:
                start_date = v.strip()
        except Exception:
            start_date = find_date("Start Date")

        try:
            end_input = page.locator(
                "xpath=//*[@id='vsp-container']//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),'end date')]/following::input[1]"
            ).first
            end_input.wait_for(state="attached", timeout=5000)
            v = end_input.input_value(timeout=5000) or ""
            if v:
                end_date = v.strip()
        except Exception:
            end_date = find_date("End Date")

        # Selected package row includes package name + ₹ amount.
        # Try to capture: "<package name> ₹<num>" after "Packages"
        # We'll use a permissive heuristic and return best match.
        package_name = None
        package_price = None
        m_pkg = re.search(
            r"Packages\s*\*?\s*([^₹]+?)\s*₹?\s*([0-9]+(?:\.[0-9]+)?)",
            txt,
            flags=re.I,
        )
        if m_pkg:
            package_name = m_pkg.group(1).strip()
            package_price = m_pkg.group(2)

        gst_rate = None
        m_gst = re.search(r"\bGST\b\s*([0-9]+(?:\.[0-9]+)?)\s*%?", txt, flags=re.I)
        if m_gst:
            gst_rate = m_gst.group(1)

        total_payable = find_money_after("Total Payable")

        # Provide raw for debugging if needed.
        return {
            "start_date": start_date,
            "end_date": end_date,
            "package_name": package_name,
            "package_price": package_price,
            "gst_rate": gst_rate,
            "total_payable": total_payable,
            "raw_text": txt,
        }


if __name__ == "__main__":
    raise SystemExit("Run via main.py")

