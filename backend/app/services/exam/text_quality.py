import re
from collections import Counter


ENGLISH_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "for", "from", "had", "has", "have",
    "he", "her", "hers", "him", "his", "if", "in", "into", "is", "it", "its", "itself", "of", "on", "or",
    "our", "ours", "she", "that", "the", "their", "theirs", "them", "they", "this", "those", "to", "was",
    "we", "were", "what", "when", "where", "which", "who", "why", "will", "with", "you", "your", "yours",
}

KOREAN_STOPWORDS = {
    "그리고", "그러나", "또한", "대한", "대한", "에서", "으로", "하기", "하는", "하다", "이다", "있는", "있다", "없다",
    "통해", "관련", "위한", "경우", "이때", "해당", "내용", "자료", "설명", "다음", "아래", "이상", "이하", "부분",
}

PDF_ARTIFACT_STOPWORDS = {
    "address", "appendix", "chapter", "copyright", "edition", "email", "example", "figure", "footer",
    "header", "http", "https", "isbn", "page", "section", "table", "www", "com", "org", "edu", "net",
}

LOW_QUALITY_TOKENS = {
    "class", "lecture", "making", "overview", "prof", "professor", "slide", "slides", "teacher",
    "making", "chapter", "introduction", "intro", "summary", "note", "notes", "ppt",
}

NOISY_SUBSTRINGS = {
    "bjseok", "hansung", "교수", "교수님", "석병진", "제시된", "수준에서", "것들로",
}

KOREAN_TRAILING_PARTICLES = ("가", "이", "은", "는", "을", "를", "에", "와", "과", "로", "도")
KOREAN_PARTICLE_ENDINGS = (
    "가", "이", "은", "는", "을", "를", "에", "에서", "에게", "와", "과", "로", "으로", "도", "만", "의",
)
AFFILIATION_KEYWORDS = {"대학교", "대학원", "학과", "학부", "교수", "교수님"}
GENERIC_FRAGMENT_TOKENS = {
    "다수의", "동시에", "오늘날", "대부분", "있다면", "없다면", "중인", "이때", "이것이", "가능해질",
    "때까지", "통해", "통한", "위한", "하려면", "하도록", "못하도록", "접근하면", "접근하여", "대기하지",
    "서비스", "루틴을", "실행하여",
}
FRAGMENT_SUFFIXES = (
    "하면", "하며", "하는", "되고", "되면", "된다", "될", "하여", "해서", "하도록", "되도록",
    "때까지", "중인", "가능해질", "못하도록", "접근하면", "접근하여", "대기하지",
)
AWKWARD_PATTERNS = (
    r"쓰기(?:를)?\s+접근",
    r"읽기(?:를)?\s+접근",
    r"들어오지\s+못하도록",
    r"가능해질\s+때까지",
    r"[A-Za-z0-9_]+에\s+동시에\s+접근",
)

STOPWORDS = ENGLISH_STOPWORDS | KOREAN_STOPWORDS | PDF_ARTIFACT_STOPWORDS | LOW_QUALITY_TOKENS


def is_meaningful_term(term: str) -> bool:
    value = re.sub(r"\s+", " ", term.strip().lower())
    if not value or value in STOPWORDS:
        return False
    if len(value) < 3:
        return False
    if len(value) > 80:
        return False
    if len(value.split()) > 6:
        return False
    if value.isdigit():
        return False
    if re.fullmatch(r"[0-9\-_.]+", value):
        return False
    if not re.search(r"[a-z가-힣]", value):
        return False
    if any(token in value for token in ["?", ":", ";"]):
        return False
    if re.fullmatch(r"(.)\1{2,}", value):
        return False
    return True


def contains_low_quality_language(text: str) -> bool:
    lowered = re.sub(r"\s+", " ", text.strip().lower())
    tokens = re.findall(r"[a-z가-힣][a-z가-힣0-9_-]*", lowered)
    return (
        any(token in LOW_QUALITY_TOKENS for token in tokens)
        or any(fragment in lowered for fragment in NOISY_SUBSTRINGS)
        or any(pattern and re.search(pattern, lowered) for pattern in AWKWARD_PATTERNS)
    )


def looks_like_sentence_fragment(text: str) -> bool:
    lowered = re.sub(r"\s+", " ", text.strip().lower())
    if not lowered:
        return False
    if any(pattern and re.search(pattern, lowered) for pattern in AWKWARD_PATTERNS):
        return True

    tokens = re.findall(r"[a-z가-힣][a-z가-힣0-9_-]*", lowered)
    if any(token in GENERIC_FRAGMENT_TOKENS for token in tokens):
        return True
    if any(token.endswith(FRAGMENT_SUFFIXES) for token in tokens if len(token) >= 3):
        return True

    particle_like = sum(1 for token in tokens if len(token) >= 2 and token.endswith(KOREAN_PARTICLE_ENDINGS))
    if len(tokens) >= 2 and particle_like >= 2:
        return True
    return False


def clean_pdf_text(text: str) -> str:
    cleaned_lines: list[str] = []
    raw_lines = [line.strip() for line in text.splitlines()]

    for line in raw_lines:
        normalized = re.sub(r"\s+", " ", line).strip()
        lowered = normalized.lower()
        if not normalized:
            if cleaned_lines and cleaned_lines[-1] != "":
                cleaned_lines.append("")
            continue
        if "@" in normalized or "http://" in lowered or "https://" in lowered or "www." in lowered:
            continue
        if re.fullmatch(r"[\d\W_]+", normalized):
            continue
        if len(normalized) <= 40 and any(keyword in normalized for keyword in AFFILIATION_KEYWORDS):
            continue
        if len(normalized) <= 20 and any(fragment in lowered for fragment in NOISY_SUBSTRINGS):
            continue
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{1,30}", normalized):
            continue
        cleaned_lines.append(normalized)

    cleaned = "\n".join(cleaned_lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def is_preferred_keyword_term(term: str) -> bool:
    value = re.sub(r"\s+", " ", term.strip())
    lowered = value.lower()
    if not is_meaningful_term(value):
        return False
    if contains_low_quality_language(value):
        return False
    if looks_like_sentence_fragment(value):
        return False
    if len(value.split()) > 4:
        return False
    if " " in value and value.endswith(KOREAN_TRAILING_PARTICLES):
        return False
    return True


def select_preferred_terms(terms: list[str], limit: int = 8) -> list[str]:
    preferred = sanitize_terms([term for term in terms if is_preferred_keyword_term(term)], limit=limit)
    if preferred:
        return preferred
    return sanitize_terms(terms, limit=limit)


def sanitize_terms(terms: list[str], limit: int = 8) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for term in terms:
        value = re.sub(r"\s+", " ", str(term).strip())
        if not is_meaningful_term(value):
            continue
        if contains_low_quality_language(value) or looks_like_sentence_fragment(value):
            continue
        lowered = value.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        cleaned.append(value)
        if len(cleaned) >= limit:
            break
    return cleaned


def extract_candidate_terms(text: str, limit: int = 8) -> list[str]:
    words = re.findall(r"[0-9A-Za-z가-힣][0-9A-Za-z가-힣_-]{1,}", text.lower())
    counts: Counter[str] = Counter()

    for word in words:
        if is_meaningful_term(word):
            counts[word] += 1

    ranked = [word for word, _ in counts.most_common(limit * 3)]
    return sanitize_terms(ranked, limit=limit)


def extract_candidate_phrases(text: str, limit: int = 8) -> list[str]:
    counts: Counter[str] = Counter()
    sentence_candidates = [segment.strip() for segment in re.split(r"(?<=[.!?])\s+|\n+", text) if segment.strip()]

    for sentence in sentence_candidates:
        tokens = re.findall(r"[A-Za-z가-힣][A-Za-z가-힣0-9_-]*", sentence)
        if len(tokens) < 2:
            continue
        for size in (3, 2):
            for start in range(0, len(tokens) - size + 1):
                phrase_tokens = tokens[start : start + size]
                normalized_tokens = [token.strip() for token in phrase_tokens]
                if not all(is_meaningful_term(token) for token in normalized_tokens):
                    continue
                phrase = " ".join(normalized_tokens)
                if not is_preferred_keyword_term(phrase):
                    continue
                counts[phrase] += size

    ranked = [phrase for phrase, _ in counts.most_common(limit * 3)]
    return select_preferred_terms(ranked, limit=limit)


def extract_topic_label(text: str, keywords: list[str] | None = None) -> str:
    phrase_candidates = extract_candidate_phrases(text, limit=3)
    if phrase_candidates:
        return ", ".join(phrase_candidates[:2])

    keyword_candidates = sanitize_terms(keywords or [], limit=3)
    if keyword_candidates:
        return ", ".join(keyword_candidates[:2])

    sentence_candidates = re.split(r"(?<=[.!?])\s+|\n+", text)
    for sentence in sentence_candidates:
        terms = extract_candidate_terms(sentence, limit=3)
        if terms:
            return ", ".join(terms[:2])

    terms = extract_candidate_terms(text, limit=3)
    if terms:
        return ", ".join(terms[:2])
    return "자료 핵심 개념"
