#!/usr/bin/env python3
"""Sprawdza cenę iPhone'a 17 256GB w wielu sklepach i wysyła maila, gdy cena < próg.

Użycie:  python price_watch.py            (normalny przebieg)
         python price_watch.py --test     (wypisuje ceny, nie wysyła maili)
"""
import json, os, re, smtplib, sys
from email.message import EmailMessage
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).parent
CONFIG = json.loads((BASE / "stores.json").read_text(encoding="utf-8"))
STATE_FILE = BASE / "state.json"
THRESHOLD = float(CONFIG.get("threshold_pln", 4000))
TEST = "--test" in sys.argv


def parse_price(text):
    """'4 199,00 zł' -> 4199.0"""
    if text is None:
        return None
    s = re.sub(r"[^\d,.\s]", "", str(text)).replace("\xa0", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def prices_from_jsonld(html):
    """Wyciąga ceny z bloków schema.org (Product/Offer), które ma większość sklepów."""
    found = []
    for block in re.findall(
        r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I
    ):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                for key in ("price", "lowPrice"):
                    if key in node:
                        p = parse_price(node[key])
                        cur = node.get("priceCurrency", "PLN")
                        if p and cur == "PLN":
                            found.append(p)
                stack.extend(node.values())
    return found


def get_price(page, store):
    page.goto(store["url"], wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(3000)
    html = page.content()

    if store.get("selector"):  # ręczny selektor CSS, jeśli JSON-LD nie działa
        el = page.query_selector(store["selector"])
        if el:
            return parse_price(el.inner_text())

    prices = prices_from_jsonld(html)
    # odrzuć śmieci (raty, akcesoria); iPhone 17 256GB nie kosztuje < 2000 zł
    prices = [p for p in prices if p >= 2000]
    return min(prices) if prices else None


def send_mail(hits):
    msg = EmailMessage()
    msg["Subject"] = f"iPhone 17 256GB poniżej {THRESHOLD:.0f} zł!"
    msg["From"] = os.environ["SMTP_USER"]
    msg["To"] = os.environ.get("MAIL_TO", os.environ["SMTP_USER"])
    lines = [f"{h['name']}: {h['price']:.2f} zł\n{h['url']}\n" for h in hits]
    msg.set_content("\n".join(lines))
    with smtplib.SMTP_SSL(
        os.environ.get("SMTP_HOST", "smtp.gmail.com"),
        int(os.environ.get("SMTP_PORT", 465)),
    ) as s:
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        s.send_message(msg)


def main():
    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    hits = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(
            locale="pl-PL",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
        )
        for store in CONFIG["stores"]:
            if store["url"].startswith("WKLEJ"):
                continue
            page = ctx.new_page()
            try:
                price = get_price(page, store)
            except Exception as e:
                print(f"[BŁĄD] {store['name']}: {e}")
                continue
            finally:
                page.close()

            print(f"{store['name']}: {price if price else 'nie znaleziono ceny'}")
            if price is None:
                continue

            last = state.get(store["name"])
            state[store["name"]] = price
            # mail tylko gdy poniżej progu i cena jest nowa/niższa niż poprzednio
            if price < THRESHOLD and (last is None or price < last or last >= THRESHOLD):
                hits.append({**store, "price": price})
        browser.close()

    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False))
    if hits and not TEST:
        send_mail(hits)
        print(f"Wysłano maila ({len(hits)} sklepów).")


if __name__ == "__main__":
    main()
