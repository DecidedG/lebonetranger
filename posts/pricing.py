"""Prices on listings. The site never handles money: members agree on a price
and pay each other directly. These helpers only display what they chose."""

from decimal import Decimal

from django.utils.translation import get_language

CURRENCY_CHOICES = [
    ("EUR", "€"),
    ("USD", "$"),
    ("CAD", "CA$"),
    ("GBP", "£"),
    ("AUD", "A$"),
    ("CHF", "CHF"),
    ("AED", "AED"),
]
SYMBOLS = dict(CURRENCY_CHOICES)
# Symbols written before the amount in English ("€10"); the rest go after ("CHF 10" / "10 CHF").
SYMBOL_FIRST = {"EUR", "USD", "CAD", "GBP", "AUD"}

MAX_PRICE = Decimal("100000")


def format_money(amount, currency):
    """10 EUR -> '10 €' in French, '€10' in English. 12.5 -> '12,50 €' / '€12.50'."""
    if amount is None:
        return ""
    amount = Decimal(amount)
    french = (get_language() or "fr").startswith("fr")
    if amount == amount.to_integral_value():
        number = f"{int(amount)}"
    else:
        number = f"{amount:.2f}"
        if french:
            number = number.replace(".", ",")
    symbol = SYMBOLS.get(currency, currency)
    if french:
        return f"{number} {symbol}"
    if currency in SYMBOL_FIRST:
        return f"{symbol}{number}"
    return f"{symbol} {number}"
