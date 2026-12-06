#!/usr/bin/env python3
"""Pobiera ceny iPhone'a 17 256GB ze sklepów z stores.json. Bez maili.

Użycie:  python fetch_prices.py
Wynik: tabela w terminalu + dopisanie wiersza do prices_history.csv
"""
import csv, json, re
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).parent
STORES = json.loads((BASE / "stores.json").read_text(encoding="utf-8"))["stores"]
HISTORY = BASE / "prices_history.csv"
BLOCK_HINTS = ("access denied", "captcha", "robot", "forbidden", "just a moment", "403")


def parse_price(text):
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
    found = []
    for block in re.findall(
        r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I
    ):
        try:
            stack = [json.loads(block)]
        except json.JSONDecodeError:
            continue
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                for key in ("price", "lowPrice"):
                    if key in node and node.get("priceCurrency", "PLN") == "PLN":
                        p = parse_price(node[key])
                        if p:
                            found.append(p)
                stack.extend(node.values())
    return found


def fetch(page, store):
    resp = page.goto(store["url"], wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(3000)
    status = resp.status if resp else None
    title = page.title()
    html = page.content()

    price, source = None, ""
    if store.get("selector"):
        el = page.query_selector(store["selector"])
        if el:
            price, source = parse_price(el.inner_text()), "selektor"
    if price is None:
        found = [p for p in prices_from_jsonld(html) if p >= 2000]
        if found:
            price, source = min(found), "JSON-LD"

    note = ""
    if price is None:
        if status and status >= 400:
            note = f"HTTP {status} (prawdopodobna blokada)"
        elif any(h in (title + html[:3000]).lower() for h in BLOCK_HINTS):
            note = "wygląda na blokadę antybotową"
        else:
            note = "brak ceny w danych strony – potrzebny selektor"
    return price, source, status, title, note


def main():
    now = datetime.now().isoformat(timespec="minutes")
    rows = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(
            locale="pl-PL",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
        )
        for store in STORES:
            if store["url"].startswith("WKLEJ"):
                continue
            page = ctx.new_page()
            try:
                price, source, status, title, note = fetch(page, store)
            except Exception as e:
                price, source, status, title, note = None, "", None, "", f"błąd: {e}"
            finally:
                page.close()
            rows.append((store["name"], price, source, note, title))
            shown = f"{price:,.2f} zł".replace(",", " ") if price else "—"
            print(f"{store['name']:<40} {shown:>14}  {source or note}")
        browser.close()

    new = not HISTORY.exists()
    with HISTORY.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["czas", "sklep", "cena_pln", "zrodlo", "uwagi"])
        for name, price, source, note, _ in rows:
            w.writerow([now, name, price if price else "", source, note])
    print(f"\nZapisano do {HISTORY.name}")


if __name__ == "__main__":
    main()
