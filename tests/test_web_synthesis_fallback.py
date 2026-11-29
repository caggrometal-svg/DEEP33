from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

import backend.main as main
from backend.main import (
    _compact_web_synthesis_payload,
    _extractive_web_evidence_fallback,
    _normalize_web_search_query,
    _news_recovery_search_result,
    _merge_recovered_provider_provenance,
    _has_verified_search_provider_quorum,
    _rank_recent_news_candidates,
    _is_publishable_realtime_news_source,
)


def evidence_payload() -> dict:
    evidence = {
        "query": "Carlos Muñoz Ferrada",
        "fetched_pages": [
            {
                "title": "Fuente histórica",
                "url": "https://example.org/history",
                "domain": "example.org",
                "provider": "provider-a",
                "text": (
                    "Esta frase pertenece literalmente a una página de origen y "
                    "no debe convertirse en la respuesta final de DEEP33."
                ),
            },
            {
                "title": "Segunda fuente",
                "url": "https://example.net/research",
                "domain": "example.net",
                "provider": "provider-b",
                "text": "Segunda evidencia documental para contrastar los datos disponibles.",
            },
        ],
        "search_results": [],
        "verification": {"distinct_providers": 2},
        "contrast_required": True,
    }
    return {
        "messages": [
            {
                "role": "system",
                "content": (
                    "Contexto de síntesis. Server-side web evidence for this request follows."
                    + json.dumps(evidence, ensure_ascii=False)
                ),
            },
            {"role": "user", "content": "Investiga y responde quién fue."},
        ],
    }


def test_snippet_fallback_requires_substantial_independent_sources() -> None:
    search_result = {"fresh_request": True, "retrieved_at": "2026-11-28T00:00:00Z"}
    assert main._snippet_fallback_allowed(
        query="what is a distributed system",
        realtime=False,
        strict_news_request=False,
        snippets_sufficient=True,
        snippet_domains={"one.example", "two.example"},
        search_result=search_result,
    )
    assert not main._snippet_fallback_allowed(
        query="what is a distributed system",
        realtime=False,
        strict_news_request=False,
        snippets_sufficient=True,
        snippet_domains={"one.example"},
        search_result=search_result,
    )


def test_snippet_fallback_rejects_strict_news_and_unverified_realtime() -> None:
    query = "últimas noticias de Chile hoy"
    search_result = {"fresh_request": True, "retrieved_at": "2026-11-28T00:00:00Z"}
    assert not main._snippet_fallback_allowed(
        query=query,
        realtime=True,
        strict_news_request=True,
        snippets_sufficient=True,
        snippet_domains={"one.example", "two.example"},
        search_result=search_result,
    )
    assert not main._snippet_fallback_allowed(
        query="current exchange rate",
        realtime=True,
        strict_news_request=False,
        snippets_sufficient=True,
        snippet_domains={"one.example", "two.example"},
        search_result={"fresh_request": False},
    )


def test_web_evidence_is_never_emitted_as_extractive_answer() -> None:
    payload = evidence_payload()

    fallback = _extractive_web_evidence_fallback(payload)

    assert fallback is None


def test_compacted_retry_keeps_source_evidence_for_model_synthesis() -> None:
    payload = evidence_payload()

    compacted = _compact_web_synthesis_payload(payload)

    assert compacted is not None
    instruction = compacted["messages"][0]["content"]
    evidence_content = compacted["messages"][1]["content"]
    assert "Responde directamente a la última pregunta" in instruction
    assert "Mantén la respuesta acotada" in instruction
    assert "prioriza las tres más relevantes como máximo" in instruction
    assert "resume cada historia distinta" in instruction
    assert "Nunca respondas solo con el número de noticias" in instruction
    assert "resume cada una" in instruction
    assert "Excluye publirreportajes" in instruction
    assert "Fuente histórica" in evidence_content
    assert "example.org/history" in evidence_content
    assert "Contexto de síntesis" not in evidence_content
    assert "no debe convertirse en la respuesta final" in evidence_content
    assert compacted["messages"][2]["content"] == "Investiga y responde quién fue."
    assert compacted["max_tokens"] == 768
    assert compacted["stream"] is False


def test_inference_diagnostic_returns_structured_failure_instead_of_http_500(monkeypatch) -> None:
    async def fail_inference(_request_id: str):
        raise RuntimeError("provider chain unavailable")

    monkeypatch.setattr(main, "request_id_from_request", lambda _request: "diagnostic-test")
    monkeypatch.setattr(main, "run_inference_check", fail_inference)

    result = asyncio.run(main.inference_check(object()))

    assert result["status"] == "FAIL"
    assert result["request_id"] == "diagnostic-test"
    assert result["error_type"] == "RuntimeError"
    assert result["attempts"] == []



def test_news_search_query_drops_answer_instructions_before_provider_search() -> None:
    query = (
        "Busca las últimas noticias de Chile hoy. "
        "Resume cada historia distinta con evidencia suficiente y termina con NEWS_STREAM_PASS."
    )

    assert _normalize_web_search_query(query) == "últimas noticias de Chile hoy"





def test_publisher_html_candidates_survive_political_query_without_feed_timestamp() -> None:
    candidate = {
        "title": "Gobierno presenta proyecto de ley y el Congreso inicia debate",
        "url": "https://www.24horas.cl/actualidad/politica/gobierno-presenta-proyecto",
        "source_domain": "24horas.cl",
        "provider": "publisher_html",
        "snippet": "Gobierno presenta proyecto de ley y el Congreso inicia debate",
    }

    ranked = _rank_recent_news_candidates(
        "política Chile hoy últimas noticias",
        [candidate],
    )

    assert len(ranked) == 1
    assert ranked[0]["provider"] == "publisher_html"
    assert ranked[0]["source_domain"] == "24horas.cl"


def test_accented_chile_politics_query_keeps_fresh_local_rss_evidence() -> None:
    published_at = datetime.now(timezone.utc).isoformat()
    candidate = {
        "title": "Gobierno presenta proyecto de ley de sala cuna universal",
        "url": "https://www.ex-ante.cl/nacional/proyecto-ley-sala-cuna-universal/",
        "source_domain": "ex-ante.cl",
        "provider": "publisher_rss",
        "snippet": "La iniciativa será revisada por el Congreso y contempla un subsidio para las familias.",
        "published_at": published_at,
    }

    ranked = _rank_recent_news_candidates(
        "política Chile hoy últimas noticias",
        [candidate],
    )

    assert len(ranked) == 1
    assert ranked[0]["source_domain"] == "ex-ante.cl"


def test_broad_chile_news_accepts_recent_trusted_local_section() -> None:
    published_at = datetime.now(timezone.utc).isoformat()
    source = {
        "provider": "publisher_rss",
        "source_domain": "cooperativa.cl",
        "published_at": published_at,
        "title": "La Serena vence a Colo-Colo en la Liga de Primera",
        "url": "https://www.cooperativa.cl/noticias/deportes/futbol/la-serena-colo-colo/2026-11-29/000500.html",
    }
    fetched_page = {
        "final_url": source["url"],
        "published_at": published_at,
        "title": source["title"],
        "text": "La Serena logró una victoria en la Liga de Primera y modificó la tabla del campeonato nacional. " * 5,
    }

    assert _is_publishable_realtime_news_source(
        "principales acontecimientos actuales en Chile hoy",
        source,
        fetched_page,
    ) is True


def test_political_chile_news_accepts_recent_local_legislative_article() -> None:
    published_at = datetime.now(timezone.utc).isoformat()
    source = {
        "provider": "publisher_rss",
        "source_domain": "ex-ante.cl",
        "published_at": published_at,
        "title": "Gobierno presenta proyecto de ley de sala cuna universal",
        "url": "https://www.ex-ante.cl/nacional/proyecto-ley-sala-cuna-universal/",
    }
    fetched_page = {
        "final_url": source["url"],
        "published_at": published_at,
        "title": source["title"],
        "text": "La iniciativa del Gobierno será revisada por el Congreso. El proyecto de ley contempla un subsidio para las familias. " * 5,
    }

    assert _is_publishable_realtime_news_source(
        "política Chile hoy últimas noticias",
        source,
        fetched_page,
    ) is True


def test_broad_chile_news_rejects_unrelated_entertainment_feed_item() -> None:
    published_at = datetime.now(timezone.utc).isoformat()
    source = {
        "provider": "publisher_rss",
        "source_domain": "publimetro.cl",
        "published_at": published_at,
        "title": "Música nueva para oídos curiosos",
        "url": "https://www.publimetro.cl/entretenimiento/2026/11/29/musica-nueva/",
    }
    fetched_page = {
        "final_url": source["url"],
        "published_at": published_at,
        "title": source["title"],
        "text": "Una selección de canciones y artistas para descubrir nuevas propuestas musicales. " * 5,
    }

    assert _is_publishable_realtime_news_source(
        "principales acontecimientos actuales en Chile hoy",
        source,
        fetched_page,
    ) is False


def test_broad_chile_current_events_keep_fresh_publisher_and_google_news_candidates() -> None:
    published_at = datetime.now(timezone.utc).isoformat()
    candidates = [
        {
            "title": "Gobierno presenta nuevas medidas de transporte público",
            "url": "https://www.cooperativa.cl/noticias/site/artic/20261129/pags/20261129000500.html",
            "source_domain": "cooperativa.cl",
            "provider": "publisher_rss",
            "snippet": "El Ejecutivo presentó nuevas medidas y explicó los cambios para el transporte público.",
            "published_at": published_at,
        },
        {
            "title": "Comisión del Senado inicia debate presupuestario",
            "url": "https://www.latercera.com/politica/noticia/comision-del-senado-inicia-debate-presupuestario/",
            "source_domain": "latercera.com",
            "provider": "publisher_rss",
            "snippet": "La comisión inició el debate y recibió antecedentes de los ministerios.",
            "published_at": published_at,
        },
        {
            "title": "Congreso analiza nuevas medidas económicas",
            "url": "https://news.google.com/rss/articles/CBMi-example-article",
            "source_domain": "biobiochile.cl",
            "provider": "google_news",
            "snippet": "El Congreso revisa las medidas económicas y las próximas votaciones.",
            "published_at": published_at,
        },
    ]

    ranked = _rank_recent_news_candidates(
        "principales acontecimientos actuales en Chile hoy",
        candidates,
    )

    assert len(ranked) == 3
    assert {item["source_domain"] for item in ranked} == {
        "cooperativa.cl",
        "latercera.com",
        "biobiochile.cl",
    }


def test_recovered_google_news_index_updates_final_provider_quorum() -> None:
    result = {
        "ok": False,
        "providers": ["bing"],
        "verification": {
            "distinct_providers": 1,
            "provider_quorum_met": False,
        },
    }

    _merge_recovered_provider_provenance(
        result,
        [{"provider": "google_news", "provider_sources": ["google_news"]}],
    )

    assert _has_verified_search_provider_quorum(result) is True
    assert result["verification"]["distinct_providers"] == 2


def test_publisher_rss_does_not_create_a_second_search_index() -> None:
    result = {
        "ok": False,
        "providers": ["bing"],
        "verification": {
            "distinct_providers": 1,
            "provider_quorum_met": False,
        },
    }

    _merge_recovered_provider_provenance(
        result,
        [{"provider": "publisher_rss", "provider_sources": ["publisher_rss"]}],
    )

    assert _has_verified_search_provider_quorum(result) is False


def test_news_recovery_requires_independent_indexes_and_three_publishers() -> None:
    candidates = [
        {
            "title": "Noticia A",
            "url": "https://one.example/news/a",
            "source_domain": "one.example",
            "provider": "google_news",
        },
        {
            "title": "Noticia B",
            "url": "https://two.example/news/b",
            "source_domain": "two.example",
            "provider": "bing",
        },
        {
            "title": "Noticia C",
            "url": "https://three.example/news/c",
            "source_domain": "three.example",
            "provider": "publisher_rss",
        },
    ]

    result = _news_recovery_search_result(candidates)

    assert result is not None
    assert result["verification"]["distinct_domains"] == 3
    assert result["verification"]["distinct_providers"] == 2
    assert result["verification"]["provider_quorum_met"] is True


def test_news_recovery_does_not_count_publisher_rss_as_search_index() -> None:
    candidates = [
        {
            "title": f"Noticia {index}",
            "url": f"https://publisher{index}.example/news/item",
            "source_domain": f"publisher{index}.example",
            "provider": "publisher_rss",
        }
        for index in range(3)
    ]

    assert _news_recovery_search_result(candidates) is None
