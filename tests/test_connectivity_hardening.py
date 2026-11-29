from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")



def test_vercel_health_endpoints_are_uncached_and_global_gate_checks_vercel_sha() -> None:
    main = read("backend/main.py")
    helper = main.split("def _set_no_cache_headers(", 1)[1].split('@app.get("/health")', 1)[0]
    health = main.split('@app.get("/health")', 1)[1].split('@app.get("/ready")', 1)[0]
    ready = main.split('@app.get("/ready")', 1)[1].split('@app.get("/v1/', 1)[0]
    assert 'Cache-Control' in helper and 'no-store, no-cache' in helper
    assert 'CDN-Cache-Control' in helper and 'Vercel-CDN-Cache-Control' in helper
    assert 'async def health(response: Response)' in health
    assert '_set_no_cache_headers(response)' in health
    assert '_set_no_cache_headers(response)' in ready

    workflow = read(".github/workflows/deep33-global-gate.yml")
    assert "DEEP33_BASE_URL: https://deep33-backend.vercel.app" in workflow
    assert "Wait for exact main SHA on canonical Vercel" in workflow
    assert "/health?cache_bust=$cache_bust" in workflow
    assert "VERCEL_EXACT_SHA_PASS" in workflow
    assert "VERCEL_EXACT_SHA_FAIL" in workflow
    assert "RENDER_EXACT_SHA" not in workflow

    search = read("tools/web_search.py")
    mwmbl = search.split("async def _mwmbl_search(", 1)[1].split(
        "async def _duckduckgo_search", 1
    )[0]
    assert "connect=min(2.5, bounded)" in search
    assert "read=min(3.5, bounded)" in search
    assert search.count("min(float(timeout_seconds), 3.5)") >= 6
    assert search.count("min(3.5, max(0.8, float(timeout_seconds)))") == 4
    assert "timeout=_http_timeout(min(float(timeout_seconds), 3.5))" in mwmbl


def test_android_transport_is_https_and_deadline_bounded() -> None:
    source = read("android/app/src/main/java/cl/caggrometal/deep33/Deep33Api.kt")
    assert 'connection.instanceFollowRedirects = false' in source
    assert 'connection.setRequestProperty("Accept-Encoding", "identity")' in source
    assert 'connection.setRequestProperty("Cache-Control", "no-cache")' in source
    assert '.coerceAtLeast(3_000L)' not in source
    assert 'if (remainingMs <= 250L) break' in source
    assert 'private fun validateEndpoint(' in source
    assert 'scheme != "https"' in source
    assert 'uri.userInfo != null' in source
    assert 'uri.query != null' in source
    assert 'uri.fragment != null' in source
    assert 'allowIsolatedTestEndpoint' in source
    assert 'BuildConfig.DEBUG' in source
    assert 'host.endsWith(".invalid")' in source
    assert 'responseContentType.contains("json", ignoreCase = true)' in source


def test_android_manifest_forbids_cleartext_and_keeps_recovery_service_alive() -> None:
    source = read("android/app/src/main/AndroidManifest.xml")
    assert '<uses-permission android:name="android.permission.INTERNET" />' in source
    assert '<uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />' in source
    assert '<uses-permission android:name="android.permission.WAKE_LOCK" />' in source
    assert 'android:usesCleartextTraffic="false"' in source
    assert 'android:stopWithTask="false"' in source
    assert 'android:exported="false"' in source


def test_android_endpoint_contract_is_immutable_with_vercel_primary_and_render_failover() -> None:
    source = read("android/app/build.gradle.kts")
    api_source = read("android/app/src/main/java/cl/caggrometal/deep33/Deep33Api.kt")
    package_workflow = read(".github/workflows/android-package.yml")
    android_e2e_script = read("android/deep33-real-connectivity-e2e.sh")
    primary = '"https://deep33-backend.vercel.app"'
    secondary = '"https://deep33-backup.onrender.com"'
    tertiary = '"https://deep33-api.onrender.com"'
    assert primary in source
    assert secondary in source
    assert tertiary in source
    assert source.index(primary) < source.index(secondary) < source.index(tertiary)
    assert '"https://deep33-backend.onrender.com"' not in source
    assert 'immutable by build environment' in source
    assert 'rejected overrides' in source
    assert 'canonicalEndpoints.distinct().size == canonicalEndpoints.size' in source
    assert '/functions/v1/deep33-proxy' not in source
    assert '/functions/v1/deep33-tertiary' not in source
    assert 'railway.app' not in source.lower()
    assert 'http://' not in source
    assert 'BuildConfig.DEEP33_PRIMARY_URL' in api_source
    assert 'BuildConfig.DEEP33_SECONDARY_URL' in api_source
    assert 'BuildConfig.DEEP33_TERTIARY_URL' in api_source
    assert 'x-vercel-protection-bypass' not in api_source
    assert ': "${DEEP33_PRIMARY_URL:=https://deep33-backend.vercel.app}"' in android_e2e_script
    assert ': "${DEEP33_SECONDARY_URL:=https://deep33-backup.onrender.com}"' in android_e2e_script
    assert ': "${DEEP33_TERTIARY_URL:=https://deep33-api.onrender.com}"' in android_e2e_script
    assert 'VERCEL PRIMARY AND RENDER FAILOVER PREFLIGHT' in android_e2e_script
    assert 'DEEP33_PRIMARY_URL: https://deep33-backend.vercel.app' in package_workflow
    assert 'DEEP33_SECONDARY_URL: https://deep33-backup.onrender.com' in package_workflow
    assert 'DEEP33_TERTIARY_URL: https://deep33-api.onrender.com' in package_workflow
    assert 'Verify DEEP33 Vercel backend' in package_workflow
    assert 'DEEP33_VERCEL_GATE_PASS' in package_workflow
    assert 'android/**' in package_workflow
    assert 'pull_request:' in package_workflow
    assert 'push:' in package_workflow
    assert 'DEEP33-vercel-primary-debug-apk' in package_workflow
    assert 'Require certified production-pass' not in package_workflow


def test_backend_provider_and_memory_clients_are_redirect_strict() -> None:
    gateway = read("backend/gateway.py")
    memory = read("backend/memory.py")
    main = read("backend/main.py")
    assert 'follow_redirects=False' in gateway
    assert 'follow_redirects=False' in memory
    assert 'follow_redirects=False' in main
    assert '_provider_url_is_secure' in gateway
    assert 'from urllib.parse import urlsplit' in gateway
    assert 'parsed.username is not None' in gateway
    assert 'from urllib.parse import urlsplit' in memory
    assert 'parsed.password is not None' in memory
    assert 'NETWORK_CHECK_URL = os.getenv("NETWORK_CHECK_URL", "https://www.google.com/generate_204")' in main


def test_edge_upstream_is_https_only_and_redirect_strict() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        assert 'const UPSTREAM = RAW_UPSTREAM === "https://deep33-backend.onrender.com" &&' in source
        assert 'isSecureHttpsUrl(RAW_UPSTREAM)' in source
        assert 'url.port === "" || url.port === "443"' in source
        assert 'redirect: "error"' in source
        assert 'AbortSignal.timeout(EDGE_INTERNAL_FETCH_TIMEOUT_MS)' in source
        assert 'function isSecureHttpsUrl' in source
        assert '!url.username' in source
        assert '!url.password' in source
        assert '!url.search' in source
        assert '!url.hash' in source
        assert 'isSecureHttpsUrl(EDGE_AI_URL)' in source
        assert '!isSecureHttpsUrl(url)' in source
        assert '!isSecureHttpsUrl(MEMORY_FUNCTION_URL)' in source
        assert '!isSecureHttpsUrl(HYBRID_FUNCTION_URL)' in source
        assert 'const UPSTREAM = RAW_UPSTREAM === "https://deep33-backend.onrender.com" &&' in source
        assert ".onrender.com" in source.lower()
        assert ".railway.app" not in source.lower()
        assert "replit.app" not in source.lower()


def test_android_transport_workflows_keep_vercel_primary_and_render_failover() -> None:
    primary = "https://deep33-backend.vercel.app"
    secondary = "https://deep33-backup.onrender.com"
    tertiary = "https://deep33-api.onrender.com"
    android_package_paths = [
        ".github/workflows/android-debug-apk.yml",
        ".github/workflows/android-fast-apk.yml",
        ".github/workflows/android-package.yml",
    ]
    for path in android_package_paths:
        source = read(path)
        urls = set(re.findall(r'https://[^\s$"]+', source))
        assert primary in urls, path
        assert {secondary, tertiary}.issubset(urls), path
        assert "http://" not in source
        assert "c-33.blitz.cloud" not in source.lower()

    ci_workflow = read(".github/workflows/ci.yml")
    assert "PRIMARY_URL: https://deep33-backend.vercel.app" in ci_workflow
    assert ci_workflow.count("DEEP33_PRIMARY_URL: https://deep33-backend.vercel.app") >= 3
    assert secondary in ci_workflow and tertiary in ci_workflow
    assert "ANDROID_E2E_VERCEL_PRIMARY=$DEEP33_PRIMARY_URL" in ci_workflow
    assert "canonical Render cluster" not in ci_workflow

    production_e2e = read(".github/workflows/production-e2e.yml")
    assert "https://deep33-backend.onrender.com" in production_e2e
    assert "https://deep33-backup.onrender.com" in production_e2e
    assert "https://deep33-api.onrender.com" in production_e2e
    assert "RAILWAY_BASE_URL" not in production_e2e
    assert "railway.app" not in production_e2e.lower()
    assert "vercel.app" not in production_e2e.lower()
    assert "http://" not in production_e2e
    assert "c-33.blitz.cloud" not in production_e2e.lower()

def test_release_gate_dispatches_certified_apk_workflows() -> None:
    source = read(".github/workflows/ci.yml")
    assert "actions: write" in source
    assert "gh workflow run android-debug-apk.yml --ref production-pass" in source
    assert "gh workflow run android-fast-apk.yml --ref production-pass" in source
    assert "gh workflow run android-package.yml --ref production-pass" in source


def test_apk_workflows_require_certified_production_pass() -> None:
    for path in (
        ".github/workflows/android-fast-apk.yml",
        ".github/workflows/android-debug-apk.yml",
    ):
        source = read(path)
        assert "workflow_dispatch:" in source
        assert 'push:\n    tags: [production-pass]' in source
        assert "push:\n    branches: [main]" not in source
        assert "Require certified production-pass" in source
        assert "APK_CERTIFICATION_GATE_PASS" in source
        assert "DEEP33_PRIMARY_URL" in source

    package = read(".github/workflows/android-package.yml")
    assert '- "production-pass"' in package



def test_edge_connectivity_audit_scopes_internal_memory_probe_to_authenticated_user() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        assert "async function probeMemory(sessionId: string, memoryProfileId?: string)" in source
        assert 'memoryCall("context", sessionId, ownerScope)' in source
        assert "probeMemory(auditSession, memoryProfileId)" in source


def test_edge_realtime_search_does_not_require_generic_geography_words_in_every_result() -> None:
    source = read("supabase/functions/deep33-proxy/index.ts")
    assert "function edgeFilterSearchResults(" in source
    assert '"comuna","comunas","municipio","municipios","municipalidad","municipalidades"' in source
    assert 'tokens.delete("chile")' in source
    assert '"noticias recientes en Chile"' in source


def test_edge_connectivity_audit_reports_internet_dns_and_search_separately() -> None:
    source = read("supabase/functions/deep33-proxy/index.ts")
    assert "async function probeInternetConnectivity()" in source
    assert 'async function auditSearch(sessionId: string, userAuthorization = "")' in source
    assert "edgeSearch(candidates[index], sessionId, userAuthorization, false, false)" in source
    assert "edgeSearch(candidates[index], sessionId, userAuthorization, true, false)" in source
    assert "sufficientSearchCoverage" in source
    assert 'const safeSearch = auditSearch(auditSession, req.headers.get("authorization") || "");' in source
    assert 'INTERNET: internetOk ? "PASS" : "FAIL"' in source
    assert 'DNS: dnsOk ? "PASS" : "FAIL"' in source
    assert 'SEARCH: searchOk ? "PASS" : "FAIL"' in source
    assert "audit_attempts" in source


def test_edge_render_backend_receives_the_authenticated_bearer() -> None:
    source = read("supabase/functions/deep33-proxy/index.ts")
    assert 'idempotencyContext,\n            req.headers.get("authorization") || "",\n          );' in source
    assert 'provider.requires_auth && authorization ? { "Authorization": authorization }' in source
    assert 'function isInternalBackendProvider(provider: EdgeAIProvider): boolean' in source
    assert 'EDGE_AI_UPSTREAM_URLS.some((base) =>' in source
    assert 'const internalBackendFallback = isInternalBackendProvider(provider);' in source
    assert 'const authorization = internalBackendFallback && userAuthorization.startsWith("Bearer ")' in source


def test_render_backend_fallback_synthesizes_session_for_internal_diagnostics() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        headers = source.split("function providerRequestHeaders(", 1)[1].split(
            "\\nconst PROVIDER_POLICY_BLOCK_PATTERNS", 1
        )[0]
        assert "const fallbackSessionId = internalBackendFallback && !sessionId" in headers
        assert '"X-DEEP33-Session-Id": fallbackSessionId' in headers
        assert '"X-DEEP33-Session-Id": sessionId' in headers


def test_realtime_news_rejects_results_without_recent_publication_dates() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        assert "const newsFreshEnough = !currentNews || hasRecentPublication(publishedAt, 7) ||" in source
        assert "(googleNewsStory && publicationDateUnknown)" in source
        assert "googleNewsStory || publicationDateUnknown" not in source


def test_realtime_edge_search_filters_static_wikipedia_and_uses_actual_providers() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        assert 'host.endsWith(".wikipedia.org")' in source
        assert "edgeFilterSearchResults" in source
        assert "edgeProvidersForResults" in source
        assert "provider: item.value.name" in source
        assert "function rssText(itemXml: string, tag: string)" in source
        assert "function hasRecentPublication(value: unknown, maxAgeDays = 7)" in source
        assert 'path.startsWith("/rss/articles/")' in source
        assert "genericLandingPage" in source
        if path.endswith("deep33-proxy/index.ts"):
            assert 'results: finalResults.map(({ provider: _provider, domain: _domain, ...result }) => ({ ...result, provider: _provider }))' in source


def test_secondary_edge_idempotency_is_scoped_to_authenticated_owner() -> None:
    source = read("supabase/functions/deep33-tertiary/index.ts")
    assert "memory_profile_id: context.memoryProfileId" in source
    assert "owner_user_id: context.memoryProfileId" in source
    assert "memoryProfileId: string;" in source
    idempotency_calls = re.findall(
        r"buildEdgeIdempotencyContext\(([\s\S]*?)\n\s*\);",
        source,
    )
    assert len(idempotency_calls) == 4  # Builder declaration plus three calls.
    assert sum(
        bool(re.search(r"\bsessionId,\s+memoryProfileId,\s+idempotencyKey,", call))
        for call in idempotency_calls
    ) == 3


def test_production_e2e_requires_relevant_live_search_results() -> None:
    source = read(".github/workflows/production-e2e.yml")
    assert '.status=="PASS"' in source
    assert '.edge=="PASS"' in source
    assert '.internet=="PASS"' in source
    assert '.upstream.ready==true' in source
    assert '.search.ok==true' in source
    assert '(.search.results|length)>=1' in source
    assert '.checks.INTERNET=="PASS"' not in source
    assert '.search.verification.relevant_results' not in source


def test_secondary_memory_calls_send_internal_token() -> None:
    source = read("supabase/functions/deep33-tertiary/index.ts")
    memory_call = source.split("async function memoryCall(", 1)[1].split(
        "\nasync function hybridCall(", 1
    )[0]
    assert '"x-deep33-internal-token": SUPABASE_SECRET_KEY' in memory_call
    assert 'Authorization: "Bearer " + SUPABASE_SECRET_KEY' in memory_call

def test_production_e2e_retries_transient_real_inference_failures() -> None:
    source = read(".github/workflows/production-e2e.yml")
    assert "for attempt in $(seq 1 4); do" in source
    assert 'DEEP33_REAL_INFERENCE_NOT_READY attempt=$attempt http=$status' in source
    assert 'DEEP33_REAL_INFERENCE_PASS' in source
    assert 'X-Idempotency-Key: prod-${GITHUB_RUN_ID}-${attempt}' in source

def test_ci_recovery_and_release_gates_report_failures_instead_of_skipping() -> None:
    source = read(".github/workflows/ci.yml")
    recovery = source.split("  recovery_gate:", 1)[1].split("  release_gate:", 1)[0]
    release = source.split("  release_gate:", 1)[1]
    assert "needs: [android_e2e, android_validation, change_scope]" in recovery
    assert "always()" in recovery
    assert "needs.android_validation.result == 'success'" in recovery
    assert (
        "needs: [change_scope, backend_unit, production_realtime_search, "
        "android_validation, performance_gate, "
        "android_feature_instrumentation, production_gate, android_e2e, recovery_gate]"
    ) in release
    assert "always() && github.event_name == 'push' && github.ref == 'refs/heads/main'" in release
    assert "DEEP33_RELEASE_BLOCKED" in release
    assert "vercel_realtime_search:\n    if: false" in source
    assert "needs.vercel_realtime_search.result" not in release
    android_e2e = source.split("  android_e2e:", 1)[1].split("  recovery_gate:", 1)[0]
    assert "DEEP33_PRIMARY_URL: https://deep33-backend.vercel.app" in android_e2e
    assert "DEEP33_SECONDARY_URL: https://deep33-backup.onrender.com" in android_e2e
    assert "DEEP33_TERTIARY_URL: https://deep33-api.onrender.com" in android_e2e
    assert "ANDROID_E2E_VERCEL_PRIMARY=$DEEP33_PRIMARY_URL" in android_e2e
    assert "vercel" in android_e2e.lower()
    assert "deep33-backend.onrender.com" not in android_e2e
    for gate in (
        "CHANGE_SCOPE", "BACKEND_UNIT", "REALTIME_SEARCH", 
        "ANDROID_VALIDATION", "PERFORMANCE_GATE", "ANDROID_FEATURE",
        "PRODUCTION_GATE", "ANDROID_E2E", "RECOVERY_GATE",
    ):
        assert f"DEEP33_{gate}_RESULT" in release
    assert '"success success success success success success success success success"' in release

def test_secondary_edge_has_authenticated_render_ai_fallback() -> None:
    source = read("supabase/functions/deep33-tertiary/index.ts")
    internal = source.split("function addInternalInferenceBackends(", 1)[1].split(
        "\nconst FREE_INFERENCE_REQUEST_TIMEOUT_MS", 1
    )[0]
    providers = source.split("function edgeProviders()", 1)[1].split(
        "\nfunction edgeAIConfigured()", 1
    )[0]
    assert '"render-backend-primary"' in internal
    assert '"https://deep33-backend.onrender.com"' in source
    assert ".onrender.com" in source
    assert ".railway.app" not in source
    assert "replit.app" not in source
    assert 'const url = base + "/v1/ai/generate";' in internal
    assert 'requires_auth: true' in internal
    assert 'addInternalInferenceBackends(providers);' in providers
    assert 'const internalBackendFallback = isInternalBackendProvider(provider);' in source

def test_android_edge_requests_include_publishable_key_and_bearer_auth() -> None:
    source = read("android/app/src/main/java/cl/caggrometal/deep33/Deep33Api.kt")
    assert source.count(
        'connection.setRequestProperty("apikey", BuildConfig.DEEP33_SUPABASE_PUBLISHABLE_KEY)'
    ) == 2
    assert source.count(
        '?.let { connection.setRequestProperty("Authorization", "Bearer " + it) }'
    ) == 2

def test_secondary_edge_render_fallback_supports_streaming() -> None:
    source = read("supabase/functions/deep33-tertiary/index.ts")
    internal = source.split("function addInternalInferenceBackends(", 1)[1].split(
        "\nconst FREE_INFERENCE_REQUEST_TIMEOUT_MS", 1
    )[0]
    assert "stream_url?: string" in source
    assert 'const streamUrl = base + "/v1/chat/stream";' in internal
    assert 'stream_url: streamUrl' in internal
    assert 'fetch(provider.stream_url || provider.url, {' in source
    assert 'const stream_url = String(value.stream_url || url).trim();' in source
    assert 'if (!isSecureHttpsUrl(url) || !isSecureHttpsUrl(stream_url)' in source

def test_edge_render_fallback_forwards_session_and_idempotency_headers() -> None:
    primary = read("supabase/functions/deep33-proxy/index.ts")
    secondary = read("supabase/functions/deep33-tertiary/index.ts")
    for source in (primary, secondary):
        assert '"X-DEEP33-Session-Id": sessionId' in source
        assert '"X-Idempotency-Key": idempotencyKey' in source
        assert '"X-DEEP33-Skip-Web-Tools": "true"' in source
    assert 'leaseContext?.sessionId || sessionId' in secondary
    assert 'idempotencyContext?.sessionId || fallbackSessionId || ""' in secondary
    assert 'fallbackSessionId = ""' in secondary
    assert 'leaseContext?.sessionId || ""' in primary
    assert 'leaseContext?.idempotencyKey || ""' in primary
    assert 'requestId + "-stream-fallback"' in primary

def test_primary_edge_diagnostics_forward_session_to_render_fallback() -> None:
    source = read("supabase/functions/deep33-proxy/index.ts")
    signature = source.split("async function callEdgeAI(", 1)[1].split(
        "): Promise<{ body:", 1
    )[0]
    assert 'sessionId = ""' in signature
    assert "leaseContext?.sessionId || sessionId || \"\"" in source
    assert source.count('req.headers.get("x-deep33-session-id") || ""') >= 1
    assert "sessionId," in source


def test_country_scoped_news_search_rejects_unrelated_google_news_stories() -> None:
    primary = read("supabase/functions/deep33-proxy/index.ts")
    secondary = read("supabase/functions/deep33-tertiary/index.ts")
    # Primary preserves the RSS publisher host, allowing Chilean Google News
    # wrappers only when their publisher provenance confirms a .cl source.
    assert 'const publisherHost = String(item.source_domain || "")' in primary
    assert 'host.endsWith(".cl") || publisherHost.endsWith(".cl")' in primary
    # Tertiary keeps its independent existing country filter.
    assert (
        'if (googleNewsStory) return !countryIntent || '
        r'/\bchile\b|chilean|\blas\s+condes\b|\bsantiago\b/i.test(evidence) '
        '|| host.endsWith(".cl");'
    ) in secondary


def test_diagnostic_probe_trims_provider_whitespace_and_recovery_retries() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        assert source.count('const ok = text.trim().length > 0;') == 2
        assert 'const ok = text === "DEEP33_DIAGNOSTIC_OK";' not in source

    source = read(".github/workflows/ci.yml")
    recovery = source.split("  recovery_gate:", 1)[1].split("  release_gate:", 1)[0]
    assert "for attempt in $(seq 1 3)" in recovery
    assert "RECOVERY_INFERENCE_NOT_READY attempt=$attempt" in recovery
    assert '.online==true and .checks.MODEL=="PASS" and .checks.CHAT=="PASS"' in recovery
    assert 'test "$inference_ok" = "1"' in recovery


def test_production_gate_retries_transient_inference_failures() -> None:
    source = read(".github/workflows/ci.yml")
    production = source.split("  production_gate:", 1)[1].split(
        "  android_e2e:", 1
    )[0]
    assert "PRIMARY_INFERENCE_NOT_READY attempt=$attempt" in production
    assert 'test "$diagnostics_ok" = "1"' in production
    assert '.online==true and .checks.MODEL=="PASS" and .checks.CHAT=="PASS"' in production

def test_release_gate_uses_supported_token_permissions() -> None:
    source = read(".github/workflows/ci.yml")
    release = source.split("  release_gate:", 1)[1].split(
        "# Full certification trigger", 1
    )[0]
    permissions = release.split("    runs-on:", 1)[0]
    assert "      contents: write" in permissions
    assert "      actions: write" in permissions
    assert "      workflows: write" not in permissions


def test_recovery_gate_retries_transient_node_readiness_failures() -> None:
    source = read(".github/workflows/ci.yml")
    recovery = source.split("  recovery_gate:", 1)[1].split("  release_gate:", 1)[0]
    assert "RECOVERY_NOT_READY attempt=$attempt health=$health_code ready=$ready_code" in recovery
    assert 'test "$node_ok" = "1"' in recovery
    assert '.status=="PASS" and .ready==true' in recovery
    assert 'test "$inference_ok" = "1"' in recovery


def test_production_e2e_measures_multiple_real_search_latencies() -> None:
    workflow = read(".github/workflows/production-e2e.yml")
    assert "Measure live production search latency (10 independent requests)" in workflow
    assert "for sample in $(seq 1 10)" in workflow
    assert '"PRODUCTION_SEARCH_LATENCY "' in workflow
    assert "p95_ms={p95:.2f}" in workflow
    assert "(.results | length) >= 1" in workflow
    assert "(.providers | length) >= 1" in workflow


def test_edge_ai_health_diagnostics_use_the_real_streaming_chat_route() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        probe = source.split("async function probeInference(", 1)[1].split(
            "async function probeMemory(", 1
        )[0]
        diagnostics = source.split('if (path === "/v1/ai/diagnostics"', 1)[1].split(
            'if (path === "/v1/ai/generate"', 1
        )[0]
        assert "await streamEdgeAI(" in probe
        assert "const text = response.text;" in probe
        assert "await streamEdgeAI(" in diagnostics
        assert "callEdgeAI({" not in diagnostics


def test_edge_ai_diagnostics_trim_the_fixed_probe_token() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        diagnostics = source.split('if (path === "/v1/ai/diagnostics"', 1)[1].split(
            'if (path === "/v1/ai/generate"', 1
        )[0]
        assert "const text = response.text.trim();" in diagnostics
        assert "const textOk = text.length > 0;" in diagnostics
        assert "status: textOk ? \"PASS\" : \"FAIL\"" in diagnostics


def test_realtime_edge_search_uses_lazy_fallback_and_bounded_rss_retries() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        search = (
            source.split("async function publicWebSearchUncached(", 1)[1].split(
                "function edgeSearchCacheKey(", 1
            )[0]
            if "async function publicWebSearchUncached(" in source
            else source.split("async function publicWebSearch(query: string)", 1)[1].split(
                "async function edgeSearch(", 1
            )[0]
        )
        assert ".slice(0, realtimeNewsPlan ? 1 : 3)" in search
        assert "const recoveryPlan = [" in search
        assert "const realtimeNewsCoverageIncomplete = () => {" in search
        assert "realtimeNewsPlan && realtimeNewsCoverageIncomplete()" in search
        assert "politicalRecoveryQueries" in search
        assert "site:biobiochile.cl Chile política gobierno noticias hoy" in search
        assert "internationalSection &&" in source
        assert "const recoveryBatches = await Promise.all(recoveryPlan.map(async (candidate) => ({" in search
        assert 'event: "edge_web_search_recovery_complete"' in search
        assert "const rescueQuery = edgeBroadWorldNewsQuery(plan.original)" in search
        assert "query: rescueQuery" in search
        assert '"parallel_recovery_failed"' in search
        assert "const broadFallbackPromise = realtimeNewsPlan" not in search
        assert "providerTimeoutMs?: number" in source
        assert "providerTimeoutMs ??" in source


def test_edge_stream_records_404_and_410_provider_failures() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        stream = source.split("async function streamEdgeAI(", 1)[1].split(
            "function normalizePersonality(", 1
        )[0]
        assert "response.status === 404 || response.status === 410" in stream
        assert "recordProviderFailure(provider);" in stream


def test_initial_realtime_provider_network_errors_enter_bounded_fallback() -> None:
    for path in (
        "supabase/functions/deep33-proxy/index.ts",
        "supabase/functions/deep33-tertiary/index.ts",
    ):
        source = read(path)
        assert "errors: [\"initial_provider_request_failed\"]" in source
        assert ".catch(() => ({" in source
        search = (
            source.split("async function publicWebSearchUncached(", 1)[1].split(
                "function edgeSearchCacheKey(", 1
            )[0]
            if "async function publicWebSearchUncached(" in source
            else source.split("async function publicWebSearch(query: string)", 1)[1].split(
                "async function edgeSearch(", 1
            )[0]
        )
        assert "if (realtimeNewsPlan &&" in search
        assert "const recoveryPlan = [" in search
        assert "const recoveryBatches = await Promise.all(recoveryPlan.map(async (candidate) => ({" in search
        assert 'event: "edge_web_search_recovery_complete"' in search

def test_primary_edge_silent_internal_provider_fails_fast_without_empty_success() -> None:
    source = read("supabase/functions/deep33-proxy/index.ts")
    assert "const EDGE_AI_INTERNAL_FIRST_CHUNK_TIMEOUT_MS = 2500;" in source
    assert 'if (!fullText.trim()) throw new Error("EDGE_AI_EMPTY_RESPONSE");' in source
    assert "if (emitted) {" in source
    assert "EDGE_AI_RETRY_COUNT = 0;" in source

def test_certified_apk_workflows_require_current_main_certification() -> None:
    paths = (
        ".github/workflows/android-certified-apk.yml",
        ".github/workflows/android-delivery-apk.yml",
        ".github/workflows/android-current-apk.yml",
        ".github/workflows/android-debug-apk.yml",
        ".github/workflows/android-fast-apk.yml",
    )
    for path in paths:
        source = read(path)
        assert "production-pass" in source, path
        assert "git fetch origin refs/heads/main:refs/remotes/origin/main --force" in source, path
        assert 'main_head="$(git rev-parse refs/remotes/origin/main^{commit})"' in source, path
        assert 'test "$certified" = "$current" && test "$certified" = "$main_head"' in source, path
        # The only APK artifacts distributed as current/certified must come from
        # a successful main release gate, not from a direct push to main.
        assert "branches: [main]" not in source, path

    package_workflow = read(".github/workflows/android-package.yml")
    assert "pull_request:" in package_workflow
    assert "DEEP33-vercel-primary-debug-apk" in package_workflow
    assert "Require certified production-pass" not in package_workflow




def test_render_and_vercel_runtime_revision_sources_are_supported() -> None:
    main = read("backend/main.py")
    assert 'os.getenv("RENDER_GIT_COMMIT"' in main
    assert 'os.getenv("VERCEL_GIT_COMMIT_SHA"' in main
    assert 'os.getenv("VERCEL_GIT_COMMIT_REF"' in main
    assert 'os.getenv("VERCEL_DEPLOYMENT_ID"' in main
    assert 'os.getenv("DEEP33_GIT_SHA"' in main
    assert "RAILWAY_GIT_COMMIT_SHA" not in main


def test_render_ai_and_search_budgets_are_explicit_and_bounded() -> None:
    render = read("render.yaml")
    assert render.count("key: AI_GATEWAY_MODEL") == 3
    assert render.count("key: AI_GATEWAY_FALLBACKS_JSON") == 3
    assert render.count('baidu/ernie-5.5-flash-preview:free') == 3
    assert render.count('nvidia/nemotron-3.5-super-vl:free') == 3
    assert render.count('nvidia/nemotron-3-ultra-550b-a55b:free') == 3
    assert render.count("key: AI_PROVIDER_TIMEOUT_SECONDS") == 3
    assert render.count("key: AI_TIMEOUT_SECONDS") == 3
    assert render.count('value: "45"') == 3
    assert render.count("key: DEEP33_NON_STREAM_AI_TIMEOUT_SECONDS") == 3
    assert render.count('value: "20"') == 3
    assert render.count("key: WEB_SEARCH_TOTAL_TIMEOUT_SECONDS") == 3
    assert render.count('value: "12"') >= 6
    search = read("tools/web_search.py")
    fetch = read("tools/web_fetch.py")
    assert "pool=min(4.0, bounded)" in search
    assert 'min(20, int(os.getenv("WEB_SEARCH_HTTP_CONCURRENCY", "16")))' in search
    assert "max_connections=32" in search and "max_keepalive_connections=16" in search
    assert "connect=min(2.0, DEFAULT_TIMEOUT_SECONDS)" in fetch
    assert "pool=max(4.0, min(6.0, DEFAULT_TIMEOUT_SECONDS))" in fetch
    assert "max_connections=20" in fetch and "max_keepalive_connections=10" in fetch


def test_android_build_is_versioned_for_render_only_migration() -> None:
    gradle = read("android/app/build.gradle.kts")
    assert "versionCode = 11" in gradle
    assert 'versionName = "0.5.3"' in gradle


def test_valid_stream_text_survives_missing_done_marker() -> None:
    main = read("backend/main.py")
    assert "stream_gateway_text_without_done_marker" in main
    assert "if not saw_done or not assistant_text" not in main
    assert "gateway._content_text(content_value)" in main


def test_backend_connectivity_audit_uses_representative_search_probe(monkeypatch) -> None:
    import asyncio
    import backend.main as main

    captured = {}

    async def fake_network_probe():
        return {"internet_available": True}

    async def fake_gateway_probe():
        return {"gateway": "PASS", "model": "test-model"}

    async def fake_search(query, **kwargs):
        captured["query"] = query
        captured.update(kwargs)
        return {
            "ok": True,
            "results": [{
                "title": "asyncio — Asynchronous I/O",
                "url": "https://docs.python.org/3/library/asyncio.html",
            }],
        }

    monkeypatch.setattr(main, "network_probe", fake_network_probe)
    monkeypatch.setattr(main, "gateway_probe", fake_gateway_probe)
    monkeypatch.setattr(main, "search_web", fake_search)

    result = asyncio.run(main.connectivity_audit())

    assert captured["query"] == "Python asyncio TaskGroup documentación oficial"
    assert captured["fresh"] is True
    assert captured["fast"] is False
    assert captured["timeout_seconds"] == 8.0
    assert result["search"]["ok"] is True


def test_backend_connectivity_audit_requires_real_page_extraction() -> None:
    source = read("backend/main.py")
    audit = source.split('@app.get("/v1/connectivity/audit")', 1)[1].split(
        '@app.get("/v1/network/status")', 1
    )[0]
    assert "_fetch_web_source(" in audit
    assert "direct_timeout_seconds=1.5" in audit
    assert '"extracted_pages": len(extracted_pages)' in audit
    assert 'search.get("ok") is True' in audit
    assert 'and bool(extracted_pages)' in audit
    assert '"status": "PASS" if extracted_pages else "FAIL"' in audit


def test_realtime_locality_query_preserves_multiword_place_names() -> None:
    from backend.search.resilient import WebOrchestrator

    query = "situación actual de la comuna de Las Condes en Chile"
    provider_query = WebOrchestrator._provider_query(query)

    assert "Las Condes" in provider_query
    assert "Chile" in provider_query
    assert provider_query.casefold() != "condes chile latest"


def test_news_domain_quorum_triggers_youcom_when_provider_quorum_is_already_met() -> None:
    source = read("backend/search/resilient.py")
    fallback = source.split("youcom_available = (", 1)[1].split(
        "if youcom_available:", 1
    )[0]

    assert "len(relevant_provider_names(outcomes)) < required_provider_count" in fallback
    assert "len(selected_domains_for_fallback) < required_domain_count" in fallback
    assert "len(selected) < minimum_coverage" in fallback


def test_strict_news_ranking_uses_original_query_after_provider_compaction() -> None:
    source = read("backend/search/resilient.py")

    assert "ranking_query = cleaned if strict_news_request else provider_query" in source
    assert "rank_results(ranking_query" in source


def test_youcom_domain_quorum_fallback_is_limited_to_strict_news() -> None:
    source = read("backend/search/resilient.py")
    fallback = source.split("youcom_available = (", 1)[1].split(
        "if youcom_available:", 1
    )[0]

    assert "strict_news_request" in fallback
    assert "len(selected_domains_for_fallback) < required_domain_count" in fallback
    assert "len(selected) < minimum_coverage" in fallback


def test_chile_political_news_uses_broader_retrieval_query_without_changing_original_query() -> None:
    from backend.main import _recent_news_recovery_query

    assert _recent_news_recovery_query(
        "política Chile hoy últimas noticias"
    ) == "Chile noticias hoy"
    assert _recent_news_recovery_query(
        "presidente actual de Chile"
    ) == "presidente actual de Chile"
    assert _recent_news_recovery_query(
        "clima actual Santiago Chile"
    ) == "clima actual Santiago Chile"


def test_chile_news_scope_rejects_foreign_story_syndicated_by_chilean_publisher() -> None:
    from backend.main import _is_chile_scoped_news_candidate

    foreign_story = {
        "title": "La participación electoral roza el 46% en España - BioBioChile",
        "snippet": "Elecciones generales en España y participación de votantes.",
        "url": "https://news.google.com/rss/articles/example",
        "original_url": "https://www.biobiochile.cl/noticias/internacional/europa/2026/11/29/elecciones.shtml",
        "source_domain": "biobiochile.cl",
    }
    domestic_story = {
        "title": "Presidenta del PDG y voto de Parisi en acusación constitucional - BioBioChile",
        "snippet": "La diputada participará en la votación del Congreso Nacional.",
        "url": "https://www.biobiochile.cl/noticias/nacional/chile/2026/11/29/politica.shtml",
        "source_domain": "biobiochile.cl",
    }

    assert _is_chile_scoped_news_candidate("política Chile hoy últimas noticias", foreign_story) is False
    assert _is_chile_scoped_news_candidate("política Chile hoy últimas noticias", domestic_story) is True

