"""Very small language detector for en / ms / zh."""
import re

_CJK = re.compile(r"[一-鿿]")
_WORD = re.compile(r"[a-z]+")

MALAY_MARKERS = {
    "saya", "nak", "tak", "boleh", "berapa", "bila", "mana", "pesanan", "penghantaran", "barang",
    "terima", "kasih", "apa", "bagaimana", "macam", "untuk", "dengan", "sudah", "belum", "kenapa",
    "mahu", "hendak", "waranti", "pulangkan", "bayaran", "tolong", "lama", "ada", "dan", "yang",
    "ini", "itu", "tidak", "awak", "anda", "hantar", "alamat", "batal", "rosak", "pulang",
}
ENGLISH_MARKERS = {
    "the", "is", "my", "where", "what", "how", "you", "your", "do", "does", "can", "order", "when",
    "i", "a", "and", "please", "return", "shipping", "long",
}

LANG_NAMES = {"en": "English", "ms": "Bahasa Melayu", "zh": "Simplified Chinese"}


def detect_language(text: str) -> str:
    if _CJK.search(text or ""):
        return "zh"
    words = _WORD.findall((text or "").lower())
    ms = sum(w in MALAY_MARKERS for w in words)
    en = sum(w in ENGLISH_MARKERS for w in words)
    return "ms" if ms > en else "en"
