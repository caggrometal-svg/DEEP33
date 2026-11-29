from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import httpx

from urllib.parse import urlparse

from tools.web_search import _parse_bing_rss, _plain_rss_snippet, _PublisherArticleLinkParser




def test_publisher_html_article_parser_extracts_direct_article_links() -> None:
    parser = _PublisherArticleLinkParser("https://www.24horas.cl/")
    parser.feed(
        '<a href="/actualidad/politica/gobierno-presenta-proyecto">'
        'Gobierno presenta proyecto de ley y el Congreso inicia debate</a>'
    )

    assert parser.links == [{
        "url": "https://www.24horas.cl/actualidad/politica/gobierno-presenta-proyecto",
        "title": "Gobierno presenta proyecto de ley y el Congreso inicia debate",
    }]


def test_publisher_html_search_returns_direct_unstamped_candidates(monkeypatch) -> None:
    import asyncio
    import tools.web_search as module

    page_url = "https://www.24horas.cl/"
    page_html = (
        '<a href="/actualidad/politica/gobierno-presenta-proyecto">'
        'Gobierno presenta proyecto de ley y el Congreso inicia debate</a>'
    )

    class FakeResponse:
        status_code = 200
        url = page_url
        text = page_html

        def raise_for_status(self):
            return None

    class FakeClient:
        async def get(self, *_args, **_kwargs):
            return FakeResponse()

    async def fake_client():
        return FakeClient()

    monkeypatch.setattr(module, "_search_http_client", fake_client)
    monkeypatch.setattr(
        module,
        "PUBLISHER_NEWS_HTML_PAGES",
        (("24horas.cl", page_url),),
    )
    results = asyncio.run(
        module._publisher_html_search("política Chile hoy", 1.0, 5)
    )

    assert len(results) == 1
    assert results[0]["provider"] == "publisher_html"
    assert results[0]["source_domain"] == "24horas.cl"
    assert results[0]["url"].startswith("https://www.24horas.cl/actualidad/politica/")
    assert "published_at" not in results[0]


def test_web_search_adapter_preserves_twelve_result_candidate_limit(monkeypatch) -> None:
    import backend.search.resilient as resilient
    import tools.web_search as module

    seen = {}

    class FakeOrchestrator:
        async def search(self, query, *, fresh=False):
            return {"ok": True, "query": query, "results": []}

    def factory(max_results):
        seen["max_results"] = max_results
        return FakeOrchestrator()

    monkeypatch.setattr(resilient, "get_web_orchestrator", factory)
    result = asyncio.run(
        module.search_web("últimas noticias de Chile hoy", max_results=12, fresh=True)
    )

    assert seen["max_results"] == 12
    assert result["ok"] is True


def test_recent_news_recovery_discards_stale_google_before_bing_fallback(monkeypatch) -> None:
    import tools.web_search as module

    seen = {}

    async def fake_google_news(query, timeout_seconds, max_results):
        seen["google_query"] = query
        seen.setdefault("google_max_results_values", []).append(max_results)
        return [
            {
                "title": f"Noticia antigua {index}",
                "url": f"https://old-news-{index}.example/noticia.html",
                "source_domain": f"old-news-{index}.example",
                "published_at": "2026-11-01T12:00:00+00:00",
                "snippet": "Artículo antiguo de prueba.",
                "provider": "google_news",
            }
            for index in range(12)
        ]

    async def fake_bing_news(query, timeout_seconds, max_results):
        seen.setdefault("bing_queries", []).append(query)
        seen["bing_max_results"] = max_results
        return [{
            "title": "Noticia reciente de Chile",
            "url": "https://www.cooperativa.cl/noticias/pais/2026/11/11/nota.html",
            "source_domain": "cooperativa.cl",
            "published_at": datetime.now(timezone.utc).isoformat(),
            "snippet": "Información periodística reciente sobre Chile.",
            "provider": "bing",
        }]

    async def no_publisher_rss(*_args, **_kwargs):
        return []

    async def no_google_top_stories(*_args, **_kwargs):
        return []

    async def no_mwmbl(*_args, **_kwargs):
        return []

    monkeypatch.setattr(module, "_google_news_search", fake_google_news)
    monkeypatch.setattr(module, "_google_news_top_stories_search", no_google_top_stories)
    monkeypatch.setattr(module, "_bing_recent_news_search", fake_bing_news)
    monkeypatch.setattr(module, "_publisher_rss_search", no_publisher_rss)
    monkeypatch.setattr(module, "_publisher_html_search", no_publisher_rss)
    monkeypatch.setattr(module, "_mwmbl_search", no_mwmbl)
    result = asyncio.run(
        module.search_recent_news_candidates(
            "Chile noticias hoy",
            timeout_seconds=2.0,
            max_results=12,
        )
    )

    assert len(result) == 1
    assert result[0]["provider"] == "bing"
    assert result[0]["source_domain"] == "cooperativa.cl"
    assert result[0]["published_at"] != "2026-11-01T12:00:00+00:00"
    assert 12 in seen["google_max_results_values"]
    assert 3 in seen["google_max_results_values"]
    assert seen["bing_max_results"] == 12
    assert len(seen["bing_queries"]) == 6
    assert any("site:biobiochile.cl" in query for query in seen["bing_queries"])
    assert any("site:cooperativa.cl" in query for query in seen["bing_queries"])



def test_google_news_query_does_not_depend_on_when_operator(monkeypatch):
    import asyncio
    import httpx
    import tools.web_search as module

    class FakeClient:
        async def get(self, url, **kwargs):
            assert url == "https://news.google.com/rss/search"
            assert kwargs["params"]["q"] == "Chile noticias hoy"
            assert "when:1d" not in kwargs["params"]["q"]
            xml = """<?xml version="1.0" encoding="UTF-8"?>
            <rss version="2.0"><channel><item>
              <title>Actualidad de Chile - Cooperativa</title>
              <link>https://news.google.com/rss/articles/example-query</link>
              <description>Noticias recientes de Chile.</description>
              <source url="https://www.cooperativa.cl">Cooperativa</source>
              <pubDate>Tue, 24 Nov 2026 01:40:00 GMT</pubDate>
            </item></channel></rss>"""
            return httpx.Response(
                200,
                text=xml,
                request=httpx.Request("GET", url),
            )

    async def fake_client():
        return FakeClient()

    monkeypatch.setattr(module, "_search_http_client", fake_client)
    results = asyncio.run(module._google_news_search("Chile noticias hoy", 1.5, 5))

    assert len(results) == 1
    assert results[0]["provider"] == "google_news"
    assert results[0]["source_domain"] == "www.cooperativa.cl"


def test_google_news_article_requires_matching_bing_title_and_domain_for_quorum(monkeypatch):
    import asyncio
    import tools.web_search as module

    candidate = {
        "provider": "google_news",
        "provider_sources": ["google_news"],
        "source_domain": "www.latercera.com",
        "title": "Presupuesto: diputados PC y DC ratifican acuerdos con Quiroz",
        "url": "https://news.google.com/rss/articles/example",
    }
    calls = []

    async def fake_bing(query, timeout, limit):
        calls.append(query)
        return [{
            "provider": "bing",
            "source_domain": "latercera.com",
            "title": "Presupuesto: diputados PC y DC ratifican acuerdos con Quiroz",
            "url": "https://www.latercera.com/politica/noticia/presupuesto/ARTICLE/",
        }]

    async def no_mwmbl(*_args, **_kwargs):
        return []

    monkeypatch.setattr(module, "_bing_recent_news_search", fake_bing)
    monkeypatch.setattr(module, "_mwmbl_search", no_mwmbl)
    asyncio.run(
        module._corroborate_google_news_candidates_with_indexes(
            [candidate],
            1.5,
            max_candidates=2,
        )
    )

    assert calls and "site:www.latercera.com" in calls[0]
    assert candidate["provider_sources"] == ["bing", "google_news"]
    assert candidate["providers"] == ["bing", "google_news"]


def test_google_news_article_can_be_corroborated_by_mwmbl(monkeypatch):
    import asyncio
    import tools.web_search as module

    candidate = {
        "provider": "google_news",
        "provider_sources": ["google_news"],
        "source_domain": "theclinic.cl",
        "title": "Hombre detenido por contrabando de especies exóticas en Hualpén",
        "url": "https://news.google.com/rss/articles/example-ddg",
    }

    async def no_bing(*_args, **_kwargs):
        return []

    async def fake_mwmbl(query, timeout, limit):
        assert '"Hombre detenido por contrabando de especies exóticas en Hualpén"' in query
        assert "site:" not in query
        return [{
            "title": "Hombre detenido por contrabando de especies exóticas en Hualpén",
            "url": "https://www.theclinic.cl/2026/11/23/noticia-hualpen/",
            "source_domain": "theclinic.cl",
        }]

    monkeypatch.setattr(module, "_bing_recent_news_search", no_bing)
    monkeypatch.setattr(module, "_mwmbl_search", fake_mwmbl)
    asyncio.run(
        module._corroborate_google_news_candidates_with_indexes(
            [candidate],
            1.5,
            max_candidates=1,
        )
    )

    assert candidate["provider_sources"] == ["google_news", "mwmbl"]


def test_google_news_top_stories_adapter_returns_publisher_linked_candidates(monkeypatch):
    import tools.web_search as module

    class FakeClient:
        async def get(self, url, **kwargs):
            assert url == "https://news.google.com/rss"
            assert kwargs["params"] == {
                "hl": "es-419",
                "gl": "CL",
                "ceid": "CL:es-419",
            }
            xml = f"""<?xml version="1.0" encoding="UTF-8"?>
            <rss version="2.0"><channel><item>
              <title>Chile anuncia nuevas medidas económicas - Cooperativa</title>
              <link>https://news.google.com/rss/articles/example</link>
              <description>Información actual de Chile y medidas económicas.</description>
              <source url="https://www.cooperativa.cl">Cooperativa</source>
              <pubDate>{datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")}</pubDate>
            </item></channel></rss>"""
            return httpx.Response(
                200,
                text=xml,
                request=httpx.Request("GET", url),
            )

    async def fake_client():
        return FakeClient()

    monkeypatch.setattr(module, "_search_http_client", fake_client)
    results = asyncio.run(module._google_news_top_stories_search(1.5, 5))

    assert len(results) == 1
    assert results[0]["provider"] == "google_news"
    assert results[0]["source_domain"] == "www.cooperativa.cl"
    assert results[0]["published_at"]
    assert results[0]["url"].startswith("https://news.google.com/")


def test_web_orchestrator_accepts_twelve_news_candidates() -> None:
    from backend.search.resilient import WebOrchestrator

    assert WebOrchestrator(max_results=12).max_results == 12
    assert WebOrchestrator(max_results=99).max_results == 12


def test_plain_rss_snippet_removes_html_tags_and_decodes_entities() -> None:
    snippet = (
        '<a href="https://news.google.com/rss/articles/example">Headline</a>'
        '&nbsp;&nbsp;<font color="#666">Publisher Name</font>'
    )

    result = _plain_rss_snippet(snippet)

    assert result == "Headline Publisher Name"
    assert "<a" not in result
    assert "href=" not in result


def test_rss_parser_returns_clean_description_text() -> None:
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><item>
      <title>Headline for a current report</title>
      <link>https://example.com/report</link>
      <description><![CDATA[<a href="https://example.com/report">Headline</a>&nbsp;<font>Publisher Name</font>]]></description>
    </item></channel></rss>"""

    result = asyncio.run(_parse_bing_rss(httpx.Response(200, content=xml), 5))

    assert len(result) == 1
    assert result[0]["snippet"] == "Headline Publisher Name"
    assert "<font" not in result[0]["snippet"]

def test_rss_parser_accepts_dublin_core_publication_dates() -> None:
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/">
      <channel><item>
        <title>Chile political news published today</title>
        <link>https://example.com/news/chile-politics</link>
        <description>Current report about Chilean politics.</description>
        <dc:date>2026-11-29T00:05:00Z</dc:date>
      </item></channel>
    </rss>"""

    result = asyncio.run(_parse_bing_rss(httpx.Response(200, content=xml), 5))

    assert len(result) == 1
    assert result[0]["published_at"] == "2026-11-29T00:05:00Z"


def test_publisher_rss_feed_list_replaces_non_feed_landing_page() -> None:
    from tools.web_search import PUBLISHER_NEWS_RSS_FEEDS

    assert ("ex-ante.cl", "https://www.ex-ante.cl/feed/") in PUBLISHER_NEWS_RSS_FEEDS
    assert not any(
        domain == "eldesconcierto.cl" and url == "https://eldesconcierto.cl/rss"
        for domain, url in PUBLISHER_NEWS_RSS_FEEDS
    )


def test_cl0q_response_normalizer_keeps_external_web_results():
    from tools.web_search import _cl0q_result_items

    results = _cl0q_result_items(
        {
            "results": [
                {
                    "url": "https://science.nasa.gov/moon/",
                    "title": "NASA Artemis lunar exploration",
                    "description": "Research and missions involving the Moon.",
                },
                {
                    "url": "https://www.esa.int/Science_Exploration/Space_Science",
                    "title": "ESA space science",
                    "snippet": "Science missions and current research.",
                },
            ]
        },
        5,
    )
    assert len(results) == 2
    assert results[0]["url"] == "https://science.nasa.gov/moon/"
    assert results[0]["snippet"] == "Research and missions involving the Moon."
    assert results[1]["url"].startswith("https://www.esa.int/")


def test_cl0q_response_normalizer_rejects_unknown_payload():
    import pytest
    from tools.web_search import WebSearchError, _cl0q_result_items

    with pytest.raises(WebSearchError, match="WEB_SEARCH_CL0Q_INVALID_RESPONSE"):
        _cl0q_result_items({"message": "not a results payload"}, 5)

def test_orchestrator_waits_for_two_successful_independent_providers():
    from backend.search.resilient import WebOrchestrator

    async def provider_one(query, timeout, limit):
        return [
            {
                "title": "NASA Artemis mission and lunar exploration",
                "url": "https://science.nasa.gov/artemis/",
                "snippet": "NASA Artemis mission lunar exploration update.",
            },
            {
                "title": "ESA Artemis lunar research mission",
                "url": "https://www.esa.int/Science_Exploration/Artemis",
                "snippet": "Artemis mission lunar science research.",
            },
            {
                "title": "Space.com Artemis mission guide",
                "url": "https://www.space.com/artemis-mission",
                "snippet": "A guide to the NASA Artemis lunar mission.",
            },
        ]

    async def provider_two(query, timeout, limit):
        await asyncio.sleep(0.04)
        return [
            {
                "title": "NASA Artemis mission update from independent index",
                "url": "https://spacenews.com/artemis-mission-update/",
                "snippet": "NASA Artemis mission update and lunar exploration.",
            }
        ]

    async def no_results(query, timeout, limit):
        return []

    async def exercise():
        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.2,
            global_budget_seconds=0.8,
            fallback_delay_seconds=0,
        )
        orchestrator.providers = {
            "bing": provider_one,
            "google": provider_two,
            "cl0q": no_results,
            "mojeek": no_results,
            "duckduckgo": no_results,
        }
        return await orchestrator.search("NASA Artemis mission", fresh=True)

    result = asyncio.run(exercise())
    assert result["ok"] is True
    assert result["verification"]["distinct_domains"] >= 3
    assert result["verification"]["distinct_providers"] >= 2
    assert {"bing", "google"}.issubset(set(result["providers"]))
def test_google_provider_returns_parsed_candidates_for_central_relevance_filter(monkeypatch):
    from tools import web_search

    class FakeClient:
        async def get(self, *args, **kwargs):
            return httpx.Response(
                200,
                text=(
                    '<html><body><a href="https://weather.example/Santiago-Chile">'
                    '<h3>Santiago Chile Weather Forecast</h3></a></body></html>'
                ),
                request=httpx.Request("GET", "https://www.google.com/search"),
            )

    async def fake_client():
        return FakeClient()

    monkeypatch.setattr(web_search, "_search_http_client", fake_client)
    results = asyncio.run(web_search._google_search("clima actual Santiago Chile", 1.0, 5))
    assert len(results) == 1
    assert results[0]["title"] == "Santiago Chile Weather Forecast"
    assert results[0]["url"] == "https://weather.example/Santiago-Chile"



def test_smartphone_recovery_query_uses_common_web_search_terms():
    from backend.search.resilient import WebOrchestrator

    query = "producto tecnológico smartphone actual especificaciones"
    assert WebOrchestrator._recovery_query(query) == (
        "smartphone specifications current models comparison review"
    )


def test_current_chile_politics_search_requires_independent_provider_quorum():
    from backend.search.resilient import WebOrchestrator

    initial_query = "política Chile hoy últimas noticias"
    recovered_queries = []

    def news_item(domain, title_suffix):
        return {
            "title": f"Últimas noticias de política en Chile: {title_suffix}",
            "url": f"https://{domain}/chile/politica",
            "snippet": (
                f"Chile política: noticias actuales del gobierno y Congreso. "
                f"Información sobre {title_suffix}."
            ),
            "published_at": datetime.now(timezone.utc).isoformat(),
        }

    async def provider(query, timeout, limit):
        recovered_queries.append(query)
        if "Chile política gobierno Congreso noticias hoy" in query:
            return [
                news_item("gobierno.example", "Gobierno y Congreso"),
                news_item("radio.example", "Actualidad política"),
                news_item("diario.example", "Noticias nacionales"),
            ]
        return [
            news_item("megapublisher.example", "Últimas noticias"),
            news_item("international.example", "Actualidad en Chile"),
            news_item("regional.example", "Política nacional"),
        ]

    async def empty(query, timeout, limit):
        return []

    async def exercise():
        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.2,
            global_budget_seconds=0.8,
            fallback_delay_seconds=0,
        )
        orchestrator.providers = {
            "bing": provider,
            "google": provider,
            "cl0q": empty,
            "mojeek": empty,
            "duckduckgo": empty,
        }
        return await orchestrator.search(initial_query, fresh=True)

    result = asyncio.run(exercise())
    assert result["ok"] is True, result
    assert result["verification"]["distinct_providers"] >= 2
    assert {"bing", "google"}.issubset(set(result["providers"]))
    assert result["verification"]["distinct_domains"] >= 3


def test_chile_government_site_recovery_uses_official_portal_terms():
    from backend.search.resilient import WebOrchestrator

    assert WebOrchestrator._recovery_query(
        "sitio gubernamental Chile información pública"
    ) == (
        "ChileAtiende datos.gob.cl cplt.cl gob.cl Chile "
        "public information government transparency servicios públicos"
    )




def test_google_news_recovery_keeps_realtime_marker(monkeypatch):
    from backend.search.resilient import WebOrchestrator
    import backend.search.resilient as module

    observed = []

    async def fake_google_news(query, timeout, limit):
        observed.append(query)
        return []

    monkeypatch.setattr(module, "_google_news_search", fake_google_news)

    orchestrator = WebOrchestrator(max_results=5)
    asyncio.run(
        orchestrator._google_news(
            "situación actual de la comuna de Las Condes en Chile",
            1.0,
            5,
        )
    )

    assert observed
    assert module._looks_realtime_news(observed[0])
    assert "condes" in observed[0].casefold()


def test_chile_public_information_fans_out_distinct_official_domains():
    from backend.search.resilient import WebOrchestrator

    calls = []

    def item(domain, title, snippet):
        return {
            "title": title,
            "url": f"https://{domain}/",
            "snippet": snippet,
            "source_domain": domain,
        }

    targets = {
        "site:chileatiende.gob.cl": item("www.chileatiende.gob.cl", "ChileAtiende", "Servicios públicos y trámites en Chile"),
        "site:datos.gob.cl": item("datos.gob.cl", "Datos abiertos Chile", "Información pública y datos abiertos del Gobierno de Chile"),
        "site:cplt.cl": item("www.cplt.cl", "Consejo para la Transparencia", "Transparencia e información pública en Chile"),
        "site:bcn.cl/leychile": item("www.bcn.cl", "Ley de Transparencia", "Ley sobre acceso a la información pública en Chile"),
    }

    def provider_for(provider_name):
        async def provider(query, _timeout, _limit):
            calls.append((provider_name, query))
            for marker, result in targets.items():
                if marker in query.casefold():
                    return [result]
            if provider_name == "bing":
                return [item("www.gob.cl", "Gobierno de Chile", "Información pública del Gobierno de Chile")]
            return []
        return provider

    async def exercise():
        async def no_mwmbl(_query, _timeout, _limit):
            return []

        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.1,
            global_budget_seconds=0.8,
            fallback_delay_seconds=0,
        )
        orchestrator.providers = {
            name: provider_for(name)
            for name in ("bing", "google", "google_news", "cl0q", "mojeek", "duckduckgo")
        }
        orchestrator.fallback_providers["yahoo"] = provider_for("yahoo")
        orchestrator.fallback_providers["mwmbl"] = no_mwmbl
        orchestrator.circuits = {
            name: orchestrator.circuits[name]
            for name in orchestrator.providers
        } | {"yahoo": orchestrator.circuits["yahoo"]}
        return await orchestrator.search(
            "sitio gubernamental Chile información pública",
            fresh=True,
        )

    result = asyncio.run(exercise())

    assert result["ok"] is True, result
    assert result["verification"]["distinct_domains"] >= 3
    assert any(provider == "bing" and "site:chileatiende.gob.cl" in query for provider, query in calls)
    assert any(provider == "google" and "site:datos.gob.cl" in query for provider, query in calls)
    assert any(provider == "duckduckgo" and "site:cplt.cl" in query for provider, query in calls)
    assert any(provider == "cl0q" and "site:bcn.cl/leychile" in query for provider, query in calls)


def test_primary_search_reserves_deadline_for_multisource_recovery():
    from backend.search.resilient import WebOrchestrator

    initial_query = "política Chile hoy últimas noticias"

    def item(domain, title):
        return {
            "title": title,
            "url": f"https://{domain}/chile/politica",
            "snippet": f"Política Chile noticias: {title}",
        }

    async def provider_for(name):
        async def provider(query, timeout, limit):
            if "Chile política gobierno Congreso noticias hoy" not in query:
                if name == "bing":
                    return [item("solo.example", "Política Chile última noticia")]
                await asyncio.sleep(0.6)
                return []
            if name == "bing":
                return [
                    item("biobiochile.cl", "Política Chile noticias gobierno"),
                    item("cooperativa.cl", "Política Chile últimas noticias"),
                    item("emol.com", "Política Chile noticias de hoy"),
                ]
            if name == "mojeek":
                return [
                    item("latercera.com", "Política Chile últimas noticias del gobierno"),
                    item("24horas.cl", "Noticias política en Chile hoy"),
                ]
            return []

        return provider

    async def exercise():
        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.2,
            global_budget_seconds=0.4,
            fallback_delay_seconds=0,
            cache_ttl_seconds=30,
        )
        orchestrator.providers = {
            name: await provider_for(name)
            for name in ("bing", "google", "cl0q", "mojeek", "duckduckgo")
        }
        return await orchestrator.search(initial_query, fresh=True)

    result = asyncio.run(exercise())
    assert result["ok"] is True
    assert result["verification"]["distinct_providers"] >= 2
    assert result["verification"]["distinct_domains"] >= 3
    assert len(result["results"]) >= 3


def test_official_chile_portal_query_is_not_compressed_into_generic_topic_tokens():
    from backend.search.resilient import WebOrchestrator

    query = "sitio gubernamental Chile información pública"
    provider_query = WebOrchestrator._provider_query(query)
    assert "Chile" in provider_query
    assert "government" in provider_query
    assert "ChileAtiende" in provider_query


def test_yahoo_search_parses_general_web_destinations(monkeypatch):
    import tools.web_search as module

    page = """
    <html><body>
      <div class="algo">
        <h3><a href="https://en.wikipedia.org/wiki/Asyncio">asyncio - Wikipedia</a></h3>
        <p>Python asyncio reference and examples.</p>
      </div>
      <div class="algo">
        <a href="https://docs.python.org/3/library/asyncio.html">
          <h3>asyncio — Asynchronous I/O</h3>
        </a>
      </div>
      <div><h3><a href="https://search.yahoo.com/preferences">Search preferences</a></h3></div>
    </body></html>
    """

    class FakeClient:
        async def get(self, url, **kwargs):
            assert url == "https://search.yahoo.com/search"
            assert kwargs["params"]["p"] == "Wikipedia asyncio Python"
            return httpx.Response(
                200,
                text=page,
                request=httpx.Request("GET", url),
            )

    async def fake_client():
        return FakeClient()

    monkeypatch.setattr(module, "_search_http_client", fake_client)
    results = asyncio.run(
        module._yahoo_search(
            "Wikipedia asyncio Python",
            2.0,
            5,
            preserve_candidates=True,
        )
    )

    assert len(results) == 2
    assert results[0]["title"] == "asyncio - Wikipedia"
    assert results[0]["url"] == "https://en.wikipedia.org/wiki/Asyncio"
    assert any(item["url"].startswith("https://docs.python.org/") for item in results)


def test_mwmbl_adapter_only_accepts_its_own_independent_index(monkeypatch):
    from tools import web_search

    class FakeResponse:
        status_code = 200
        content = b"{}"

        def json(self):
            return {
                "results": [
                    {
                        "url": "https://docs.python.org/3/library/asyncio.html",
                        "title": "Python asyncio documentation",
                        "content": "Python asyncio task groups and asynchronous I/O.",
                        "engine": "mwmbl",
                        "score": 0.9,
                    },
                    {
                        "url": "https://www.python.org/",
                        "title": "Python",
                        "content": "Python programming language.",
                        "engine": "google",
                        "score": 0.8,
                    },
                    {
                        "url": "https://en.wikipedia.org/wiki/Asyncio",
                        "title": "Asyncio",
                        "content": "Asynchronous I/O in Python.",
                        "engine": "wikipedia",
                        "score": 0.7,
                    },
                ]
            }

    class FakeClient:
        async def get(self, url, **kwargs):
            assert url == "https://api.mwmbl.org/api/v2/search/"
            assert kwargs["params"]["q"] == "Python asyncio official documentation"
            return FakeResponse()

    async def fake_client():
        return FakeClient()

    monkeypatch.setattr(web_search, "_search_http_client", fake_client)
    results = asyncio.run(
        web_search._mwmbl_search("Python asyncio official documentation", 1.0, 5)
    )
    assert len(results) == 1
    assert results[0]["url"] == "https://docs.python.org/3/library/asyncio.html"


def test_mwmbl_independent_fallback_can_complete_provider_quorum():
    from backend.search.resilient import WebOrchestrator

    query = "Python asyncio TaskGroup official documentation"
    bing_results = [
        {
            "title": "Python asyncio TaskGroup documentation",
            "url": "https://docs.python.org/3/library/asyncio-task.html",
            "snippet": "Python asyncio TaskGroup and task cancellation.",
        },
        {
            "title": "Python asyncio concurrency guide",
            "url": "https://realpython.com/async-io-python/",
            "snippet": "Python asyncio concurrency and structured tasks.",
        },
        {
            "title": "Python asynchronous programming",
            "url": "https://peps.python.org/pep-0654/",
            "snippet": "Python exception groups and asynchronous programming.",
        },
    ]
    mwmbl_results = [
        {
            "title": "Python asyncio documentation and task groups",
            "url": "https://docs.python.org/3/library/asyncio.html",
            "snippet": "Official Python documentation for asyncio.",
        }
    ]

    async def empty_provider(_query, _timeout, _limit):
        return []

    async def bing_provider(_query, _timeout, _limit):
        return bing_results

    async def mwmbl_provider(_query, _timeout, _limit):
        return mwmbl_results

    async def exercise():
        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.15,
            global_budget_seconds=0.7,
            fallback_delay_seconds=0,
        )
        for name in tuple(orchestrator.providers):
            orchestrator.providers[name] = empty_provider
        orchestrator.providers["bing"] = bing_provider
        orchestrator.fallback_providers["mwmbl"] = mwmbl_provider
        orchestrator.fallback_providers["yahoo"] = empty_provider
        return await orchestrator.search(query, fresh=True)

    result = asyncio.run(exercise())
    assert result["ok"] is True, result
    assert {"bing", "mwmbl"}.issubset(set(result["providers"]))
    assert result["verification"]["distinct_providers"] == 2
    assert result["verification"]["provider_quorum_met"] is True


def test_provider_aliases_do_not_count_as_independent_search_indexes():
    from backend.search.resilient import _provider_family

    assert _provider_family("yahoo") == "bing"
    assert _provider_family("duckduckgo") == "bing"
    assert _provider_family("google_news") == "google"
    assert _provider_family("mojeek") == "mojeek"
    assert _provider_family("cl0q") == "cl0q"


def test_orchestrator_fails_closed_when_yahoo_is_the_only_generic_search_provider():
    from backend.search.resilient import WebOrchestrator

    candidates = [
        {
            "title": "asyncio - Wikipedia",
            "url": "https://en.wikipedia.org/wiki/Asyncio",
            "snippet": "Python asyncio reference and asynchronous input output.",
        },
        {
            "title": "asyncio — Asynchronous I/O",
            "url": "https://docs.python.org/3/library/asyncio.html",
            "snippet": "Python asyncio documentation and event loop APIs.",
        },
        {
            "title": "Async IO in Python",
            "url": "https://realpython.com/async-io-python/",
            "snippet": "A practical guide to asynchronous programming with Python asyncio.",
        },
    ]

    async def empty_provider(_query, _timeout, _limit):
        return []

    async def yahoo_provider(_query, _timeout, _limit):
        return candidates

    async def exercise():
        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.15,
            global_budget_seconds=0.5,
            fallback_delay_seconds=0,
        )
        orchestrator.fallback_providers["mwmbl"] = empty_provider
        for provider in tuple(orchestrator.providers):
            orchestrator.providers[provider] = empty_provider
        orchestrator.fallback_providers["yahoo"] = yahoo_provider
        return await orchestrator.search("Wikipedia asyncio Python", fresh=True)

    result = asyncio.run(exercise())
    assert result["ok"] is False, result
    assert result["status"] == "INSUFFICIENT_PROVIDER_QUORUM"
    assert result["providers"] == ["yahoo"]
    assert result["verification"]["distinct_providers"] == 1
    assert result["verification"]["provider_quorum_met"] is False
    assert any("wikipedia.org" in item["url"] for item in result["results"])
    assert result["verification"]["distinct_domains"] >= 3


def test_yahoo_does_not_fake_independent_quorum_when_bing_already_returned():
    from backend.search.resilient import WebOrchestrator

    partial_results = [
        {
            "title": "Python official documentation and release notes",
            "url": "https://docs.python.org/3/whatsnew/3.15.html",
            "snippet": "Official Python documentation describing the latest Python release.",
        },
        {
            "title": "Real Python official documentation and release notes",
            "url": "https://realpython.com/python-releases/",
            "snippet": "Python release notes, official documentation references and current release information.",
        },
    ]
    yahoo_results = [
        {
            "title": "Python Package Index",
            "url": "https://pypi.org/",
            "snippet": "Python packages and release information.",
        }
    ]
    yahoo_calls = {"count": 0}

    async def empty_provider(_query, _timeout, _limit):
        return []

    async def bing_provider(_query, _timeout, _limit):
        return partial_results

    async def yahoo_provider(_query, _timeout, _limit):
        yahoo_calls["count"] += 1
        return yahoo_results

    async def exercise():
        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.15,
            global_budget_seconds=0.5,
            fallback_delay_seconds=0,
        )
        for provider in tuple(orchestrator.providers):
            orchestrator.providers[provider] = empty_provider
        orchestrator.providers["bing"] = bing_provider
        orchestrator.fallback_providers["mwmbl"] = empty_provider
        orchestrator.fallback_providers["yahoo"] = yahoo_provider
        return await orchestrator.search(
            "Python official documentation and release notes",
            fresh=True,
        )

    result = asyncio.run(exercise())
    assert yahoo_calls["count"] == 0
    assert result["ok"] is False, result
    assert result["status"] == "INSUFFICIENT_PROVIDER_QUORUM"
    assert result["providers"] == ["bing"]
    assert result["verification"]["distinct_domains"] == 2
    assert result["verification"]["distinct_providers"] == 1
    assert result["verification"]["provider_quorum_met"] is False



def test_yahoo_fallback_adds_domains_after_independent_provider_quorum_is_met():
    from backend.search.resilient import WebOrchestrator

    query = "situación actual de Las Condes Chile"
    shared_domain_results = [
        {
            "title": "Actualidad de Las Condes Chile: información comunal",
            "url": "https://prensamercosur.org/chile/las-condes-actualidad",
            "snippet": "Información actual de Las Condes Chile y decisiones comunales recientes.",
        },
        {
            "title": "Las Condes Chile: cambios y actualidad municipal",
            "url": "https://prensamercosur.org/chile/las-condes-municipal",
            "snippet": "Actualidad municipal de Las Condes Chile y novedades comunales.",
        },
    ]
    yahoo_results = [
        {
            "title": "Las Condes: noticias y actualidad comunal",
            "url": "https://www.emol.com/noticias/Nacional/2026/11/29/las-condes.html",
            "snippet": "Información y actualidad reciente de la comuna de Las Condes en Chile.",
        },
        {
            "title": "Las Condes Chile: información local actual",
            "url": "https://www.latercera.com/nacional/noticia/las-condes-actualidad/",
            "snippet": "Noticias e información local de Las Condes, Chile.",
        },
    ]
    yahoo_calls = {"count": 0}

    async def empty_provider(_query, _timeout, _limit):
        return []

    async def bing_provider(_query, _timeout, _limit):
        return shared_domain_results

    async def youcom_provider(_query, _timeout, _limit):
        return shared_domain_results

    async def yahoo_provider(_query, _timeout, _limit):
        yahoo_calls["count"] += 1
        return yahoo_results

    async def exercise():
        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.15,
            global_budget_seconds=0.8,
            fallback_delay_seconds=0,
        )
        for provider in tuple(orchestrator.providers):
            orchestrator.providers[provider] = empty_provider
        orchestrator.providers["bing"] = bing_provider
        orchestrator.providers["youcom"] = youcom_provider
        orchestrator.fallback_providers["mwmbl"] = empty_provider
        orchestrator.fallback_providers["yahoo"] = yahoo_provider
        return await orchestrator.search(query, fresh=True)

    result = asyncio.run(exercise())
    assert yahoo_calls["count"] == 1
    assert result["ok"] is True, result
    assert result["verification"]["provider_quorum_met"] is True
    assert result["verification"]["domain_quorum_met"] is True
    assert result["verification"]["distinct_providers"] >= 2
    assert result["verification"]["distinct_domains"] >= 2


def test_rss_publisher_metadata_preserves_real_domains_behind_google_news_links():
    import tools.web_search as module
    from backend.search.engine import deduplicate, rank_results

    pub_date = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>Política en Chile hoy: gobierno anuncia medidas</title>
        <link>https://news.google.com/rss/articles/article-emol</link>
        <description>Política y gobierno de Chile, medidas públicas anunciadas hoy.</description>
        <source url="https://www.emol.com/">Emol</source>
        <pubDate>{pub_date}</pubDate>
      </item>
      <item>
        <title>Política de Chile: Congreso y gobierno informan cambios</title>
        <link>https://news.google.com/rss/articles/article-latercera</link>
        <description>Últimas noticias de política y gobierno en Chile.</description>
        <source url="https://www.latercera.com/">La Tercera</source>
        <pubDate>{pub_date}</pubDate>
      </item>
      <item>
        <title>Gobierno de Chile comunica nuevas medidas políticas</title>
        <link>https://news.google.com/rss/articles/article-biobio</link>
        <description>Información actual de Chile y del gobierno.</description>
        <source url="https://www.biobiochile.cl/">BioBioChile</source>
        <pubDate>{pub_date}</pubDate>
      </item>
    </channel></rss>"""

    response = httpx.Response(
        200,
        text=feed,
        request=httpx.Request("GET", "https://news.google.com/rss/search"),
    )
    parsed = asyncio.run(module._parse_bing_rss(response, 10))
    assert [item["source_domain"] for item in parsed] == [
        "www.emol.com",
        "www.latercera.com",
        "www.biobiochile.cl",
    ]
    assert all(item["url"].startswith("https://news.google.com/") for item in parsed)

    ranked = rank_results("política Chile hoy últimas noticias", parsed, realtime=True)
    selected = deduplicate(ranked, 5)
    assert len({item["source_domain"] for item in selected}) >= 3


def test_google_news_fallback_uses_expanded_provider_query(monkeypatch):
    import backend.search.resilient as module
    from backend.search.resilient import WebOrchestrator

    query = "política Chile hoy últimas noticias"
    observed = []

    async def fake_google_news(search_query, timeout, limit):
        observed.append((search_query, timeout, limit))
        return []

    monkeypatch.setattr(module, "_google_news_search", fake_google_news)
    orchestrator = WebOrchestrator(
        max_results=5,
        provider_total_seconds=0.2,
        global_budget_seconds=0.8,
        fallback_delay_seconds=0,
    )
    result = asyncio.run(orchestrator._google_news(query, 0.2, 5))

    assert result == []
    assert observed == [
        (
            "Chile política gobierno Congreso noticias hoy",
            0.2,
            5,
        )
    ]


def test_provider_query_preserves_country_and_website_intent():
    from backend.search.resilient import WebOrchestrator

    query = "sitio comercial tecnología Chile"
    provider_query = WebOrchestrator._provider_query(query)

    assert "chile" in provider_query.casefold()
    assert "commercial" in provider_query.casefold()
    assert "technology" in provider_query.casefold()
    assert "website" in provider_query.casefold()
    assert provider_query.casefold() != "comercial technology"


def test_realtime_football_query_matches_english_and_spanish_publisher_terms():
    from backend.search.engine import rank_results
    from backend.search.resilient import WebOrchestrator

    query = "fútbol internacional resultados hoy"
    recovery = WebOrchestrator._recovery_query(query)
    assert recovery == "international football soccer results scores fixtures standings today"

    results = [
        {
            "title": "International soccer scores and results",
            "url": "https://www.espn.com/soccer/scores",
            "snippet": "Latest international football results, fixtures, standings and scores.",
        },
        {
            "title": "Resultados de fútbol internacional",
            "url": "https://www.ole.com.ar/futbol-internacional/resultados",
            "snippet": "Últimos resultados y marcadores de fútbol internacional.",
        },
        {
            "title": "Weather in Santiago",
            "url": "https://weather.example/santiago",
            "snippet": "Current temperature and weather forecast.",
        },
    ]
    ranked = rank_results(query, results, realtime=True)
    assert len(ranked) >= 2
    assert all(any(word in (item.get("title", "") + " " + item.get("snippet", "")).casefold()
                   for word in ("football", "fútbol", "soccer")) for item in ranked)


def test_chile_public_information_recovery_expands_official_domains():
    from backend.search.engine import rank_results
    from backend.search.resilient import WebOrchestrator

    query = "sitio gubernamental Chile información pública"
    recovery = WebOrchestrator._recovery_query(query)
    folded = recovery.casefold()

    assert "chileatiende" in folded
    assert "datos.gob.cl" in folded
    assert "gob.cl" in folded
    assert "cplt.cl" in folded

    candidates = [
        {
            "title": "ChileAtiende",
            "url": "https://www.chileatiende.gob.cl/",
            "snippet": "Servicios y trámites del Estado.",
        },
        {
            "title": "Datos abiertos",
            "url": "https://datos.gob.cl/",
            "snippet": "Catálogo de datos públicos.",
        },
        {
            "title": "Consejo para la Transparencia",
            "url": "https://www.cplt.cl/",
            "snippet": "Portal institucional y transparencia.",
        },
    ]
    ranked = rank_results(query, candidates, realtime=False)
    domains = {item.get("source_domain") for item in ranked}
    assert len(domains) >= 3



def test_chile_commercial_technology_recovery_preserves_country_and_topic():
    from backend.search.resilient import WebOrchestrator

    recovery = WebOrchestrator._recovery_query("sitio comercial tecnología Chile")
    folded = recovery.casefold()

    assert "chile" in folded
    assert "technology" in folded
    assert "companies" in folded


def test_commercial_technology_site_ranking_rejects_social_network_profiles():
    from backend.search.engine import rank_results

    query = "sitio comercial tecnología Chile"
    candidates = [
        {
            "title": "Empresa de tecnología en Chile",
            "url": "https://www.facebook.com/exampletech",
            "snippet": "Tecnología comercial en Chile",
        },
        {
            "title": "Empresa de tecnología en Chile",
            "url": "https://exampletech.cl/",
            "snippet": "Sitio comercial con soluciones de tecnología para empresas en Chile",
        },
    ]

    ranked = rank_results(query, candidates, realtime=False)

    assert ranked
    assert all("facebook.com" not in item["source_domain"] for item in ranked)

def test_wikipedia_asyncio_recovery_broadens_to_independent_python_sources():
    from backend.search.resilient import WebOrchestrator

    query = "Wikipedia asyncio Python"
    recovery = WebOrchestrator._recovery_query(query)

    assert recovery == "Python asyncio"
    assert recovery.casefold() != query.casefold()


def test_orchestrator_adds_independent_provider_when_domains_are_many_but_provider_is_single():
    from backend.search.resilient import WebOrchestrator

    query = "latest artificial intelligence research and technology news today"
    bing_results = [
        {
            "title": f"Artificial intelligence research technology news today {index}",
            "url": f"https://ai-source-{index}.example.com/article",
            "snippet": "Latest artificial intelligence research and technology news today.",
            "published_at": datetime.now(timezone.utc).isoformat(),
        }
        for index in range(5)
    ]
    mojeek_results = [
        {
            "title": "Artificial intelligence research technology news today independent",
            "url": "https://independent-ai.example.org/article",
            "snippet": "Latest artificial intelligence research and technology news today.",
            "published_at": datetime.now(timezone.utc).isoformat(),
        }
    ]
    mojeek_calls = {"count": 0}

    async def bing_provider(_query, _timeout, _limit):
        return bing_results

    async def empty_provider(_query, _timeout, _limit):
        return []

    async def mojeek_provider(_query, _timeout, _limit):
        mojeek_calls["count"] += 1
        return mojeek_results

    async def exercise():
        orchestrator = WebOrchestrator(
            max_results=8,
            provider_total_seconds=0.15,
            global_budget_seconds=0.7,
            fallback_delay_seconds=0,
        )
        for provider in tuple(orchestrator.providers):
            orchestrator.providers[provider] = empty_provider
        orchestrator.providers["bing"] = bing_provider
        orchestrator.providers["mojeek"] = mojeek_provider
        return await orchestrator.search(query, fresh=True)

    result = asyncio.run(exercise())
    assert result["ok"] is True, result
    assert mojeek_calls["count"] == 1
    assert result["verification"]["distinct_domains"] >= 3
    assert result["verification"]["distinct_providers"] >= 2
    assert {"bing", "mojeek"}.issubset(set(result["providers"]))


def test_wikipedia_asyncio_ranking_accepts_independent_async_io_sources():
    from backend.search.engine import rank_results

    query = "Wikipedia asyncio Python"
    candidates = [
        {
            "title": "asyncio — Asynchronous I/O — Python documentation",
            "url": "https://docs.python.org/3/library/asyncio.html",
            "snippet": "Python asyncio library for asynchronous I/O.",
        },
        {
            "title": "Async IO in Python: A Complete Walkthrough",
            "url": "https://realpython.com/async-io-python/",
            "snippet": "Learn asynchronous IO and Python concurrency.",
        },
        {
            "title": "Asyncio in Python",
            "url": "https://www.geeksforgeeks.org/python/asyncio-in-python/",
            "snippet": "Python asyncio tutorial and examples.",
        },
    ]

    ranked = rank_results(query, candidates, realtime=False)
    domains = {item.get("source_domain") for item in ranked}
    assert len(domains) >= 3
    assert "docs.python.org" in domains
    assert "realpython.com" in domains


def test_commercial_chile_site_intent_treats_commercial_as_shape_not_topic():
    from backend.search.engine import rank_results

    query = "sitio comercial tecnología Chile"
    candidates = [
        {
            "title": "Soluciones de tecnología para empresas",
            "url": "https://tecnologia-ejemplo.cl/",
            "snippet": "Software, nube y servicios tecnológicos para organizaciones.",
        },
        {
            "title": "Technology solutions",
            "url": "https://foreign-example.com/",
            "snippet": "Enterprise software and cloud services.",
        },
    ]

    ranked = rank_results(query, candidates, realtime=False)
    domains = {item.get("source_domain") for item in ranked}
    assert "tecnologia-ejemplo.cl" in domains
    assert "foreign-example.com" not in domains


def test_named_health_organization_allows_independent_topic_corroboration():
    from backend.search.engine import rank_results
    from backend.search.resilient import WebOrchestrator

    query = "World Health Organization dengue fact sheet"
    recovery = WebOrchestrator._recovery_query(query)
    assert "dengue" in recovery.casefold()
    assert "who" in recovery.casefold()
    assert "cdc" in recovery.casefold()
    assert "paho" in recovery.casefold()

    candidates = [
        {
            "title": "Dengue and severe dengue",
            "url": "https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue",
            "snippet": "World Health Organization fact sheet on dengue.",
        },
        {
            "title": "About Dengue",
            "url": "https://www.cdc.gov/dengue/about/index.html",
            "snippet": "Public health information about dengue infection and prevention.",
        },
        {
            "title": "Dengue",
            "url": "https://www.paho.org/en/topics/dengue",
            "snippet": "Regional public health information about dengue.",
        },
    ]
    ranked = rank_results(query, candidates, realtime=False)
    domains = {item.get("source_domain") for item in ranked}
    assert {"www.who.int", "www.cdc.gov", "www.paho.org"}.issubset(domains)



def test_chile_commercial_technology_search_uses_real_company_websites():
    from backend.search.resilient import WebOrchestrator

    calls = []
    company_results = {
        "sonda": {
            "title": "SONDA soluciones TI y tecnología digital",
            "url": "https://www.sonda.com/es",
            "snippet": "Servicios de tecnología, cloud, ciberseguridad y soluciones digitales para empresas.",
            "source_domain": "www.sonda.com",
        },
        "entel": {
            "title": "Soluciones tecnológicas para empresas Entel",
            "url": "https://www.entel.cl/corporaciones/sdwan",
            "snippet": "Solución tecnológica para empresas, conectividad segura y servicios digitales en Chile.",
            "source_domain": "www.entel.cl",
        },
        "wom": {
            "title": "WOM canales digitales e internet",
            "url": "https://www.wom.cl/",
            "snippet": "Servicios móviles, internet y canales digitales para clientes en Chile.",
            "source_domain": "www.wom.cl",
        },
        "movistar": {
            "title": "Movistar Empresas soluciones digitales y tecnología",
            "url": "https://ww2.movistar.cl/empresas/comunidad/soluciones-digitales-para-tu-negocio/",
            "snippet": "Soluciones tecnológicas, servicios digitales, cloud y conectividad para negocios en Chile.",
            "source_domain": "ww2.movistar.cl",
        },
    }
    press_results = [
        {
            "title": "Technology energy announcement in Chile",
            "url": "https://energy.einnews.com/article/technology-chile",
            "snippet": "Technology development and energy announcement in Chile.",
            "source_domain": "energy.einnews.com",
        },
        {
            "title": "Technology press release Chile",
            "url": "https://www.prnewswire.com/news-releases/technology-chile.html",
            "snippet": "Commercial technology announcement for Chile.",
            "source_domain": "www.prnewswire.com",
        },
    ]

    def make_provider(name):
        async def provider(query, _timeout, _limit):
            calls.append((name, query))
            for marker, item in company_results.items():
                if marker in query.casefold():
                    return [item]
            return press_results
        return provider

    async def exercise():
        async def no_mwmbl(_query, _timeout, _limit):
            return []

        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.1,
            global_budget_seconds=1.0,
            fallback_delay_seconds=0,
        )
        orchestrator.providers = {
            name: make_provider(name)
            for name in ("bing", "google", "google_news", "cl0q", "mojeek", "duckduckgo")
        }
        orchestrator.fallback_providers["yahoo"] = make_provider("yahoo")
        orchestrator.fallback_providers["mwmbl"] = no_mwmbl
        orchestrator.circuits = {
            name: orchestrator.circuits[name]
            for name in orchestrator.providers
        } | {"yahoo": orchestrator.circuits["yahoo"]}
        return await orchestrator.search("sitio comercial tecnología Chile", fresh=True)

    result = asyncio.run(exercise())
    domains = {str(item.get("url", "")).split("/")[2].removeprefix("www.") for item in result["results"]}
    assert result["ok"] is True, result
    assert len(domains) >= 3, result["results"]
    assert not any("prnewswire.com" in item.get("url", "") or "einnews.com" in item.get("url", "") for item in result["results"])
    assert any("sonda" in query.casefold() for _provider, query in calls)
    assert any("entel" in query.casefold() for _provider, query in calls)
    assert any("wom" in query.casefold() for _provider, query in calls)
    assert any("movistar" in query.casefold() for _provider, query in calls)
    assert not any(query.casefold().lstrip().startswith("site:") for _provider, query in calls)


def test_named_health_organization_search_keeps_who_dengue_fact_sheet():
    from backend.search.resilient import WebOrchestrator

    calls = []
    who = {
        "title": "Dengue and severe dengue",
        "url": "https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue",
        "snippet": "World Health Organization fact sheet on dengue.",
        "source_domain": "www.who.int",
    }
    cdc = {
        "title": "About Dengue",
        "url": "https://www.cdc.gov/dengue/about/index.html",
        "snippet": "Public health information about dengue infection and prevention.",
        "source_domain": "www.cdc.gov",
    }
    paho = {
        "title": "Dengue",
        "url": "https://www.paho.org/en/topics/dengue",
        "snippet": "Regional public health information about dengue.",
        "source_domain": "www.paho.org",
    }

    def provider_for(name):
        async def provider(query, _timeout, _limit):
            calls.append((name, query))
            if "site:who.int/news-room/fact-sheets/detail" in query:
                return [who]
            if "dengue" in query.casefold():
                return [cdc, paho]
            return []
        return provider

    async def exercise():
        async def no_mwmbl(_query, _timeout, _limit):
            return []

        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.1,
            global_budget_seconds=0.8,
            fallback_delay_seconds=0,
        )
        orchestrator.providers = {
            name: provider_for(name)
            for name in ("bing", "google", "google_news", "cl0q", "mojeek", "duckduckgo")
        }
        orchestrator.fallback_providers["yahoo"] = provider_for("yahoo")
        orchestrator.fallback_providers["mwmbl"] = no_mwmbl
        orchestrator.circuits = {
            name: orchestrator.circuits[name]
            for name in orchestrator.providers
        } | {"yahoo": orchestrator.circuits["yahoo"]}
        return await orchestrator.search("World Health Organization dengue fact sheet", fresh=True)

    result = asyncio.run(exercise())
    assert result["ok"] is True, result
    assert any("site:who.int/news-room/fact-sheets/detail" in query for _provider, query in calls)
    assert any(
        "who.int" in str(item.get("url", "")).casefold() and "dengue" in str(item.get("url", "")).casefold()
        for item in result["results"]
    ), result["results"]

def test_realtime_smartphone_provider_query_is_broad_and_rankable():
    from backend.search.engine import rank_results
    from backend.search.resilient import WebOrchestrator

    query = "producto tecnológico smartphone actual especificaciones"
    provider_query = WebOrchestrator._provider_query(query)
    assert "smartphone" in provider_query.casefold()
    assert "specifications" in provider_query.casefold()
    assert provider_query.casefold() != query.casefold()

    candidates = [
        {
            "title": "Phone specifications and comparison",
            "url": "https://www.gsmarena.com/compare.php3",
            "snippet": "Compare smartphone specifications, models and features.",
        },
        {
            "title": "Smartphone comparison",
            "url": "https://www.phonearena.com/phones/compare",
            "snippet": "Compare current phone specifications and models.",
        },
        {
            "title": "Phone reviews and specifications",
            "url": "https://www.notebookcheck.net/Smartphone-Reviews.127.0.html",
            "snippet": "Current smartphone reviews, specifications and comparisons.",
        },
    ]
    ranked = rank_results(query, candidates, realtime=True)
    assert len({item.get("source_domain") for item in ranked}) >= 3


def test_realtime_smartphone_anchor_ignores_product_shape_words():
    from backend.search.engine import _realtime_anchor_tokens

    assert _realtime_anchor_tokens(
        "producto tecnológico smartphone actual especificaciones"
    ) == {"smartphone"}

    branded = _realtime_anchor_tokens(
        "Samsung Galaxy smartphone actual especificaciones"
    )
    assert "smartphone" in branded
    assert "samsung" in branded
    assert "galaxy" in branded
    assert "specifications" not in branded


def test_chile_economic_recovery_preserves_topic_and_independent_sources():
    from backend.search.resilient import WebOrchestrator

    recovery = WebOrchestrator._recovery_query("noticias económicas Chile hoy")
    folded = recovery.casefold()

    assert "chile" in folded
    assert "econom" in folded
    assert "mercad" in folded
    assert "diario financiero" in folded
    assert "pulso" in folded


def test_python_asyncio_official_intent_launches_targeted_bing_queries():
    from backend.search.resilient import WebOrchestrator

    query = WebOrchestrator._provider_query("Python asyncio official documentation")
    assert "python" in query.casefold()
    assert "asyncio" in query.casefold()


def test_chile_economic_recovery_uses_real_source_oriented_terms():
    from backend.search.resilient import WebOrchestrator

    recovery = WebOrchestrator._recovery_query("noticias económicas Chile hoy").casefold()
    assert "diario financiero" in recovery
    assert "pulso" in recovery
    assert "banco central" in recovery


def test_chile_current_political_news_recovers_independent_domains() -> None:
    from backend.search.resilient import WebOrchestrator

    base_results = [
        {
            "title": "Política de Chile: el gobierno presenta medidas hoy",
            "url": "https://elpais.com/chile/politica/medidas.html",
            "snippet": "Noticias actuales de política y gobierno de Chile.",
        },
        {
            "title": "Gobierno de Chile informa cambios políticos hoy",
            "url": "https://www.gob.cl/noticias/cambios",
            "snippet": "Política pública, Congreso y gobierno de Chile hoy.",
        },
    ]
    source_results = {
        "biobiochile.cl": {
            "title": "Política Chile: gobierno y Congreso anuncia medidas",
            "url": "https://www.biobiochile.cl/noticias/nacional/chile/politica.shtml",
            "snippet": "Actualidad política del gobierno de Chile y el Congreso hoy.",
        },
        "emol.com": {
            "title": "Política en Chile: últimas noticias del gobierno",
            "url": "https://www.emol.com/noticias/Nacional/Politica.html",
            "snippet": "Noticias de política chilena, gobierno y Congreso de hoy.",
        },
        "cooperativa.cl": {
            "title": "Gobierno y política de Chile: cobertura actual",
            "url": "https://cooperativa.cl/noticias/pais/politica/",
            "snippet": "Actualidad política y noticias del gobierno de Chile.",
        },
        "latercera.com": {
            "title": "Chile hoy: noticias de política y gobierno",
            "url": "https://www.latercera.com/politica/",
            "snippet": "Noticias políticas actuales de Chile, gobierno y Congreso.",
        },
    }
    calls: list[tuple[str, str]] = []

    def provider_for(name: str):
        async def provider(query, _timeout, _limit):
            calls.append((name, query))
            lowered_query = query.casefold()
            for host, result in source_results.items():
                if f"site:{host}" in lowered_query:
                    return [result]
            return base_results
        return provider

    async def no_yahoo(_query, _timeout, _limit):
        return []

    async def exercise():
        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.15,
            global_budget_seconds=0.8,
            fallback_delay_seconds=0,
        )
        orchestrator.providers = {
            name: provider_for(name)
            for name in ("bing", "google", "google_news", "cl0q", "mojeek", "duckduckgo")
        }
        orchestrator.fallback_providers["yahoo"] = no_yahoo
        return await orchestrator.search(
            "política Chile hoy últimas noticias",
            fresh=True,
        )

    result = asyncio.run(exercise())
    result_domains = {
        str(item.get("source_domain") or urlparse(str(item.get("url") or "")).hostname or "").casefold()
        for item in result["results"]
    }
    assert result["ok"] is True, result
    assert len(result_domains - {""}) >= 3, result["results"]
    assert result["verification"]["distinct_domains"] >= 3
    assert any("site:" in query for _provider, query in calls)
    assert all(
        any(host in item.get("url", "") for host in ("elpais.com", "gob.cl", "biobiochile.cl", "emol.com", "cooperativa.cl", "latercera.com"))
        for item in result["results"]
    )


def test_chile_current_political_news_rejects_generic_landing_pages() -> None:
    from backend.search.engine import deduplicate, rank_results

    query = "política Chile hoy últimas noticias"
    candidates = [
        {
            "title": "Gobierno de Chile - Gob.cl",
            "url": "https://www.gob.cl/",
            "snippet": "",
            "provider": "bing",
        },
        {
            "title": "Gobierno Regional De Aysén - Gobierno Regional De Aysén",
            "url": "https://www.goreaysen.cl/",
            "snippet": "",
            "provider": "bing",
        },
        {
            "title": "Diputados presentan reforma política en Chile",
            "url": "https://www.biobiochile.cl/noticias/nacional/chile/politica/diputados-reforma.shtml",
            "snippet": "La Cámara discutirá el proyecto del gobierno durante la sesión de hoy en el Congreso nacional.",
            "provider": "bing",
            "published_at": datetime.now(timezone.utc).isoformat(),
        },
        {
            "title": "Oposición cuestiona nueva propuesta política del gobierno chileno",
            "url": "https://www.emol.com/noticias/Nacional/2026/10/14/oposicion-gobierno.shtml",
            "snippet": "La oposición criticó la medida presentada hoy y pidió explicaciones a los ministros del gobierno.",
            "provider": "google_news",
            "published_at": datetime.now(timezone.utc).isoformat(),
        },
        {
            "title": "Senadores debaten nueva ley política en Chile",
            "url": "https://cooperativa.cl/noticias/pais/politica/senadores-debaten-ley/2026-10-14/120000.html",
            "snippet": "La comisión debatió la iniciativa y los parlamentarios esperan una votación durante esta jornada.",
            "provider": "duckduckgo",
            "published_at": datetime.now(timezone.utc).isoformat(),
        },
    ]

    ranked = rank_results(query, candidates, realtime=True)
    selected = deduplicate(ranked, 5)
    domains = {
        str(item.get("source_domain") or "")
        for item in selected
    }

    assert len(domains) >= 3, selected
    assert all(item.get("url") not in {
        "https://www.gob.cl/",
        "https://www.goreaysen.cl/",
    } for item in selected)
    assert any("biobiochile.cl" in item.get("url", "") for item in selected)
    assert any("emol.com" in item.get("url", "") for item in selected)
    assert any("cooperativa.cl" in item.get("url", "") for item in selected)


def test_google_news_keeps_explicit_publisher_site_scope(monkeypatch) -> None:
    import backend.search.resilient as module
    from backend.search.resilient import WebOrchestrator

    seen: list[str] = []

    async def fake_google_news_search(query, _timeout, _limit):
        seen.append(query)
        return []

    monkeypatch.setattr(module, "_google_news_search", fake_google_news_search)
    orchestrator = WebOrchestrator(
        provider_total_seconds=0.1,
        global_budget_seconds=0.3,
        fallback_delay_seconds=0,
    )

    asyncio.run(
        orchestrator._google_news(
            "site:emol.com Chile política gobierno Congreso noticias hoy",
            0.1,
            5,
        )
    )

    assert seen == ["site:emol.com Chile política gobierno Congreso noticias hoy"]


def test_chile_commercial_technology_recovery_uses_broad_brand_queries():
    from backend.search.resilient import _commercial_technology_queries

    queries = _commercial_technology_queries()
    assert len(queries) >= 4
    assert all(not query.casefold().lstrip().startswith("site:") for _, query in queries)
    corpus = " ".join(query.casefold() for _, query in queries)
    assert all(brand in corpus for brand in ("sonda", "entel", "wom", "movistar"))
    from backend.search.resilient import _provider_family
    assert len(queries) == 6
    assert len({_provider_family(provider) for provider, _ in queries}) == 4



def test_search_web_propagates_non_fast_budget_to_orchestrator(monkeypatch):
    from tools import web_search

    seen = {}

    class FakeOrchestrator:
        async def search(self, query, *, fresh=False, budget_seconds=None):
            seen["query"] = query
            seen["fresh"] = fresh
            seen["budget_seconds"] = budget_seconds
            return {
                "ok": True,
                "results": [{
                    "title": "Example result",
                    "url": "https://example.com/article",
                    "snippet": "Relevant example result.",
                    "source_domain": "example.com",
                    "provider": "fake",
                }],
                "sources": [],
                "providers": ["fake"],
                "providers_attempted": ["fake"],
                "errors": [],
            }

    monkeypatch.setattr(
        "backend.search.resilient.get_web_orchestrator",
        lambda _limit: FakeOrchestrator(),
    )
    monkeypatch.setattr(
        "backend.search.resilient.WebOrchestrator",
        FakeOrchestrator,
    )

    result = asyncio.run(web_search.search_web(
        "current example topic",
        timeout_seconds=4.75,
        max_results=5,
        fresh=True,
    ))

    assert result["ok"] is True
    assert seen["fresh"] is True
    assert seen["budget_seconds"] == 4.75


def test_weather_specialist_fallback_keeps_web_candidates(monkeypatch):
    import backend.search.resilient as resilient
    import backend.weather as weather
    from tools import web_search

    class FakeOrchestrator:
        async def search(self, query, *, fresh=False, budget_seconds=None):
            return {
                "ok": False,
                "status": "INSUFFICIENT_PROVIDER_QUORUM",
                "results": [
                    {
                        "title": "Clima en Santiago",
                        "url": "https://weather.example/santiago",
                        "snippet": "Pronóstico y condiciones actuales en Santiago.",
                        "source_domain": "weather.example",
                        "provider": "duckduckgo",
                        "providers": ["duckduckgo"],
                    },
                    {
                        "title": "Pronóstico de Santiago",
                        "url": "https://forecast.example/santiago",
                        "snippet": "Temperatura y condiciones del tiempo.",
                        "source_domain": "forecast.example",
                        "provider": "duckduckgo",
                        "providers": ["duckduckgo"],
                    },
                ],
                "sources": [],
                "providers": ["duckduckgo"],
                "providers_attempted": ["duckduckgo"],
                "errors": ["INSUFFICIENT_PROVIDER_QUORUM"],
            }

    async def fake_weather(query, *, timeout_seconds):
        assert "Santiago" in query
        assert timeout_seconds == 4.0
        return {
            "provider": "Open-Meteo",
            "source_url": "https://api.open-meteo.com/v1/forecast?latitude=-33.45&longitude=-70.66",
            "location_name": "Santiago",
            "country": "Chile",
            "temperature_c": 22,
            "condition": "cielo despejado",
            "relative_humidity_pct": 45,
            "wind_speed_kmh": 6,
            "time": "2026-11-26T04:00",
            "timezone": "America/Santiago",
        }

    monkeypatch.setattr(resilient, "WebOrchestrator", FakeOrchestrator)
    monkeypatch.setattr(resilient, "get_web_orchestrator", lambda _limit: FakeOrchestrator())
    monkeypatch.setattr(weather, "fetch_named_location_weather", fake_weather)
    monkeypatch.setattr(weather, "is_weather_query", lambda _query: True)

    result = asyncio.run(
        web_search.search_web(
            "clima actual Santiago Chile",
            timeout_seconds=8.0,
            max_results=6,
            fresh=True,
        )
    )

    assert result["ok"] is True
    assert result["specialist_provider"] == "open_meteo"
    assert result["provider"] == "open_meteo"
    assert result["verification"]["level"] == "specialist-data-plus-web-context"
    assert result["verification"]["provider_quorum_met"] is False
    assert any(item["provider"] == "open_meteo" for item in result["results"])
    assert any(item["provider"] == "duckduckgo" for item in result["results"])
    assert len({item["source_domain"] for item in result["results"]}) >= 3


def test_known_reference_query_uses_general_web_search_fanout(monkeypatch):
    import backend.search.resilient as resilient
    from backend.search.resilient import WebOrchestrator
    from tools import web_search

    calls = []

    class FakeOrchestrator(WebOrchestrator):
        async def search(self, query, *, fresh=False, budget_seconds=None):
            calls.append(query)
            return {
                "ok": True,
                "status": "OK",
                "query": query,
                "realtime": False,
                "providers": ["bing", "google"],
                "provider": "bing",
                "winner_provider": "bing",
                "results": [
                    {
                        "title": "Asyncio general web result",
                        "url": "https://example.org/asyncio",
                        "snippet": "Independent general-web result for the requested topic.",
                        "source_domain": "example.org",
                    }
                ],
                "sources": [],
                "verification": {
                    "level": "multi-provider",
                    "distinct_domains": 1,
                    "distinct_providers": 2,
                    "relevant_results": 1,
                },
                "errors": [],
            }

    orchestrator = FakeOrchestrator(max_results=5)
    monkeypatch.setattr(
        resilient,
        "get_web_orchestrator",
        lambda _max_results: orchestrator,
    )

    result = asyncio.run(
        web_search.search_web(
            "python asyncio official documentation",
            timeout_seconds=2.0,
            max_results=5,
            fresh=True,
        )
    )

    assert calls == ["python asyncio official documentation"]
    assert result["providers"] == ["bing", "google"]
    assert result["results"][0]["url"] == "https://example.org/asyncio"
    assert result["fresh_request"] is True

def test_spanish_python_release_query_rejects_off_topic_debian_page():
    from backend.search.engine import is_realtime_query, rank_results

    query = (
        "Busca en Internet cuál es la versión estable más reciente de Python publicada oficialmente. "
        "Contrasta las páginas oficiales recuperadas y cita enlaces directos."
    )
    unrelated = {
        "title": "Debian -- Versiones de Debian",
        "url": "https://www.debian.org/releases/index.es.html",
        "snippet": "Versiones estables y documentación de Debian GNU/Linux.",
        "source_domain": "www.debian.org",
    }
    relevant = {
        "title": "Python Release Python 3.15.1",
        "url": "https://www.python.org/downloads/release/python-3151/",
        "snippet": "Python 3.15.1 is the latest stable release of Python.",
        "source_domain": "www.python.org",
    }

    assert is_realtime_query(query)
    assert rank_results(query, [unrelated], realtime=True) == []
    ranked = rank_results(query, [unrelated, relevant], realtime=True)
    assert [item["url"] for item in ranked] == [relevant["url"]]


def test_search_provider_concurrency_limit_is_bounded(monkeypatch):
    from backend.search.resilient import _bounded_env_float

    monkeypatch.setenv("WEB_SEARCH_MAX_CONCURRENT_PROVIDER_CALLS", "8")
    assert _bounded_env_float(
        "WEB_SEARCH_MAX_CONCURRENT_PROVIDER_CALLS", 8.0, 4.0, 12.0
    ) == 8.0

    monkeypatch.setenv("WEB_SEARCH_MAX_CONCURRENT_PROVIDER_CALLS", "100")
    assert _bounded_env_float(
        "WEB_SEARCH_MAX_CONCURRENT_PROVIDER_CALLS", 8.0, 4.0, 12.0
    ) == 12.0

    monkeypatch.setenv("WEB_SEARCH_MAX_CONCURRENT_PROVIDER_CALLS", "invalid")
    assert _bounded_env_float(
        "WEB_SEARCH_MAX_CONCURRENT_PROVIDER_CALLS", 8.0, 4.0, 12.0
    ) == 8.0


def test_recent_news_publisher_queries_preserve_original_topic(monkeypatch):
    import asyncio
    import tools.web_search as module

    seen = []

    async def no_results(*_args, **_kwargs):
        return []

    async def capture_bing(query, _timeout, _limit):
        seen.append(query)
        return []

    monkeypatch.setattr(module, "_publisher_rss_search", no_results)
    monkeypatch.setattr(module, "_publisher_html_search", no_results)
    monkeypatch.setattr(module, "_google_news_top_stories_search", no_results)
    monkeypatch.setattr(module, "_google_news_search", no_results)
    monkeypatch.setattr(module, "_mwmbl_search", no_results)
    monkeypatch.setattr(module, "_bing_recent_news_search", capture_bing)

    asyncio.run(module.search_recent_news_candidates(
        "política Chile hoy últimas noticias",
        timeout_seconds=2.0,
        max_results=8,
    ))

    targeted = [query for query in seen if "site:" in query]
    assert len(targeted) == 5
    assert all("política" in query for query in targeted)
    assert any("site:biobiochile.cl" in query for query in targeted)
    assert any("site:cooperativa.cl" in query for query in targeted)


def test_search_orchestrator_caps_active_provider_calls(monkeypatch):
    import asyncio
    from backend.search.resilient import WebOrchestrator

    monkeypatch.setenv("WEB_SEARCH_MAX_CONCURRENT_PROVIDER_CALLS", "4")
    orchestrator = WebOrchestrator(
        max_results=5,
        provider_total_seconds=0.5,
        global_budget_seconds=1.5,
        fallback_delay_seconds=0,
    )
    active = 0
    peak = 0

    async def provider(query, _timeout, _limit):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        try:
            await asyncio.sleep(0.04)
            return [{
                "title": "Chile noticias hoy: reporte de actualidad",
                "url": f"https://{query.replace(' ', '-')}.example/noticia",
                "snippet": "Noticias de Chile hoy con información reciente y actualidad.",
                "published_at": "2026-11-28T00:00:00Z",
            }]
        finally:
            active -= 1

    orchestrator.providers = {
        f"index{index}": provider for index in range(12)
    }
    result = asyncio.run(orchestrator.search(
        "noticias Chile hoy",
        fresh=True,
        budget_seconds=1.5,
    ))

    assert peak <= 4
    assert result["providers_attempted"]


def test_bounded_async_client_caps_global_outbound_concurrency():
    import asyncio
    from tools.web_search import _BoundedAsyncClient

    class FakeClient:
        def __init__(self):
            self.active = 0
            self.peak = 0

        async def request(self, method, url, **kwargs):
            self.active += 1
            self.peak = max(self.peak, self.active)
            try:
                await asyncio.sleep(0.01)
                return {"method": method, "url": url}
            finally:
                self.active -= 1

        async def aclose(self):
            return None

    async def run():
        raw = FakeClient()
        client = _BoundedAsyncClient(raw, asyncio.Semaphore(3))
        await asyncio.gather(*(
            client.get(f"https://example-{index}.test")
            for index in range(20)
        ))
        return raw.peak

    assert asyncio.run(run()) <= 3



def test_publisher_rss_search_starts_all_feeds_in_one_recovery_wave(monkeypatch):
    import asyncio
    import tools.web_search as module

    active = 0
    peak = 0

    class FakeResponse:
        status_code = 200

        def __init__(self, domain):
            self.text = (
                "<rss><channel><item>"
                f"<title>Política de Chile hoy en {domain}</title>"
                f"<link>https://{domain}/noticias/politica-chile</link>"
                f"<description>Información política actual de Chile publicada por {domain}. "
                "Detalles de gobierno y actualidad nacional.</description>"
                "<pubDate>Sat, 28 Nov 2026 07:00:00 GMT</pubDate>"
                "</item></channel></rss>"
            )
            self.content = self.text.encode()

    class FakeClient:
        async def get(self, url, **_kwargs):
            nonlocal active, peak
            domain = next(
                domain for domain, feed_url in module.PUBLISHER_NEWS_RSS_FEEDS
                if feed_url == url
            )
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.02)
            active -= 1
            return FakeResponse(domain)

    async def fake_client():
        return FakeClient()

    monkeypatch.setattr(module, "_search_http_client", fake_client)
    results = asyncio.run(
        module._publisher_rss_search(
            "política Chile hoy",
            timeout_seconds=2.5,
            max_results=12,
        )
    )

    expected_domains = {domain for domain, _url in module.PUBLISHER_NEWS_RSS_FEEDS}
    assert peak == len(expected_domains)
    assert {item["source_domain"] for item in results} == expected_domains


def test_chile_political_recovery_skips_unregistered_provider_adapters():
    from backend.search.resilient import WebOrchestrator

    async def empty_provider(_query, _timeout, _limit):
        return []

    async def exercise():
        orchestrator = WebOrchestrator(
            max_results=5,
            provider_total_seconds=0.1,
            global_budget_seconds=0.5,
            fallback_delay_seconds=0,
        )
        orchestrator.providers = {
            "bing": empty_provider,
            "google": empty_provider,
            "cl0q": empty_provider,
            "duckduckgo": empty_provider,
        }
        orchestrator.fallback_providers = {}
        return await orchestrator.search(
            "política Chile hoy últimas noticias",
            fresh=True,
        )

    result = asyncio.run(exercise())
    assert not any(
        "SEARCH_PROVIDER_NOT_REGISTERED" in str(error)
        for error in result.get("errors", [])
    )



def test_locality_recovery_query_keeps_the_named_commune_and_news_context():
    from backend.search.resilient import WebOrchestrator

    assert WebOrchestrator._recovery_query(
        "situación actual de la comuna de Las Condes en Chile"
    ) == "Las Condes Chile noticias hoy municipalidad comuna"



def test_recent_news_recovery_includes_enabled_mojeek_as_independent_undated_source(monkeypatch):
    import asyncio
    import tools.web_search as module

    async def empty(*_args, **_kwargs):
        return []

    async def mojeek(_query, _timeout, _limit):
        return [{
            "title": "Gobierno de Chile anuncia medidas políticas",
            "url": "https://example.com/nacional/politica/gobierno-chile",
            "snippet": "Información política nacional de Chile.",
        }]

    async def no_corroboration(*_args, **_kwargs):
        return None

    monkeypatch.setenv("WEB_SEARCH_MOJEEK_ENABLED", "true")
    monkeypatch.setattr(module, "_publisher_rss_search", empty)
    monkeypatch.setattr(module, "_publisher_html_search", empty)
    monkeypatch.setattr(module, "_google_news_top_stories_search", empty)
    monkeypatch.setattr(module, "_mwmbl_search", empty)
    monkeypatch.setattr(module, "_google_news_search", empty)
    monkeypatch.setattr(module, "_bing_recent_news_search", empty)
    monkeypatch.setattr(module, "_mojeek_search", mojeek)
    monkeypatch.setattr(module, "_corroborate_google_news_candidates_with_indexes", no_corroboration)

    results = asyncio.run(
        module.search_recent_news_candidates(
            "política Chile hoy",
            timeout_seconds=1.0,
            max_results=6,
        )
    )

    assert any(item.get("provider") == "mojeek" for item in results)


def test_chile_political_realtime_search_rejects_foreign_section_story() -> None:
    from backend.search.engine import rank_results

    query = "política Chile hoy últimas noticias"
    foreign_story = {
        "title": "La participación electoral roza el 46% en España",
        "url": "https://www.biobiochile.cl/noticias/internacional/europa/2026/11/29/elecciones.shtml",
        "snippet": "Elecciones generales en España y participación de votantes.",
        "source_domain": "biobiochile.cl",
    }

    assert rank_results(query, [foreign_story], realtime=True) == []


def test_search_web_preserves_original_strict_news_intent_for_orchestrator(monkeypatch):
    from tools import web_search

    seen = {}

    class FakeOrchestrator:
        async def search(self, query, *, fresh=False, budget_seconds=None):
            seen["query"] = query
            seen["fresh"] = fresh
            return {
                "ok": False,
                "status": "INSUFFICIENT_PROVIDER_QUORUM",
                "results": [],
                "sources": [],
                "providers": [],
                "providers_attempted": [],
                "errors": [],
            }

    monkeypatch.setattr(
        "backend.search.resilient.get_web_orchestrator",
        lambda _limit: FakeOrchestrator(),
    )
    monkeypatch.setattr(
        "backend.search.resilient.WebOrchestrator",
        FakeOrchestrator,
    )

    query = "política Chile hoy últimas noticias"
    result = asyncio.run(web_search.search_web(query, fresh=True))

    assert result["ok"] is False
    assert seen["query"] == query
    assert seen["fresh"] is True

