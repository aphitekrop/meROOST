"""Unicode hashtags, kept separate from URLs and normalized for exact lookup."""
import re
import unicodedata

HASHTAG = re.compile(r"(?<![\w/#@])#(\w{1,64})(?!\w)", re.UNICODE)
URL = re.compile(r"https?://\S+", re.IGNORECASE)


def extract_hashtags(text: str) -> list[str]:
    clean = URL.sub(" ", unicodedata.normalize("NFKC", text))
    return sorted({m.group(1).casefold() for m in HASHTAG.finditer(clean)})
