from functools import lru_cache
import re
from typing import Optional

from src.config import PROTECTED_TECH_TOKENS, STOPWORDS_ID, TECH_NORMALIZATION_RULES

try:
    from Sastrawi.Stemmer.StemmerFactory import StemmerFactory as _StemmerFactory
    _SASTRAWI_STEMMER = _StemmerFactory().create_stemmer()
except Exception:
    _SASTRAWI_STEMMER = None

_FALLBACK_PREFIXES = ("meng", "meny", "men", "mem", "me", "peng", "peny", "pen", "pem", "ber", "per", "ter", "di", "ke", "se")
_FALLBACK_SUFFIXES = ("kannya", "annya", "inya", "kan", "an", "i", "nya")


@lru_cache(maxsize=32768)
def _stem_id_word(word: str) -> str:
    """Stemming satu kata Bahasa Indonesia menggunakan Sastrawi (Nazief-Adriani) dengan cache."""
    if _SASTRAWI_STEMMER is not None:
        return _SASTRAWI_STEMMER.stem(word)

    stemmed = word
    for suf in _FALLBACK_SUFFIXES:
        if stemmed.endswith(suf) and len(stemmed) - len(suf) >= 4:
            stemmed = stemmed[:-len(suf)]
            break
    for pre in _FALLBACK_PREFIXES:
        if stemmed.startswith(pre) and len(stemmed) - len(pre) >= 4:
            stemmed = stemmed[len(pre):]
            break
    return stemmed


class TextPreprocessor:
    def __init__(self, use_stemming: bool = True):
        self.rules = TECH_NORMALIZATION_RULES
        self.stopwords = STOPWORDS_ID
        self.protected_tokens = PROTECTED_TECH_TOKENS
        self.use_stemming = use_stemming

    def stem_token(self, token: str) -> str:
        """
        Melakukan stemming selektif pada token Bahasa Indonesia sambil melindungi
        token teknis, kode alfanumerik, angka desimal, merek, dan istilah pendek.
        """
        if not token or len(token) <= 3:
            return token
        if "." in token or any(ch.isdigit() for ch in token):
            return token
        if token in self.protected_tokens:
            return token
        return _stem_id_word(token)

    def clean_text(self, text: str, use_stemming: Optional[bool] = None) -> str:
        apply_stem = self.use_stemming if use_stemming is None else use_stemming
        text = str(text).lower()
        text = re.sub(r'(\d),(\d)', r'\1.\2', text)
        for pattern, replacement in self.rules.items():
            text = re.sub(pattern, replacement, text)
        text = re.sub(r'[^a-z0-9.\s]', ' ', text)
        text = re.sub(r'(?<!\d)\.|\.(?!\d)', ' ', text)

        tokens = []
        for w in text.split():
            if w in self.stopwords:
                continue
            if apply_stem:
                w = self.stem_token(w)
                if w in self.stopwords:
                    continue
            tokens.append(w)
        return " ".join(tokens)
