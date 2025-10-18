import os
import time
from datetime import datetime
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

URL = "https://www.hkex.com.hk/eng/market/rm/rm_dcrm/riskdata/srprices/seriesprices.asp"


def get_download_dir() -> Path:
    base = Path(os.getenv("DOWNLOAD_DIR", Path(__file__).resolve().parent))
    d = (base / "downloads").resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d


DOWNLOAD_DIR = get_download_dir()


def chrome_with_download_dir(download_dir: Path) -> webdriver.Chrome:
    opts = Options()
    # opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1400,1000")
    prefs = {
        "download.default_directory": str(download_dir),
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        "safebrowsing.enabled": True,
    }
    opts.add_experimental_option("prefs", prefs)

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=opts)
    return driver


def find_clickable_day_links(driver: webdriver.Chrome):
    """
    Return list of (day_int, WebElement) for anchors whose visible text is a day number (1..31).
    """
    # Grab all anchors; we'll filter to those whose text is purely digits and 1..31
    anchors = driver.find_elements(By.TAG_NAME, "a")
    day_links = []
    for a in anchors:
        txt = a.text.strip()
        if not txt:
            continue
        if txt.isdigit():
            try:
                day = int(txt)
            except ValueError:
                continue
            if 1 <= day <= 31 and a.is_enabled() and a.is_displayed():
                day_links.append((day, a))
    # Deduplicate by day (prefer last visible instance)
    # Some calendars may repeat days for layout; pick unique highest
    # We’ll sort by day then by DOM order to keep the last instance for each day.
    day_links.sort(key=lambda x: x[0])
    # Keep only the last element per day
    unique = {}
    for day, el in day_links:
        unique[day] = el
    return sorted([(d, el) for d, el in unique.items()], key=lambda x: x[0])


def wait_for_new_download(download_dir: Path, before: set[str], timeout=90) -> Path:
    end = time.time() + timeout
    while time.time() < end:
        if list(download_dir.glob("*.crdownload")):
            time.sleep(0.5)
            continue

        new_zips = [p for p in download_dir.glob("*.zip") if p.name not in before]
        if new_zips:
            return max(new_zips, key=lambda p: p.stat().st_mtime)

        time.sleep(0.5)
    raise TimeoutError("Timed out waiting for ZIP download to finish.")


def stamp_and_move(src: Path, prefix: str) -> Path:
    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    dst = src.with_name(f"{prefix}_settlements_{ts}.zip")
    i, base = 1, dst
    while dst.exists():
        dst = base.with_name(f"{base.stem}_{i}{base.suffix}")
        i += 1
    return src.rename(dst)


def main():
    driver = chrome_with_download_dir(DOWNLOAD_DIR)
    try:
        driver.get(URL)

        try:
            WebDriverWait(driver, 5).until(
                EC.element_to_be_clickable(
                    (
                        By.XPATH,
                        "//button[contains(., 'Accept') or contains(., 'Agree')]",
                    )
                )
            ).click()
        except Exception:
            pass

        day_links = find_clickable_day_links(driver)
        if not day_links:
            raise RuntimeError(
                "No clickable day links found on the current month. "
                "The latest month may not have data yet. Try running later or switch months manually."
            )

        latest_day, latest_el = day_links[-1]
        print(f"Clicking latest available date in current month: day {latest_day}")

        existing = {p.name for p in DOWNLOAD_DIR.glob("*.zip")}

        existing = {p.name for p in DOWNLOAD_DIR.glob("*.csv")}

        latest_el.click()

        zip_path = wait_for_new_download(DOWNLOAD_DIR, existing, timeout=90)
        final_path = stamp_and_move(zip_path, "hkex")
        print(f"Saved as: {final_path}")

    finally:
        driver.quit()


if __name__ == "__main__":
    main()
