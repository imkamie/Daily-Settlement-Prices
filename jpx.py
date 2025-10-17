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

URL = "https://www.jpx.co.jp/english/markets/derivatives/settlement-price/index.html"


def get_download_dir() -> Path:
    base = Path(os.getenv("DOWNLOAD_DIR", Path(__file__).resolve().parent))
    d = (base / "downloads").resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d


DOWNLOAD_DIR = get_download_dir()


def chrome_with_download_dir(download_dir: Path) -> webdriver.Chrome:
    opts = Options()
    opts.add_argument("--headless=new")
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


def wait_for_new_download(download_dir: Path, before: set[str], timeout=90) -> Path:
    end = time.time() + timeout
    while time.time() < end:
        if list(download_dir.glob("*.crdownload")):
            time.sleep(0.5)
            continue

        new_csvs = [p for p in download_dir.glob("*.csv") if p.name not in before]
        if new_csvs:
            return max(new_csvs, key=lambda p: p.stat().st_mtime)

        time.sleep(0.5)
    raise TimeoutError("Timed out waiting for CSV download to finish.")


def stamp_and_move(src: Path, prefix: str) -> Path:
    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    dst = src.with_name(f"{prefix}_settlements_{ts}.csv")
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

        csv_link = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//a[descendant::img[contains(@src,'icon-csv') or contains(@alt,'icon-csv')]]",
                )
            )
        )

        existing = {p.name for p in DOWNLOAD_DIR.glob("*.csv")}
        csv_link.click()

        csv_path = wait_for_new_download(DOWNLOAD_DIR, existing, timeout=90)
        final_path = stamp_and_move(csv_path, "jpx")
        print(f"Saved as: {final_path}")

    finally:
        driver.quit()


if __name__ == "__main__":
    main()
