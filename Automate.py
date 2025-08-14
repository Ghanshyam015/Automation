import asyncio
import os
import random
import time
import logging
from dataclasses import dataclass, field
from typing import List, Optional

from dotenv import load_dotenv
from playwright.async_api import async_playwright, TimeoutError as PWTimeout

# -----------------------------
# Selectors
# -----------------------------
@dataclass
class Selectors:
    username: List[str] = field(default_factory=lambda: ["input[name='text']", "input[type='text']"])
    password: List[str] = field(default_factory=lambda: ["input[name='password']", "input[type='password']"])
    login_button: List[str] = field(default_factory=lambda: ["div[role='button']:has-text('Log in')", "button:has-text('Log in')"])
    target_button: List[str] = field(default_factory=lambda: ["text=Post", "a[aria-label='Post']"])
    profile_or_ready: List[str] = field(default_factory=lambda: ["[aria-label='Profile']", "a[href*='/home']"])
    logout_open: List[str] = field(default_factory=lambda: ["[aria-label='Account menu']", "div[role='button']:has-text('Profile')"])
    logout_confirm: List[str] = field(default_factory=lambda: ["text=Log out", "div[role='menuitem']:has-text('Log out')"])

# -----------------------------
# Config
# -----------------------------
@dataclass
class Config:
    login_url: str = os.getenv("LOGIN_URL", "https://x.com/login")
    after_login_url_contains: str = os.getenv("AFTER_LOGIN_URL_CONTAINS", "/home")
    headless: bool = os.getenv("HEADLESS", "false").lower() == "true"
    slow_mo_ms: int = int(os.getenv("SLOW_MO_MS", "40"))
    nav_timeout_ms: int = int(os.getenv("NAV_TIMEOUT_MS", "60000"))
    op_timeout_ms: int = int(os.getenv("OP_TIMEOUT_MS", "20000"))
    max_retries: int = int(os.getenv("MAX_RETRIES", "2"))
    take_screenshots: bool = os.getenv("SCREENSHOTS", "true").lower() == "true"
    screenshot_dir: str = os.getenv("SCREENSHOT_DIR", "screens")
    selectors: Selectors = field(default_factory=Selectors)  # ✅ FIX

# -----------------------------
# Load env & credentials
# -----------------------------
load_dotenv()
USERNAME = os.getenv("USERNAME", "").strip()
PASSWORD = os.getenv("PASSWORD", "").strip()
cfg = Config()

# Logging
os.makedirs(cfg.screenshot_dir, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    handlers=[logging.FileHandler("automation.log", encoding="utf-8"), logging.StreamHandler()],
)

def ss_name(step: str) -> str:
    ts = int(time.time() * 1000)
    safe = "".join(c for c in step if c.isalnum() or c in "-_").strip("-_")
    return os.path.join(cfg.screenshot_dir, f"{ts}_{safe}.png")

# -----------------------------
# Helpers
# -----------------------------
async def first_selector(page, options: List[str], timeout: int) -> Optional[object]:
    for sel in options:
        try:
            loc = page.locator(sel)
            await loc.first.wait_for(state="visible", timeout=timeout)
            return loc.first
        except PWTimeout:
            continue
    return None

async def click_with_mouse(page, locator, step_name="click"):
    box = await locator.bounding_box()
    if not box:
        raise RuntimeError("Element not visible")
    target_x = box["x"] + random.uniform(0.3, 0.7) * box["width"]
    target_y = box["y"] + random.uniform(0.3, 0.7) * box["height"]
    start_x, start_y = random.uniform(50, 300), random.uniform(50, 300)
    steps = random.randint(15, 28)
    for i in range(steps):
        t = (i + 1) / steps
        cx = (1 - t) * start_x + t * target_x + random.uniform(-1.2, 1.2)
        cy = (1 - t) * start_y + t * target_y + random.uniform(-1.2, 1.2)
        await page.mouse.move(cx, cy)
        await asyncio.sleep(random.uniform(0.01, 0.04))
    await locator.click()
    if cfg.take_screenshots:
        await page.screenshot(path=ss_name(step_name))

async def type_like_human(page, locator, text: str):
    await locator.click()
    for ch in text:
        await page.keyboard.type(ch)
        await asyncio.sleep(random.uniform(0.02, 0.07))

async def with_retries(coro_factory, task_name: str):
    last_err = None
    for attempt in range(1, cfg.max_retries + 2):
        try:
            logging.info(f"{task_name} (attempt {attempt})")
            return await coro_factory()
        except Exception as e:
            last_err = e
            logging.warning(f"{task_name} failed (attempt {attempt}): {e}")
            await asyncio.sleep(0.6 * attempt)
    raise last_err

# -----------------------------
# Main automation
# -----------------------------
async def perform_task():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=cfg.headless, slow_mo=cfg.slow_mo_ms)
        context = await browser.new_context(storage_state="session.json" if os.path.exists("session.json") else None)
        page = await context.new_page()

        try:
            logging.info("Opening site...")
            await page.goto(cfg.login_url, timeout=cfg.nav_timeout_ms)

            if not os.path.exists("session.json"):
                logging.info("Logging in manually...")
                user_loc = await first_selector(page, cfg.selectors.username, cfg.op_timeout_ms)
                if user_loc:
                    await type_like_human(page, user_loc, USERNAME)
                    await page.keyboard.press("Enter")

                pass_loc = await first_selector(page, cfg.selectors.password, cfg.op_timeout_ms)
                if pass_loc:
                    await type_like_human(page, pass_loc, PASSWORD)
                    await page.keyboard.press("Enter")

                await page.wait_for_load_state("networkidle", timeout=cfg.nav_timeout_ms)
                await context.storage_state(path="session.json")
                logging.info("Session saved. Next time will skip login.")

            # Perform the task
            async def click_task():
                btn = await first_selector(page, cfg.selectors.target_button, cfg.op_timeout_ms)
                if not btn:
                    raise RuntimeError("Task button not found.")
                await click_with_mouse(page, btn, "click_task")

            await with_retries(click_task, "Click Task Button")

            logging.info("Task completed ✅")

        finally:
            await context.close()
            await browser.close()

if __name__ == "__main__":
    logging.info("🚀 Script started")
    try:
        asyncio.run(perform_task())
    except Exception as e:
        logging.exception(f"Automation failed: {e}")
        raise
