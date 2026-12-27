"""Tests for Akin's deterministic opportunity tool orchestration."""

import pytest
from app.config.settings import settings
from app.services import agent_service


@pytest.fixture(autouse=True)
def disable_live_web_search_unless_a_test_enables_it(monkeypatch) -> None:
    """Keep tests isolated from a developer's local Tavily source binding."""
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", "")


def _item(
    *,
    title: str,
    opportunity_type: str = "FELLOWSHIP",
    audience: str = "INDIVIDUALS",
    segments: list[str] | None = None,
    student_relevance: str = "EARLY_CAREER_RESEARCH",
    international: str = "NOT_STATED",
) -> dict:
    return {
        "source_item_id": "source-1",
        "external_id": "12345",
        "title": title,
        "agency": "National Science Foundation",
        "publication_url": "https://example.org/opportunity/12345",
        "published_at": "2026-12-01",
        "source_updated_at": "2026-12-02",
        "metadata": {"applicant_types": ["Individuals"]},
        "classification": {
            "opportunity_type": opportunity_type,
            "target_audience": audience,
            "audience_segments": segments or ["INDIVIDUALS", "STUDENTS"],
            "student_relevance": student_relevance,
            "student_relevance_score": 70,
            "international_individual_eligibility": international,
            "funding_coverage": "AWARD_AMOUNT_PUBLISHED",
            "confidence": "HIGH",
            "evidence": [
                {"field": "applicant_types", "explanation": "Source evidence."}
            ],
        },
        "attribution": "Source attribution.",
    }


def test_plan_instruction_detects_compound_french_filters() -> None:
    plan = agent_service.plan_instruction(
        "Trouve des bourses pour étudiants internationaux au Bénin"
    )

    assert plan["categories"] == ["SCHOLARSHIP"]
    assert plan["international_only"] is True
    assert plan["student_only"] is True
    assert plan["intent"] == "FIND_INTERNATIONAL_OPPORTUNITIES"


def test_international_preference_keeps_unknown_and_conflicting_candidates() -> None:
    items = [
        _item(title="Open fellowship", international="EXPLICITLY_ALLOWED"),
        _item(title="Restricted fellowship", international="EXPLICITLY_RESTRICTED"),
        _item(title="Unclear fellowship", international="NOT_STATED"),
        _item(title="Conflicting fellowship", international="CONFLICTING_SIGNALS"),
    ]
    plan = agent_service.plan_instruction(
        "Trouve des opportunités accessibles aux candidats internationaux"
    )

    results = agent_service._filter_catalog(items, plan)

    titles = [item["title"] for item in results]
    assert "Open fellowship" in titles
    assert "Unclear fellowship" in titles
    assert "Conflicting fellowship" in titles
    assert "Restricted fellowship" not in titles


def test_strict_international_request_requires_explicit_allowance() -> None:
    items = [
        _item(title="Open fellowship", international="EXPLICITLY_ALLOWED"),
        _item(title="Unclear fellowship", international="NOT_STATED"),
    ]
    plan = agent_service.plan_instruction(
        "Trouve uniquement des programmes dont l’éligibilité internationale est explicitement confirmée"
    )

    assert plan["require_explicit_international_eligibility"] is True
    assert [item["title"] for item in agent_service._filter_catalog(items, plan)] == [
        "Open fellowship"
    ]


def test_keyword_match_does_not_drop_other_relevant_category_candidates() -> None:
    scholarship = _item(
        title="Public Health Scholarship",
        opportunity_type="SCHOLARSHIP",
    )
    fellowship = _item(
        title="Artificial Intelligence Research Fellowship",
        opportunity_type="FELLOWSHIP",
    )
    plan = agent_service.plan_instruction(
        "Trouve des bourses en intelligence artificielle"
    )

    results = agent_service._filter_catalog([scholarship, fellowship], plan)

    titles = [item["title"] for item in results]
    assert "Public Health Scholarship" in titles
    assert "Artificial Intelligence Research Fellowship" in titles
    ranked = agent_service._rank_catalog([scholarship, fellowship], plan)
    public_health = next(
        candidate
        for candidate in ranked
        if candidate["item"]["title"] == "Public Health Scholarship"
    )
    prepared = agent_service._result_item(public_health, plan)
    assert prepared["match_level"] == "POTENTIAL"
    assert any(
        "possibilité contextuelle" in warning for warning in prepared["warnings"]
    )


def test_international_student_preferences_do_not_replace_missing_domain_match() -> (
    None
):
    unrelated = _item(
        title="Aquatic Invasive Species Grant",
        opportunity_type="OTHER_FUNDING",
        audience="UNRESTRICTED_ENTITY_TYPES",
        student_relevance="UNKNOWN",
    )
    relevant = _item(
        title="Artificial Intelligence Fellowship",
        opportunity_type="FELLOWSHIP",
        audience="INDIVIDUALS",
        segments=["STUDENTS"],
        student_relevance="DIRECT",
    )
    plan = agent_service.plan_instruction(
        "Trouve des opportunités internationales pour étudiants en intelligence artificielle"
    )

    results = agent_service._filter_catalog([unrelated, relevant], plan)

    assert [item["title"] for item in results] == ["Artificial Intelligence Fellowship"]


def test_student_filter_excludes_institutional_awards() -> None:
    items = [
        _item(title="Individual fellowship"),
        _item(
            title="University scholarship support",
            opportunity_type="SCHOLARSHIP",
            audience="ORGANIZATIONS",
            segments=["HIGHER_EDUCATION_INSTITUTIONS"],
            student_relevance="INDIRECT_INSTITUTIONAL",
        ),
    ]
    plan = agent_service.plan_instruction("Trouve des programmes pour étudiants")

    results = agent_service._filter_catalog(items, plan)

    assert [item["title"] for item in results] == ["Individual fellowship"]


def test_category_filter_handles_scholarships_and_fellowships() -> None:
    items = [
        _item(title="Student scholarship", opportunity_type="SCHOLARSHIP"),
        _item(title="Postdoctoral fellowship", opportunity_type="FELLOWSHIP"),
        _item(title="University research funding", opportunity_type="RESEARCH_FUNDING"),
    ]
    plan = agent_service.plan_instruction("Trouve des bourses")

    results = agent_service._filter_catalog(items, plan)

    titles = [item["title"] for item in results]
    assert titles[0] == "Student scholarship"
    assert "Postdoctoral fellowship" in titles
    assert "University research funding" not in titles


def test_multiword_ai_query_uses_complete_phrases_not_isolated_words() -> None:
    plan = agent_service.plan_instruction(
        "Trouve des opportunités internationales pour étudiants en intelligence artificielle"
    )
    assert plan["query_terms"] == ["artificial intelligence"]

    super_intelligence = _item(title="Super Intelligence Award")
    machine_learning = _item(title="Machine Learning Research Award")
    artificial_intelligence = _item(title="Artificial Intelligence Fellowship")

    assert agent_service._score_item(super_intelligence, plan["query_terms"]) == 0
    assert agent_service._score_item(machine_learning, plan["query_terms"]) > 0
    assert agent_service._score_item(artificial_intelligence, plan["query_terms"]) > 0


def test_two_letter_ai_acronyms_require_exact_tokens() -> None:
    assert agent_service._score_item(_item(title="Training Opportunity"), ["ai"]) == 0
    assert agent_service._score_item(_item(title="AI Research Opportunity"), ["ai"]) > 0


def test_organization_only_audience_overrides_researcher_segment() -> None:
    classification = {
        "target_audience": "ORGANIZATIONS",
        "audience_segments": ["RESEARCHERS"],
    }
    assert agent_service._is_individual_candidate(classification) is False


def test_student_preference_keeps_unknown_audience_but_excludes_organization_only() -> (
    None
):
    unknown = _item(
        title="Fellowship with unspecified audience",
        audience="NOT_SPECIFIED",
        segments=[],
        student_relevance="UNKNOWN",
    )
    organization = _item(
        title="University institutional award",
        audience="ORGANIZATIONS",
        segments=["HIGHER_EDUCATION_INSTITUTIONS"],
        student_relevance="INDIRECT_INSTITUTIONAL",
    )
    plan = agent_service.plan_instruction("Trouve des programmes pour étudiants")

    results = agent_service._filter_catalog([unknown, organization], plan)

    assert [item["title"] for item in results] == [
        "Fellowship with unspecified audience"
    ]


def test_potentially_direct_student_label_is_not_direct_eligibility_proof() -> None:
    classification = {
        "target_audience": "NOT_SPECIFIED",
        "audience_segments": ["STUDENTS"],
        "student_relevance": "POTENTIALLY_DIRECT",
    }
    assert agent_service._student_target_confirmed(classification) is False


def test_student_target_confirmation_requires_individual_applicant_path() -> None:
    classification = {
        "target_audience": "INDIVIDUALS",
        "audience_segments": ["STUDENTS"],
        "student_relevance": "DIRECT",
    }
    assert agent_service._student_target_confirmed(classification) is True


def test_strong_match_requires_requested_audience_and_international_eligibility() -> (
    None
):
    item = _item(
        title="Artificial Intelligence Fellowship",
        audience="NOT_SPECIFIED",
        segments=["RESEARCHERS"],
        student_relevance="UNKNOWN",
        international="NOT_STATED",
    )
    plan = agent_service.plan_instruction(
        "Trouve des opportunités internationales pour étudiants en intelligence artificielle"
    )
    candidate = agent_service._rank_catalog([item], plan)[0]

    result = agent_service._result_item(candidate, plan)

    assert candidate["query_score"] > 0
    assert result["match_level"] == "POTENTIAL"


def test_strong_match_requires_all_requested_criteria_to_be_confirmed() -> None:
    item = _item(
        title="Artificial Intelligence Student Fellowship",
        audience="INDIVIDUALS",
        segments=["INDIVIDUALS", "STUDENTS"],
        student_relevance="DIRECT",
        international="EXPLICITLY_ALLOWED",
    )
    plan = agent_service.plan_instruction(
        "Trouve des opportunités internationales pour étudiants en intelligence artificielle"
    )
    candidate = agent_service._rank_catalog([item], plan)[0]

    assert agent_service._result_item(candidate, plan)["match_level"] == "STRONG"


def test_student_and_source_unknowns_are_explicitly_warned() -> None:
    item = _item(
        title="AI research opportunity",
        audience="UNRESTRICTED_ENTITY_TYPES",
        segments=["RESEARCHERS"],
        student_relevance="UNKNOWN",
    )
    item["publication_url"] = None
    plan = agent_service.plan_instruction(
        "Trouve des opportunités internationales pour étudiants en intelligence artificielle"
    )
    candidate = next(
        candidate for candidate in agent_service._rank_catalog([item], plan)
    )

    result = agent_service._result_item(candidate, plan)

    assert any(
        "ne confirme pas que les étudiants" in warning for warning in result["warnings"]
    )
    assert any(
        "ne fournit pas de lien officiel" in warning for warning in result["warnings"]
    )


def test_funding_preference_keeps_unreported_funding_unless_full_funding_is_required() -> (
    None
):
    funded = _item(title="Funded fellowship")
    unknown = _item(title="Fellowship with unknown funding")
    unknown["classification"]["funding_coverage"] = "NOT_SPECIFIED"

    preference = agent_service.plan_instruction("Trouve des fellowships financés")
    strict = agent_service.plan_instruction(
        "Trouve uniquement des programmes entièrement financés explicitement confirmés"
    )

    assert unknown in agent_service._filter_catalog([funded, unknown], preference)
    assert strict["require_explicit_full_funding"] is True
    assert unknown not in agent_service._filter_catalog([funded, unknown], strict)


class FakeUpstreamResponse:
    status_code = 200

    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        return None


class FakeAsyncClient:
    def __init__(self, *, response: FakeUpstreamResponse, **kwargs) -> None:
        self.response = response
        self.options = kwargs
        self.calls: list[dict] = []
        self.post_calls: list[dict] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return None

    async def get(self, url: str, *, params: dict, headers: dict):
        self.calls.append({"url": url, "params": params, "headers": headers})
        return self.response

    async def post(self, url: str, *, json: dict, headers: dict):
        self.post_calls.append({"url": url, "json": json, "headers": headers})
        return self.response


@pytest.mark.asyncio
async def test_execute_instruction_returns_trace_and_source_backed_results(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "eventlink-test-service-token"
    )
    payload = {"items": [_item(title="Postdoctoral Research Fellowship")]}
    clients: list[FakeAsyncClient] = []

    def fake_client(**kwargs):
        client = FakeAsyncClient(response=FakeUpstreamResponse(payload), **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", fake_client)

    result = await agent_service.execute_instruction(
        "Trouve un fellowship en recherche"
    )

    assert result["status"] == "completed"
    assert result["intent"] == "FIND_BY_CATEGORY"
    assert result["tools_used"] == [
        "opportunity_catalog.list",
        "opportunity_catalog.filter",
    ]
    assert result["result_count"] == 1
    assert (
        result["results"][0]["publication_url"]
        == "https://example.org/opportunity/12345"
    )
    assert result["results"][0]["evidence"][0]["field"] == "applicant_types"
    assert [step["status"] for step in result["steps"]] == [
        "completed",
        "completed",
        "completed",
        "completed",
    ]
    assert clients[0].calls[0]["params"] == {"limit": 50, "offset": 0}
    assert clients[0].calls[0]["headers"] == {
        "Accept": "application/json",
        "Authorization": "Bearer eventlink-test-service-token",
    }
    assert clients[0].options["follow_redirects"] is False
    assert clients[0].options["trust_env"] is False


@pytest.mark.asyncio
async def test_execute_instruction_asks_for_clarification_before_using_tools(
    monkeypatch,
) -> None:
    async def fake_plan(_message: str):
        return {
            "intent": "SEARCH_OPPORTUNITIES",
            "categories": [],
            "international_only": False,
            "student_only": False,
            "compare": False,
            "funding_request": False,
            "query_terms": [],
            "clarifying_question": "Tu recherches plutôt un stage ou une bourse ?",
            "planning_mode": "gemini",
        }

    async def unexpected_catalog_call(*args, **kwargs):
        raise AssertionError(
            "Le catalogue ne doit pas être appelé avant clarification."
        )

    monkeypatch.setattr(agent_service, "plan_with_gemini", fake_plan)
    monkeypatch.setattr(agent_service.httpx, "AsyncClient", unexpected_catalog_call)

    result = await agent_service.execute_instruction("Trouve-moi quelque chose")

    assert result["status"] == "needs_input"
    assert (
        result["assistant_message"] == "Tu recherches plutôt un stage ou une bourse ?"
    )
    assert result["tools_used"] == []
    assert result["animation_state"] == "listening"


@pytest.mark.asyncio
async def test_execute_instruction_reads_multiple_catalog_pages(monkeypatch) -> None:
    monkeypatch.setattr(agent_service, "plan_with_gemini", lambda _message: _none())
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "eventlink-test-service-token"
    )
    first_page = []
    for index in range(50):
        item = _item(title=f"Old unrelated fellowship {index}")
        item["source_item_id"] = f"source-{index}"
        item["external_id"] = str(index)
        first_page.append(item)
    second_page_item = _item(title="Artificial Intelligence Fellowship")
    second_page_item["source_item_id"] = "source-page-2"
    second_page_item["external_id"] = "page-2"

    class Response(FakeUpstreamResponse):
        def __init__(self, payload: dict) -> None:
            super().__init__(payload)

    class PagedClient:
        def __init__(self, **kwargs) -> None:
            self.calls: list[dict] = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url: str, *, params: dict, headers: dict):
            self.calls.append({"url": url, "params": params, "headers": headers})
            if params["offset"] == 0:
                return Response(
                    {"items": first_page, "limit": 50, "offset": 0, "has_more": True}
                )
            return Response(
                {
                    "items": [second_page_item],
                    "limit": 50,
                    "offset": 50,
                    "has_more": False,
                }
            )

    clients: list[PagedClient] = []

    def fake_client(**kwargs):
        client = PagedClient(**kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", fake_client)

    result = await agent_service.execute_instruction(
        "Trouve des fellowships en intelligence artificielle"
    )

    assert len(clients[0].calls) == 2
    assert [call["params"]["offset"] for call in clients[0].calls] == [0, 50]
    assert result["result_summary"]["catalog_count"] == 51
    assert result["result_summary"]["pages_read"] == 2
    assert result["result_summary"]["catalog_complete"] is True
    assert result["status"] == "completed"
    assert result["result_count"] == 4
    assert result["results"][0]["source_item_id"] == "source-page-2"
    assert any(
        "source-page-2" == item["source_item_id"] and item["match_level"] == "STRONG"
        for item in result["results"]
    )
    assert sum(item["match_level"] == "POTENTIAL" for item in result["results"]) == 3


@pytest.mark.asyncio
async def test_execute_instruction_marks_catalog_scan_partial_when_page_cap_is_reached(
    monkeypatch,
) -> None:
    monkeypatch.setattr(agent_service, "plan_with_gemini", lambda _message: _none())
    monkeypatch.setattr(agent_service, "MAX_CATALOG_PAGES", 1)

    class OnePageClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url: str, *, params: dict, headers: dict):
            item = _item(title="Open fellowship")
            return FakeUpstreamResponse(
                {"items": [item], "limit": 50, "offset": 0, "has_more": True}
            )

    monkeypatch.setattr(
        agent_service.httpx, "AsyncClient", lambda **kwargs: OnePageClient()
    )

    result = await agent_service.execute_instruction("Trouve des fellowships")

    assert result["status"] == "partial"
    assert result["result_summary"]["catalog_complete"] is False
    assert "parcours du catalogue est partiel" in result["assistant_message"]


async def _none():
    return None


def test_web_discovery_query_expansion_covers_social_and_institutional_families() -> None:
    queries = agent_service._build_web_discovery_queries(
        "Trouve des stages de recherche en intelligence artificielle au Bénin"
    )

    families = [family for family, _query in queries]
    assert families == [
        "general_web",
        "linkedin_public",
        "facebook_public",
        "x_public",
        "institutions_academia_communities",
    ]
    assert len(queries) <= agent_service.MAX_WEB_DISCOVERY_QUERIES
    assert "site:linkedin.com/posts" in queries[1][1]
    assert "site:facebook.com" in queries[2][1]
    assert "site:x.com" in queries[3][1]
    assert "UNESCO" in queries[4][1]
    assert agent_service._build_web_discovery_queries("   ") == []


@pytest.mark.asyncio
async def test_multi_source_web_discovery_merges_urls_and_tracks_families(monkeypatch) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id)

    class MultiSourceClient:
        def __init__(self) -> None:
            self.post_calls: list[dict] = []

        async def post(self, url: str, *, json: dict, headers: dict):
            self.post_calls.append(json)
            family_index = len(self.post_calls)
            hit_url = (
                "https://example.org/shared"
                if family_index in {1, 2}
                else f"https://example.org/family-{family_index}"
            )
            return FakeUpstreamResponse(
                {
                    "source_id": source_id,
                    "provider_id": "tavily-search-v1",
                    "query": json["query"],
                    "retrieved_at": "2026-12-27T12:00:00Z",
                    "persisted": False,
                    "results_are_verified_opportunities": False,
                    "results": [
                        {
                            "title": f"Opportunity {family_index}",
                            "url": hit_url,
                            "content": "An opportunity for students.",
                            "score": 0.8,
                        }
                    ],
                }
            )

    client = MultiSourceClient()
    items, warning, attempted, family_counts = (
        await agent_service._fetch_multi_source_web_discovery(
            client, "AI research internships"
        )
    )

    assert attempted is True
    assert warning is None
    assert len(client.post_calls) == 5
    assert len(items) == 4
    assert family_counts == {
        "general_web": 1,
        "facebook_public": 1,
        "x_public": 1,
        "institutions_academia_communities": 1,
    }
    assert all(item["metadata"]["_akin_web_search_lead"] for item in items)
    assert all(item["metadata"].get("_akin_discovery_family") for item in items)


def test_web_search_lead_is_always_potential_and_warns_about_unverified_fields() -> (
    None
):
    lead = agent_service._web_search_result_item(
        {
            "title": "Artificial Intelligence Fellowship for Students",
            "url": "https://example.org/ai-fellowship",
            "content": "Artificial intelligence fellowship opportunity for students.",
            "score": 0.91,
            "published_date": "2027-01-15",
        },
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-27T12:00:00Z",
    )
    assert lead is not None
    plan = agent_service.plan_instruction(
        "Trouve des opportunités en intelligence artificielle"
    )
    candidate = agent_service._rank_catalog([lead], plan)[0]
    result = agent_service._result_item(candidate, plan)

    assert result["publication_url"] == "https://example.org/ai-fellowship"
    assert result["international_individual_eligibility"] == "NOT_STATED"
    assert result["funding_coverage"] == "NOT_SPECIFIED"
    assert result["match_level"] == "POTENTIAL"
    assert any("pas encore vérifiée" in warning for warning in result["warnings"])
    assert "Tavily" in result["attribution"]


def test_web_search_lead_discards_missing_or_invalid_provider_fields() -> None:
    assert (
        agent_service._web_search_result_item(
            {"title": "No URL", "content": "An excerpt."},
            source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
            provider_id="tavily-search-v1",
            retrieved_at="2026-12-27T12:00:00Z",
        )
        is None
    )


@pytest.mark.asyncio
async def test_fetch_web_search_leads_uses_governed_agent_route_and_shared_service_token(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        settings,
        "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID",
        "01a29233-74a7-7608-9f93-3483853fa4d5",
    )
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "eventlink-test-service-token"
    )
    response = FakeUpstreamResponse(
        {
            "source_id": "01a29233-74a7-7608-9f93-3483853fa4d5",
            "provider_id": "tavily-search-v1",
            "query": "bourses intelligence artificielle",
            "retrieved_at": "2026-12-27T12:00:00Z",
            "credits_used": 1,
            "persisted": False,
            "results_are_verified_opportunities": False,
            "results": [
                {
                    "title": "AI scholarship",
                    "url": "https://example.org/ai-scholarship",
                    "content": "A scholarship for students interested in AI.",
                    "score": 0.88,
                    "published_date": "2027-01-15",
                }
            ],
        }
    )
    client = FakeAsyncClient(response=response)

    items, warning, attempted = await agent_service._fetch_web_search_leads(
        client,
        "bourses intelligence artificielle",
    )

    assert attempted is True
    assert warning is None
    assert len(items) == 1
    assert items[0]["metadata"]["_akin_web_search_lead"] is True
    assert items[0]["metadata"]["search_excerpt"].startswith("A scholarship")
    assert client.post_calls[0]["url"].endswith("/api/v1/search/web")
    assert client.post_calls[0]["json"]["source_id"] == (
        "01a29233-74a7-7608-9f93-3483853fa4d5"
    )
    assert client.post_calls[0]["headers"]["Authorization"] == (
        "Bearer eventlink-test-service-token"
    )


@pytest.mark.asyncio
async def test_fetch_web_search_leads_stays_disabled_without_source_id(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", "")
    client = FakeAsyncClient(response=FakeUpstreamResponse({"results": []}))

    items, warning, attempted = await agent_service._fetch_web_search_leads(
        client,
        "AI scholarships",
    )

    assert items == []
    assert warning is None
    assert attempted is False
    assert client.post_calls == []


@pytest.mark.asyncio
async def test_execute_instruction_merges_web_search_leads_as_unverified_potential_results(
    monkeypatch,
) -> None:
    monkeypatch.setattr(agent_service, "plan_with_gemini", lambda _message: _none())
    monkeypatch.setattr(
        settings,
        "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID",
        "01a29233-74a7-7608-9f93-3483853fa4d5",
    )
    catalog = FakeUpstreamResponse(
        {"items": [], "limit": 50, "offset": 0, "has_more": False}
    )
    web_search = FakeUpstreamResponse(
        {
            "source_id": "01a29233-74a7-7608-9f93-3483853fa4d5",
            "provider_id": "tavily-search-v1",
            "query": "Trouve des opportunités en intelligence artificielle",
            "retrieved_at": "2026-12-27T12:00:00Z",
            "credits_used": 1,
            "persisted": False,
            "results_are_verified_opportunities": False,
            "results": [
                {
                    "title": "Artificial Intelligence Fellowship",
                    "url": "https://example.org/ai-fellowship",
                    "content": "Artificial intelligence fellowship opportunity for students.",
                    "score": 0.9,
                    "published_date": "2027-01-15",
                }
            ],
        }
    )

    class SearchClient(FakeAsyncClient):
        def __init__(self, **kwargs):
            super().__init__(response=catalog, **kwargs)

        async def post(self, url: str, *, json: dict, headers: dict):
            self.post_calls.append({"url": url, "json": json, "headers": headers})
            payload = web_search.json().copy()
            payload["query"] = json["query"]
            return FakeUpstreamResponse(payload)

    clients = []

    def fake_client(**kwargs):
        client = SearchClient(**kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", fake_client)

    result = await agent_service.execute_instruction(
        "Trouve des opportunités en intelligence artificielle"
    )

    assert result["result_count"] == 1
    assert result["results"][0]["match_level"] == "POTENTIAL"
    assert any(
        "pas encore vérifiée" in warning for warning in result["results"][0]["warnings"]
    )
    assert result["result_summary"]["catalog_count"] == 0
    assert result["result_summary"]["web_search_count"] == 1
    assert result["result_summary"]["web_search_family_counts"] == {"general_web": 1}
    assert result["results"][0]["discovery_family"] == "general_web"
    assert "web_search.search" in result["tools_used"]
    assert any(step["id"] == "web_search" for step in result["steps"])
    assert clients[0].post_calls[0]["json"]["query"] == (
        "Trouve des opportunités en intelligence artificielle"
    )


@pytest.mark.parametrize(
    ("compare", "expected_limit", "expected_web_count"),
    [(False, 10, 3), (True, 3, 1)],
)
def test_rank_catalog_preserves_web_search_source_diversity(
    compare: bool,
    expected_limit: int,
    expected_web_count: int,
) -> None:
    """Structured catalog scores must not crowd every eligible Web lead out."""
    plan = agent_service.plan_instruction(
        "Trouve des bourses en intelligence artificielle"
    )
    plan["compare"] = compare
    catalog_items = [
        {
            **_item(
                title=f"Artificial Intelligence Scholarship {index}",
                opportunity_type="SCHOLARSHIP",
            ),
            "source_item_id": f"catalog-{index}",
        }
        for index in range(12)
    ]
    web_items = [
        agent_service._web_search_result_item(
            {
                "title": f"Artificial Intelligence Scholarship Web Lead {index}",
                "url": f"https://example.net/web-lead/{index}",
                "content": "Scholarship opportunity related to artificial intelligence.",
                "score": 0.95,
            },
            source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
            provider_id="tavily-search-v1",
            retrieved_at="2026-12-27T12:00:00Z",
        )
        for index in range(10)
    ]

    ranked = agent_service._rank_catalog(catalog_items + web_items, plan)
    displayed_web_items = [
        candidate
        for candidate in ranked
        if candidate["item"].get("metadata", {}).get("_akin_web_search_lead")
        is True
    ]
    displayed_catalog_items = [
        candidate
        for candidate in ranked
        if candidate["item"].get("metadata", {}).get("_akin_web_search_lead")
        is not True
    ]

    assert len(ranked) == expected_limit
    assert len(displayed_web_items) == expected_web_count
    assert len(displayed_catalog_items) == expected_limit - expected_web_count


@pytest.mark.asyncio
async def test_execute_instruction_reports_web_leads_actually_shown_to_the_user(
    monkeypatch,
) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    query = "Trouve des bourses en intelligence artificielle"
    monkeypatch.setattr(agent_service, "plan_with_gemini", lambda _message: _none())
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id)
    catalog = FakeUpstreamResponse(
        {
            "items": [
                {
                    **_item(
                        title=f"Artificial Intelligence Scholarship {index}",
                        opportunity_type="SCHOLARSHIP",
                    ),
                    "source_item_id": f"catalog-{index}",
                }
                for index in range(12)
            ],
            "limit": 50,
            "offset": 0,
            "has_more": False,
        }
    )
    web_search = FakeUpstreamResponse(
        {
            "source_id": source_id,
            "provider_id": "tavily-search-v1",
            "query": query,
            "retrieved_at": "2026-12-27T12:00:00Z",
            "credits_used": 1,
            "persisted": False,
            "results_are_verified_opportunities": False,
            "results": [
                {
                    "title": f"Artificial Intelligence Scholarship Web Lead {index}",
                    "url": f"https://example.net/web-lead/{index}",
                    "content": "Scholarship opportunity related to artificial intelligence.",
                    "score": 0.95,
                }
                for index in range(10)
            ],
        }
    )

    class SearchClient(FakeAsyncClient):
        def __init__(self, **kwargs):
            super().__init__(response=catalog, **kwargs)

        async def post(self, url: str, *, json: dict, headers: dict):
            self.post_calls.append({"url": url, "json": json, "headers": headers})
            payload = web_search.json().copy()
            payload["query"] = json["query"]
            return FakeUpstreamResponse(payload)

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", SearchClient)

    result = await agent_service.execute_instruction(query)
    displayed_web_items = [
        item for item in result["results"] if item["source_item_id"].startswith("web-search:")
    ]

    assert result["result_count"] == 10
    assert result["result_summary"]["candidate_count"] == 22
    assert result["result_summary"]["web_search_count"] == 10
    assert result["result_summary"]["web_search_displayed_count"] == 3
    assert result["result_summary"]["catalog_displayed_count"] == 7
    assert result["result_summary"]["source"] == "Grants.gov API + Web search"
    assert len(displayed_web_items) == 3
    assert all(item["match_level"] == "POTENTIAL" for item in displayed_web_items)
    assert all(
        any("pas encore vérifiée" in warning for warning in item["warnings"])
        for item in displayed_web_items
    )


@pytest.mark.asyncio
async def test_rate_limited_web_search_does_not_claim_web_as_a_result_source(
    monkeypatch,
) -> None:
    source_id = "01a2b7c3-bed6-735e-94e9-eb0e9b91e40f"
    monkeypatch.setattr(agent_service, "plan_with_gemini", lambda _message: _none())
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id
    )
    catalog = FakeUpstreamResponse(
        {
            "items": [_item(title="Artificial Intelligence Research Fellowship")],
            "limit": 50,
            "offset": 0,
            "has_more": False,
        }
    )

    class RateLimitedResponse(FakeUpstreamResponse):
        status_code = 429

    class SearchClient(FakeAsyncClient):
        def __init__(self, **kwargs):
            super().__init__(response=catalog, **kwargs)

        async def post(self, url: str, *, json: dict, headers: dict):
            self.post_calls.append({"url": url, "json": json, "headers": headers})
            return RateLimitedResponse({"detail": "rate limit reached"})

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", SearchClient)

    result = await agent_service.execute_instruction(
        "Trouve un fellowship en intelligence artificielle"
    )

    assert result["result_summary"]["catalog_count"] == 1
    assert result["result_summary"]["web_search_count"] == 0
    assert result["result_summary"]["source"] == "Grants.gov API"
    assert result["result_summary"]["web_search_warning"] is not None
    assert "web_search.search" in result["tools_used"]


@pytest.mark.asyncio
async def test_fetch_web_search_leads_rejects_mismatched_source_or_query(
    monkeypatch,
) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id)
    payload = {
        "source_id": "00000000-0000-0000-0000-000000000001",
        "provider_id": "tavily-search-v1",
        "query": "different query",
        "retrieved_at": "2026-12-27T12:00:00Z",
        "persisted": False,
        "results_are_verified_opportunities": False,
        "results": [],
    }
    client = FakeAsyncClient(response=FakeUpstreamResponse(payload))

    items, warning, attempted = await agent_service._fetch_web_search_leads(
        client,
        "requested query",
    )

    assert items == []
    assert attempted is True
    assert warning is not None and "provenance" in warning


@pytest.mark.asyncio
async def test_fetch_web_search_leads_requires_unverified_non_persistent_response(
    monkeypatch,
) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id)
    payload = {
        "source_id": source_id,
        "provider_id": "tavily-search-v1",
        "query": "requested query",
        "retrieved_at": "2026-12-27T12:00:00Z",
        "persisted": False,
        "results_are_verified_opportunities": True,
        "results": [],
    }
    client = FakeAsyncClient(response=FakeUpstreamResponse(payload))

    items, warning, attempted = await agent_service._fetch_web_search_leads(
        client,
        "requested query",
    )

    assert items == []
    assert attempted is True
    assert warning is not None and "non vérifiée" in warning
