import json
import re
import httpx
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

CACHE_FILE = Path(__file__).parent / "tickers_cache.json"

# Words that look like tickers but aren't — reduces false positives
COMMON_WORD_BLOCKLIST = {
    "A", "I", "AM", "AN", "ARE", "AS", "AT", "BE", "BY", "DO", "GO",
    "HE", "IF", "IN", "IS", "IT", "ME", "MY", "NO", "OF", "OK", "ON",
    "OR", "SO", "TO", "UP", "US", "WE", "ALL", "AND", "ANY", "ARE",
    "BUT", "CAN", "DID", "FOR", "GET", "GOT", "HAD", "HAS", "HIM",
    "HIS", "HOW", "ITS", "LET", "MAY", "NEW", "NOT", "NOW", "OFF",
    "OLD", "ONE", "OUR", "OUT", "OWN", "SAY", "SHE", "THE", "TOO",
    "TWO", "USE", "WAS", "WAY", "WHO", "WHY", "YET", "YOU", "YOUR",
    "WERE", "WILL", "WITH", "THEY", "THEM", "THAN", "THAT", "THIS",
    "THEN", "WHEN", "FROM", "HAVE", "BEEN", "ALSO", "WHAT", "LIKE",
    "MORE", "SOME", "OVER", "JUST", "VERY", "MOST", "INTO", "MADE",
    "EACH", "MUCH", "EVEN", "BACK", "WELL", "GOOD", "NEED", "NEXT",
    "ONLY", "OPEN", "SAID", "SAME", "SUCH", "TAKE", "USED", "WEEK",
    "WORK", "YEAR", "COME", "DOES", "DONE", "DOWN", "FIND", "FIRST",
    "GIVE", "GOES", "GONE", "KEEP", "KNEW", "KNOW", "LAST", "LESS",
    "LONG", "LOOK", "MAKE", "MANY", "MEAN", "BOTH", "CALL", "CAME",
    "CASE", "DAYS", "DEAL", "ELSE", "EVER", "FACT", "FALL", "FEEL",
    "FULL", "HELP", "HERE", "HIGH", "HOLD", "HOME", "HOPE", "IDEA",
    "JOHN", "JUST", "KIND", "LATE", "LIFE", "LINE", "LIST", "LIVE",
    "LOVE", "MOVE", "MUCH", "NEAR", "NICE", "PART", "PAST", "PLAN",
    "PLAY", "PLUS", "PUTS", "RATE", "READ", "REAL", "RISK", "ROLE",
    "ROOM", "RULE", "RUNS", "SALE", "SEEN", "SENT", "SHOW", "SIDE",
    "SIGN", "SORT", "SOON", "SORT", "STAY", "STEP", "STOP", "SURE",
    "TALK", "TELL", "TEST", "TIME", "TOLD", "TURN", "TYPE", "UPON",
    "VIEW", "WANT", "WAYS", "WEEK", "WENT", "WIDE", "WISE", "WISH",
    "WORD", "ZERO", "ABOVE", "ABOUT", "AFTER", "AGAIN", "ALONG",
    "AMONG", "BELOW", "SINCE", "THESE", "THOSE", "BEING", "COULD",
    "EVERY", "FOUND", "GREAT", "GROUP", "LARGE", "LATER", "MIGHT",
    "MONEY", "NEVER", "OFTEN", "OTHER", "PLACE", "POINT", "PRICE",
    "QUITE", "RANGE", "RIGHT", "ROUND", "SMALL", "SPACE", "STILL",
    "STUDY", "THEIR", "THERE", "THREE", "TIMES", "TOTAL", "UNDER",
    "UNTIL", "USING", "VALUE", "WHILE", "WOULD", "WRITE", "YEARS",
    "BASED", "BEGIN", "BRING", "BUILD", "CAUSE", "CLOSE", "COSTS",
    "COVER", "CROSS", "DAILY", "EARLY", "EARTH", "EIGHT", "ENJOY",
    "ENTER", "ERROR", "EXIST", "EXTRA", "FACE", "FIFTH", "FIFTY",
    "FINAL", "FIXED", "FOCUS", "FORCE", "FORMS", "FORTH", "FOUND",
    "GIVEN", "GOING", "GUESS", "HEART", "HEAVY", "HENCE", "HOUSE",
    "HUMAN", "KNOWN", "LEARN", "LEAVE", "LEVEL", "LIGHT", "LIMIT",
    "LOCAL", "LOWER", "LUCKY", "MAJOR", "MATCH", "MEDIA", "MINOR",
    "MINUS", "MODEL", "MONTH", "MOVED", "NIGHT", "NORTH", "NOTED",
    "OCCUR", "ORDER", "OWNER", "PAPER", "PARTS", "PHASE", "PHONE",
    "POWER", "PRESS", "PRIOR", "PROVE", "QUICK", "RAISE", "REACH",
    "READY", "REFER", "RELAX", "REPLY", "SOUTH", "SPEED", "SPEND",
    "SPLIT", "STAGE", "START", "STATE", "STOCK", "STORE", "SUPER",
    "TABLE", "TAKEN", "TASKS", "TEACH", "TERMS", "THESE", "THINK",
    "TODAY", "TOKEN", "TOPIC", "TOUGH", "TRACK", "TRADE", "TRAIL",
    "TREAT", "TREND", "TRIAL", "TRIED", "TRULY", "TRUST", "TRUTH",
    "TWICE", "ULTRA", "UPPER", "USERS", "USUAL", "VIDEO", "VISIT",
    "VITAL", "VOICE", "WASTE", "WATCH", "WATER", "WHERE", "WHICH",
    "WHOLE", "WORTH", "WRONG", "YIELD",
    # Finance terms that look like tickers
    "EPS", "IPO", "ETF", "SPY", "QQQ", "DIA", "IWM", "VIX", "GDP",
    "CPI", "FED", "SEC", "CEO", "CFO", "COO", "CTO", "LOL", "IMO",
    "FOMO", "HODL", "YOLO", "TLDR", "AFAIK", "IIRC", "ATH", "ATL",
    "EOD", "EOW", "EOY", "WSB", "OTC", "P&L", "ROI", "YTD", "YOY",
}


def load_tickers() -> dict[str, str]:
    """Return {ticker: company_name} for all US-listed stocks."""
    if CACHE_FILE.exists():
        try:
            with open(CACHE_FILE) as f:
                data = json.load(f)
            logger.info(f"Loaded {len(data)} tickers from cache")
            return data
        except Exception:
            pass

    logger.info("Fetching ticker list from SEC...")
    try:
        resp = httpx.get(
            "https://www.sec.gov/files/company_tickers.json",
            timeout=30,
            headers={"User-Agent": "StockMentionAgent research@example.com"},
        )
        resp.raise_for_status()
        raw = resp.json()
        tickers = {
            entry["ticker"]: entry["title"]
            for entry in raw.values()
            if re.match(r'^[A-Z]{1,5}$', entry["ticker"])
            and entry["ticker"] not in COMMON_WORD_BLOCKLIST
        }
        with open(CACHE_FILE, "w") as f:
            json.dump(tickers, f)
        logger.info(f"Fetched and cached {len(tickers)} tickers")
        return tickers
    except Exception as e:
        logger.error(f"Failed to fetch tickers: {e}. Using fallback list.")
        return _fallback_tickers()


def _fallback_tickers() -> dict[str, str]:
    return {
        "AAPL": "Apple Inc", "MSFT": "Microsoft Corporation",
        "GOOGL": "Alphabet Inc", "AMZN": "Amazon.com Inc",
        "NVDA": "NVIDIA Corporation", "META": "Meta Platforms Inc",
        "TSLA": "Tesla Inc", "BRK": "Berkshire Hathaway",
        "JPM": "JPMorgan Chase", "V": "Visa Inc",
        "UNH": "UnitedHealth Group", "JNJ": "Johnson & Johnson",
        "XOM": "Exxon Mobil", "WMT": "Walmart Inc",
        "MA": "Mastercard", "PG": "Procter & Gamble",
        "HD": "Home Depot", "CVX": "Chevron Corporation",
        "LLY": "Eli Lilly", "ABBV": "AbbVie Inc",
        "MRK": "Merck & Co", "KO": "Coca-Cola Company",
        "PEP": "PepsiCo Inc", "AVGO": "Broadcom Inc",
        "COST": "Costco Wholesale", "AMD": "Advanced Micro Devices",
        "TMO": "Thermo Fisher Scientific", "MCD": "McDonald's",
        "CSCO": "Cisco Systems", "ACN": "Accenture",
        "BAC": "Bank of America", "CRM": "Salesforce",
        "ADBE": "Adobe Inc", "DIS": "Walt Disney",
        "NFLX": "Netflix Inc", "INTC": "Intel Corporation",
        "VZ": "Verizon Communications", "CMCSA": "Comcast",
        "TXN": "Texas Instruments", "NKE": "Nike Inc",
        "PM": "Philip Morris", "NEE": "NextEra Energy",
        "RTX": "Raytheon Technologies", "QCOM": "Qualcomm",
        "UPS": "United Parcel Service", "HON": "Honeywell",
        "LOW": "Lowe's Companies", "IBM": "IBM",
        "GS": "Goldman Sachs", "CAT": "Caterpillar",
        "BA": "Boeing", "MMM": "3M Company",
        "AMT": "American Tower", "SBUX": "Starbucks",
        "SPCE": "Virgin Galactic", "GME": "GameStop",
        "AMC": "AMC Entertainment", "BB": "BlackBerry",
        "PLTR": "Palantir Technologies", "RIVN": "Rivian Automotive",
        "LCID": "Lucid Group", "SOFI": "SoFi Technologies",
        "HOOD": "Robinhood Markets", "COIN": "Coinbase",
        "MSTR": "MicroStrategy", "ARKK": "ARK Innovation ETF",
    }
