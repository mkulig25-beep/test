# iPhone 17 256GB – monitor cen

Pliki:
- stores.json – lista sklepów (wklej linki zamiast WKLEJ_LINK) i próg ceny
- fetch_prices.py – tylko pobiera ceny, bez maili (zapis do prices_history.csv)
- price_watch.py – pobiera ceny i wysyła maila, gdy cena < próg
- .github/workflows/price-watch.yml – uruchamianie co godzinę na GitHub Actions

Start:
    pip install -r requirements.txt
    playwright install chromium
    python fetch_prices.py

Powiadomienia (price_watch.py) wymagają zmiennych: SMTP_USER, SMTP_PASSWORD, opcjonalnie MAIL_TO.
Na GitHubie wpisz je w Settings -> Secrets and variables -> Actions.
