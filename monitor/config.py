"""Che cosa seguire. Questo è il file da modificare per cambiare aziende, temi e parole chiave."""

COMPANIES = {
    # ticker: nome, codice SEC (CIK), modi in cui il nome compare nei titoli
    "LMT": {"name": "Lockheed Martin", "cik": 936468, "match": r"\blockheed\b|\$LMT\b|\bNYSE:\s*LMT\b"},
    "CRM": {"name": "Salesforce", "cik": 1108524, "match": r"\bsalesforce\b|\bagentforce\b|\bNYSE:\s*CRM\b"},
    "BA": {"name": "Boeing", "cik": 12927, "match": r"\bboeing\b|\bNYSE:\s*BA\b"},
    "OKLO": {"name": "Oklo", "cik": 1849056, "match": r"\boklo\b"},
}

TOPICS = {
    "WAR": {
        "name": "Guerra",
        "match": r"\b(war|wars|warfare|missiles?|air ?strikes?|drone (strike|attack)s?|cease-?fire|truce|invasion|invades?|"
                 r"troops|military|bomb(ing|ed|s)?|shelling|offensive|warships?|NATO|pentagon|defen[cs]e (ministry|minister|secretary)|"
                 r"air defen[cs]e|hostilities|warheads?)\b",
        # parole che somigliano alla guerra ma non lo sono
        "exclude": r"\b(price|trade|culture|bidding|star|console|streaming|talent) wars?\b|world war (i|ii|1|2|one|two)\b|"
                   r"\b(war (movie|film|game|memorial|hero|crimes museum))\b|\b(nfl|nba|premier league|super bowl)\b",
        "gdelt": '("missile strike" OR airstrike OR ceasefire OR "drone attack" OR invasion OR "military operation" OR "defense ministry")',
        "google": '(missile OR airstrike OR ceasefire OR invasion OR "drone attack" OR NATO)',
    },
    "AI": {
        "name": "AI",
        "match": r"\bA\.?I\b\.?|\bartificial intelligence\b|\b(openai|anthropic|deepmind|nvidia|chatgpt|gemini|mistral|xai|deepseek|"
                 r"large language models?|LLMs?|data cent(er|re)s?)\b",
        "exclude": r"\bgemini (horoscope|zodiac)\b|\bair india\b",
        "gdelt": '("artificial intelligence" OR OpenAI OR Anthropic OR Nvidia OR DeepMind)',
        "google": '("artificial intelligence" OR OpenAI OR Anthropic OR Nvidia)',
    },
    "NUC": {
        "name": "Nucleare",
        "match": r"\b(nuclear (power|energy|reactors?|plants?|fuel|stations?|industry|regulat\w+|fission|fusion)|small modular reactors?|SMRs?|"
                 r"micro-?reactors?|uranium|HALEU|NRC|nuclear regulatory|reactors?)\b",
        "exclude": r"\bnuclear (family|option)\b",
        "gdelt": '("nuclear reactor" OR "nuclear power" OR "nuclear energy" OR "small modular reactor" OR uranium)',
        "google": '("nuclear reactor" OR "nuclear power" OR "small modular reactor" OR uranium)',
    },
}

# Per guerra, AI e nucleare una notizia passa se arriva da una di queste testate
# oppure se la riportano almeno tre siti diversi.
TRUSTED = {
    "reuters.com", "apnews.com", "bbc.com", "bbc.co.uk", "ft.com", "wsj.com", "nytimes.com", "washingtonpost.com",
    "bloomberg.com", "cnbc.com", "theguardian.com", "aljazeera.com", "politico.com", "politico.eu", "axios.com",
    "cnn.com", "nbcnews.com", "cbsnews.com", "abcnews.go.com", "npr.org", "dw.com", "france24.com", "economist.com",
    "defensenews.com", "breakingdefense.com", "defenseone.com", "janes.com", "twz.com", "flightglobal.com",
    "aviationweek.com", "spacenews.com", "world-nuclear-news.org", "ans.org", "utilitydive.com", "powermag.com",
    "techcrunch.com", "theverge.com", "arstechnica.com", "wired.com", "technologyreview.com", "theinformation.com",
    "marketwatch.com", "barrons.com", "businesswire.com", "prnewswire.com", "globenewswire.com",
    "ansa.it", "ilsole24ore.com", "nrc.gov", "war.gov", "defense.gov", "sec.gov", "energy.gov", "faa.gov",
}

TIMEZONE = "Europe/Rome"
FIRST_HOUR = 8      # primo controllo
LAST_HOUR = 3       # ultimo controllo, dopo mezzanotte

KEEP_DAYS = 7       # quanto restano le notizie nell'app
MAX_ITEMS = 700
MAX_ALERTS = 8      # notizie per messaggio Telegram; le altre restano nell'app
CONTRACT_HIGH = 500_000_000     # contratti del Pentagono: da qui in su importanza alta
CONTRACT_MEDIUM = 50_000_000
