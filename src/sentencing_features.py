"""Legal facts read from the facts text: drugs, money and prior convictions."""

import math
import re
import unicodedata


_DRUGS = {
    "drug_heroin": r"h[eê]\s*r[oô]\s*in",
    "drug_methamphetamine": r"methamphetamin|ma t(?:úy|uý) đá",
    "drug_ketamine": r"ketamin|kê\s*ta\s*min",
    "drug_mdma": r"mdma|thuốc lắc|ecstasy",
    "drug_cannabis": r"cần sa",
    "drug_opium": r"thuốc phiện",
}
FEATURE_NAMES = (
    "drug_grams_max",
    "drug_grams_sum",
    "drug_weight_count",
    *_DRUGS,
    "money_max",
    "money_sum",
    "money_count",
    "prior_conviction",
)
_LOGARITHMIC = {"drug_grams_max", "drug_grams_sum", "money_max", "money_sum"}

# A number must not continue a plate, date, file number or another number.
_START = r"(?<![\w.,/-])"
_WEIGHT = re.compile(
    # PDF text often puts a space or line break beside the decimal comma.
    _START + r"(\d{1,3}(?:\.\d{3})+,\d+|\d+(?:\s?,\s?\d+|\.\d+)?)"
    r"\s*(mg|kg|gram|gam|gr|g)(?!\w)"
)
_GRAMS = {"mg": 0.001, "kg": 1000.0, "gram": 1.0, "gam": 1.0, "gr": 1.0, "g": 1.0}
_MONEY = re.compile(
    _START + r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)"
    r"\s*(?:(tỷ(?!\s*lệ)|triệu|nghìn|ngàn)(?!\w)(?:\s*(?:đồng|đ)(?!\w))?"
    r"|(?:đồng|vnđ|vnd|đ)(?!\w))"
)
_UNITS = {"tỷ": 1e9, "triệu": 1e6, "nghìn": 1e3, "ngàn": 1e3}
_THOUSANDS = re.compile(r"\d{1,3}(?:[.,]\d{3})+")
# A bare amount below this is a count of things, such as "2 đồng hồ" (watches).
_SMALLEST_BARE_AMOUNT = 1000
_PRIOR = re.compile(
    r"(?P<before>(?:không|chưa)\s+(?:có\s+)?)?tiền án"
    r"(?P<after>(?:\s*(?:[,/–-]|và)\s*tiền sự)?\s*:\s*(?:không|chưa))?"
)


def _weights(text):
    found = set()
    for number, unit in _WEIGHT.findall(text):
        if "," in number:
            number = "".join(number.split()).replace(".", "").replace(",", ".")
        found.add(round(float(number) * _GRAMS[unit], 6))
    return found


def _amounts(text):
    found = set()
    for number, unit in _MONEY.findall(text):
        if _THOUSANDS.fullmatch(number):
            value = float(re.sub(r"[.,]", "", number))
        else:
            value = float(number.replace(",", "."))
        if unit:
            found.add(value * _UNITS[unit])
        elif value >= _SMALLEST_BARE_AMOUNT:
            found.add(value)
    return found


def extract_facts(text: str) -> dict[str, float]:
    """Each distinct weight and amount counts once, however often it is repeated."""
    text = unicodedata.normalize("NFC", text).casefold()
    weights, amounts = _weights(text), _amounts(text)
    return {
        "drug_grams_max": max(weights, default=0.0),
        "drug_grams_sum": sum(weights),
        "drug_weight_count": float(len(weights)),
        **{
            name: float(bool(re.search(pattern, text)))
            for name, pattern in _DRUGS.items()
        },
        "money_max": max(amounts, default=0.0),
        "money_sum": sum(amounts),
        "money_count": float(len(amounts)),
        "prior_conviction": float(
            any(
                not (found["before"] or found["after"])
                for found in _PRIOR.finditer(text)
            )
        ),
    }


def feature_vector(text: str) -> list[float]:
    """The facts in FEATURE_NAMES order, with sizes on a logarithmic scale."""
    facts = extract_facts(text)
    return [
        math.log1p(facts[name]) if name in _LOGARITHMIC else facts[name]
        for name in FEATURE_NAMES
    ]
