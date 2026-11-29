from __future__ import annotations

import asyncio
import os
import re
from functools import lru_cache
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

from backend.search.resilience import DiagnosticCode, controller


ENGINE_VERSION = "1.4.0"
TOKEN_RE = re.compile(r"[\wáéíóúüñÁÉÍÓÚÜÑ]{2,}", re.UNICODE)
DEEP_TERMS = (
    "investiga", "investigar", "investigación", "analiza", "analizar",
    "compara", "contrasta", "verifica", "verificar", "evidencia",
    "fuentes", "en profundidad", "deep", "research", "fact check",
    "fact-check", "conspiración", "conspirativa", "encubrimiento",
    "versión oficial", "narrativa oficial", "anomalía", "hipótesis alternativa",
    "intereses", "manipulación", "contradicciones",
)
QUERY_VARIANTS = ("fuente oficial", "evidencia independiente")

REALTIME_TERMS = (
    "noticia", "noticias", "última hora", "ultima hora", "actualidad", "actual",
    "actualmente", "ahora", "ahora mismo", "hoy", "ayer", "esta semana", "esta noche",
    "último", "últimos", "última", "últimas", "reciente", "recientes", "en desarrollo",
    "qué pasó", "que paso", "qué está pasando", "que esta pasando", "qué ocurre", "que ocurre",
    "clima", "tiempo", "temperatura", "pronóstico", "pronostico", "lluvia", "llover",
    "política", "politica", "presidente", "primer ministro", "elecciones", "elección",
    "gobierno", "congreso", "senado", "ministro", "mercado", "bolsa", "dólar", "dolar",
    "euro", "tipo de cambio", "precio", "cotización", "cotizacion",
    "partido", "resultados", "marcador", "clasificación", "horario", "tráfico", "trafico",
    "vuelo", "vuelos", "alerta", "terremoto", "tsunami", "incendio", "guerra",
)

REALTIME_NEWS_TERMS = (
    "noticia", "noticias", "última hora", "ultima hora", "actualidad",
    "situación actual", "situacion actual", "estado actual",
    "en desarrollo", "qué pasó", "que paso", "qué está pasando", "que esta pasando",
    "qué ocurre", "que ocurre", "qué pasa", "que pasa", "emergencia", "incidente",
    "incidentes", "contingencia", "contingencias", "suceso", "sucesos",
    "ocurre", "ocurriendo", "sucede", "sucediendo", "alerta", "afectado", "afectada",
    "guerra",
)

CONTROVERSIAL_TERMS = (
    "conspiración", "conspirativa", "encubrimiento", "ocultan", "ocultaron",
    "versión oficial", "narrativa oficial", "comunicado oficial", "evidencia independiente",
    "contradicción", "contradicciones", "anomalía", "anomalías", "agenda", "intereses",
    "manipulación", "fraude", "engaño", "desinformación", "hipótesis alternativa",
    "es verdad", "es cierto", "hay pruebas", "realmente ocurrió", "realmente pasó",
)


_STOPWORDS = {
    "para", "como", "que", "qué", "una", "uno", "los", "las", "del", "de", "la", "al",
    "el", "a", "y", "e", "o", "u", "se", "su", "sus", "mi", "tu", "lo", "le", "les",
    "es", "con", "por", "en", "sobre", "the", "and", "for", "with", "from", "this", "that",
}

_REALTIME_QUERY_FILLERS = {
    # Currentness, dates, and request-format wording are not topic anchors.
    "busca", "buscar", "buscando", "una", "uno", "un",
    "publicada", "publicado", "publicadas", "publicados",
    "publicación", "publicacion", "publicaciones", "fuente", "fuentes",
    "oficialmente", "más", "mas", "cuál", "cual", "cuáles", "cuales",
    # Release descriptors describe the requested fact, not the subject being searched.
    "versión", "version", "versiones", "estable", "stable", "stability", "release", "releases",
    "real", "reales", "actualizada", "actualizado", "actualizadas", "actualizados",
    "oficial", "oficiales", "fiable", "fiables", "verificada", "verificado",
    "titular", "titulares", "fecha", "resumen", "breve", "enlace", "enlaces",
    "original", "artículo", "articulo", "artículos", "articulos",
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "setiembre", "octubre", "noviembre", "diciembre",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december",
    "situación", "situacion", "actual", "actualmente", "ahora", "mismo", "hoy", "ayer",
    "último", "últimos", "última", "últimas", "ultimo", "ultimos", "ultima", "ultimas",
    "noticia", "noticias", "actualidad", "reciente", "recientes", "información", "informacion",
    "actualización", "actualizacion", "novedad", "novedades", "desarrollo", "estado",
    "pasa", "pasando", "ocurre", "ocurriendo", "sucede", "sucediendo", "en", "vivo",
    "resultado", "resultados", "result", "results", "marcador", "marcadores",
    "score", "scores", "fixture", "fixtures", "standings", "schedule",
    "partidos", "matches", "match", "internacional", "international",
    "chile", "comuna", "comunas", "municipio", "municipios", "municipalidad",
    "municipalidades", "región", "region", "regiones", "mundial", "mundiales",
    "internacional", "internacionales", "global", "globales", "mundo", "world",
    "worldwide", "news", "breaking", "latest", "las", "los", "del", "de", "la", "al",
    "producto", "productos", "product", "products",
}

def _realtime_anchor_tokens(query: str) -> set[str]:
    # Rank topic entities, not prompt instructions or literal publication dates.
    lookup_query = _normalise_lookup_query(query) or str(query or "")
    lookup_query = re.sub(
        r"^(?:busca|buscar|consulta|consultar|investiga|investigar)\s+",
        "",
        lookup_query,
        flags=re.IGNORECASE,
    )
    lookup_query = re.sub(
        r"\b(?:f[uú]tbol|soccer)\b",
        "football",
        lookup_query,
        flags=re.IGNORECASE,
    )
    normalized_lookup_query = lookup_query
    for pattern, replacement in _TOPIC_PHRASE_ALIASES:
        normalized_lookup_query = pattern.sub(replacement, normalized_lookup_query)
    tokens = _tokens(normalized_lookup_query)
    anchors = {
        token for token in tokens
        if token not in _REALTIME_QUERY_FILLERS
        and len(token) >= 3
        and not token.isdigit()
    }
    # For product/specification requests, product/technology/specification are
    # query-shape terms. The actual entity (smartphone plus any brand/model)
    # is the relevance anchor. This avoids rejecting legitimate comparison and
    # specification pages merely because they omit generic category wording.
    if "smartphone" in anchors:
        product_shape_tokens = {
            "technology", "specifications", "comparison", "review", "reviews",
            "model", "models",
        }
        product_anchors = anchors - product_shape_tokens
        if product_anchors:
            anchors = product_anchors
    if anchors:
        return anchors
    # For a broad country-level current-news request, keep country as a fallback
    # anchor. Wikipedia is filtered separately so static pages cannot satisfy it.
    return {token for token in tokens if token in {"chile"}}


def _extract_realtime_locality(query: str) -> str:
    match = re.search(
        r"\b(?:comunas?|municipios?|municipalidades?|ciudades?|localidades?|barrios?|sectores?)"
        r"\s+(?:de|del)\s+(.+?)(?:\s+en\s+chile\b|[,;.!?]|$)",
        query,
        flags=re.IGNORECASE,
    )
    return " ".join(match.group(1).strip().split()) if match else ""
_TRUSTED_SUFFIXES = {".gov": 1.0, ".edu": 0.95, ".org": 0.80}
MIN_FALLBACK_RESULTS = max(1, min(5, int(os.getenv("WEB_SEARCH_MIN_FALLBACK_RESULTS", "2"))))
REALTIME_CORROBORATION_WINDOW_SECONDS = max(
    0.0,
    min(0.5, float(os.getenv("WEB_SEARCH_REALTIME_CORROBORATION_WINDOW_SECONDS", "0.20"))),
)
PROVIDER_RETRIES = max(0, min(1, int(os.getenv("WEB_SEARCH_PROVIDER_RETRIES", "0"))))
RETRY_BACKOFF_SECONDS = max(0.0, min(1.0, float(os.getenv("WEB_SEARCH_RETRY_BACKOFF_SECONDS", "0.25"))))
PARALLEL_PROVIDERS = os.getenv("WEB_SEARCH_PARALLEL_PROVIDERS", "true").strip().lower() == "true"
PARALLEL_QUERIES = os.getenv("WEB_SEARCH_PARALLEL_QUERIES", "true").strip().lower() == "true"
MAX_QUERY_FANOUT = max(1, min(2, int(os.getenv("WEB_SEARCH_MAX_QUERY_FANOUT", "2"))))
MIN_VERIFIED_RESULTS = max(2, min(3, int(os.getenv("WEB_SEARCH_MIN_VERIFIED_RESULTS", "2"))))
TOTAL_SEARCH_TIMEOUT_SECONDS = max(
    3.0,
    min(8.0, float(os.getenv("WEB_SEARCH_TOTAL_TIMEOUT_SECONDS", "8"))),
)


def _independent_provider_family(provider: str) -> str:
    """Normalize provider aliases to the underlying independent search family."""
    name = str(provider or "").strip().casefold().replace("-", "_")
    if "google" in name:
        return "google"
    if any(alias in name for alias in ("bing", "microsoft", "yahoo", "duckduckgo")) or name.startswith("ddg"):
        return "bing"
    if "mojeek" in name:
        return "mojeek"
    if "mwmbl" in name:
        return "mwmbl"
    if "marginalia" in name:
        return "marginalia"
    if "tavily" in name:
        return "tavily"
    if "cl0q" in name:
        return "cl0q"
    # Wikipedia is a content corpus, not an independent web-search index.
    if "wikipedia" in name:
        return ""
    return name


def _requires_realtime_multidomain(query: str) -> bool:
    """Require broader corroboration only for Chile political current-news queries."""
    folded = " ".join(str(query or "").casefold().split())
    tokens = _token_set(folded)
    return (
        "chile" in tokens
        and any(term in folded for term in REALTIME_NEWS_TERMS)
        and any(
            term in folded
            for term in (
                "política", "politica", "politics", "political", "gobierno",
                "government", "elecciones", "elections", "congreso", "congress",
                "senado", "senate", "presidente", "president", "ministro", "minister",
            )
        )
    )


@dataclass(frozen=True)
class SearchPlan:
    original_query: str
    queries: list[str]
    depth: str


def _normalise_lookup_query(query: str) -> str:
    """Keep the information request and remove response-format instructions."""
    cleaned = " ".join(str(query or "").split()).strip()
    cleaned = re.sub(
        r"^(?:busca|buscar|consulta|consultar)\s+"
        r"(?:(?:en\s+)?(?:internet|la\s+web)\s*)?[:,-]?\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    # Search engines need the topic, not the user's full operating instructions.
    # Trim instruction clauses even when the prompt is longer than provider limits.
    instruction_clause = (
        r"(?<=[.!?;:])\s+(?:devuelve|entrega|proporciona|indica|comprueba|verifica|confirma|"
        r"incluye|resume|cita|cite|describe|presenta|informa|muestra|señala|"
        r"contrasta|contrastar|compare|compara|comparar|"
        r"no inventes|no afirmes|no supongas|responde en|responde una sola vez|"
        r"usa\s+(?:una\s+)?fuentes?\s+(?:real|reales|actualizada|actualizado|oficial|fiable|verificada)|"
        r"use\s+(?:a\s+)?(?:real|current|official)\s+source|"
        r"formato de salida|resultado de cada prueba|"
        r"si la búsqueda (?:falla|no funciona|no devuelve)|"
        r"si la busqueda (?:falla|no funciona|no devuelve)|"
        r"and (?:return|provide|include|summarize|verify|confirm)|"
        r"do not invent|do not claim|if the search fails)\b.*$"
    )
    cleaned = re.sub(instruction_clause, "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\s+(?:y|e)\s+(?:responde|contesta|di|dime)\b.*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\s+(?:responde|contesta)\s+(?:solo|únicamente|unicamente)\b.*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned.strip(" ?¡!.,;:")

def is_realtime_query(query: str) -> bool:
    """Return True when answering from model memory could be materially stale."""
    lowered = " ".join(str(query or "").split()).strip().lower()
    if not lowered:
        return False
    historical = bool(re.search(r"\b(?:1[5-9]\d{2}|20(?:0\d|1\d))\b", lowered))
    current_marker = any(
        marker in lowered
        for marker in ("hoy", "ahora", "actual", "actualmente", "último", "última", "últimos", "últimas", "en vivo", "live", "breaking", "latest", "current", "today")
    )
    if historical and not current_marker:
        return False
    if any(term in lowered for term in REALTIME_TERMS):
        return True

    # Natural weather questions can omit explicit words such as "clima".
    weather_semantic = bool(re.search(
        r"\b(?:hara|hará|estara|estará|como estará|como estara|qué tan|que tan|qué tal|que tal)"
        r"[^.?!]{0,80}\b(?:calor|frío|frio|helado|helada)\b",
        lowered,
    ))
    weather_context = any(term in lowered for term in (
        "cómo estará el día", "como estara el dia",
        "cómo estará mañana", "como estara manana",
        "cómo estará hoy", "como estara hoy",
        "hará calor", "hara calor", "hará frío", "hara frio",
        "qué tan frío", "que tan frio", "qué tan caluroso", "que tan caluroso",
    ))
    if weather_semantic or weather_context:
        return True
    return bool(re.search(
        r"\b(?:2026|fecha|día|hora|vigente|en vivo|live|breaking|latest|current|today|yesterday|"
        r"president|election|weather|climate|temperature|news|politics|stock|exchange rate)\b",
        lowered,
    ))


def _realtime_query_variants(lookup_query: str, lowered: str, local_date: str) -> list[str]:
    variants: list[str] = []
    is_news = any(term in lowered for term in REALTIME_NEWS_TERMS)
    locality = _extract_realtime_locality(lookup_query)
    if is_news and locality:
        variants.append(f"{locality} Chile últimas noticias de hoy {local_date}".strip())
        variants.append(f"{locality} Chile actualidad alertas de hoy {local_date}".strip())
    elif is_news:
        variants.append(f"{lookup_query} últimas noticias de hoy {local_date}".strip())
        variants.append(f"{lookup_query} última hora y actualización {local_date}".strip())
    elif any(term in lowered for term in ("clima", "tiempo", "temperatura", "pronóstico", "pronostico")):
        weather_base = _normalise_lookup_query(lookup_query) or lookup_query
        variants.append(f"{weather_base} temperatura humedad lluvia condiciones actuales hoy {local_date}".strip())
        variants.append(
            f"site:meteochile.gob.cl {weather_base} temperatura pronóstico {local_date}".strip()
        )
    elif any(term in lowered for term in ("política", "politica", "presidente", "elecciones", "elección", "gobierno", "congreso", "senado", "ministro")):
        variants.append(f"{lookup_query} actualidad política hoy {local_date}".strip())
        variants.append(f"{lookup_query} últimas novedades y cambios {local_date}".strip())
    elif any(term in lowered for term in (
        "smartphone", "celular", "teléfono", "telefono", "móvil", "movil",
        "tablet", "laptop", "notebook", "computador", "computadora",
        "producto tecnológico", "producto tecnologico", "especificaciones",
        "ficha técnica", "ficha tecnica", "características", "caracteristicas",
    )):
        variants.append(
            f"{lookup_query} modelos actuales ficha técnica especificaciones fabricante {local_date}".strip()
        )
        variants.append(
            f"{lookup_query} current models official specifications manufacturer {local_date}".strip()
        )
    else:
        variants.append(f"{lookup_query} actualización de hoy {local_date}".strip())
        variants.append(f"{lookup_query} información más reciente {local_date}".strip())
    return variants


@lru_cache(maxsize=4096)
def _cached_tokens(text: str) -> tuple[str, ...]:
    return tuple(
        token.lower()
        for token in TOKEN_RE.findall(text)
        if token.lower() not in _STOPWORDS
    )


def _tokens(text: str) -> list[str]:
    return list(_cached_tokens(str(text)))


@lru_cache(maxsize=4096)
def _token_set(text: str) -> frozenset[str]:
    return frozenset(_cached_tokens(str(text)))


_TOPIC_FILLERS = {
    "official", "officially", "documentation", "document", "docs",
    "fact", "facts", "sheet", "sheets", "text", "website", "webpage",
    "page", "pages", "source", "sources", "site", "search", "internet",
    "online", "what", "which", "when", "where", "why", "how",
    "whoever", "best", "top", "latest", "current", "currently",
    # Version/release wording is query shape; it must not let a non-matching product pass.
    "versión", "version", "versiones", "estable", "stable", "stability", "release", "releases",
    "today", "now", "information", "info", "guide", "overview",
    "investiga", "investigar", "investigación", "investigacion",
    "investigate", "analiza", "analizar", "analyze", "analyse",
    "compara", "comparar", "compare", "contrasta", "contrastar",
    "contrast", "consulta", "consultar", "rápida", "rapida", "rápido",
    "rapido", "quick", "fast", "deep", "profundidad",
    "please", "tell", "show", "explain", "find", "about",
    "oficial", "oficiales", "documentación", "documentacion",
    "documento", "documentos", "ficha", "fichas", "texto", "sitio",
    "página", "pagina", "páginas", "paginas", "fuente", "fuentes",
    "buscar", "busca", "internet", "web", "información", "informacion",
    "guía", "guia", "resumen", "sobre", "cuándo", "cuando", "dónde",
    "donde", "porqué", "porque", "cómo", "como", "mejor", "mejores",
    "medicina", "medical", "medicine", "general", "salud", "health",
    "comercial", "commercial", "comercio", "commerce", "empresa", "company",
}
_TOPIC_PHRASE_ALIASES = (
    # Normalize common industry abbreviations before strict topic filtering.
    (re.compile(r"\basync[\s-]+io\b", re.IGNORECASE), "asyncio"),
    # This preserves relevance gates while allowing equivalent terms across providers.
    (re.compile(r"\b(?:AI|artificial\s+intelligence|inteligencia\s+artificial|machine\s+learning|deep\s+learning|neural\s+networks?|large\s+language\s+models?|generative\s+AI)\b", re.IGNORECASE), "artificial intelligence"),
    (re.compile(r"\b(?:universidad(?:es)?|universitari[oa]s?|university|universities|college|colleges)\b", re.IGNORECASE), "university"),
    (re.compile(r"\b(?:investigaci[oó]n(?:es)?|researchers?|research|paper(?:s)?|estudio(?:s)?|stud(?:y|ies))\b", re.IGNORECASE), "research"),
    (re.compile(r"\b(?:tech|technology|technologies|technological|tecnolog[ií]a|tecnol[oó]gic[oa]s?)\b", re.IGNORECASE), "technology"),
    (re.compile(r"\b(?:smart\s?phones?|mobile\s+phones?|cell\s+phones?|phones?|tel[eé]fonos?(?:\s+m[oó]viles?)?|celulares?)\b", re.IGNORECASE), "smartphone"),
    (re.compile(r"\b(?:especificaci[oó]n(?:es)?|caracter[ií]sticas|technical\s+specifications?|specs?)\b", re.IGNORECASE), "specifications"),
    (re.compile(r"\bworld\s+health\s+organization\b", re.IGNORECASE), "who"),
    (re.compile(r"\bnational\s+aeronautics\s+and\s+space\s+administration\b", re.IGNORECASE), "nasa"),
    (
        re.compile(
            r"\b(?:econ[oó]m(?:ia|ía|ico|ica|icos|icas)|econ(?:omy|omic|omics)|"
            r"finanzas?|financier[oa]s?|financial|markets?|mercados?)\b",
            re.IGNORECASE,
        ),
        "economia",
    ),
    # Search indexes frequently omit Spanish diacritics or return English synonyms.
    # Normalize equivalent political terms before applying strict realtime relevance.
    (
        re.compile(
            r"\b(?:pol[ií]tic[oa]s?|politics?|political|polic(?:y|ies))\b",
            re.IGNORECASE,
        ),
        "politics",
    ),
    (
        re.compile(r"\b(?:gubernamental(?:es)?|government(?:al)?|governments?|gobierno|gobiernos|gob)\b", re.IGNORECASE),
        "government",
    ),
    (
        re.compile(r"\b(?:digital(?:es|izaci[oó]n|izaci[oó]n|izado|izada)?|transformaci[oó]n\s+digital|digital\s+transformation)\b", re.IGNORECASE),
        "technology",
    ),
    (
        re.compile(r"\b(?:p[uú]blic[oa]s?|publicly|public|transparencia|transparency|open\s+data|datos\s+abiertos)\b", re.IGNORECASE),
        "public",
    ),
)


def _topic_tokens(query: str) -> list[str]:
    normalized = _normalise_lookup_query(query)
    for pattern, replacement in _TOPIC_PHRASE_ALIASES:
        normalized = pattern.sub(replacement, normalized)
    ignored = _TOPIC_FILLERS | _REALTIME_QUERY_FILLERS
    return [
        token
        for token in _tokens(normalized)
        if token not in ignored and not token.isdigit()
    ]


def _canonical_url(url: str) -> str:
    parsed = urlparse(url.strip())
    path = parsed.path.rstrip("/") or "/"
    return parsed._replace(fragment="", path=path).geturl()


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower().rstrip(".")


def _domain_quality(url: str, source_domain: str | None = None) -> float:
    host = str(source_domain or _host(url)).casefold().rstrip(".")
    if not host:
        return 0.0
    exact = {
        "reuters.com": 0.95,
        "apnews.com": 0.95,
        "bbc.com": 0.90,
        "bbc.co.uk": 0.90,
        "nasa.gov": 1.0,
        "who.int": 1.0,
        "un.org": 1.0,
        "meteochile.gob.cl": 1.0,
    }
    if host in exact:
        return exact[host]
    for suffix, score in _TRUSTED_SUFFIXES.items():
        if host.endswith(suffix) or f"{suffix}." in host:
            return score
    return 0.55


def _evidence_text(item: dict) -> str:
    return f'{item.get("title", "")} {item.get("snippet", "")}'.lower()


def _source_host(item: dict) -> str:
    """Use a feed-provided publisher host when it is valid, otherwise the result URL host."""
    domain = str(item.get("source_domain") or "").strip().casefold().rstrip(".")
    if domain and re.fullmatch(r"[a-z0-9.-]{1,253}", domain) and "." in domain:
        return domain
    return _host(str(item.get("url") or ""))


def _similarity(left: dict, right: dict) -> float:
    a = _token_set(_evidence_text(left))
    b = _token_set(_evidence_text(right))
    if not a or not b:
        return 0.0
    return len(a & b) / max(1, len(a | b))


def _corroboration_counts(results: list[dict]) -> dict[int, int]:
    counts = {id(item): 0 for item in results}
    prepared = [
        (_source_host(item), _token_set(_evidence_text(item)))
        for item in results
    ]
    for index, (left_host, left_tokens) in enumerate(prepared):
        if not left_host or not left_tokens:
            continue
        for right_index in range(index + 1, len(prepared)):
            right_host, right_tokens = prepared[right_index]
            if not right_host or not right_tokens or left_host == right_host:
                continue
            similarity = len(left_tokens & right_tokens) / max(
                1, len(left_tokens | right_tokens)
            )
            if similarity >= 0.25:
                counts[id(results[index])] += 1
                counts[id(results[right_index])] += 1
    return counts


def _freshness_score(item: dict) -> float:
    value = str(item.get("published_at") or "").strip()
    if not value:
        return 0.0
    try:
        published = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        age_days = max(
            0.0,
            (datetime.now(timezone.utc) - published.astimezone(timezone.utc)).total_seconds() / 86400,
        )
        return max(0.0, 1.0 - min(age_days / 365.0, 1.0))
    except ValueError:
        return 0.0


_LEXICAL_REFERENCE_DOMAINS = {
    "bab.la", "spanishdict.com", "wordreference.com", "linguee.com",
    "glosbe.com", "reverso.net", "dictionary.com", "wiktionary.org",
    "thefreedictionary.com", "vocabulary.com", "urbandictionary.com",
    "collinsdictionary.com", "merriam-webster.com", "yourdictionary.com",
    "oxfordlearnersdictionaries.com", "dictionary.cambridge.org",
    "deepl.com",
}
_LEXICAL_PATH_MARKERS = (
    "/dictionary/", "/diccionario/", "/translate/", "/translator/",
    "/translation/", "/traductor/", "/conjugation/", "/conjugate/",
    "/conjugacion/", "/grammar/", "/gramatica/", "/definition/",
    "/pronunciation/", "/vocabulary/",
)
_REALTIME_NEWS_SIGNALS = (
    "noticia", "noticias", " news", "news ", "breaking news", "breaking",
    "última hora", "ultima hora", "actualidad", "situación actual",
    "situacion actual", "qué pasó", "que paso", "qué está pasando",
    "que esta pasando", "qué ocurre", "que ocurre", "qué pasa", "que pasa",
    "noticias recientes", "noticia reciente", "últimos cambios",
    "ultimos cambios", "últimas novedades", "ultimas novedades",
    "cambios recientes", "actualización reciente", "actualizaciones recientes",
    "latest news", "current events", "current affairs", "release notes",
    "latest release", "latest version", "security advisory",
    "vulnerabilidades recientes", "incidente reciente", "incidentes recientes",
    "en desarrollo", "acontecimientos actuales", "acontecimiento actual",
    "eventos actuales", "eventos recientes", "últimos acontecimientos",
    "ultimos acontecimientos", "hechos recientes",
)
_REALTIME_MARKERS = (
    "hoy", "ahora", "ahora mismo", "ayer", "actual", "actualmente",
    "último", "última", "últimos", "últimas", "reciente", "recientes",
    "en vivo", "última hora", "ultima hora", "today", "right now",
    "latest", "current", "breaking", "this week", "recent",
)

# Strict publisher-article quorum applies only to explicit news/current-events
# intent. Product releases, documentation updates and generic "situación actual"
# questions remain realtime searches but do not require three news articles.
_STRICT_NEWS_SIGNALS = (
    "noticia", "noticias", "news", "breaking", "última hora", "ultima hora",
    "actualidad", "qué pasó", "que paso", "qué está pasando", "que esta pasando",
    "qué ocurre", "que ocurre", "qué pasa", "que pasa", "current events",
    "current affairs", "acontecimientos actuales", "acontecimiento actual",
    "eventos actuales", "eventos recientes", "últimos acontecimientos",
    "ultimos acontecimientos", "hechos recientes",
)


def is_strict_news_query(query: str) -> bool:
    lowered = " ".join(str(query or "").split()).casefold()
    return bool(lowered) and any(signal in lowered for signal in _STRICT_NEWS_SIGNALS)


def is_realtime_news_query(query: str) -> bool:
    """Return True for explicit current-news/recent-change requests."""
    lowered = " ".join(str(query or "").split()).casefold()
    if not lowered:
        return False
    return (
        any(signal in lowered for signal in _REALTIME_NEWS_SIGNALS)
        and (
            is_realtime_query(lowered)
            or any(marker in lowered for marker in _REALTIME_MARKERS)
        )
    )


def _is_lexical_reference_result(item: dict) -> bool:
    """Identify dictionary, translation, grammar and conjugation destinations."""
    url = str(item.get("url") or "").strip()
    parsed = urlparse(url)
    host = str(item.get("source_domain") or parsed.hostname or "")
    host = host.casefold().rstrip(".").removeprefix("www.")
    if any(host == domain or host.endswith("." + domain) for domain in _LEXICAL_REFERENCE_DOMAINS):
        return True
    if host in {"translate.google.com", "translate.googleusercontent.com"}:
        return True
    path = parsed.path.casefold()
    if any(marker in path for marker in _LEXICAL_PATH_MARKERS):
        return True
    title = str(item.get("title") or "").casefold()
    return any(marker in title for marker in (
        " dictionary", "diccionario", " translation", "traducción",
        "traduccion", " conjugation", "conjugación", " grammar", "gramática",
    ))


def _published_timestamp(item: dict) -> datetime | None:
    """Parse publisher time; retrieval time is never substituted for publication time."""
    raw = next(
        (
            str(item.get(key) or "").strip()
            for key in ("published_at", "published_date", "published", "pubDate", "date")
            if str(item.get(key) or "").strip()
        ),
        "",
    )
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(raw)
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _is_recently_published(item: dict, query: str) -> bool:
    """Fail closed for current-news evidence with missing, future or stale publication time."""
    published = _published_timestamp(item)
    if published is None:
        return False
    now = datetime.now(timezone.utc)
    age_seconds = (now - published).total_seconds()
    if age_seconds < -300:
        return False

    try:
        hours = max(
            1,
            min(168, int(os.getenv("DEEP33_REALTIME_NEWS_MAX_AGE_HOURS", "72"))),
        )
    except (TypeError, ValueError):
        hours = 72
    lowered = " ".join(str(query or "").split()).casefold()
    if any(marker in lowered for marker in (
        "hoy", "ahora", "ahora mismo", "última hora", "ultima hora",
        "breaking", "today", "right now", "en vivo",
    )):
        hours = min(hours, 24)
    return age_seconds <= hours * 3600


def rank_results(
    query: str,
    results: list[dict],
    *,
    realtime: bool = False,
) -> list[dict]:
    realtime_news_query = is_realtime_news_query(query)
    if realtime_news_query:
        # Ranking is a candidate-discovery stage. Search indexes do not always
        # expose publication time, so keep undated article candidates for the
        # page-fetch validation stage. Reject lexical noise and any candidate
        # whose *known* publisher timestamp is stale/future.
        admissible: list[dict] = []
        for candidate in results:
            if not isinstance(candidate, dict) or _is_lexical_reference_result(candidate):
                continue
            published = _published_timestamp(candidate)
            if published is not None and not _is_recently_published(candidate, query):
                continue
            admissible.append(candidate)
        results = admissible
    query_tokens = _tokens(query)
    topic_tokens = _topic_tokens(query)
    topic_token_set = set(topic_tokens)
    academic_ai_research_intent = {
        "university", "research", "artificial", "intelligence"
    }.issubset(topic_token_set)
    anchor_tokens = _realtime_anchor_tokens(query) if realtime else set()
    support = _corroboration_counts(results)
    ranked = []
    for item in results:
        url = str(item.get("url") or "").strip()
        if not url:
            continue
        if realtime and _is_lexical_reference_result(item):
            continue
        if realtime and _source_host(item).endswith("wikipedia.org"):
            # Static encyclopedia content is not live/current evidence.
            continue
        if realtime and re.search(
            r"\s[-–|]\s*(?:facebook|instagram|tiktok|reddit|youtube)\s*$",
            str(item.get("title") or ""),
            re.IGNORECASE,
        ):
            # Google News can wrap social-media reposts in RSS article URLs;
            # they are not independent newsroom sources for a current-news answer.
            continue
        if realtime and _source_host(item).removeprefix("www.") in {
            "facebook.com", "instagram.com", "tiktok.com", "reddit.com",
            "youtube.com", "m.youtube.com", "youtu.be",
        }:
            # Realtime evidence must resolve to a readable primary/article source.
            # Social/video landing pages routinely return shells or anti-bot pages
            # and should not crowd out fetchable independent sources.
            continue
        query_folded_for_site = str(query or "").casefold()
        commercial_site_intent = (
            any(term in query_folded_for_site for term in ("sitio comercial", "commercial site", "company website"))
            and any(term in query_folded_for_site for term in ("tecnología", "tecnologia", "technology", "tech"))
        )
        if commercial_site_intent:
            candidate_host = _source_host(item).removeprefix("www.")
            if candidate_host in {
                "facebook.com", "instagram.com", "tiktok.com", "youtube.com", "linkedin.com",
                "prnewswire.com", "einnews.com", "globenewswire.com", "businesswire.com",
                "accesswire.com", "newswire.ca", "prweb.com", "newsfilecorp.com",
            } or any(candidate_host.endswith("." + domain) for domain in (
                "prnewswire.com", "einnews.com", "globenewswire.com", "businesswire.com",
                "accesswire.com", "newswire.ca", "prweb.com", "newsfilecorp.com",
            )):
                continue
        parsed_url = urlparse(url)
        source_host = _source_host(item)
        anchor_evidence = (
            _evidence_text(item)
            + " "
            + (parsed_url.hostname or "")
            + " "
            + source_host
            + " "
            + parsed_url.path.replace("-", " ").replace("_", " ").replace("/", " ")
        )
        if realtime and _extract_realtime_locality(query):
            locality_host = source_host.removeprefix("www.")
            candidate_title = str(item.get("title") or "").casefold()
            travel_hosts = {
                "airbnb.com", "booking.com", "expedia.com", "tripadvisor.com",
                "hotels.com", "vrbo.com", "kayak.com", "skyscanner.net",
            }
            travel_title_markers = (
                "vacation rental", "vacation rentals", "holiday rental",
                "holiday rentals", "travel guide", "guía de viaje", "guia de viaje",
                "alojamiento turístico", "alojamiento turistico", "hospedaje",
                "apartments for rent", "departamentos en arriendo",
            )
            if (
                locality_host in travel_hosts
                or locality_host.endswith(".travel")
                or any(marker in candidate_title for marker in travel_title_markers)
            ):
                continue
        if commercial_site_intent and "chile" in _token_set(query):
            # "commercial/site" describes the requested result shape; it is not a
            # lexical topic that every legitimate company page must repeat.
            # Keep Chile as a hard locality constraint and let technology remain
            # the topical relevance anchor.
            if source_host.endswith(".cl"):
                anchor_evidence = f"{anchor_evidence} Chile"
            elif "chile" not in _token_set(anchor_evidence):
                continue
        # Current-news searches explicitly scoped to Chile must not fill results
        # with unrelated publishers from another country's politics section.
        query_folded = str(query or "").casefold()
        # Broad country-level Chile current-events questions can lack a useful
        # lexical topic anchor (e.g. "principales acontecimientos actuales en
        # Chile"). Do not apply this rescue to a named city/comuna query; its
        # locality must remain the stronger relevance anchor.
        chile_locality_scope = bool(_extract_realtime_locality(query)) or bool(
            re.search(
                r"\b(?:las\s+condes|santiago|valpara[ií]so|viña\s+del\s+mar|"
                r"concepci[oó]n|temuco|antofagasta|arica|iquique|puerto\s+montt|"
                r"punta\s+arenas|la\s+serena|coquimbo|rancagua|talca|chill[aá]n|"
                r"copiap[oó]|calama|ñuñoa|providencia|maip[uú]|puente\s+alto)\b",
                query_folded,
            )
        )
        chile_general_current_news_intent = (
            realtime
            and not chile_locality_scope
            and "chile" in _token_set(query)
            and any(
                marker in query_folded
                for marker in (
                    "noticia", "noticias", "actualidad", "acontecimiento",
                    "acontecimientos", "evento", "eventos", "hecho", "hechos",
                    "suceso", "sucesos", "incidente", "incidentes", "contingencia",
                )
            )
        )
        chile_current_news_intent = (
            chile_general_current_news_intent
            and any(
                marker in query_folded
                for marker in (
                    "política", "politica", "politics", "political", "gobierno",
                    "government", "elecciones", "elections", "congreso", "congress",
                    "senado", "presidente", "ministro",
                )
            )
        )
        host = source_host
        if chile_general_current_news_intent:
            publisher_host = host.removeprefix("www.")
            is_chile_news_publisher = publisher_host.endswith(".cl") or any(
                publisher_host == publisher or publisher_host.endswith("." + publisher)
                for publisher in ("emol.com", "latercera.com", "cnnchile.com")
            )
            if (
                publisher_host == "britannica.com"
                or publisher_host.endswith(".britannica.com")
                or publisher_host == "wikipedia.org"
                or publisher_host.endswith(".wikipedia.org")
            ):
                continue
            # Country locality must be explicit in the publisher or article
            # evidence. A .cl host is only a candidate signal, never proof.
            if not is_chile_news_publisher and "chile" not in _token_set(anchor_evidence):
                continue
            path_segments = [part for part in parsed_url.path.split("/") if part.strip()]
            story_title = str(item.get("title") or "").strip()
            if (
                not path_segments
                or len(story_title.split()) < 3
                or re.fullmatch(
                    r"/(?:noticias|news|mundo|world|ultimas-noticias|latest-news)/?",
                    parsed_url.path,
                    re.IGNORECASE,
                )
            ):
                continue
            if is_chile_news_publisher:
                anchor_evidence = f"{anchor_evidence} Chile"
        if chile_current_news_intent:
            # A Chilean ccTLD is reliable locality metadata even when a result
            # headline omits the country name. Topic relevance remains mandatory.
            known_chile_publishers = (
                "emol.com",
                "latercera.com",
                "cnnchile.com",
            )
            is_chile_news_publisher = host.endswith(".cl") or any(
                host == publisher or host.endswith("." + publisher)
                for publisher in known_chile_publishers
            )
            if is_chile_news_publisher:
                anchor_evidence = f"{anchor_evidence} Chile"
            if host == "britannica.com" or host.endswith(".britannica.com"):
                # Britannica is reference material, not a current-news source.
                continue
            if not is_chile_news_publisher and "chile" not in _token_set(anchor_evidence):
                continue

            # Live political evidence needs a real result path and descriptive
            # title/snippet text. Keep valid short headlines and one-segment article
            # URLs, but never count a bare homepage just because its host is Chilean.
            story_title = str(item.get("title") or "").strip()
            story_snippet = str(item.get("snippet") or "").strip()
            path_segments = [part for part in parsed_url.path.split("/") if part.strip()]
            story_text = f"{story_title} {story_snippet}"
            international_section = any(
                segment.casefold() in {
                    "internacional", "international", "europa", "europe",
                    "mundo", "world",
                }
                for segment in path_segments
            )
            if international_section and "chile" not in _token_set(story_text):
                # A Chilean publisher can syndicate foreign political coverage.
                # Its .cl domain is not proof that the story is about Chile.
                continue
            political_story_signal = re.search(
                r"\b(?:pol[ií]tic\w*|gobiern\w*|president\w*|elecci\w*|"
                r"congreso|congress|senad\w*|ministro\w*|parlament\w*|"
                r"diputad\w*|legislador\w*|oposici[oó]n|oficialismo|"
                r"candidat\w*|campa[nñ]a\w*|partido(?:s)?|bancada(?:s)?|"
                r"votaci[oó]n(?:es)?|plebiscito(?:s)?|reforma(?:s)?|"
                r"proyecto de ley|gabinete|subsecretar\w*|"
                r"primarias|gobernador\w*|constituci[oó]n|decreto(?:s)?|"
                r"comisi[oó]n(?:es)?)\b",
                story_text,
                re.IGNORECASE,
            )
            if (
                not path_segments
                or len(story_title.split()) < 4
                or len(story_snippet.split()) < 5
                or not political_story_signal
            ):
                continue
        # For government/public-information portal intents, country locality is
        # a hard constraint. Keep general locality and realtime searches governed by
        # their existing anchor rules so named-city results on international domains
        # are not incorrectly discarded.
        query_folded = str(query or "").casefold()
        chile_public_info_intent = (
            "chile" in _token_set(query)
            and re.search(
                r"\b(?:sitio\s+gubernamental|sitio\s+oficial|informaci[oó]n\s+p[uú]blica|"
                r"public\s+information|portal\s+del\s+gobierno|portal\s+gubernamental|"
                r"datos\s+abiertos|transparencia)\b",
                query_folded,
                re.IGNORECASE,
            ) is not None
        )
        if chile_public_info_intent:
            host = source_host
            if "chile" not in _token_set(anchor_evidence) and not host.endswith(".cl"):
                continue
            # Official Chilean public-information domains carry reliable locality
            # and government semantics even when a terse result title omits those
            # words. This preserves strict topical ranking while allowing distinct
            # official portals (Gobierno, ChileAtiende, Datos, Transparencia) to
            # contribute independent evidence.
            official_public_hosts = {
                "gob.cl",
                "www.gob.cl",
                "datos.gob.cl",
                "www.datos.gob.cl",
                "chileatiende.gob.cl",
                "www.chileatiende.gob.cl",
                "cplt.cl",
                "www.cplt.cl",
                "portaltransparencia.cl",
                "www.portaltransparencia.cl",
                "bcn.cl",
                "www.bcn.cl",
            }
            if host in official_public_hosts or host.endswith(".gob.cl"):
                anchor_evidence = (
                    f"{anchor_evidence} Chile government gobierno "
                    "public information información pública transparencia"
                )
        normalized_anchor_evidence = re.sub(
            r"\b(?:f[uú]tbol|soccer)\b",
            " football ",
            anchor_evidence,
            flags=re.IGNORECASE,
        )
        normalized_anchor_evidence = re.sub(
            r"\b(?:weather|forecast|forecasting|tiempo|pronostico|pronóstico|meteorologia|meteorología)\b",
            " clima ",
            normalized_anchor_evidence,
            flags=re.IGNORECASE,
        )
        normalized_anchor_evidence = re.sub(
            r"\b(?:temperature|temperatures|temperatura|temperaturas|climate|climatic|rain|rainfall|precipitation|humidity|humedad|lluvia|viento|wind|meteorological|meteorol[oó]gic[oa]s?|condiciones)\b",
            " clima ",
            normalized_anchor_evidence,
            flags=re.IGNORECASE,
        )
        normalized_anchor_query = re.sub(
            r"\b(?:weather|forecast|forecasting|tiempo|pronostico|pronóstico|meteorologia|meteorología|temperature|temperatures|temperatura|temperaturas|climate|climatic|rain|rainfall|precipitation|humidity|humedad|lluvia|viento|wind|meteorological|meteorol[oó]gic[oa]s?|condiciones)\b",
            " clima ",
            " ".join(anchor_tokens),
            flags=re.IGNORECASE,
        )
        for pattern, replacement in _TOPIC_PHRASE_ALIASES:
            normalized_anchor_evidence = pattern.sub(replacement, normalized_anchor_evidence)
            normalized_anchor_query = pattern.sub(replacement, normalized_anchor_query)
        if chile_current_news_intent:
            # Only for a Chile-focused political-news ranking, treat offices,
            # elections and legislative terms as political evidence. Keep this
            # contextual: the same aliases must not rewrite provider search queries.
            political_context = re.compile(
                r"\b(?:gobierno|gobiernos|gubernamental(?:es)?|government(?:al)?|governments?|"
                r"president(?:e|es)?|presidencia|presidential|congreso|congress|"
                r"parlament(?:o|ario|aria|arios|arias)?|parliament(?:ary)?|"
                r"elecci[oó]n(?:es)?|election(?:s)?|ministro(?:s)?|minister(?:s)?|"
                r"senado|senate|candidatura(?:s)?|campaign(?:s)?|campa[nñ]a(?:s)?)\b",
                re.IGNORECASE,
            )
            normalized_anchor_evidence = political_context.sub(" politics ", normalized_anchor_evidence)
            normalized_anchor_query = political_context.sub(" politics ", normalized_anchor_query)
        query_folded_for_authority = str(query or "").casefold()
        requested_authority = None
        source_reference_tokens: set[str] = set()
        if re.search(r"\bnasa\b|national aeronautics and space administration", query_folded_for_authority):
            requested_authority = "nasa.gov"
            source_reference_tokens.add("nasa")
        elif "world health organization" in query_folded_for_authority or re.search(r"\bwho\b", query_folded_for_authority):
            requested_authority = "who.int"
            source_reference_tokens.add("who")

        effective_anchor_tokens = _token_set(normalized_anchor_query) - source_reference_tokens
        # For broad country-level current events, validate country context here;
        # article-specific relevance is checked after fetching the actual page.
        # Requiring both "principales" and "acontecimientos" in every headline
        # falsely discarded all results before navigation could occur.
        if chile_general_current_news_intent:
            effective_anchor_tokens = {"chile"}
        # Request-shape words such as "official" and generic "mission" do not
        # count as independent topic anchors when a named authority was requested.
        if requested_authority:
            effective_anchor_tokens -= {"official", "officially", "mission", "fact", "sheet"}
        evidence_tokens = _token_set(normalized_anchor_evidence)
        anchor_hits = len(effective_anchor_tokens & evidence_tokens)
        # Long natural-language prompts often contain several descriptive anchors,
        # while search indexes return concise headlines using only the core entity.
        # Keep the strict two-hit gate for short queries; for 4+ anchors allow one
        # topical hit, but require it in title/snippet/description (never URL alone).
        relaxed_anchor_gate = realtime and len(effective_anchor_tokens) >= 4
        required_anchor_hits = (
            1 if relaxed_anchor_gate else min(2, len(effective_anchor_tokens))
        )
        content_evidence = " ".join(
            str(item.get(key) or "")
            for key in ("title", "snippet", "description")
        )
        content_anchor_hits = len(
            effective_anchor_tokens & _token_set(content_evidence)
        )
        if realtime and anchor_tokens:
            host = source_host.removeprefix("www.")
            is_requested_authority = bool(
                requested_authority
                and (host == requested_authority or host.endswith("." + requested_authority))
            )
            authority_topic_hits = len(effective_anchor_tokens & evidence_tokens)
            if relaxed_anchor_gate:
                # Long-query relaxation must be grounded in visible result content;
                # a matching URL slug or host alone is not enough.
                if content_anchor_hits < 1 and not (
                    is_requested_authority and authority_topic_hits >= 1
                ):
                    continue
            elif anchor_hits < required_anchor_hits:
                if not (is_requested_authority and authority_topic_hits >= 1):
                    # Country/currentness words alone do not prove relevance to a named locality.
                    # For an explicitly requested authority, one topical anchor is sufficient
                    # only after the candidate host is verified against that authority domain.
                    continue
        topic_evidence = anchor_evidence
        for pattern, replacement in _TOPIC_PHRASE_ALIASES:
            topic_evidence = pattern.sub(replacement, topic_evidence)
        if chile_current_news_intent:
            topic_evidence = political_context.sub(" politics ", topic_evidence)
        topic_evidence_tokens = _token_set(topic_evidence)
        if academic_ai_research_intent and not {
            "artificial", "intelligence"
        }.issubset(topic_evidence_tokens):
            # Academic relevance alone is insufficient when the query explicitly asks for AI research.
            continue
        relevance_topic_tokens = list(topic_tokens)
        source_reference_tokens = set()
        query_folded_for_source = str(query or "").casefold()
        if "world health organization" in query_folded_for_source or re.search(r"\bwho\b", query_folded_for_source):
            source_reference_tokens.add("who")
        if re.search(r"\bnasa\b", query_folded_for_source) or "national aeronautics and space administration" in query_folded_for_source:
            source_reference_tokens.add("nasa")
        independent_topics = [
            token for token in relevance_topic_tokens
            if token not in source_reference_tokens
        ]
        if independent_topics:
            relevance_topic_tokens = independent_topics
        topic_hits = len(set(relevance_topic_tokens) & topic_evidence_tokens)
        required_topic_hits = min(2, len(relevance_topic_tokens))
        if chile_current_news_intent and relevance_topic_tokens and topic_hits < 1:
            # A current-news result must have at least one actual political topic hit.
            continue
        if not realtime and relevance_topic_tokens and topic_hits < required_topic_hits:
            # Domain reputation and corroboration must never make unrelated results relevant.
            continue
        scoring_tokens = topic_tokens or query_tokens
        title_tokens = _token_set(str(item.get("title") or ""))
        snippet_tokens = _token_set(str(item.get("snippet") or ""))
        query_token_set = set(scoring_tokens)
        title_score = (
            len(query_token_set & title_tokens) / max(1, len(query_token_set))
        )
        snippet_score = (
            len(query_token_set & snippet_tokens) / max(1, len(query_token_set))
        )
        quality = _domain_quality(url, source_host)
        freshness = _freshness_score(item)
        query_match = max(
            _text_score(query_tokens, item),
            _text_score(topic_tokens, item) if topic_tokens else 0.0,
        )

        # The relevance/locality filters above are hard gates. These penalties only
        # break ties and demote weak/intermediary result shapes; they never make an
        # unrelated result eligible.
        penalties = 0.0
        host = _host(url)
        query_requests_pdf = bool(re.search(r"\b(?:pdf|download|descargar|full[-\s]?text|full[-\s]?paper)\b", query, re.IGNORECASE))
        result_is_pdf = parsed_url.path.casefold().endswith(".pdf") or bool(
            re.search(r"(?:^|[&?])(?:format|type|download)=pdf(?:&|$)", parsed_url.query, re.IGNORECASE)
        )
        # The fetcher reads HTML/text. Prefer readable result pages unless PDF is requested.
        if result_is_pdf and not query_requests_pdf:
            penalties += 0.24
        if host in {"news.google.com", "www.google.com", "google.com"}:
            penalties += 0.10
        if not str(item.get("title") or "").strip():
            penalties += 0.05
        if not str(item.get("snippet") or "").strip():
            penalties += 0.05
        if urlparse(url).query and any(
            marker in urlparse(url).query.lower()
            for marker in ("utm_", "gclid=", "fbclid=", "mc_cid=")
        ):
            penalties += 0.03

        # Contract requested by DEEP33-TEST-GLOBAL-101026:
        # 0.30 Title + 0.25 Snippet + 0.20 Domain + 0.15 Freshness
        # + 0.10 QueryMatch - penalties.
        score = (
            0.30 * title_score
            + 0.25 * snippet_score
            + 0.20 * quality
            + 0.15 * freshness
            + 0.10 * query_match
            - penalties
        )
        ranked.append({
            **item,
            "score": round(max(0.0, score), 6),
            "score_components": {
                "title": round(title_score, 6),
                "snippet": round(snippet_score, 6),
                "domain": round(quality, 6),
                "freshness": round(freshness, 6),
                "query_match": round(query_match, 6),
                "penalties": round(penalties, 6),
            },
            "corroboration_count": support.get(id(item), 0),
            "corroborated": support.get(id(item), 0) >= 1,
            "anchor_hits": anchor_hits,
            "source_domain": source_host,
        })
    ranked.sort(
        key=lambda item: (
            item.get("score", 0.0),
            item.get("corroboration_count", 0),
            str(item.get("title", "")).lower(),
        ),
        reverse=True,
    )
    return ranked


def validate_realtime_evidence(query: str, items: list[dict]) -> dict:
    """Validate freshness, relevance, editorial domains, and independent indexes."""
    fresh = [
        item
        for item in rank_results(query, items, realtime=True)
        if _is_recently_published(item, query)
        and float(item.get("score") or 0.0) >= 0.28
    ]
    domains = {
        str(item.get("source_domain") or _host(str(item.get("url") or ""))).casefold().removeprefix("www.")
        for item in fresh
    } - {""}
    provider_families = set()
    for item in fresh:
        names = item.get("providers")
        if not isinstance(names, list) or not names:
            names = [item.get("provider")]
        provider_families.update(
            family
            for family in (_independent_provider_family(str(name or "")) for name in names)
            if family
        )
    return {
        "fresh_items": fresh,
        "domains": len(domains),
        "providers": len(provider_families),
        "ok": len(fresh) >= 3 and len(domains) >= 3 and len(provider_families) >= 2,
    }


def _requires_research_contrast(query: str) -> bool:
    return bool(re.search(
        r"\\b(?:investiga(?:r|ci[oó]n)?|research|contrasta(?:r)?|contrast|"
        r"compara(?:r|ci[oó]n)?|compare|an[aá]lisis comparativo|comparative analysis)\\b",
        str(query or ""),
        re.IGNORECASE,
    ))


def _text_score(query_tokens: list[str], item: dict) -> float:
    title = str(item.get("title") or "").lower()
    snippet = str(item.get("snippet") or "").lower()
    if not query_tokens:
        return 0.0
    title_hits = sum(1 for token in query_tokens if token in title)
    snippet_hits = sum(1 for token in query_tokens if token in snippet)
    return (title_hits / len(query_tokens)) * 0.70 + (snippet_hits / len(query_tokens)) * 0.30


def deduplicate(results: list[dict], limit: int) -> list[dict]:
    # Preserve every independent provider that returned the same canonical URL.
    # The selected result remains a single fetch target, but provenance must not
    # disappear when duplicate URLs are collapsed.
    providers_by_url: dict[str, list[str]] = {}
    for item in results:
        url = _canonical_url(str(item.get("url") or ""))
        if not url:
            continue
        existing = item.get("providers")
        names = [*(existing if isinstance(existing, list) else []), item.get("provider")]
        bucket = providers_by_url.setdefault(url, [])
        for name in names:
            provider = str(name or "").strip()
            if provider and provider not in bucket:
                bucket.append(provider)

    def preserve_provenance(item: dict, url: str) -> dict:
        selected = {**item, "url": url}
        providers = providers_by_url.get(url, [])
        if providers:
            selected["providers"] = list(providers)
        return selected

    seen_urls = set()
    seen_title_domain = set()
    seen_domains = set()
    seen_provider_families: set[str] = set()
    output = []
    deferred_same_provider: list[dict] = []

    def provider_families(item: dict) -> set[str]:
        names = item.get("providers")
        if not isinstance(names, list):
            names = [item.get("provider")]
        families = set()
        for raw_name in names:
            family = _independent_provider_family(str(raw_name or ""))
            if family:
                families.add(family)
        return families

    # Pass 1: prefer one source from each independent provider family while
    # retaining editorial-domain diversity. Repeated results from one index are
    # deferred, not discarded; the next pass fills remaining slots.
    for item in results:
        url = _canonical_url(str(item.get("url") or ""))
        title = " ".join(str(item.get("title") or "").lower().split())
        domain = _source_host(item).removeprefix("www.")
        title_key = (domain, title) if title else None
        if not url or url in seen_urls or (title_key and title_key in seen_title_domain):
            continue
        if domain and domain in seen_domains:
            continue
        families = provider_families(item)
        if families and families.issubset(seen_provider_families):
            deferred_same_provider.append(item)
            continue
        seen_urls.add(url)
        if title_key:
            seen_title_domain.add(title_key)
        if domain:
            seen_domains.add(domain)
        seen_provider_families.update(families)
        output.append(preserve_provenance(item, url))
        if len(output) >= limit:
            return output

    # Fill the first-pass slots with other editorial domains even when the
    # independent provider did not return enough fetchable candidates.
    for item in deferred_same_provider:
        url = _canonical_url(str(item.get("url") or ""))
        title = " ".join(str(item.get("title") or "").lower().split())
        domain = _source_host(item).removeprefix("www.")
        title_key = (domain, title) if title else None
        if not url or url in seen_urls or (title_key and title_key in seen_title_domain):
            continue
        if domain and domain in seen_domains:
            continue
        seen_urls.add(url)
        if title_key:
            seen_title_domain.add(title_key)
        if domain:
            seen_domains.add(domain)
        output.append(preserve_provenance(item, url))
        if len(output) >= limit:
            return output

    # Pass 2: fill remaining slots, capped by two results per domain.
    domain_counts: dict[str, int] = {}
    for item in output:
        domain = _source_host(item).removeprefix("www.")
        domain_counts[domain] = domain_counts.get(domain, 0) + 1

    for item in results:
        url = _canonical_url(str(item.get("url") or ""))
        title = " ".join(str(item.get("title") or "").lower().split())
        domain = _source_host(item).removeprefix("www.")
        title_key = (domain, title) if title else None
        if not url or url in seen_urls or (title_key and title_key in seen_title_domain):
            continue
        if domain and domain_counts.get(domain, 0) >= 2:
            continue
        seen_urls.add(url)
        if title_key:
            seen_title_domain.add(title_key)
        domain_counts[domain] = domain_counts.get(domain, 0) + 1
        output.append(preserve_provenance(item, url))
        if len(output) >= limit:
            break
    return output

class SearchEngine:
    """Provider-agnostic DEEP33 web-search orchestration layer."""

    def __init__(self, *, max_results: int = 5, max_queries: int = 3) -> None:
        self.max_results = max(1, min(12, int(max_results)))
        self.max_queries = max(1, min(3, int(max_queries)))

    def plan(self, query: str) -> SearchPlan:
        cleaned = " ".join(query.split()).strip()
        lookup_query = _normalise_lookup_query(cleaned) or cleaned
        lowered = cleaned.lower()
        exact_deep = bool(re.search(r"\bdeep\b", lowered))
        deep_signal = exact_deep or any(
            term != "deep" and term in lowered for term in DEEP_TERMS
        )
        realtime_signal = is_realtime_query(cleaned)
        if realtime_signal:
            depth = "realtime"
        elif deep_signal:
            depth = "deep"
        else:
            depth = "standard"
        queries = [lookup_query]
        if depth == "realtime":
            local_date = datetime.now(timezone.utc).date().isoformat()
            for candidate in _realtime_query_variants(lookup_query, lowered, local_date):
                if candidate.lower() != lookup_query.lower() and len(queries) < self.max_queries:
                    queries.append(candidate)
        elif depth == "deep":
            controversial = any(term in lowered for term in CONTROVERSIAL_TERMS)
            variant_pool = ("versión oficial", "evidencia independiente") if controversial else QUERY_VARIANTS
            for variant in variant_pool:
                candidate = f"{lookup_query} {variant}".strip()
                if candidate.lower() != lookup_query.lower() and len(queries) < self.max_queries:
                    queries.append(candidate)
        return SearchPlan(original_query=cleaned, queries=queries, depth=depth)

    async def _provider_search(
        self,
        provider: str,
        query: str,
        *,
        timeout_seconds: float,
        api_key: str,
    ) -> list[dict]:
        from tools.web_search import _bing_search, _duckduckgo_search, _google_news_search, _mojeek_search, _tavily_search

        if provider == "tavily":
            if not api_key:
                return []
            return await _tavily_search(query, api_key, timeout_seconds, self.max_results)
        if provider == "google_news":
            return await _google_news_search(query, timeout_seconds, self.max_results)
        if provider == "bing":
            return await _bing_search(query, timeout_seconds, self.max_results)
        if provider == "mojeek":
            return await _mojeek_search(query, timeout_seconds, self.max_results)
        return await _duckduckgo_search(query, timeout_seconds, self.max_results)

    async def _provider_search_with_retry(
        self,
        provider: str,
        query: str,
        *,
        timeout_seconds: float,
        api_key: str,
        fast_mode: bool = False,
    ) -> tuple[list[dict], list[str]]:
        errors: list[str] = []
        max_attempts = 1 if fast_mode else PROVIDER_RETRIES + 1
        for attempt in range(max_attempts):
            try:
                result = await asyncio.wait_for(
                    self._provider_search(
                        provider,
                        query,
                        timeout_seconds=timeout_seconds,
                        api_key=api_key,
                    ),
                    timeout=max(1.0, float(timeout_seconds) + 0.5),
                )
                return result, errors
            except Exception as exc:
                errors.append(f"{provider}:{type(exc).__name__}:attempt={attempt + 1}")
                if (
                    not fast_mode
                    and attempt < max_attempts - 1
                    and RETRY_BACKOFF_SECONDS
                ):
                    await asyncio.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
        return [], errors

    def _providers(self, provider_name: str, api_key: str, fallback_ddg: bool) -> list[str]:
        bing_enabled = os.getenv("WEB_SEARCH_BING_ENABLED", "true").strip().lower() == "true"
        mojeek_enabled = os.getenv("WEB_SEARCH_MOJEEK_ENABLED", "true").strip().lower() == "true"
        if provider_name == "tavily":
            providers = ["tavily"]
            if bing_enabled:
                providers.append("bing")
            if mojeek_enabled:
                providers.append("mojeek")
            if fallback_ddg:
                providers.append("duckduckgo")
            return providers
        if provider_name == "bing":
            providers = ["bing"]
            if mojeek_enabled:
                providers.append("mojeek")
            if fallback_ddg:
                providers.append("duckduckgo")
            return providers
        if provider_name == "mojeek":
            return ["mojeek"]
        if provider_name == "duckduckgo":
            return ["duckduckgo"]
        providers: list[str] = []
        if api_key:
            providers.append("tavily")
        if bing_enabled:
            providers.append("bing")
        if mojeek_enabled:
            providers.append("mojeek")
        if fallback_ddg or not providers:
            providers.append("duckduckgo")
        return providers

    async def _run_query(
        self,
        providers: list[str],
        planned_query: str,
        *,
        plan_depth: str,
        timeout_seconds: float,
        api_key: str,
        fast_mode: bool = False,
    ) -> tuple[list[tuple[str, list[dict]]], list[str], list[str]]:
        """Run independent providers with a strict staged failover budget.

        T0 starts the configured primary providers. DuckDuckGo is held back as an
        independent fallback until T+2s unless the primary stage already produced
        sufficient relevant evidence. Every created task is cancelled and drained.
        """
        successful: list[tuple[str, list[dict]]] = []
        errors: list[str] = []
        attempted: list[str] = []
        required_coverage = 1 if fast_mode or plan_depth == "realtime" else min(
            self.max_results, MIN_FALLBACK_RESULTS
        )

        def relevant(items: list[dict]) -> list[dict]:
            return rank_results(
                planned_query,
                items,
                realtime=plan_depth == "realtime",
            )

        def enough() -> bool:
            combined = [item for _provider, batch in successful for item in batch]
            ranked = relevant(combined)
            urls = {
                _canonical_url(str(item.get("url") or ""))
                for item in ranked
                if str(item.get("url") or "").strip()
            }
            domains = {_host(url) for url in urls if _host(url)}
            if fast_mode:
                return bool(ranked)
            if plan_depth == "realtime":
                if is_strict_news_query(planned_query):
                    # Three domains from one index are not an independent news quorum.
                    # Keep collecting until two underlying provider families contribute.
                    provider_families = {
                        _independent_provider_family(name)
                        for name, _batch in successful
                        if _independent_provider_family(name)
                    }
                    return (
                        len(provider_families) >= 2
                        and len(domains) >= min(3, self.max_results)
                    )
                if _requires_realtime_multidomain(planned_query):
                    return len(domains) >= min(3, self.max_results)
                return bool(ranked)
            if plan_depth == "deep" and len(providers) > 1:
                return len({name for name, _batch in successful}) >= 2 and len(urls) >= min(3, self.max_results)
            return len(urls) >= required_coverage and len(domains) >= min(required_coverage, 2)

        async def call(name: str) -> tuple[str, list[dict], list[str]]:
            wrapper_errors: list[str] = []

            async def operation() -> list[dict]:
                results, existing_errors = await self._provider_search_with_retry(
                    name,
                    planned_query,
                    timeout_seconds=min(
                        float(timeout_seconds),
                        controller.budgets.provider_total_seconds,
                    ),
                    api_key=api_key,
                    fast_mode=fast_mode or plan_depth == "realtime",
                )
                wrapper_errors.extend(existing_errors)
                return results

            results, attempt = await controller.run_provider(
                name,
                operation,
                timeout_seconds=min(
                    float(timeout_seconds),
                    controller.budgets.provider_total_seconds,
                ),
            )
            provider_errors = list(wrapper_errors)
            if not attempt.ok and not provider_errors:
                provider_errors.append(
                    f"{name}:{attempt.code}:elapsed_ms={attempt.elapsed_ms:.2f}"
                )
            return name, results, provider_errors

        async def collect(tasks: list[asyncio.Task], timeout: float | None) -> list[asyncio.Task]:
            if not tasks:
                return []
            done, pending = await asyncio.wait(
                tasks,
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            pending_list = list(pending)
            for task in done:
                try:
                    name, results, provider_errors = task.result()
                except asyncio.CancelledError:
                    continue
                except Exception as exc:
                    errors.append(f"provider_task:{type(exc).__name__}")
                    continue
                if name and name not in attempted:
                    attempted.append(name)
                errors.extend(provider_errors)
                ranked = relevant(results)
                if ranked:
                    successful.append((name, results))
                elif results:
                    errors.append(f"{name}:no_relevant_results:{len(results)}")
                elif not provider_errors:
                    errors.append(f"{name}:{DiagnosticCode.NO_RESULTS}")
            return pending_list

        # Preserve explicitly configured premium/news providers at T0, while the
        # public general-web path uses Bing + Mojeek first and DDG as delayed fallback.
        primary_names = [name for name in providers if name != "duckduckgo"]
        fallback_names = [name for name in providers if name == "duckduckgo"]
        if not primary_names and fallback_names:
            primary_names = fallback_names
            fallback_names = []

        primary_tasks = [
            controller.safe_task(
                call(name),
                name=f"web-search:{name}",
            )
            for name in primary_names
        ]
        all_tasks = list(primary_tasks)
        try:
            # T0 -> T+2: accept early useful evidence without waiting for dead peers.
            deadline = asyncio.get_running_loop().time() + max(
                0.1,
                min(float(timeout_seconds), controller.budgets.global_search_seconds),
            )
            staged_until = min(
                deadline,
                asyncio.get_running_loop().time() + controller.budgets.fallback_delay_seconds,
            )
            pending = list(primary_tasks)
            while pending and asyncio.get_running_loop().time() < staged_until and not enough():
                remaining = max(0.0, staged_until - asyncio.get_running_loop().time())
                pending = await collect(pending, remaining)

            if enough():
                return successful, errors, attempted

            fallback_tasks = [
                controller.safe_task(
                    call(name),
                    name=f"web-search:{name}",
                )
                for name in fallback_names
            ]
            all_tasks.extend(fallback_tasks)
            pending.extend(fallback_tasks)

            # Continue within the strict provider/global caller budget.
            while pending and asyncio.get_running_loop().time() < deadline and not enough():
                remaining = max(0.0, deadline - asyncio.get_running_loop().time())
                pending = await collect(pending, remaining)

            if not successful and asyncio.get_running_loop().time() >= deadline:
                errors.append("search:deadline")
            return successful, errors, attempted
        finally:
            await controller.cancel_and_drain(all_tasks)

    async def search(
        self,
        query: str,
        *,
        provider: str,
        api_key: str,
        timeout_seconds: float,
        fallback_ddg: bool,
        fast_mode: bool = False,
    ) -> dict:
        plan = self.plan(query)
        provider_name = provider.strip().lower() or "auto"
        providers = self._providers(provider_name, api_key, fallback_ddg)
        normalized_query = " ".join(str(query or "").split()).lower()
        if plan.depth == "realtime" and any(term in normalized_query for term in REALTIME_NEWS_TERMS):
            if "google_news" not in providers:
                providers.insert(0, "google_news")

        successful: list[tuple[str, str, list[dict]]] = []
        errors: list[str] = []
        providers_attempted: list[str] = []

        planned_queries = plan.queries[:1] if fast_mode else plan.queries

        search_deadline = asyncio.get_running_loop().time() + TOTAL_SEARCH_TIMEOUT_SECONDS

        async def run_planned(planned_query: str):
            remaining = search_deadline - asyncio.get_running_loop().time()
            if remaining <= 0.25:
                return planned_query, ([], ["search:deadline"], [])
            try:
                batch = await asyncio.wait_for(
                    self._run_query(
                        providers,
                        planned_query,
                        plan_depth=plan.depth,
                        timeout_seconds=min(timeout_seconds, max(1.0, remaining)),
                        api_key=api_key,
                        fast_mode=fast_mode,
                    ),
                    timeout=remaining,
                )
                return planned_query, batch
            except asyncio.TimeoutError:
                return planned_query, ([], ["search:deadline"], [])

        if (
            not fast_mode
            and plan.depth in {"deep", "realtime"}
            and len(planned_queries) > 1
        ):
            # First query is authoritative. Expand only when the initial result
            # set is not sufficiently verified, instead of always running all
            # variants in parallel.
            first_batch = await run_planned(planned_queries[0])
            planned_batches = [first_batch]
            first_results, _first_errors, _first_attempted = first_batch[1]
            first_relevant_by_provider = [
                (
                    name,
                    rank_results(
                        plan.original_query,
                        items,
                        realtime=plan.depth == "realtime",
                    ),
                )
                for name, items in first_results
            ]
            first_relevant_by_provider = [
                (name, items) for name, items in first_relevant_by_provider if items
            ]
            first_provider_count = len(first_relevant_by_provider)
            first_result_count = sum(
                len(items) for _name, items in first_relevant_by_provider
            )
            required_results = (
                min(3, self.max_results)
                if plan.depth == "deep"
                else min(MIN_VERIFIED_RESULTS, self.max_results)
            )
            if plan.depth == "realtime":
                first_domains = {
                    _host(str(item.get("url") or ""))
                    for _name, items in first_relevant_by_provider
                    for item in items
                    if _host(str(item.get("url") or ""))
                }
                if is_strict_news_query(plan.original_query):
                    first_provider_families = {
                        _independent_provider_family(name)
                        for name, _items in first_relevant_by_provider
                        if _independent_provider_family(name)
                    }
                    sufficiently_verified = (
                        len(first_provider_families) >= 2
                        and len(first_domains) >= min(3, self.max_results)
                        and first_result_count >= min(3, self.max_results)
                    )
                elif _requires_realtime_multidomain(plan.original_query):
                    sufficiently_verified = len(first_domains) >= min(3, self.max_results)
                else:
                    sufficiently_verified = first_provider_count >= 1 and first_result_count >= 1
            else:
                min_provider_successes = 1 if len(providers) == 1 else 2
                sufficiently_verified = (
                    first_provider_count >= min_provider_successes
                    and first_result_count >= required_results
                )
            if not sufficiently_verified:
                remaining = planned_queries[1:MAX_QUERY_FANOUT]
                if remaining:
                    planned_batches.extend(
                        await asyncio.gather(*(run_planned(q) for q in remaining))
                    )
        else:
            planned_batches = []
            for q in planned_queries:
                planned_batches.append(await run_planned(q))

        for planned_query, (batch, batch_errors, attempted) in planned_batches:
            errors.extend(batch_errors)
            for provider_used in attempted:
                if provider_used not in providers_attempted:
                    providers_attempted.append(provider_used)
            for provider_used, items in batch:
                successful.append((planned_query, provider_used, items))

        executed_queries = [query for query, _batch in planned_batches]
        if not successful:
            locality = _extract_realtime_locality(plan.original_query)
            local_date = datetime.now(timezone.utc).date().isoformat()
            lowered_original = plan.original_query.lower()
            is_news_request = any(term in lowered_original for term in REALTIME_NEWS_TERMS)
            if plan.depth == "realtime" and locality:
                rescue = f"{locality} Chile noticias hoy {local_date}"
            elif (
                plan.depth == "realtime"
                and is_news_request
                and "chile" in _tokens(plan.original_query)
            ):
                rescue = f"Chile noticias hoy {local_date}"
            else:
                rescue_base = _normalise_lookup_query(plan.original_query)
                tokens = [
                    token for token in _tokens(rescue_base)
                    if token not in _REALTIME_QUERY_FILLERS and not token.isdigit()
                ]
                rescue = " ".join(tokens[:-1]).strip() if len(tokens) >= 3 else rescue_base
            # Never record or issue a rescue query after the shared deadline.
            remaining_budget = search_deadline - asyncio.get_running_loop().time()
            if (
                rescue
                and rescue.lower() != plan.original_query.lower()
                and remaining_budget > 0.25
            ):
                executed_queries.append(rescue)
                _rescue_query, rescue_result = await run_planned(rescue)
                batch, batch_errors, attempted = rescue_result
                errors.extend(batch_errors)
                for provider_used in attempted:
                    if provider_used not in providers_attempted:
                        providers_attempted.append(provider_used)
                for provider_used, items in batch:
                    successful.append((rescue, provider_used, items))

        merged = []
        for planned_query, name, items in successful:
            for item in items:
                merged.append({
                    **item,
                    "search_query": planned_query,
                    "provider": name,
                })

        ranked = rank_results(
            plan.original_query,
            merged,
            realtime=plan.depth == "realtime",
        )
        selected = deduplicate(ranked, self.max_results)
        strict_news_request = is_strict_news_query(plan.original_query)
        research_contrast_request = _requires_research_contrast(plan.original_query)
        realtime_evidence = (
            validate_realtime_evidence(plan.original_query, selected)
            if strict_news_request
            else None
        )
        if realtime_evidence is not None:
            selected = realtime_evidence["fresh_items"]
        distinct_domains = sorted({
            _host(str(item.get("url") or "")).removeprefix("www.")
            for item in selected
            if _host(str(item.get("url") or ""))
        })
        relevant_provider_names = []
        relevant_provider_families = set()
        for item in selected:
            names = item.get("providers")
            if not isinstance(names, list) or not names:
                names = [item.get("provider")]
            for name in names:
                raw_name = str(name or "").strip()
                family = _independent_provider_family(raw_name)
                if raw_name and raw_name not in relevant_provider_names:
                    relevant_provider_names.append(raw_name)
                if family:
                    relevant_provider_families.add(family)
        providers_used = relevant_provider_names
        required_domains = 3 if strict_news_request else 2 if research_contrast_request else 1
        domain_quorum_met = len(distinct_domains) >= required_domains
        provider_quorum_met = (
            realtime_evidence["ok"]
            if realtime_evidence is not None
            else bool(relevant_provider_families)
        )
        result_quorum_met = (
            realtime_evidence["ok"]
            if realtime_evidence is not None
            else bool(selected) and domain_quorum_met
        )
        corroborated = sum(1 for item in selected if item.get("corroborated"))
        if corroborated:
            verification_level = "corroborated"
        elif len(distinct_domains) >= 2:
            verification_level = "multi-source"
        elif selected:
            verification_level = "single-source"
        else:
            verification_level = "none"

        return {
            "ok": result_quorum_met,
            "realtime": plan.depth == "realtime",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "engine": "DEEP33 Search Engine",
            "engine_version": ENGINE_VERSION,
            "provider_independent": True,
            "query": plan.original_query,
            "depth": plan.depth,
            "realtime_news": any(
                term in plan.original_query.lower() for term in REALTIME_NEWS_TERMS
            ),
            "queries": list(planned_queries),
            "queries_executed": executed_queries,
            "providers_attempted": providers_attempted,
            "providers": providers_used,
            "provider": providers_used[0] if len(providers_used) == 1 else "multi" if providers_used else None,
            "results": selected,
            "sources": selected,
            "verification": {
                "level": verification_level,
                "distinct_domains": len(distinct_domains),
                "distinct_providers": len(relevant_provider_families),
                "required_domains": required_domains,
                "domain_quorum_met": domain_quorum_met,
                "provider_quorum_met": provider_quorum_met,
                "fresh_news_items": len(realtime_evidence["fresh_items"]) if realtime_evidence is not None else 0,
                "corroborated_results": corroborated,
            },
            "errors": errors[:8],
        }
