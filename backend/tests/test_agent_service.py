"""Tests for Akin's deterministic opportunity tool orchestration."""

import re
from datetime import date

import httpx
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


def test_plan_instruction_detects_free_training_preference_without_claiming_funding() -> (
    None
):
    plan = agent_service.plan_instruction(
        "Recherche des formations gratuites en intelligence artificielle accessibles aux étudiants béninois."
    )

    assert plan["categories"] == ["TRAINING"]
    assert plan["free_training_preference"] is True
    assert plan["funding_preference"] is False
    assert plan["query_terms"] == ["artificial intelligence"]
    expanded = agent_service._build_web_discovery_queries(
        "Recherche des formations gratuites en intelligence artificielle accessibles aux étudiants béninois.",
        plan=plan,
    )
    assert expanded
    assert all("free courses" in query for _, query in expanded)
    assert all(len(query) <= 500 for _, query in expanded)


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
    assert agent_service._assess_web_discovery_relevance(
        artificial_intelligence, plan["query_terms"]
    ) == ("RELEVANT", 5)
    assert agent_service._assess_web_discovery_relevance(
        _item(title="Deep Learning Fellowship"), plan["query_terms"]
    ) == ("WEAK", 2)
    assert agent_service._assess_web_discovery_relevance(
        super_intelligence, plan["query_terms"]
    ) == ("IRRELEVANT", 0)


def test_adaptive_source_family_selection_prioritizes_relevant_uncovered_sources() -> None:
    remaining = [
        {"family": "african_opportunity_aggregators", "query": "aggregators"},
        {"family": "benin_west_africa_opportunity_portals", "query": "regional"},
        {"family": "international_organizations_humanitarian", "query": "international"},
        {"family": "universities_scholarships_research_training", "query": "academic"},
    ]
    plan = {
        "categories": ["SCHOLARSHIP", "TRAINING"],
        "benin_preference": True,
        "require_benin_specific_eligibility": True,
    }

    selected = agent_service._prioritize_uncovered_web_families(
        remaining, plan=plan, attempted_families={"universities_scholarships_research_training"}
    )

    assert selected[0]["family"] == "benin_west_africa_opportunity_portals"
    assert all(
        item["family"] != "universities_scholarships_research_training"
        for item in selected
    )
    assert {item["family"] for item in selected} == {
        "african_opportunity_aggregators",
        "benin_west_africa_opportunity_portals",
        "international_organizations_humanitarian",
    }


def test_adaptive_source_family_selection_is_stable_without_intent() -> None:
    remaining = [
        {"family": "african_opportunity_aggregators", "query": "first"},
        {"family": "universities_scholarships_research_training", "query": "second"},
    ]
    selected = agent_service._prioritize_uncovered_web_families(
        remaining, plan=None, attempted_families=set()
    )
    assert [item["query"] for item in selected] == ["first", "second"]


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
    def __init__(self, payload: dict, *, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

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
    assert result["reasoning_plan"]["version"] == "akin-reasoning-plan-v2"
    assert result["reasoning_plan"]["mode"] == "deterministic_task_graph"
    assert result["execution_evaluation"]["version"] == "akin-adaptive-replanning-v1"
    assert result["execution_evaluation"]["mode"] == "evidence_grounded_advisory"
    assert result["execution_evaluation"]["summary"]["automatic_retries_executed"] == 0
    assert [item["status"] for item in result["execution_evaluation"]["observations"]] == [
        "success",
        "success",
        "success",
    ]
    assert result["reasoning_plan"]["tools_selected"] == [
        "opportunity_catalog.list",
        "opportunity_catalog.filter",
    ]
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
    assert "catalogue n’a été parcouru qu’en partie" in result["assistant_message"]
    catalog_observation = next(
        item
        for item in result["execution_evaluation"]["observations"]
        if item["task_id"] == "catalog_discovery"
    )
    assert catalog_observation["status"] == "partial"
    catalog_decision = next(
        item
        for item in result["execution_evaluation"]["decisions"]
        if item["task_id"] == "catalog_discovery"
    )
    assert catalog_decision["decision"] == "review_partial_result"


async def _none():
    return None


def test_web_discovery_query_expansion_covers_diverse_opportunity_sources() -> None:
    queries = agent_service._build_web_discovery_queries(
        "Trouve des stages de recherche en intelligence artificielle au Bénin"
    )

    families = [family for family, _query in queries]
    assert families == [
        "general_web",
        "african_opportunity_aggregators",
        "benin_west_africa_opportunity_portals",
        "international_organizations_humanitarian",
        "universities_scholarships_research_training",
    ]
    assert len(queries) == agent_service.MAX_WEB_DISCOVERY_QUERIES
    assert all(len(expanded_query) <= 500 for _, expanded_query in queries)

    aggregator_query = queries[1][1]
    assert "site:leboursier.net" in aggregator_query
    assert "site:opportunafrique.com" in aggregator_query
    for domain in (
        "site:opportunitiesforafricans.com",
        "site:opportunitiesforyouth.org",
        "site:opportunitydesk.org",
        "site:afterschoolafrica.com",
        "site:opportunity.africanofilter.org",
        "site:hub.africa",
        "site:setondji.org",
        "site:youthmedia.net",
        "site:jobrapide.org",
        "site:humanitairejobs.org",
    ):
        assert domain in aggregator_query

    benin_query = queries[2][1]
    for domain in (
        "site:anpe.bj",
        "site:sica.anpe.bj",
        "site:bourses.enseignementsuperieur.gouv.bj",
        "site:semecity.bj",
        "site:jobsbenin.org",
        "site:postulo.bj",
        "site:benin4you.com",
        "site:banouto.bj",
        "site:auf.org",
        "site:ecowas.int",
        "site:agenceemploijeunes.ci",
        "site:educarriere.ci",
    ):
        assert domain in benin_query

    international_query = queries[3][1]
    for domain in (
        "site:unesco.org",
        "site:jobs.fao.org",
        "site:unfccc.int",
        "site:agora.unicef.org",
        "site:reliefweb.int",
        "site:devex.com",
        "site:careers.un.org",
        "site:unv.org",
        "site:usembassy.gov",
    ):
        assert domain in international_query

    academic_query = queries[4][1]
    for domain in (
        "site:euraxess.ec.europa.eu",
        "site:daad.de",
        "site:campusfrance.org",
        "site:erasmus-plus.ec.europa.eu",
        "site:iccr.gov.in",
        "site:unavarra.es",
        "site:uquebec.ca",
        "site:cern.ch",
        "site:univ-iuit.com",
        "site:aims.ac.za",
        "site:twas.org",
    ):
        assert domain in academic_query
    assert agent_service._build_web_discovery_queries("   ") == []


def test_benin_sources_are_preserved_for_sector_specific_discovery() -> None:
    scenarios = (
        (
            "Find climate grants and journalism fellowships in Benin",
            (
                "site:anpe.bj",
                "site:sica.anpe.bj",
                "site:bourses.enseignementsuperieur.gouv.bj",
                "site:semecity.bj",
                "site:setondji.org",
                "site:wascal.org",
                "site:climatetracker.org",
            ),
        ),
        (
            "Find volunteer opportunities and ambassador programmes in Benin",
            (
                "site:anpe.bj",
                "site:sica.anpe.bj",
                "site:semecity.bj",
                "site:setondji.org",
                "site:volunteer.africa",
                "site:yali.state.gov",
            ),
        ),
    )

    for request, expected_domains in scenarios:
        queries = dict(agent_service._build_web_discovery_queries(request))
        regional_query = queries["benin_west_africa_opportunity_portals"]
        assert len(regional_query) <= 500
        for domain in expected_domains:
            assert domain in regional_query, f"{domain} missing for {request!r}"
        discovered_domains = re.findall(r"site:([^ )]+)", regional_query)
        assert len(discovered_domains) == len(set(discovered_domains))


def test_web_discovery_routes_additional_source_packs_by_request_category() -> None:
    scenarios = [
        (
            "Find startup grants and hackathons in Africa",
            {
                "african_opportunity_aggregators": (
                    "site:opportunitylab.net",
                    "site:f6s.com",
                    "site:vc4a.com",
                ),
                "benin_west_africa_opportunity_portals": (
                    "site:zindi.world",
                    "site:codefest.africa",
                    "site:onthetable.africa",
                ),
                "universities_scholarships_research_training": (
                    "site:zindi.world",
                    "site:codefest.africa",
                    "site:onthetable.africa",
                ),
            },
        ),
        (
            "Find climate grants and journalism fellowships in Africa",
            {
                "benin_west_africa_opportunity_portals": (
                    "site:wascal.org",
                    "site:climatetracker.org",
                    "site:africanclimatefoundation.org",
                ),
                "international_organizations_humanitarian": (
                    "site:climateshieldhub.com",
                    "site:pulitzercenter.org",
                    "site:informedstories.org",
                ),
            },
        ),
        (
            "Find training courses and certificates in Africa",
            {
                "universities_scholarships_research_training": (
                    "site:alxafrica.com",
                    "site:datacamp.com",
                    "site:openwho.org",
                    "site:kayaconnect.org",
                    "site:coursera.org",
                    "site:edx.org",
                ),
            },
        ),
        (
            "Find volunteer opportunities and ambassador programmes in Africa",
            {
                "benin_west_africa_opportunity_portals": (
                    "site:volunteer.africa",
                    "site:anpe.bj",
                    "site:yali.state.gov",
                ),
                "international_organizations_humanitarian": (
                    "site:volunteer.africa",
                    "site:idealist.org",
                    "site:oneyoungworld.com",
                    "site:globalshapers.org",
                ),
                "universities_scholarships_research_training": (
                    "site:unv.org",
                    "site:volunteerworld.com",
                    "site:france-volontaires.org",
                ),
            },
        ),
        (
            "Find volunteer opportunities in Benin",
            {
                "benin_west_africa_opportunity_portals": (
                    "site:volunteer.africa",
                    "site:anpe.bj",
                    "site:yali.state.gov",
                    "site:ecowas.int",
                ),
            },
        ),
        (
            "Find NGO jobs and humanitarian vacancies in Africa",
            {
                "international_organizations_humanitarian": (
                    "site:ngoportal.africa",
                    "site:jobs.ngoportal.africa",
                    "site:impactpool.org",
                    "site:unjobs.org",
                    "site:unfccc.int",
                    "site:usembassy.gov",
                ),
                "universities_scholarships_research_training": (
                    "site:carrieres.boad.org",
                    "site:jobs.fao.org",
                    "site:jobs.unicef.org",
                    "site:careers.un.org",
                ),
            },
        ),
    ]

    for request, expected_domains_by_family in scenarios:
        queries = agent_service._build_web_discovery_queries(request)
        assert len(queries) == agent_service.MAX_WEB_DISCOVERY_QUERIES
        query_by_family = dict(queries)
        assert all(len(expanded_query) <= 500 for _, expanded_query in queries)
        for family, expected_domains in expected_domains_by_family.items():
            for domain in expected_domains:
                assert domain in query_by_family[family], (
                    f"{domain} missing for {request!r} in {family}"
                )
        assert all(query.startswith("(") for _family, query in queries[1:])
        assert all(query.endswith(")") for _family, query in queries[1:])


def test_deterministic_fallback_queries_stay_within_500_characters_for_long_user_prompt() -> (
    None
):
    query = (
        "Je recherche des formations gratuites en intelligence artificielle, accessibles aux étudiants "
        "vivant au Bénin. Privilégie les formations en ligne, avec certification si possible. "
        "Je souhaite obtenir des opportunités encore ouvertes aux candidatures."
    )
    plan = agent_service.plan_instruction(query)
    expanded = agent_service._build_web_discovery_queries(query, plan=plan)

    assert len(expanded) == agent_service.MAX_WEB_DISCOVERY_QUERIES
    assert all(1 <= len(search_query) <= 500 for _, search_query in expanded)


def test_web_search_title_detects_explicitly_closed_opportunities() -> None:
    closed_titles = [
        "Clôturé · Bourse de formation en intelligence artificielle : l’EEIA 2026",
        "Nebius x NVIDIA Global AI Hackathon 2026, closed | Qualify Africa",
        "Closed grant — Call for Submissions: Pan-African Student Competition",
        "AI Fellowship — Applications are no longer open",
        "Appel à candidatures : date limite dépassée",
        "Candidatures clôturées pour le programme de recherche",
        "The scholarship deadline has passed",
    ]
    for title in closed_titles:
        assert agent_service._web_search_title_is_closed(title) is True

    closed_item = agent_service._web_search_result_item(
        {
            "title": closed_titles[0],
            "url": "https://www.setondji.org/explore/opportunites/example",
        },
        source_id="01a2b7c3-bed6-735e-94e9-eb0e9b91e40f",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-30T15:00:00Z",
    )
    assert closed_item is not None
    assert closed_item["metadata"]["application_status"] == "closed"
    assert agent_service._application_status(closed_item) == "CLOSED"

    active_or_unknown_titles = [
        "MOPGA 2027: Visiting fellowship program for early career researchers",
        "Applications open for climate journalism fellowship",
        "Volontariat au Bénin - ANPE BENIN",
    ]
    for title in active_or_unknown_titles:
        assert agent_service._web_search_title_is_closed(title) is False


def test_climate_media_queries_do_not_fall_back_to_generic_opportunity_terms() -> None:
    queries = dict(
        agent_service._build_web_discovery_queries(
            "Find climate journalism opportunities and environmental research in Africa"
        )
    )
    regional_query = queries["benin_west_africa_opportunity_portals"]
    assert "climate fellowships" in regional_query
    assert "journalism fellowships" in regional_query
    assert "site:wascal.org" in regional_query
    assert "site:climatetracker.org" in regional_query
    assert "scholarships" not in regional_query
    assert "internships" not in regional_query


def test_planned_web_discovery_selects_the_best_variant_for_each_source_family() -> (
    None
):
    planned_queries = [
        {"query_id": "q001", "query": "Find opportunities in Benin"},
        {"query_id": "q002", "query": "startup grants and accelerators in Africa"},
        {
            "query_id": "q003",
            "query": "climate grants and journalism fellowships in Africa",
        },
        {"query_id": "q004", "query": "training courses in Africa"},
        {"query_id": "q005", "query": "Find NGO jobs in West Africa"},
    ]

    details = agent_service._build_planned_web_discovery_queries(planned_queries)

    assert [entry["family"] for entry in details] == [
        "general_web",
        "african_opportunity_aggregators",
        "benin_west_africa_opportunity_portals",
        "international_organizations_humanitarian",
        "universities_scholarships_research_training",
    ]
    assert "site:f6s.com" in details[1]["query"]
    assert "site:vc4a.com" in details[1]["query"]
    assert "site:postulo.bj" in details[2]["query"]
    assert "site:climateshieldhub.com" in details[3]["query"]
    assert "site:pulitzercenter.org" in details[3]["query"]
    assert "site:alxafrica.com" in details[4]["query"]
    assert details[1]["plan_metadata"]["query_id"] == "q002"
    assert details[2]["plan_metadata"]["query_id"] == "q001"
    assert details[3]["plan_metadata"]["query_id"] == "q003"
    assert details[4]["plan_metadata"]["query_id"] == "q004"
    assert all(len(entry["query"]) <= 500 for entry in details)


def test_agent_search_plan_payload_bounds_generated_topic_terms_to_api_contract() -> (
    None
):
    long_term = "intelligence artificielle et apprentissage automatique " * 8
    query = "Trouve des formations en intelligence artificielle au Bénin"
    payload = agent_service._build_agent_search_plan_payload(
        query,
        {"categories": ["TRAINING"], "query_terms": [long_term]},
    )

    assert payload is not None
    assert all(
        1 <= len(term) <= 160
        for terms in payload["topics_by_language"].values()
        for term in terms
    )


def test_summer_school_is_a_training_search_category() -> None:
    plan = agent_service.plan_instruction(
        "Recherche l’École d’Été sur l’Intelligence Artificielle (EEIA) 2026 au Bénin."
    )
    assert "TRAINING" in plan["categories"]


def test_agent_search_plan_compacts_long_detail_prompts_and_keeps_program_acronym() -> (
    None
):
    query = (
        "Recherche l’École d’Été sur l’Intelligence Artificielle (EEIA) 2026 au Bénin. "
        "Je souhaite connaître l’organisateur, le lieu, le contenu, les objectifs, le public, "
        "les conditions d’admission, les dates, la durée, les frais et le lien officiel. "
        "Présente les faits confirmés et les inconnues sans rien inventer."
    )
    plan = agent_service.plan_instruction(query)
    payload = agent_service._build_agent_search_plan_payload(query, plan)

    assert payload is not None
    assert (
        payload["intent"]
        == "Recherche l’École d’Été sur l’Intelligence Artificielle (EEIA) 2026 au Bénin."
    )
    assert len(payload["intent"]) <= 360
    assert "training" in payload["categories"]
    assert payload["keywords_by_language"] == {
        "fr": ["EEIA 2026"],
        "en": ["EEIA 2026"],
    }
    assert all(len(value) <= 500 for value in [payload["intent"]])


def test_specific_named_summer_school_target_is_extracted_and_filters_similar_courses() -> (
    None
):
    query = (
        "Recherche l’École d’Été sur l’Intelligence Artificielle (EEIA) 2026 au Bénin. "
        "Je souhaite connaître l’organisateur, les dates et le lien officiel."
    )
    target = agent_service._extract_specific_program_target(query)
    assert target is not None
    assert "EEIA" in target

    exact = agent_service._web_search_result_item(
        {
            "title": "EEIA 2026 – École d’Été sur l’Intelligence Artificielle au Bénin",
            "url": "https://example.org/eeia",
        },
        source_id="01a29233-74a7-760e-94e9-eb0e9b91e40f",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-30T12:00:00Z",
    )
    unrelated = agent_service._web_search_result_item(
        {
            "title": "Bénin : une formation en Intelligence Artificielle de l’Université de Parakou",
            "url": "https://example.org/parakou-ai",
        },
        source_id="01a29233-74a7-760e-94e9-eb0e9b91e40f",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-30T12:00:00Z",
    )
    assert exact is not None and unrelated is not None
    plan = agent_service.plan_instruction(query)
    plan["specific_program_target"] = target
    ranked = agent_service._rank_catalog([exact, unrelated], plan)
    assert [candidate["item"]["title"] for candidate in ranked] == [exact["title"]]
    assert (
        agent_service._web_search_title_matches_specific_program(
            "ACCUEIL | École d’Eté sur l’Intelligence Artificielle",
            target,
            "https://www.eeia.bj/",
        )
        is True
    )


def test_specific_program_no_result_summary_explains_exact_match_was_not_found() -> (
    None
):
    target = "École d’Été sur l’Intelligence Artificielle (EEIA) 2026 au Bénin"
    summary = agent_service._assistant_summary(
        plan={"specific_program_target": target},
        raw_count=0,
        results=[],
        catalog_complete=True,
        pages_read=1,
        web_search_count=5,
    )
    assert "aucune annonce correspondant précisément" in summary
    assert "EEIA" in summary


def test_fallback_discovery_query_preserves_specific_program_name() -> None:
    query = (
        "Recherche l’École d’Été sur l’Intelligence Artificielle (EEIA) 2026 au Bénin. "
        "Je souhaite connaître l’organisateur et les conditions d’admission."
    )
    plan = agent_service.plan_instruction(query)
    queries = agent_service._build_web_discovery_queries(query, plan=plan)
    assert queries
    assert all("EEIA" in expanded_query for _, expanded_query in queries)
    assert all(len(expanded_query) <= 500 for _, expanded_query in queries)
    regional_query = dict(queries)["benin_west_africa_opportunity_portals"]
    assert "site:eeia.bj" in regional_query
    assert "site:beninexcellence.org" in regional_query


def test_ai_benin_directory_and_training_partnership_news_are_excluded() -> None:
    assert (
        agent_service._web_search_title_is_directory(
            "IA Bénin - Formations en Intelligence Artificielle"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_news_article(
            "Benin Partners With China to Expand AI Training for Young People – FAME Foundation"
        )
        is True
    )


def test_agent_search_plan_payload_maps_categories_topics_and_benin_scope() -> None:
    query = "Trouve des bourses et stages en intelligence artificielle au Bénin"
    plan = agent_service.plan_instruction(query)

    payload = agent_service._build_agent_search_plan_payload(query, plan)

    assert payload is not None
    assert payload["categories"] == ["scholarship", "internship"]
    assert payload["primary_language"] == "fr"
    assert payload["languages"] == ["fr", "en"]
    assert payload["topics_by_language"] == {
        "fr": ["intelligence artificielle"],
        "en": ["artificial intelligence"],
    }
    assert payload["geographic_scope"] == ["Bénin"]
    assert payload["geographic_terms_by_language"] == {
        "fr": ["Bénin"],
        "en": ["Benin"],
    }
    assert payload["max_queries"] == agent_service.MAX_WEB_DISCOVERY_QUERIES
    assert payload["max_results_per_query"] == 10


@pytest.mark.asyncio
async def test_fetch_agent_search_plan_queries_uses_internal_authenticated_route(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "eventlink-test-service-token"
    )
    response = FakeUpstreamResponse(
        {
            "plan_version": "search-plan-v1",
            "provider_calls_executed": 0,
            "unexpanded_category_languages": ["training:fr"],
            "queries": [
                {
                    "query_id": "q001",
                    "query": "Bourses IA au Bénin",
                    "language": "fr",
                    "family": "original",
                    "category": None,
                    "rationale": "Original request.",
                    "criteria_refs": ["intent"],
                },
                {
                    "query_id": "q002",
                    "query": "scholarship artificial intelligence Benin",
                    "language": "en",
                    "family": "category_expansion",
                    "category": "scholarship",
                    "rationale": "English expansion.",
                    "criteria_refs": ["categories.scholarship"],
                },
            ],
        }
    )
    client = FakeAsyncClient(response=response)

    (
        queries,
        warning,
        planning_note,
    ) = await agent_service._fetch_agent_search_plan_queries(
        client,
        "Trouve des bourses IA au Bénin",
        plan={
            "categories": ["SCHOLARSHIP"],
            "query_terms": ["artificial intelligence"],
        },
    )

    assert warning is None
    assert planning_note == (
        "Le budget de planification n'a pas couvert toutes les variantes : training:fr."
    )
    assert queries is not None
    assert len(queries) == 2
    assert queries[1]["query_id"] == "q002"
    assert client.post_calls[0]["url"].endswith("/api/v1/search/plan")
    assert client.post_calls[0]["headers"]["Authorization"] == (
        "Bearer eventlink-test-service-token"
    )
    assert client.post_calls[0]["json"]["max_queries"] == 5


@pytest.mark.asyncio
async def test_fetch_agent_search_plan_falls_back_only_when_agent_route_is_missing() -> (
    None
):
    client = FakeAsyncClient(response=FakeUpstreamResponse({}, status_code=404))

    (
        queries,
        warning,
        planning_note,
    ) = await agent_service._fetch_agent_search_plan_queries(
        client,
        "Find scholarships for students",
        plan={"categories": ["SCHOLARSHIP"], "query_terms": []},
    )

    assert queries is None
    assert warning is None
    assert planning_note is None
    assert client.post_calls[0]["url"].endswith("/api/v1/search/plan")


@pytest.mark.asyncio
async def test_fetch_agent_search_plan_falls_back_when_request_contract_is_rejected() -> (
    None
):
    client = FakeAsyncClient(
        response=FakeUpstreamResponse(
            {"detail": "request validation failed"}, status_code=422
        )
    )

    (
        queries,
        warning,
        planning_note,
    ) = await agent_service._fetch_agent_search_plan_queries(
        client,
        "Trouve des formations gratuites en intelligence artificielle au Bénin",
        plan={"categories": ["TRAINING"], "query_terms": ["intelligence artificielle"]},
    )

    assert queries is None
    assert warning is None
    assert planning_note is not None
    assert "recherche multi-sources standard a été utilisée" in planning_note


@pytest.mark.asyncio
async def test_fetch_agent_search_plan_rejects_a_response_that_claims_provider_calls() -> (
    None
):
    client = FakeAsyncClient(
        response=FakeUpstreamResponse(
            {
                "plan_version": "search-plan-v1",
                "provider_calls_executed": 1,
                "queries": [],
            }
        )
    )

    (
        queries,
        warning,
        planning_note,
    ) = await agent_service._fetch_agent_search_plan_queries(
        client,
        "Find scholarships",
        plan={"categories": ["SCHOLARSHIP"], "query_terms": []},
    )

    assert queries is None
    assert warning is not None
    assert "statut d'exécution" in warning
    assert planning_note is None


@pytest.mark.asyncio
async def test_multi_source_web_discovery_uses_deterministic_fallback_after_planner_422(
    monkeypatch,
) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id)

    class FallbackClient:
        def __init__(self) -> None:
            self.plan_calls = 0
            self.search_calls: list[dict] = []

        async def post(self, url: str, *, json: dict, headers: dict):
            if url.endswith("/api/v1/search/plan"):
                self.plan_calls += 1
                return FakeUpstreamResponse(
                    {"detail": "request validation failed"}, status_code=422
                )
            self.search_calls.append(json)
            return FakeUpstreamResponse(
                {
                    "source_id": source_id,
                    "provider_id": "tavily-search-v1",
                    "query": json["query"],
                    "retrieved_at": "2026-12-27T12:00:00Z",
                    "persisted": False,
                    "results_are_verified_opportunities": False,
                    "results": [],
                }
            )

    client = FallbackClient()
    (
        items,
        warning,
        attempted,
        family_counts,
    ) = await agent_service._fetch_multi_source_web_discovery(
        client,
        "Trouve des formations gratuites en intelligence artificielle au Bénin",
        plan={"categories": ["TRAINING"], "query_terms": ["intelligence artificielle"]},
    )

    assert client.plan_calls == 1
    assert len(client.search_calls) == agent_service.MAX_WEB_DISCOVERY_QUERIES
    assert attempted is True
    assert items == []
    assert family_counts == {}
    assert warning is not None
    assert "recherche multi-sources standard a été utilisée" in warning
    assert all(len(call["query"]) <= 500 for call in client.search_calls)


@pytest.mark.asyncio
async def test_multi_source_web_discovery_broadens_soft_terms_after_zero_results(
    monkeypatch,
) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id)

    class ZeroResultClient:
        def __init__(self) -> None:
            self.search_calls: list[dict] = []

        async def post(self, url: str, *, json: dict, headers: dict):
            if url.endswith("/api/v1/search/plan"):
                return FakeUpstreamResponse({"detail": "not configured"}, status_code=404)
            self.search_calls.append(json)
            results = (
                [
                    {
                        "title": "Deep Learning Fellowship",
                        "url": "https://example.org/weak-fellowship",
                        "content": "A fellowship opportunity for students.",
                        "score": 0.92,
                    }
                ]
                if len(self.search_calls) == 1
                else []
            )
            return FakeUpstreamResponse(
                {
                    "source_id": source_id,
                    "provider_id": "tavily-search-v1",
                    "query": json["query"],
                    "retrieved_at": "2026-12-27T12:00:00Z",
                    "persisted": False,
                    "results_are_verified_opportunities": False,
                    "results": results,
                }
            )

    client = ZeroResultClient()
    plan = {
        "categories": ["SCHOLARSHIP"],
        "query_terms": ["machine learning"],
        "benin_preference": True,
        "student_preference": True,
        "require_benin_specific_eligibility": True,
        "require_individual_applicant": True,
    }
    items, warning, attempted, _counts = await agent_service._fetch_multi_source_web_discovery(
        client, "Bourses en machine learning pour étudiants béninois", plan=plan
    )

    assert len(items) == 1
    assert items[0]["metadata"]["discovery_relevance"] == "WEAK"
    assert items[0]["metadata"]["discovery_relevance_score"] == 2
    assert warning is None
    assert attempted is True
    assert len(client.search_calls) == agent_service.MAX_WEB_DISCOVERY_QUERIES
    first_query = client.search_calls[0]["query"]
    second_query = client.search_calls[1]["query"]
    assert "students" in first_query.casefold()
    assert "students" not in second_query.casefold()
    assert "candidats béninois" in second_query.casefold()
    assert "candidature individuelle" in second_query.casefold()
    assert all(len(call["query"]) <= 500 for call in client.search_calls)


@pytest.mark.asyncio
async def test_multi_source_web_discovery_uses_agent_plan_and_merges_urls(
    monkeypatch,
) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id)

    planned_queries = [
        ("q001", "Find opportunities in Benin", "fr", "original", None),
        (
            "q002",
            "stage artificial intelligence Benin",
            "fr",
            "category_expansion",
            "internship",
        ),
        (
            "q003",
            "internship artificial intelligence Benin",
            "en",
            "category_expansion",
            "internship",
        ),
        (
            "q004",
            "bourse artificial intelligence Benin",
            "fr",
            "category_expansion",
            "scholarship",
        ),
        (
            "q005",
            "scholarship artificial intelligence Benin",
            "en",
            "category_expansion",
            "scholarship",
        ),
    ]

    class MultiSourceClient:
        def __init__(self) -> None:
            self.post_calls: list[dict] = []
            self.plan_calls: list[dict] = []
            self.search_calls: list[dict] = []

        async def post(self, url: str, *, json: dict, headers: dict):
            call = {"url": url, "json": json, "headers": headers}
            self.post_calls.append(call)
            if url.endswith("/api/v1/search/plan"):
                self.plan_calls.append(call)
                return FakeUpstreamResponse(
                    {
                        "plan_version": "search-plan-v1",
                        "provider_calls_executed": 0,
                        "unexpanded_category_languages": [],
                        "queries": [
                            {
                                "query_id": query_id,
                                "query": text,
                                "language": language,
                                "family": family,
                                "category": category,
                                "rationale": "Planned query.",
                                "criteria_refs": ["intent"],
                            }
                            for query_id, text, language, family, category in planned_queries
                        ],
                    }
                )

            self.search_calls.append(call)
            family_index = len(self.search_calls)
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
    (
        items,
        warning,
        attempted,
        family_counts,
    ) = await agent_service._fetch_multi_source_web_discovery(
        client,
        "Find scholarships and internships in Benin",
        plan={
            "categories": ["INTERNSHIP", "SCHOLARSHIP", "TRAINING"],
            "query_terms": ["artificial intelligence"],
        },
    )

    assert attempted is True
    assert warning is None
    assert len(client.plan_calls) == 1
    assert len(client.search_calls) == agent_service.MAX_WEB_DISCOVERY_QUERIES
    assert len(items) == 4
    assert sum(family_counts.values()) == len(items)
    assert "general_web" in family_counts
    assert set(family_counts).issubset(
        {
            "general_web",
            "african_opportunity_aggregators",
            "benin_west_africa_opportunity_portals",
            "international_organizations_humanitarian",
            "universities_scholarships_research_training",
        }
    )
    assert all(item["metadata"]["_akin_web_search_lead"] for item in items)
    assert all(
        item["metadata"]["search_plan_version"] == "search-plan-v1" for item in items
    )
    assert all(item["metadata"].get("_akin_discovery_family") for item in items)
    search_queries = [call["json"]["query"] for call in client.search_calls]
    assert any("site:opportunitiesforafricans.com" in value for value in search_queries)
    assert any("site:jobrapide.org" in value for value in search_queries)
    assert any("site:postulo.bj" in value for value in search_queries)
    assert any("site:auf.org" in value for value in search_queries)
    assert any("site:jobs.fao.org" in value for value in search_queries)
    assert any("site:unfccc.int" in value for value in search_queries)
    assert any("site:euraxess.ec.europa.eu" in value for value in search_queries)
    assert any("site:erasmus-plus.ec.europa.eu" in value for value in search_queries)
    assert all(len(call["json"]["query"]) <= 500 for call in client.search_calls)


def test_web_search_lead_is_always_potential_and_warns_about_unverified_fields() -> (
    None
):
    lead = agent_service._web_search_result_item(
        {
            "title": "Artificial Intelligence Fellowship for Students",
            "url": "https://www.unesco.org/ai-fellowship",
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

    assert result["publication_url"] == "https://www.unesco.org/ai-fellowship"
    assert result["international_individual_eligibility"] == "NOT_STATED"
    assert result["funding_coverage"] == "NOT_SPECIFIED"
    assert result["match_level"] == "POTENTIAL"
    assert result["source_verification_status"] == "WEB_LINK_ONLY"
    assert result["source_use_mode"] == "LINK_ONLY"
    assert "n'a pas ouvert ni analysé" in result["attribution"]
    assert any(
        "page d'origine n'a pas été consultée" in warning
        for warning in result["warnings"]
    )
    assert result["eligibility_text"] is None


def test_official_inspection_budget_prioritizes_missing_benin_eligibility() -> None:
    def lead(url: str, relevance: str) -> dict:
        return {
            "publication_url": url,
            "metadata": {
                "_akin_web_search_lead": True,
                "search_provider": "tavily-search-v1",
                "discovery_relevance": relevance,
            },
        }

    irrelevant = lead("https://example.test/irrelevant", "IRRELEVANT")
    relevant = lead("https://example.test/relevant", "RELEVANT")
    weak = lead("https://example.test/weak", "WEAK")
    ranked = [
        {"item": irrelevant, "score": 100},
        {"item": relevant, "score": 10},
        {"item": weak, "score": 20},
    ]

    selected = agent_service._select_official_page_inspection_candidates(
        ranked, {"benin_preference": True}, limit=2
    )

    assert selected == [relevant, weak]
    assert "benin_eligibility_missing" in relevant["metadata"][
        "official_page_inspection_reason"
    ]
    assert relevant["metadata"]["official_page_inspection_priority"] > weak[
        "metadata"
    ]["official_page_inspection_priority"]


def test_official_inspection_budget_prioritizes_missing_funding_evidence() -> None:
    confirmed = {
        "publication_url": "https://example.test/funding-confirmed",
        "metadata": {
            "_akin_web_search_lead": True,
            "search_provider": "tavily-search-v1",
            "official_page_field_statuses": [
                {
                    "field_path": "funding.description",
                    "status": "EXPLICIT",
                    "evidence_status": "CONFIRMED",
                }
            ],
        },
    }
    unknown = {
        "publication_url": "https://example.test/funding-unknown",
        "metadata": {
            "_akin_web_search_lead": True,
            "search_provider": "tavily-search-v1",
            "discovery_relevance": "RELEVANT",
        },
    }

    selected = agent_service._select_official_page_inspection_candidates(
        [
            {"item": confirmed, "score": 100},
            {"item": unknown, "score": 10},
        ],
        {"funding_preference": True},
        limit=1,
    )

    assert selected == [unknown]
    assert "funding_evidence_gap" in unknown["metadata"][
        "official_page_inspection_reason"
    ]


def test_official_inspection_selection_skips_inspected_duplicates_and_other_sources() -> None:
    already_inspected = {
        "publication_url": "https://example.test/seen",
        "metadata": {
            "_akin_web_search_lead": True,
            "search_provider": "tavily-search-v1",
            "official_page_inspection_status": "INSPECTED",
        },
    }
    first = {
        "publication_url": "https://example.test/new",
        "metadata": {
            "_akin_web_search_lead": True,
            "search_provider": "tavily-search-v1",
            "discovery_relevance": "RELEVANT",
        },
    }
    duplicate = {"publication_url": "https://example.test/new", "metadata": dict(first["metadata"])}
    other_provider = {
        "publication_url": "https://example.test/other",
        "metadata": {"_akin_web_search_lead": True, "search_provider": "other"},
    }

    selected = agent_service._select_official_page_inspection_candidates(
        [
            {"item": already_inspected, "score": 100},
            {"item": first, "score": 10},
            {"item": duplicate, "score": 9},
            {"item": other_provider, "score": 100},
        ],
        {},
    )

    assert selected == [first]
    assert agent_service._select_official_page_inspection_candidates(
        [{"item": first, "score": 10}], {}, limit=0
    ) == []


@pytest.mark.asyncio
async def test_official_page_inspection_promotes_only_governed_source_facts(
    monkeypatch,
) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "internal-test-token"
    )
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "http://agent.test")
    lead = agent_service._web_search_result_item(
        {
            "title": "École d’été sur l’intelligence artificielle",
            "url": "https://eeia.example.test/programme",
        },
        source_id=source_id,
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-30T12:00:00Z",
    )
    assert lead is not None

    payload = {
        "provider_source_id": "01a29233-74a7-7608-9f93-3483853fa4d5",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_title": "Programme officiel",
        "page_description": "Présentation du programme.",
        "page_url": "https://eeia.example.test/programme",
        "fetched_at": "2026-12-30T12:05:00Z",
        "fields": [
            {
                "field_path": "application.opening_date",
                "status": "explicit",
                "facts": [
                    {
                        "value": "2027-03-01",
                        "quote": "Ouverture des candidatures : 1er mars 2027.",
                        "source_url": "https://eeia.example.test/programme",
                        "observed_at": "2026-12-30T12:05:00Z",
                        "locator": "body_text",
                    }
                ],
            },
            {
                "field_path": "opportunity.organizer",
                "status": "explicit",
                "facts": [
                    {
                        "value": "Fondation Vallet",
                        "quote": "Organisé par : Fondation Vallet.",
                        "source_url": "https://eeia.example.test/programme",
                        "observed_at": "2026-12-30T12:05:00Z",
                        "locator": "body_text",
                    }
                ],
            },
            {
                "field_path": "application.deadline",
                "status": "explicit",
                "facts": [
                    {
                        "value": "2027-03-31",
                        "quote": "Date limite : 31 mars 2027.",
                        "source_url": "https://eeia.example.test/programme",
                        "observed_at": "2026-12-30T12:05:00Z",
                        "locator": "body_text",
                    }
                ],
            },
            {
                "field_path": "eligibility.countries",
                "status": "explicit",
                "facts": [
                    {
                        "value": "Bénin, Togo et Sénégal",
                        "quote": "Pays éligibles : Bénin, Togo et Sénégal.",
                        "source_url": "https://eeia.example.test/programme",
                        "observed_at": "2026-12-30T12:05:00Z",
                        "locator": "body_text",
                    }
                ],
            },
            {
                "field_path": "opportunity.location",
                "status": "explicit",
                "facts": [
                    {
                        "value": "Godomey, Bénin",
                        "quote": "Lieu : Godomey, Bénin.",
                        "source_url": "https://eeia.example.test/programme",
                        "observed_at": "2026-12-30T12:05:00Z",
                        "locator": "body_text",
                    }
                ],
            },
            {
                "field_path": "eligibility.description",
                "status": "explicit",
                "facts": [
                    {
                        "value": "Être en Terminale scientifique ou à l’université.",
                        "quote": "Conditions d’admission : Être en Terminale scientifique ou à l’université.",
                        "source_url": "https://eeia.example.test/programme",
                        "observed_at": "2026-12-30T12:05:00Z",
                        "locator": "body_text",
                    }
                ],
            },
        ],
    }

    class InspectionClient(FakeAsyncClient):
        async def post(self, url: str, *, json: dict, headers: dict):
            self.post_calls.append({"url": url, "json": json, "headers": headers})
            return FakeUpstreamResponse(payload)

    client = InspectionClient(response=FakeUpstreamResponse({}))
    attempted, inspected = await agent_service._inspect_official_page_leads(
        client, [lead]
    )

    assert (attempted, inspected) == (1, 1)
    assert client.post_calls[0]["url"].endswith(
        "/api/v1/official-pages/inspect-for-akin"
    )
    assert client.post_calls[0]["json"] == {
        "page_url": "https://eeia.example.test/programme"
    }
    assert client.post_calls[0]["headers"]["Authorization"] == (
        "Bearer internal-test-token"
    )
    metadata = lead["metadata"]
    assert metadata["official_page_inspection_status"] == "INSPECTED"
    assert metadata["official_page_organizer"] == "Fondation Vallet"
    assert metadata["open_date"] == "2027-03-01"
    assert metadata["close_date"] == "2027-03-31"
    assert len(metadata["official_page_facts"]) == 5
    assert all("quote" not in fact for fact in metadata["official_page_facts"])
    assert all(
        fact["field_path"] != "eligibility.description"
        for fact in metadata["official_page_facts"]
    )
    assert metadata.get("official_page_title") is None
    assert metadata.get("official_page_description") is None

    plan = agent_service.plan_instruction("Recherche cette école d’été.")
    result = agent_service._result_item(
        agent_service._rank_catalog([lead], plan)[0], plan
    )
    assert result["source_verification_status"] == "OFFICIAL_PAGE_INSPECTED"
    assert result["source_use_mode"] == "GOVERNED_OFFICIAL_PAGE_INSPECTION"
    assert result["open_date"] == "01/03/2027"
    assert result["close_date"] == "31/03/2027"
    assert result["benin_specific_eligibility"] == "EXPLICITLY_CONFIRMED"
    assert result["benin_eligibility_evidence_status"] == "CONFIRMED"
    # A country list including Benin does not independently prove worldwide
    # international access or direct student eligibility.
    assert result["international_eligibility_evidence_status"] == "MISSING"
    assert result["agency"] == "Fondation Vallet"
    assert any(
        fact["field_path"] == "opportunity.organizer"
        and fact["value"] == "Fondation Vallet"
        and fact["status"] == "EXPLICIT"
        for fact in result["official_page_facts"]
    )
    assert any(
        fact["field_path"] == "opportunity.location"
        and fact["value"] == "Godomey, Bénin"
        for fact in result["official_page_facts"]
    )
    assert not any(
        "page d'origine n'a pas été consultée" in warning
        for warning in result["warnings"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "expected_status", "warning_fragment"),
    [
        (301, "PAGE_REDIRECTED", "ne suit pas automatiquement ce changement"),
        (302, "PAGE_REDIRECTED", "ne suit pas automatiquement ce changement"),
        (400, "INSPECTION_REJECTED", "a rejeté la demande"),
        (401, "SERVICE_AUTHENTICATION_FAILED", "n'a pas pu être authentifiée"),
        (408, "SERVICE_UNAVAILABLE", "temporairement indisponible"),
        (422, "PAGE_REJECTED", "a refusé cette adresse"),
        (429, "RATE_LIMITED", "limite de requêtes"),
        (500, "SERVICE_UNAVAILABLE", "temporairement indisponible"),
        (502, "SERVICE_UNAVAILABLE", "temporairement indisponible"),
        (503, "SERVICE_UNAVAILABLE", "temporairement indisponible"),
        (504, "SERVICE_UNAVAILABLE", "temporairement indisponible"),
    ],
)
async def test_official_inspection_maps_http_failures_to_safe_user_states(
    monkeypatch, status_code: int, expected_status: str, warning_fragment: str
) -> None:
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token"
    )
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test"
    )
    page_url = f"https://funding.example.test/status/{status_code}"
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code, json={"detail": "upstream failure"}, request=request
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert (attempted, inspected) == (1, 0)
    assert lead["metadata"]["official_page_inspection_status"] == expected_status
    result = agent_service._result_item(
        agent_service._rank_catalog(
            [lead], agent_service.plan_instruction("Trouve ce fellowship.")
        )[0],
        agent_service.plan_instruction("Trouve ce fellowship."),
    )
    assert any(warning_fragment in warning for warning in result["warnings"])
    assert result["source_verification_status"] == "WEB_LINK_ONLY"


@pytest.mark.asyncio
async def test_official_inspection_invalid_json_is_not_treated_as_verified(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token")
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test")
    page_url = "https://funding.example.test/invalid-json"
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"this is not JSON", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert (attempted, inspected) == (1, 0)
    assert lead["metadata"]["official_page_inspection_status"] == "INVALID_RESPONSE"
    assert not lead["metadata"].get("official_page_facts")
    plan = agent_service.plan_instruction("Trouve ce fellowship.")
    result = agent_service._result_item(agent_service._rank_catalog([lead], plan)[0], plan)
    assert result["source_verification_status"] == "WEB_LINK_ONLY"
    assert any("contrat attendu" in warning for warning in result["warnings"])


@pytest.mark.asyncio
async def test_official_inspection_transport_timeout_is_treated_as_temporary_unavailability(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token"
    )
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test"
    )
    page_url = "https://funding.example.test/timeout"
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("simulated local timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert (attempted, inspected) == (1, 0)
    assert lead["metadata"]["official_page_inspection_status"] == "SERVICE_UNAVAILABLE"


@pytest.mark.asyncio
async def test_official_inspection_never_exceeds_three_distinct_page_requests(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token"
    )
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test"
    )
    provider_source_id = "01a2b801-67ad-7476-8a49-deb5da6da4ac"
    leads = []
    for index in range(4):
        lead = agent_service._web_search_result_item(
            {
                "title": f"Research fellowship {index}",
                "url": f"https://funding.example.test/fellowship/{index}",
            },
            source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
            provider_id="tavily-search-v1",
            retrieved_at="2027-01-01T08:00:00Z",
        )
        assert lead is not None
        leads.append(lead)
    leads.insert(1, leads[0])  # Duplicate URLs must not consume an extra request.
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        page_url = request.read().decode().split('"page_url": "', 1)[1].split('"', 1)[0]
        calls.append(page_url)
        payload = {
            "provider_source_id": provider_source_id,
            "storage_allowed": True,
            "reporting_allowed": True,
            "page_url": page_url,
            "fetched_at": "2027-01-01T08:05:00Z",
            "fields": [],
        }
        return httpx.Response(200, json=payload, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, leads
        )

    assert (attempted, inspected) == (3, 3)
    assert len(calls) == 3
    assert len(set(calls)) == 3
    assert leads[-1]["metadata"].get("official_page_inspection_status") is None


@pytest.mark.asyncio
async def test_official_inspection_http_contract_uses_real_httpx_serialization(
    monkeypatch,
) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    page_url = "https://funding.example.test/fellowship?cohort=2027"
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token")
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test")
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id=source_id,
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None
    payload = {
        "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": page_url,
        "fetched_at": "2027-01-01T08:05:00Z",
        "fields": [
            {
                "field_path": "funding.description",
                "status": "explicit",
                "reason": None,
                "facts": [
                    {
                        "value": "USD 5,000 / month; stipend support stated",
                        "source_url": page_url,
                        "observed_at": "2027-01-01T08:05:00Z",
                        "locator": "body_text",
                    }
                ],
            },
            {
                "field_path": "application.requirements",
                "status": "explicit",
                "reason": None,
                "facts": [
                    {
                        "value": "Passport; transcript; motivation letter",
                        "source_url": page_url,
                        "observed_at": "2027-01-01T08:05:00Z",
                        "locator": "body_text",
                    }
                ],
            },
        ],
    }
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=payload, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert (attempted, inspected) == (1, 1)
    assert len(requests) == 1
    request = requests[0]
    assert request.method == "POST"
    assert str(request.url) == (
        "https://agent.contract.test/api/v1/official-pages/inspect-for-akin"
    )
    assert request.headers["Authorization"] == "Bearer http-contract-token"
    assert request.headers["Content-Type"].startswith("application/json")
    assert request.read() == (
        b'{"page_url": "https://funding.example.test/fellowship?cohort=2027"}'
    )
    assert lead["metadata"]["official_page_inspection_status"] == "INSPECTED"
    assert lead["metadata"]["official_page_facts"][0]["field_path"] == "funding.description"
    # Application material is intentionally not in the allowlist.
    assert len(lead["metadata"]["official_page_facts"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("response_payload", "expected_status"),
    [
        (
            {
                "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
                "storage_allowed": True,
                "reporting_allowed": True,
                "page_url": "https://other.example.test/fellowship",
                "fetched_at": "2027-01-01T08:05:00Z",
                "fields": [],
            },
            "INVALID_RESPONSE",
        ),
        (
            {
                "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
                "storage_allowed": True,
                "reporting_allowed": False,
                "page_url": "https://funding.example.test/fellowship",
                "fetched_at": "2027-01-01T08:05:00Z",
                "fields": [
                    {
                        "field_path": "funding.description",
                        "status": "explicit",
                        "facts": [
                            {
                                "value": "USD 5,000 / month",
                                "source_url": "https://funding.example.test/fellowship",
                            }
                        ],
                    }
                ],
            },
            "REPORTING_NOT_APPROVED",
        ),
    ],
)
async def test_official_inspection_http_contract_rejects_wrong_page_or_unapproved_reporting(
    monkeypatch, response_payload: dict, expected_status: str
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token")
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test")
    page_url = "https://funding.example.test/fellowship"
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=response_payload, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert attempted == 1
    assert inspected == 0
    assert lead["metadata"]["official_page_inspection_status"] == expected_status
    assert not lead["metadata"].get("official_page_facts")


@pytest.mark.asyncio
async def test_official_inspection_blocks_raw_funding_prose_even_from_a_valid_http_response(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token")
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test")
    page_url = "https://funding.example.test/fellowship"
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None
    payload = {
        "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": page_url,
        "fetched_at": "2027-01-01T08:05:00Z",
        "fields": [
            {
                "field_path": "funding.description",
                "status": "explicit",
                "facts": [
                    {
                        "value": "A comprehensive support package is provided to selected fellows.",
                        "source_url": page_url,
                        "observed_at": "2027-01-01T08:05:00Z",
                        "locator": "body_text",
                    }
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert (attempted, inspected) == (1, 1)
    assert lead["metadata"]["official_page_facts"] == []
    assert lead["metadata"]["official_page_field_statuses"][0]["evidence_status"] == "UNVERIFIED"
    result = agent_service._result_item(
        {
            "item": lead,
            "score": 1,
            "query_score": 1,
            "category_match": True,
            "related_category": False,
            "reasons": [],
        },
        {"funding_preference": True},
    )
    assert result["funding_evidence_status"] == "UNVERIFIED"
    assert not any(
        "comprehensive support package" in warning for warning in result["warnings"]
    )


@pytest.mark.asyncio
async def test_official_inspection_requires_storage_permission_before_accepting_facts(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token")
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test")
    page_url = "https://funding.example.test/no-storage"
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None
    payload = {
        "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
        "storage_allowed": False,
        "reporting_allowed": True,
        "page_url": page_url,
        "fetched_at": "2027-01-01T08:05:00Z",
        "fields": [
            {
                "field_path": "funding.description",
                "status": "explicit",
                "facts": [
                    {
                        "value": "USD 5,000 / month; stipend support stated",
                        "source_url": page_url,
                        "observed_at": "2027-01-01T08:05:00Z",
                        "locator": "body_text",
                    }
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert (attempted, inspected) == (1, 0)
    assert lead["metadata"]["official_page_inspection_status"] == "STORAGE_NOT_APPROVED"
    assert lead["metadata"]["official_page_storage_allowed"] is False
    assert lead["metadata"]["official_page_reporting_allowed"] is False
    assert lead["metadata"].get("official_page_facts", []) == []
    result = agent_service._result_item(
        agent_service._rank_catalog([lead], agent_service.plan_instruction("Trouve ce fellowship."))[0],
        agent_service.plan_instruction("Trouve ce fellowship."),
    )
    assert result["official_page_storage_allowed"] is False
    assert any("conservation des faits" in warning for warning in result["warnings"])


@pytest.mark.asyncio
async def test_official_inspection_never_promotes_facts_from_a_missing_field_status(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token")
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test")
    page_url = "https://funding.example.test/fellowship"
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None
    payload = {
        "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": page_url,
        "fetched_at": "2027-01-01T08:05:00Z",
        "fields": [
            {
                "field_path": "funding.description",
                "status": "missing",
                "reason": "No labelled funding facts were found.",
                "facts": [
                    {
                        "value": "full funding stated",
                        "source_url": page_url,
                        "observed_at": "2027-01-01T08:05:00Z",
                        "locator": "body_text",
                    }
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert (attempted, inspected) == (1, 1)
    assert lead["metadata"]["official_page_facts"] == []
    assert lead["metadata"]["official_page_field_statuses"][0]["evidence_status"] == "MISSING"
    assert agent_service._funding_evidence_status(
        "NOT_SPECIFIED", lead["metadata"]
    ) == "MISSING"


@pytest.mark.asyncio
async def test_official_inspection_discards_facts_without_valid_timestamp_or_locator(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token")
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test")
    page_url = "https://funding.example.test/fellowship"
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None
    payload = {
        "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": page_url,
        "fetched_at": "2027-01-01T08:05:00Z",
        "fields": [
            {
                "field_path": "funding.description",
                "status": "explicit",
                "facts": [
                    {
                        "value": "USD 5,000 / month",
                        "source_url": page_url,
                        "observed_at": "not-a-timestamp",
                        "locator": "body_text",
                    },
                    {
                        "value": "stipend support stated",
                        "source_url": page_url,
                        "observed_at": "2027-01-01T08:05:00Z",
                        "locator": "",
                    },
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert (attempted, inspected) == (1, 1)
    assert lead["metadata"]["official_page_facts"] == []
    assert lead["metadata"]["official_page_field_statuses"][0]["evidence_status"] == "UNVERIFIED"
    assert agent_service._funding_evidence_status(
        "NOT_SPECIFIED", lead["metadata"]
    ) == "UNVERIFIED"


@pytest.mark.asyncio
async def test_official_inspection_rejects_duplicate_or_unknown_field_statuses(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token")
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test")
    page_url = "https://funding.example.test/fellowship"
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None
    fields = [
        {
            "field_path": "funding.description",
            "status": "explicit",
            "facts": [],
        },
        {
            "field_path": "funding.description",
            "status": "missing",
            "facts": [],
        },
    ]
    payload = {
        "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": page_url,
        "fetched_at": "2027-01-01T08:05:00Z",
        "fields": fields,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert (attempted, inspected) == (1, 0)
    assert lead["metadata"]["official_page_inspection_status"] == "INVALID_RESPONSE"
    assert not lead["metadata"].get("official_page_facts")


@pytest.mark.asyncio
async def test_official_inspection_http_contract_discards_cross_origin_fact_attribution(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "http-contract-token")
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.contract.test")
    page_url = "https://funding.example.test/fellowship"
    lead = agent_service._web_search_result_item(
        {"title": "Research fellowship", "url": page_url},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None
    payload = {
        "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": page_url,
        "fetched_at": "2027-01-01T08:05:00Z",
        "fields": [
            {
                "field_path": "funding.description",
                "status": "explicit",
                "facts": [
                    {
                        "value": "USD 5,000 / month",
                        "source_url": "https://attacker.example.test/fake",
                        "observed_at": "2027-01-01T08:05:00Z",
                        "locator": "body_text",
                    }
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        attempted, inspected = await agent_service._inspect_official_page_leads(
            client, [lead]
        )

    assert (attempted, inspected) == (1, 1)
    assert lead["metadata"]["official_page_facts"] == []
    assert lead["metadata"]["official_page_field_statuses"][0]["evidence_status"] == "UNVERIFIED"


@pytest.mark.asyncio
async def test_official_funding_facts_are_exposed_without_inventing_funding_coverage() -> None:
    lead = agent_service._web_search_result_item(
        {
            "title": "Bourse de recherche en intelligence artificielle",
            "url": "https://funding.example.test/fellowship",
        },
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-31T12:00:00Z",
    )
    assert lead is not None
    payload = {
        "provider_source_id": "01a29233-74a7-7608-9f93-3483853fa4d5",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": "https://funding.example.test/fellowship",
        "fetched_at": "2027-01-01T08:00:00Z",
        "fields": [
            {
                "field_path": "funding.description",
                "status": "explicit",
                "facts": [
                    {
                        "value": "USD 5,000.50 / month; tuition support stated; stipend support stated",
                        "source_url": "https://funding.example.test/fellowship",
                        "observed_at": "2027-01-01T08:00:00Z",
                        "locator": "body_text",
                    }
                ],
            }
        ],
    }

    class InspectionClient(FakeAsyncClient):
        async def post(self, url: str, *, json: dict, headers: dict):
            return FakeUpstreamResponse(payload)

    attempted, inspected = await agent_service._inspect_official_page_leads(
        InspectionClient(response=FakeUpstreamResponse({})), [lead]
    )
    assert (attempted, inspected) == (1, 1)
    metadata = lead["metadata"]
    assert metadata["official_page_inspection_status"] == "INSPECTED"
    assert metadata["official_page_field_statuses"] == [
        {
            "field_path": "funding.description",
            "status": "EXPLICIT",
            "reason": "",
            "evidence_status": "CONFIRMED",
        }
    ]
    assert metadata["official_page_facts"][0]["value"] == (
        "USD 5,000.50 / month; tuition support stated; stipend support stated"
    )

    result = agent_service._result_item(
        {
            "item": lead,
            "score": 1,
            "query_score": 1,
            "category_match": True,
            "related_category": False,
            "reasons": [],
        },
        {"funding_preference": True},
    )
    # Official financial facts must not silently rewrite the catalogue coverage enum.
    assert result["funding_coverage"] == "NOT_SPECIFIED"
    assert result["funding_evidence_status"] == "CONFIRMED"
    assert result["funding_evidence_source"] == "OFFICIAL_PAGE_FIELD_ASSESSMENT"
    assert result["source_verification_status"] == "OFFICIAL_PAGE_INSPECTED"
    assert any(
        "couverture totale des frais n'est pas établie" in warning
        for warning in result["warnings"]
    )


@pytest.mark.asyncio
async def test_official_page_inspection_keeps_conflicting_deadlines_unresolved() -> (
    None
):
    lead = agent_service._web_search_result_item(
        {
            "title": "Appel à projets AUF",
            "url": "https://appels-propositions.auf.org/appel-test",
        },
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-31T12:00:00Z",
    )
    assert lead is not None
    payload = {
        "provider_source_id": "01a2cd44-f17b-71aa-9d11-f1653eda5e98",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": "https://appels-propositions.auf.org/appel-test",
        "fetched_at": "2026-12-31T12:00:00Z",
        "fields": [
            {
                "field_path": "application.deadline",
                "status": "conflicting",
                "facts": [
                    {
                        "value": "2027-01-17",
                        "source_url": "https://appels-propositions.auf.org/appel-test",
                        "observed_at": "2026-12-31T12:00:00Z",
                        "locator": "body_text",
                    },
                    {
                        "value": "2027-02-19",
                        "source_url": "https://appels-propositions.auf.org/appel-test",
                        "observed_at": "2026-12-31T12:00:00Z",
                        "locator": "body_text",
                    },
                ],
            }
        ],
    }

    class InspectionClient(FakeAsyncClient):
        async def post(self, url: str, *, json: dict, headers: dict):
            self.post_calls.append({"url": url, "json": json, "headers": headers})
            return FakeUpstreamResponse(payload)

    attempted, inspected = await agent_service._inspect_official_page_leads(
        InspectionClient(response=FakeUpstreamResponse({})), [lead]
    )
    assert (attempted, inspected) == (1, 1)
    assert lead["metadata"].get("close_date") is None
    assert lead["metadata"].get("official_page_facts", []) == []
    assert any(
        field["field_path"] == "application.deadline"
        and field["status"] == "CONFLICTING"
        for field in lead["metadata"]["official_page_field_statuses"]
    )

    # This test isolates conflict handling; directory filtering has its own tests.
    lead["metadata"]["_akin_directory_resource"] = False
    plan = agent_service.plan_instruction("Trouve cet appel à projets AUF.")
    result = agent_service._result_item(
        {
            "item": lead,
            "score": 1,
            "query_score": 1,
            "category_match": True,
            "related_category": False,
            "reasons": [],
        },
        plan,
    )
    assert result["close_date"] is None
    assert "contradictoires" in result["application_status_label"]
    assert any(
        "plusieurs dates limites contradictoires" in warning
        for warning in result["warnings"]
    )


@pytest.mark.asyncio
async def test_official_page_inspection_withholds_facts_without_redistribution_permission() -> (
    None
):
    lead = agent_service._web_search_result_item(
        {
            "title": "Appel à projets AUF",
            "url": "https://appels-propositions.auf.org/appel-test",
        },
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-31T12:00:00Z",
    )
    assert lead is not None
    payload = {
        "provider_source_id": "01a2cd44-f17b-71aa-9d11-f1653eda5e98",
        "storage_allowed": True,
        "reporting_allowed": False,
        "page_url": "https://appels-propositions.auf.org/appel-test",
        "fetched_at": "2026-12-31T12:00:00Z",
        "fields": [
            {
                "field_path": "application.deadline",
                "status": "conflicting",
                "facts": [],
            }
        ],
    }

    class InspectionClient(FakeAsyncClient):
        async def post(self, url: str, *, json: dict, headers: dict):
            self.post_calls.append({"url": url, "json": json, "headers": headers})
            return FakeUpstreamResponse(payload)

    attempted, inspected = await agent_service._inspect_official_page_leads(
        InspectionClient(response=FakeUpstreamResponse({})), [lead]
    )
    assert (attempted, inspected) == (1, 0)
    assert (
        lead["metadata"]["official_page_inspection_status"] == "REPORTING_NOT_APPROVED"
    )
    assert lead["metadata"].get("official_page_facts", []) == []

    plan = agent_service.plan_instruction("Trouve cet appel à projets AUF.")
    result = agent_service._result_item(
        {
            "item": lead,
            "score": 1,
            "query_score": 1,
            "category_match": True,
            "related_category": False,
            "reasons": [],
        },
        plan,
    )
    assert result["source_verification_status"] == "WEB_LINK_ONLY"
    assert any(
        "l'organisateur n'a pas autorisé" in warning for warning in result["warnings"]
    )


@pytest.mark.asyncio
async def test_official_page_inspection_permission_denial_keeps_link_unverified() -> (
    None
):
    lead = agent_service._web_search_result_item(
        {
            "title": "Research fellowship",
            "url": "https://provider.example.test/fellowship",
        },
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-30T12:00:00Z",
    )
    assert lead is not None

    class ForbiddenClient(FakeAsyncClient):
        async def post(self, url: str, *, json: dict, headers: dict):
            self.post_calls.append({"url": url, "json": json, "headers": headers})
            return FakeUpstreamResponse({"detail": "not approved"}, status_code=403)

    attempted, inspected = await agent_service._inspect_official_page_leads(
        ForbiddenClient(response=FakeUpstreamResponse({})), [lead]
    )

    assert (attempted, inspected) == (1, 0)
    assert (
        lead["metadata"]["official_page_inspection_status"]
        == "SOURCE_PERMISSION_DENIED"
    )
    plan = agent_service.plan_instruction("Trouve ce fellowship.")
    result = agent_service._result_item(
        agent_service._rank_catalog([lead], plan)[0], plan
    )
    assert result["source_verification_status"] == "WEB_LINK_ONLY"
    assert any(
        "La gouvernance de la source n'autorise pas" in warning
        for warning in result["warnings"]
    )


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


def test_discover_only_search_accepts_title_and_url_without_external_page_content() -> (
    None
):
    lead = agent_service._web_search_result_item(
        {
            "title": "AI research fellowship for students",
            "url": "https://research.example.org/opportunities/ai-fellowship",
        },
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-28T12:00:00Z",
    )
    assert lead is not None
    assert lead["metadata"]["source_use_mode"] == "LINK_ONLY"
    assert lead["metadata"]["search_excerpt"] is None
    assert lead["metadata"]["eligibility_text"] is None
    assert lead["classification"]["opportunity_type"] == "UNCLASSIFIED"
    assert lead["metadata"]["study_level"] is None
    assert lead["published_at"] is None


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
                    "url": "https://www.unesco.org/ai-scholarship",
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
    assert items[0]["metadata"]["source_use_mode"] == "LINK_ONLY"
    assert items[0]["metadata"]["search_excerpt"] is None
    assert items[0]["metadata"]["eligibility_text"] is None
    assert items[0]["classification"]["opportunity_type"] == "UNCLASSIFIED"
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
@pytest.mark.parametrize(
    ("inspection_enabled", "expected_inspection_calls"),
    [(False, 0), (True, 1)],
)
async def test_execute_instruction_respects_official_inspection_feature_gate(
    monkeypatch, inspection_enabled: bool, expected_inspection_calls: int
) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    monkeypatch.setattr(agent_service, "plan_with_gemini", lambda _message: _none())
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id)
    monkeypatch.setattr(
        settings,
        "OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED",
        inspection_enabled,
    )
    lead = agent_service._web_search_result_item(
        {
            "title": "Fully funded AI research fellowship",
            "url": "https://funding.example.test/ai-fellowship",
        },
        source_id=source_id,
        provider_id="tavily-search-v1",
        retrieved_at="2027-01-01T08:00:00Z",
    )
    assert lead is not None

    async def fake_catalog(_client):
        return [], True, 1, 0

    async def fake_web_discovery(*_args, **_kwargs):
        return [lead], None, True, {"general_web": 1}

    async def fake_x_discovery(*_args, **_kwargs):
        return [], None, False

    inspection_calls: list[list[dict]] = []

    async def fake_inspection(_client, candidates):
        inspection_calls.append(candidates)
        for candidate in candidates:
            candidate["metadata"]["official_page_inspection_status"] = "INSPECTED"
            candidate["metadata"]["official_page_url"] = candidate["publication_url"]
            candidate["metadata"]["official_page_facts"] = []
            candidate["metadata"]["official_page_field_statuses"] = []
        return len(candidates), len(candidates)

    class NoNetworkClient:
        def __init__(self, **kwargs):
            self.options = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return None

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", NoNetworkClient)
    monkeypatch.setattr(agent_service, "_fetch_catalog", fake_catalog)
    monkeypatch.setattr(
        agent_service, "_fetch_multi_source_web_discovery", fake_web_discovery
    )
    monkeypatch.setattr(agent_service, "_fetch_x_recent_search_leads", fake_x_discovery)
    monkeypatch.setattr(agent_service, "_inspect_official_page_leads", fake_inspection)

    result = await agent_service.execute_instruction(
        "Trouve des bourses en IA entièrement financées explicitement confirmées"
    )

    assert len(inspection_calls) == expected_inspection_calls
    inspection_step = next(
        (step for step in result["steps"] if step["id"] == "official_page_inspection"),
        None,
    )
    if inspection_enabled:
        assert inspection_step is not None
        assert "official_page.inspect" in result["tools_used"]
        assert result["results"][0]["source_verification_status"] == "OFFICIAL_PAGE_INSPECTED"
    else:
        assert inspection_step is None
        assert "official_page.inspect" not in result["tools_used"]
        assert result["results"][0]["source_verification_status"] == "WEB_LINK_ONLY"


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
        "Piste Web non vérifiée" in warning
        for warning in result["results"][0]["warnings"]
    )
    assert result["result_summary"]["catalog_count"] == 0
    assert result["result_summary"]["web_search_count"] == 1
    assert result["result_summary"]["web_search_family_counts"] == {"general_web": 1}
    assert result["results"][0]["discovery_family"] == "general_web"
    assert "web_search.search" in result["tools_used"]
    assert any(step["id"] == "web_search" for step in result["steps"])
    assert clients[0].post_calls[0]["json"]["query"] == "artificial intelligence"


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
        if candidate["item"].get("metadata", {}).get("_akin_web_search_lead") is True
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
            if url.endswith("/api/v1/search/plan"):
                return FakeUpstreamResponse(
                    {
                        "plan_version": "search-plan-v1",
                        "provider_calls_executed": 0,
                        "unexpanded_category_languages": [],
                        "queries": [
                            {
                                "query_id": "q001",
                                "query": query,
                                "language": "fr",
                                "family": "original",
                                "category": None,
                                "rationale": "Original request.",
                                "criteria_refs": ["intent"],
                            },
                            {
                                "query_id": "q002",
                                "query": "bourse intelligence artificielle",
                                "language": "fr",
                                "family": "category_expansion",
                                "category": "scholarship",
                                "rationale": "French scholarship expansion.",
                                "criteria_refs": ["categories.scholarship"],
                            },
                        ],
                    }
                )
            payload = web_search.json().copy()
            payload["query"] = json["query"]
            return FakeUpstreamResponse(payload)

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", SearchClient)

    result = await agent_service.execute_instruction(query)
    displayed_web_items = [
        item
        for item in result["results"]
        if item["source_item_id"].startswith("web-search:")
    ]

    assert result["result_count"] == 10
    assert result["result_summary"]["candidate_count"] == 22
    assert result["result_summary"]["web_search_count"] == 10
    assert result["result_summary"]["web_search_displayed_count"] == 3
    assert result["result_summary"]["catalog_displayed_count"] == 7
    assert result["result_summary"]["source"] == "Catalogue officiel + Web search"
    assert len(displayed_web_items) == 3
    assert all(item["match_level"] == "POTENTIAL" for item in displayed_web_items)
    assert all(
        any("Piste Web non vérifiée" in warning for warning in item["warnings"])
        for item in displayed_web_items
    )


@pytest.mark.asyncio
async def test_rate_limited_web_search_does_not_claim_web_as_a_result_source(
    monkeypatch,
) -> None:
    source_id = "01a2b7c3-bed6-735e-94e9-eb0e9b91e40f"
    monkeypatch.setattr(agent_service, "plan_with_gemini", lambda _message: _none())
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id)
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
            if url.endswith("/api/v1/search/plan"):
                return FakeUpstreamResponse(
                    {
                        "plan_version": "search-plan-v1",
                        "provider_calls_executed": 0,
                        "unexpanded_category_languages": [],
                        "queries": [
                            {
                                "query_id": "q001",
                                "query": "Trouve un fellowship en intelligence artificielle",
                                "language": "fr",
                                "family": "original",
                                "category": None,
                                "rationale": "Original request.",
                                "criteria_refs": ["intent"],
                            }
                        ],
                    }
                )
            return RateLimitedResponse({"detail": "rate limit reached"})

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", SearchClient)

    result = await agent_service.execute_instruction(
        "Trouve un fellowship en intelligence artificielle"
    )

    assert result["result_summary"]["catalog_count"] == 1
    assert result["result_summary"]["web_search_count"] == 0
    assert result["result_summary"]["source"] == "Catalogue officiel"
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


def test_application_deadline_parser_supports_grants_gov_iso_and_unambiguous_french_dates() -> (
    None
):
    from datetime import date

    # Ambiguous slash dates keep the documented Grants.gov MM/DD/YYYY convention.
    assert agent_service._parse_source_date("05/07/2027") == date(2027, 5, 7)
    assert agent_service._parse_source_date("2027-05-07") == date(2027, 5, 7)
    assert agent_service._parse_source_date("2027-05-07T20:00:00Z") == date(2027, 5, 7)
    # Day-first numeric dates are accepted when the month-first reading is impossible.
    assert agent_service._parse_source_date("31/12/2027") == date(2027, 12, 31)
    assert agent_service._parse_source_date("31-12-2027") == date(2027, 12, 31)
    assert agent_service._parse_source_date("31.12.2027") == date(2027, 12, 31)
    assert agent_service._parse_source_date("05.07.2027") is None
    assert agent_service._parse_source_date("not-a-date") is None


def test_program_schedule_dates_and_cohort_are_separate_from_application_deadline() -> (
    None
):
    item = _item(title="AI fellowship 2027 cohort")
    item["metadata"].update(
        {
            "cohort_name": "2027 intake",
            "program_start_date": "2027-09-01",
            "program_end_date": "2028-06-30",
        }
    )
    item["metadata"].pop("close_date", None)

    assert agent_service._application_deadline(item["metadata"]) is None
    assert agent_service._application_status(item) == "DEADLINE_NOT_SPECIFIED"

    plan = agent_service.plan_instruction("Trouve des bourses")
    result = agent_service._result_item(
        agent_service._rank_catalog([item], plan)[0], plan
    )

    assert result["close_date"] is None
    assert result["cohort_label"] == "2027 intake"
    assert result["program_start_date"] == "01/09/2027"
    assert result["program_end_date"] == "30/06/2028"


def test_program_end_date_never_closes_applications() -> None:
    item = _item(title="Long-running research programme")
    item["metadata"].update({"program_end_date": "2026-12-01"})
    item["metadata"].pop("close_date", None)

    assert agent_service._application_deadline(item["metadata"]) is None
    assert agent_service._application_status(item) == "DEADLINE_NOT_SPECIFIED"


def test_expired_application_deadlines_are_excluded_from_active_results() -> None:
    expired = _item(title="Expired AI scholarship")
    expired["metadata"]["close_date"] = "12/27/2026"
    still_open = _item(title="Open AI fellowship")
    still_open["metadata"]["close_date"] = "12/29/2099"
    upcoming = _item(title="Upcoming AI fellowship")
    upcoming["metadata"]["open_date"] = "12/29/2099"
    deadline_unknown = _item(title="Undated AI grant")

    assert agent_service._application_status(expired) == "CLOSED"
    assert agent_service._application_status(still_open) == "OPEN_UNTIL_DATE"
    assert agent_service._application_status(upcoming) == "UPCOMING"
    assert (
        agent_service._application_status(deadline_unknown) == "DEADLINE_NOT_SPECIFIED"
    )

    plan = agent_service.plan_instruction("Trouve des bourses")
    results = agent_service._filter_catalog(
        [expired, still_open, upcoming, deadline_unknown],
        plan,
    )

    titles = [item["title"] for item in results]
    assert "Expired AI scholarship" not in titles
    assert "Open AI fellowship" in titles
    assert "Upcoming AI fellowship" in titles
    assert "Undated AI grant" in titles


def test_continuous_applications_require_an_explicit_source_signal() -> None:
    posted = _item(title="Posted opportunity")
    posted["metadata"]["opportunity_status"] = "posted"
    continuous = _item(title="Rolling applications")
    continuous["metadata"]["accepting_applications_on_rolling_basis"] = True

    assert agent_service._application_status(posted) == "DEADLINE_NOT_SPECIFIED"
    assert agent_service._application_status(continuous) == "CONTINUOUS_APPLICATIONS"


def test_result_item_explains_unknown_deadlines_and_old_publications() -> None:
    from datetime import date

    item = _item(title="Old AI fellowship")
    item["published_at"] = "2019-07-29"
    item["source_updated_at"] = "2019-07-29"
    item["metadata"].pop("close_date", None)
    plan = agent_service.plan_instruction("Trouve des bourses")
    candidate = agent_service._rank_catalog([item], plan)[0]

    result = agent_service._result_item(candidate, plan)

    assert result["application_status"] == "DEADLINE_NOT_SPECIFIED"
    assert result["application_status_label"] == (
        "Date limite non précisée par la source"
    )
    assert result["publication_freshness"] == "OLD_PUBLICATION_STATUS_UNCONFIRMED"
    assert any(
        "ouverture actuelle doit être vérifiée" in warning
        for warning in result["warnings"]
    )
    assert any("publication est ancienne" in warning for warning in result["warnings"])


def test_continuous_status_label_says_it_is_source_confirmed() -> None:
    item = _item(title="Rolling AI fellowship")
    item["metadata"]["application_status"] = "rolling"
    plan = agent_service.plan_instruction("Trouve des bourses")
    candidate = agent_service._rank_catalog([item], plan)[0]

    result = agent_service._result_item(candidate, plan)

    assert result["application_status"] == "CONTINUOUS_APPLICATIONS"
    assert "confirmées par la source" in result["application_status_label"]


def test_old_undated_publications_are_deprioritized_not_mislabelled_closed() -> None:
    old = _item(title="Artificial Intelligence Scholarship")
    old["published_at"] = "2019-07-29"
    old["source_updated_at"] = "2019-07-29"
    old["metadata"].pop("close_date", None)
    recent = _item(title="Artificial Intelligence Scholarship")
    recent["published_at"] = "2026-12-01"
    recent["source_updated_at"] = "2026-12-02"
    recent["metadata"].pop("close_date", None)

    plan = agent_service.plan_instruction("Trouve des bourses")
    ranked = agent_service._rank_catalog([old, recent], plan)

    assert [candidate["item"] for candidate in ranked] == [recent, old]
    old_result = agent_service._result_item(ranked[1], plan)
    assert old_result["application_status"] == "DEADLINE_NOT_SPECIFIED"
    assert old_result["publication_freshness"] == "OLD_PUBLICATION_STATUS_UNCONFIRMED"
    assert any("dépriorisée" in reason for reason in ranked[1]["reasons"])


def test_result_item_formats_grants_gov_dates_for_french_readers() -> None:
    item = _item(title="Upcoming AI fellowship")
    item["metadata"]["open_date"] = "01/15/2027"
    item["metadata"]["close_date"] = "05/07/2027"
    plan = agent_service.plan_instruction("Trouve des bourses")
    candidate = agent_service._rank_catalog([item], plan)[0]

    result = agent_service._result_item(candidate, plan)

    assert result["open_date"] == "15/01/2027"
    assert result["close_date"] == "07/05/2027"


def test_future_deadline_does_not_claim_that_applications_are_already_open() -> None:
    item = _item(title="AI fellowship with a future deadline")
    item["metadata"]["close_date"] = "12/31/2099"
    plan = agent_service.plan_instruction("Trouve des bourses")
    candidate = agent_service._rank_catalog([item], plan)[0]

    result = agent_service._result_item(candidate, plan)

    assert result["application_status"] == "OPEN_UNTIL_DATE"
    assert "ouverture actuelle à confirmer" in result["application_status_label"]
    assert any(
        "possibilité de candidater dès aujourd'hui reste à confirmer" in warning
        for warning in result["warnings"]
    )


def test_future_opening_date_is_explained_as_not_yet_open() -> None:
    item = _item(title="AI fellowship opening next year")
    item["metadata"]["open_date"] = "01/15/2099"
    plan = agent_service.plan_instruction("Trouve des bourses")
    candidate = agent_service._rank_catalog([item], plan)[0]

    result = agent_service._result_item(candidate, plan)

    assert result["application_status"] == "UPCOMING"
    assert "pas encore ouvertes" in result["application_status_label"]
    assert any(
        "ouverture future des candidatures le 15/01/2099" in warning
        for warning in result["warnings"]
    )


def test_beninese_student_individual_request_requires_confirmed_eligibility_and_student_path() -> (
    None
):
    message = (
        "Je recherche des bourses, stages de recherche et programmes internationaux "
        "accessibles aux étudiants béninois. Je souhaite uniquement des programmes "
        "auxquels je peux candidater individuellement, et non des financements "
        "réservés aux universités ou aux organisations."
    )
    plan = agent_service.plan_instruction(message)

    assert plan["international_preference"] is True
    assert plan["require_explicit_international_eligibility"] is False
    assert plan["require_benin_specific_eligibility"] is True
    assert plan["student_preference"] is True
    assert plan["require_explicit_student_target"] is False
    assert plan["require_individual_applicant"] is True


def test_individual_beninese_student_request_excludes_unknown_or_organization_only() -> (
    None
):
    plan = agent_service.plan_instruction(
        "Trouve des bourses accessibles aux étudiants béninois auxquelles je peux "
        "candidater individuellement, et non des financements réservés aux organisations."
    )
    confirmed = _item(
        title="Beninese students AI fellowship",
        audience="INDIVIDUALS",
        segments=["INDIVIDUALS", "STUDENTS"],
        student_relevance="DIRECT",
        international="EXPLICITLY_ALLOWED",
    )
    unknown_country = _item(
        title="AI student fellowship eligibility unknown",
        audience="INDIVIDUALS",
        segments=["INDIVIDUALS", "STUDENTS"],
        student_relevance="DIRECT",
        international="NOT_STATED",
    )
    organization_only = _item(
        title="AI university institutional grant",
        opportunity_type="RESEARCH_FUNDING",
        audience="ORGANIZATIONS",
        segments=["HIGHER_EDUCATION_INSTITUTIONS"],
        student_relevance="INDIRECT_INSTITUTIONAL",
        international="EXPLICITLY_ALLOWED",
    )
    no_student_path = _item(
        title="AI researcher fellowship, student status unknown",
        audience="INDIVIDUALS",
        segments=["INDIVIDUALS", "RESEARCHERS"],
        student_relevance="EARLY_CAREER_RESEARCH",
        international="EXPLICITLY_ALLOWED",
    )

    results = agent_service._filter_catalog(
        [confirmed, unknown_country, organization_only, no_student_path], plan
    )
    assert {item["title"] for item in results} == {
        confirmed["title"],
        unknown_country["title"],
        no_student_path["title"],
    }
    ranked = agent_service._rank_catalog([confirmed, unknown_country], plan)
    unknown_candidate = next(
        candidate
        for candidate in ranked
        if candidate["item"]["title"] == unknown_country["title"]
    )
    unknown_result = agent_service._result_item(unknown_candidate, plan)
    assert unknown_result["match_level"] == "POTENTIAL"
    assert unknown_result["benin_specific_eligibility"] == "NOT_STATED"
    assert any(
        "ne confirme pas l'admissibilité des candidats béninois" in warning
        for warning in unknown_result["warnings"]
    )
    uncertain_student = next(
        item for item in results if item["title"] == no_student_path["title"]
    )
    assert any(
        "ne confirme pas que les étudiants" in warning
        for warning in agent_service._result_item(
            next(c for c in agent_service._rank_catalog([no_student_path], plan)), plan
        )["warnings"]
    )


def test_ai_robotics_search_terms_ignore_constraints_and_presentation_words() -> None:
    plan = agent_service.plan_instruction(
        "Je recherche des bourses, stages et programmes en intelligence artificielle, "
        "machine learning, deep learning et robotique, accessibles aux étudiants "
        "béninois, avec une prise en charge financière complète."
    )
    assert set(plan["query_terms"]) == {
        "artificial intelligence",
        "machine learning",
        "deep learning",
        "robotics",
    }
    assert plan["categories"] == ["SCHOLARSHIP", "INTERNSHIP"]
    assert not set(plan["query_terms"]).intersection(
        {"premiere", "annee", "prise", "charge", "complete", "financiere", "beninois"}
    )


def test_benin_specific_eligibility_requires_source_country_evidence() -> None:
    plan = agent_service.plan_instruction(
        "Trouve des bourses accessibles aux étudiants béninois."
    )
    item = _item(
        title="Artificial Intelligence Student Scholarship",
        opportunity_type="SCHOLARSHIP",
        audience="INDIVIDUALS",
        segments=["INDIVIDUALS", "STUDENTS"],
        student_relevance="DIRECT",
        international="EXPLICITLY_ALLOWED",
    )
    item["metadata"]["eligibility_text"] = (
        "Applicants from Benin are eligible to apply."
    )
    candidate = agent_service._rank_catalog([item], plan)[0]

    result = agent_service._result_item(candidate, plan)
    assert result["benin_specific_eligibility"] == "EXPLICITLY_CONFIRMED"
    assert result["match_level"] == "STRONG"


def test_student_preference_keeps_individual_candidates_with_unknown_student_label_as_potential() -> (
    None
):
    plan = agent_service.plan_instruction(
        "Trouve des bourses accessibles aux étudiants béninois."
    )
    uncertain_student = _item(
        title="AI scholarship for individual applicants",
        opportunity_type="SCHOLARSHIP",
        audience="INDIVIDUALS",
        segments=["INDIVIDUALS"],
        student_relevance="UNKNOWN",
        international="EXPLICITLY_ALLOWED",
    )
    organization_only = _item(
        title="AI university institutional grant",
        opportunity_type="SCHOLARSHIP",
        audience="ORGANIZATIONS",
        segments=["HIGHER_EDUCATION_INSTITUTIONS"],
        student_relevance="INDIRECT_INSTITUTIONAL",
        international="EXPLICITLY_ALLOWED",
    )
    ranked = agent_service._rank_catalog([uncertain_student, organization_only], plan)
    assert [candidate["item"]["title"] for candidate in ranked] == [
        uncertain_student["title"]
    ]
    result = agent_service._result_item(ranked[0], plan)
    assert result["match_level"] == "POTENTIAL"
    assert any(
        "ne confirme pas que les étudiants" in warning for warning in result["warnings"]
    )


def test_individual_request_keeps_unknown_applicant_route_as_potential_but_excludes_org_only() -> (
    None
):
    plan = agent_service.plan_instruction(
        "Trouve des bourses auxquelles je peux candidater individuellement, "
        "et non des financements réservés aux organisations."
    )
    unknown_route = _item(
        title="AI scholarship applicant type not specified",
        opportunity_type="SCHOLARSHIP",
        audience="NOT_SPECIFIED",
        segments=["UNSPECIFIED"],
        student_relevance="UNKNOWN",
    )
    unknown_route["metadata"]["applicant_types"] = []
    organization_only = _item(
        title="University-only AI grant",
        opportunity_type="SCHOLARSHIP",
        audience="ORGANIZATIONS",
        segments=["HIGHER_EDUCATION_INSTITUTIONS"],
        student_relevance="INDIRECT_INSTITUTIONAL",
    )
    ranked = agent_service._rank_catalog([unknown_route, organization_only], plan)
    assert [candidate["item"]["title"] for candidate in ranked] == [
        unknown_route["title"]
    ]
    result = agent_service._result_item(ranked[0], plan)
    assert result["match_level"] == "POTENTIAL"
    assert any("personne physique" in warning for warning in result["warnings"])


def test_benin_name_in_program_title_does_not_prove_beninese_eligibility() -> None:
    plan = agent_service.plan_instruction(
        "Trouve des bourses accessibles aux étudiants béninois."
    )
    item = _item(
        title="Benin Artificial Intelligence Student Scholarship",
        opportunity_type="SCHOLARSHIP",
        audience="INDIVIDUALS",
        segments=["INDIVIDUALS", "STUDENTS"],
        student_relevance="DIRECT",
        international="EXPLICITLY_ALLOWED",
    )
    item["metadata"]["eligibility_text"] = "International applicants are eligible."
    ranked = agent_service._rank_catalog([item], plan)
    result = agent_service._result_item(ranked[0], plan)
    assert result["benin_specific_eligibility"] == "NOT_STATED"
    assert result["match_level"] == "POTENTIAL"


def test_long_detailed_request_extracts_only_relevant_subject_domains() -> None:
    message = """Je suis étudiant béninois en première année de Génie mathématique et modélisation.
Je recherche des bourses, des stages de recherche et des programmes internationaux dans les domaines suivants :
Intelligence artificielle (IA), Machine Learning, Deep Learning, Robotique.
Trouve des opportunités accessibles aux étudiants béninois. Je souhaite privilégier les programmes offrant une prise en charge financière complète : frais de formation, transport, hébergement, restauration et autres dépenses, lorsque ces éléments sont couverts.
Je souhaite uniquement des programmes auxquels un étudiant peut candidater individuellement, et non des financements réservés aux universités ou aux organisations.
Pour chaque opportunité, indique le nom du programme, l'organisme, le pays, le niveau d'études, les conditions d'éligibilité, les frais pris en charge, le montant, la date limite, la durée et le lien officiel.
Classe les résultats selon l'éligibilité béninoise, l'éligibilité internationale à vérifier ou l'éligibilité non précisée. N'invente aucune information."""
    plan = agent_service.plan_instruction(message)
    assert set(plan["query_terms"]) == {
        "artificial intelligence",
        "deep learning",
        "machine learning",
        "robotics",
    }
    assert plan["categories"] == ["SCHOLARSHIP", "INTERNSHIP"]
    assert plan["require_individual_applicant"] is True
    assert plan["benin_preference"] is True
    assert plan["require_benin_specific_eligibility"] is True
    assert plan["require_explicit_student_target"] is False


def test_benin_eligibility_parser_distinguishes_positive_negative_and_unknown() -> None:
    assert (
        agent_service._benin_eligibility_status(
            {"eligibility_text": "Applicants from Benin are eligible to apply."}
        )
        == "EXPLICITLY_CONFIRMED"
    )
    assert (
        agent_service._benin_eligibility_status(
            {"eligibility_text": "Applicants from Benin are not eligible to apply."}
        )
        == "EXPLICITLY_RESTRICTED"
    )
    assert (
        agent_service._benin_eligibility_status(
            {"eligibility_text": "International applicants are eligible to apply."}
        )
        == "NOT_STATED"
    )
    assert (
        agent_service._benin_eligibility_status(
            {"eligibility_text": "All nationalities may apply."}
        )
        == "EXPLICITLY_CONFIRMED"
    )
    assert (
        agent_service._benin_eligibility_status(
            {
                "eligibility_text": "All nationalities may apply except applicants from Benin."
            }
        )
        == "EXPLICITLY_RESTRICTED"
    )
    assert (
        agent_service._benin_eligibility_status(
            {"eligibility_text": "Eligible countries: Benin, Ghana and Togo."}
        )
        == "EXPLICITLY_CONFIRMED"
    )
    assert (
        agent_service._benin_eligibility_status(
            {
                "eligibility_text": "Programme hosted in Benin. Eligible countries: Ghana and Togo."
            }
        )
        == "NOT_STATED"
    )
    assert (
        agent_service._benin_eligibility_status(
            {
                "eligibility_text": "Training hosted in Ghana. All nationalities may apply."
            }
        )
        == "EXPLICITLY_CONFIRMED"
    )


def test_web_discovery_uses_clean_plan_not_long_presentation_message() -> None:
    message = (
        "Étudiant béninois en première année. Recherche des bourses et stages en "
        "intelligence artificielle, machine learning, deep learning et robotique. "
        "Indique le lieu, les dates, les frais, le montant, les conditions, la durée "
        "et les liens officiels. Je veux des candidatures individuelles."
    )
    plan = agent_service.plan_instruction(message)
    queries = agent_service._build_web_discovery_queries(message, plan=plan)
    base = queries[0][1]
    assert "artificial intelligence" in base
    assert "machine learning" in base
    assert "deep learning" in base
    assert "robotics" in base
    assert "Benin" in base
    assert "individual applicants" in base
    assert "durée" not in base
    assert "conditions" not in base
    assert "lieu" not in base


def test_related_category_without_domain_match_is_not_promoted_as_contextual_result() -> (
    None
):
    training = _item(
        title="Crime Gun Intelligence Training and Technical Assistance",
        opportunity_type="TRAINING",
        audience="ORGANIZATIONS",
        segments=["GOVERNMENT"],
        student_relevance="INDIRECT_INSTITUTIONAL",
    )
    scholarship = _item(
        title="Public Health Scholarship",
        opportunity_type="SCHOLARSHIP",
        audience="INDIVIDUALS",
        segments=["INDIVIDUALS", "STUDENTS"],
        student_relevance="DIRECT",
    )
    plan = agent_service.plan_instruction(
        "Trouve des bourses et stages de recherche en intelligence artificielle"
    )
    ranked = agent_service._rank_catalog([training, scholarship], plan)
    assert [candidate["item"]["title"] for candidate in ranked] == [
        scholarship["title"]
    ]


def test_catalog_doctoral_offer_is_flagged_above_first_year_undergraduate_level() -> (
    None
):
    item = _item(
        title="Artificial Intelligence and Robotics Doctoral Fellowship",
        opportunity_type="FELLOWSHIP",
        audience="INDIVIDUALS",
        segments=["INDIVIDUALS", "RESEARCHERS"],
        student_relevance="EARLY_CAREER_RESEARCH",
        international="EXPLICITLY_ALLOWED",
    )
    item["metadata"]["study_level"] = "DOCTORAL"
    plan = agent_service.plan_instruction(
        "Je suis étudiant béninois en première année de Génie mathématique. "
        "Trouve des bourses en intelligence artificielle accessibles aux étudiants béninois."
    )
    ranked = agent_service._rank_catalog([item], plan)
    assert ranked
    result = agent_service._result_item(ranked[0], plan)
    assert result["study_level"] == "DOCTORAL"
    assert result["level_compatibility"] == "LIKELY_NOT_YET_ELIGIBLE"
    assert result["match_level"] == "POTENTIAL"
    assert any(
        "semble supérieur à ton niveau actuel" in warning
        for warning in result["warnings"]
    )


def test_web_directory_detection_handles_page_numbers_and_broad_roundups() -> None:
    directory_titles = [
        "Scholarships for Beninoi Students 2026 - 2027 - Page 4",
        "Germany AI Scholarships 2026/27 | Fully Funded Master’s & PhD Opportunities",
        "15 AI and Machine Learning Internships for Students and Graduates to Apply for in October 2026",
        "Scholarships, grants and fellowships for Beninese applicants 2027",
    ]
    for title in directory_titles:
        assert agent_service._web_search_title_is_directory(title) is True

    individual_titles = [
        "Fully Funded PhD Opportunity in the USA",
        "AI Research Internship at a University Laboratory",
        "AI Fellowship for African Researchers",
    ]
    for title in individual_titles:
        assert agent_service._web_search_title_is_directory(title) is False


def test_x_search_post_body_is_not_classified_or_retained_as_excerpt() -> None:
    lead = agent_service._web_search_result_item(
        {
            "title": "Fully Funded AI Fellowship for International Students in Benin",
            "url": "https://x.com/example/status/123",
            "content": "Applicants from Benin are eligible. Fully funded PhD scholarship.",
        },
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="x-recent-search-v2",
        retrieved_at="2026-12-28T12:00:00Z",
    )

    assert lead is not None
    assert lead["metadata"]["search_excerpt"] is None
    assert lead["title"] == "Publication X (contenu non conservé)"
    assert "Fully Funded AI Fellowship" not in lead["title"]
    assert lead["classification"]["opportunity_type"] == "UNCLASSIFIED"
    assert (
        lead["classification"]["international_individual_eligibility"] == "NOT_STATED"
    )
    assert lead["classification"]["funding_coverage"] == "NOT_SPECIFIED"


def test_user_study_level_is_extracted_for_personalized_result_warnings() -> None:
    plan = agent_service.plan_instruction(
        "Je suis étudiant béninois en première année de Génie mathématique et modélisation. "
        "Trouve des bourses en intelligence artificielle accessibles aux étudiants béninois."
    )
    assert plan["user_study_level"] == "EARLY_UNDERGRADUATE"


def test_source_date_parser_supports_month_name_metadata_without_reading_page_text() -> (
    None
):
    assert agent_service._parse_source_date("26 October 2026") == date(2026, 10, 26)
    assert agent_service._parse_source_date("03 November 2026") == date(2026, 11, 3)
    assert agent_service._parse_source_date("3 novembre 2026") == date(2026, 11, 3)
    assert agent_service._parse_source_date("1er juin 2026") == date(2026, 6, 1)


def test_web_search_title_deduplication_collapses_aggregator_copies_of_same_programme() -> (
    None
):
    first = (
        "The Carnegie Mellon University Artificial Intelligence Certificate for Africa "
        "(Free-online course) - Opportunities For Africans"
    )
    duplicate = (
        "Free Carnegie Mellon University Africa AI Certificate 2026: Apply for the "
        "Certificate in Artificial Intelligence for Africa - Opportunities for Youth"
    )
    different = "Artificial Intelligence Training Course for Students in Benin"

    assert (
        agent_service._web_search_titles_are_near_duplicates(first, duplicate) is True
    )
    assert (
        agent_service._web_search_titles_are_near_duplicates(first, different) is False
    )


def test_web_search_title_detects_explicit_application_calls_without_claiming_open_status() -> (
    None
):
    assert (
        agent_service._web_search_title_has_application_call_signal(
            "Call for Applications: Artificial Intelligence Fellowship 2027"
        )
        is True
    )
    assert (
        agent_service._web_search_title_has_application_call_signal(
            "Appel à candidatures pour une bourse en intelligence artificielle"
        )
        is True
    )
    assert (
        agent_service._web_search_title_has_application_call_signal(
            "Artificial Intelligence Scholarship Programme for African Students"
        )
        is False
    )
    assert (
        agent_service._web_search_title_has_application_call_signal(
            "Artificial Intelligence Training Library: Explore Courses"
        )
        is False
    )


def test_rank_catalog_prioritizes_explicit_application_calls_over_generic_programme_pages() -> (
    None
):
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    titles = (
        "Artificial Intelligence Scholarship Programme for African Students",
        "Call for Applications: Artificial Intelligence Scholarship 2027",
    )
    leads = [
        agent_service._web_search_result_item(
            {
                "title": title,
                "url": f"https://example.org/application-call/{index}",
                "score": 0.8,
            },
            source_id=source_id,
            provider_id="tavily-search-v1",
            retrieved_at="2026-12-30T15:00:00Z",
        )
        for index, title in enumerate(titles)
    ]
    assert all(lead is not None for lead in leads)

    ranked = agent_service._rank_catalog(
        [lead for lead in leads if lead is not None],
        {"categories": ["SCHOLARSHIP"], "query_terms": ["artificial intelligence"]},
    )

    assert ranked[0]["item"]["title"] == titles[1]
    assert any(
        "appel ou une invitation à candidater" in reason
        for reason in ranked[0]["reasons"]
    )
    assert any("l'ouverture actuelle" in reason for reason in ranked[0]["reasons"])
    assert any(
        "invitation à candidater" in signal
        for signal in ranked[0]["item"]["metadata"]["title_signals"]
    )
    assert (
        agent_service._application_status(ranked[0]["item"]) == "DEADLINE_NOT_SPECIFIED"
    )
    assert ranked[1]["item"]["title"] == titles[0]

    closed_lead = agent_service._web_search_result_item(
        {
            "title": "Call for Applications: Artificial Intelligence Scholarship 2026 — Applications Closed",
            "url": "https://example.org/closed-call",
            "score": 0.99,
        },
        source_id=source_id,
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-30T15:00:00Z",
    )
    assert closed_lead is not None
    assert closed_lead["metadata"]["_akin_title_has_application_call_signal"] is True
    assert agent_service._application_status(closed_lead) == "CLOSED"
    assert (
        agent_service._rank_catalog(
            [closed_lead],
            {"categories": ["SCHOLARSHIP"], "query_terms": ["artificial intelligence"]},
        )
        == []
    )


def test_web_search_title_detects_old_application_cycles_narrowly() -> None:
    assert (
        agent_service._web_search_title_is_stale_cycle(
            "Appel à projets AUF 2024-2025 : le réseau LTT met en œuvre sa feuille de route",
            current_year=2026,
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_stale_cycle(
            "Call for applications: AI Training Cohort 2026-2027",
            current_year=2026,
        )
        is False
    )
    assert (
        agent_service._web_search_title_is_stale_cycle(
            "AI training academic year 2024-2025",
            current_year=2026,
        )
        is False
    )


def test_web_title_quality_filters_directories_news_and_explicit_foreign_targeting() -> (
    None
):
    assert (
        agent_service._web_search_title_is_directory(
            "UN Innovation Training Library 2026: Explore Courses, Toolkits and Future-Ready Professional Skills"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_directory(
            "Your Guide to Data Science Certifications in 2026"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_directory(
            "What Is an AI Boot Camp? How to Choose a Program That Fits Your Career Goals"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_directory(
            "UNESCO External AI Courses / Formations externes de l'UNESCO sur l'IA"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_directory(
            "Meilleurs cours et certificats en Deep Learning 2026"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_directory(
            "IBM SkillsBuild Free AI, Cybersecurity & Data Learning (Courses, Credentials & Virtual Events)"
        )
        is True
    )
    assert agent_service._web_search_title_is_directory("RECHERCHE & VEILLE") is True
    assert agent_service._web_search_title_is_directory("Formations AUF") is True
    assert (
        agent_service._web_search_title_is_directory(
            "Intelligence Artificielle et Systèmes Éducatifs"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_directory(
            "Intelligence Artificielle et Systèmes Éducatifs | International Institute for Capacity Building in Africa"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_directory(
            "Formations AUF | Université numérique francophone"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_news_article(
            "Olympiades internationales de l'Intelligence artificielle 2026 : 02 jeunes Béninois primés"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_news_article(
            "AI Research Fellowship for African Students"
        )
        is False
    )
    assert (
        agent_service._web_search_title_is_news_article(
            "À Cotonou, 60 jeunes utilisent déjà l'IA pour résoudre les problèmes de leur ville"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_news_article(
            "Le Mois de la Francophonie 2025 à l'AUF"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_news_article(
            "L'IFIC, acteur incontournable de la formation en ligne dans l'espace francophone"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_news_article(
            "Budget 2027 du Bénin : 11,59 milliards FCFA prévus pour accélérer la transformation digitale"
        )
        is True
    )
    assert (
        agent_service._web_search_title_targets_organization_audience(
            "Team4Tech Experience AI Cohort 2026: Free AI Education Training for NGOs in Africa"
        )
        is True
    )
    assert (
        agent_service._web_search_title_targets_organization_audience(
            "Artificial Intelligence Training Course for Students in Benin"
        )
        is False
    )
    assert (
        agent_service._web_search_title_targets_organization_audience(
            "Microsoft Founders AI Skills Training 2026: Free"
        )
        is False
    )
    assert (
        agent_service._web_search_title_targets_professional_audience(
            "Microsoft Founders AI Skills Training 2026: Free"
        )
        is True
    )
    assert (
        agent_service._web_search_title_targets_organization_audience(
            "Prep-AI: Preparing policy-makers and educators for AI and inclusive digital transformation"
        )
        is False
    )
    assert (
        agent_service._web_search_title_targets_professional_audience(
            "Prep-AI: Preparing policy-makers and educators for AI and inclusive digital transformation"
        )
        is True
    )
    assert (
        agent_service._web_search_title_targets_professional_audience(
            "AI Training for Students and Educators in Benin"
        )
        is False
    )
    assert (
        agent_service._web_search_title_targets_organization_audience(
            "AI Training for NGOs and Graduate Students"
        )
        is False
    )
    assert "Le titre ou l'adresse semble cibler un public professionnel" in " ".join(
        agent_service._web_search_title_signals(
            "AI Training for Judges", "https://example.org/mooc-judges"
        )
    )
    assert (
        agent_service._web_search_title_targets_organization_audience(
            "Intelligence artificielle et Etat de droit : un atelier régional pour outiller les institutions de"
        )
        is True
    )
    assert (
        agent_service._web_search_title_targets_other_nationality(
            "KNUST-GIZ AI for Professionals Programme: Fully Funded Training for 120 Young Ghanaian Graduates"
        )
        is True
    )
    assert (
        agent_service._web_search_title_exclusively_targets_other_nationality(
            "Scholarship for Ghanaian students only"
        )
        is True
    )
    assert (
        agent_service._web_search_title_exclusively_targets_other_nationality(
            "Bourse réservée uniquement aux étudiants ghanéens"
        )
        is True
    )
    assert (
        agent_service._web_search_title_exclusively_targets_other_nationality(
            "Training for young Ghanaian graduates"
        )
        is False
    )
    assert (
        agent_service._web_search_title_targets_other_country_location(
            "AI summer school hosted in Ghana for African applicants"
        )
        is True
    )
    assert (
        agent_service._web_search_title_targets_other_country_location(
            "Scholarship for Nigerian students"
        )
        is False
    )
    assert (
        agent_service._web_search_title_targets_other_nationality(
            "La jeunesse gabonaise enthousiaste aux perspectives d’avenir qu’offre l’intelligence artificielle"
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_news_article(
            "Lancement officiel du projet Africa Digital Campus lancé au Bénin pour la formation en ligne"
        )
        is True
    )
    assert (
        agent_service._web_search_url_targets_professional_audience(
            "https://www.unesco.org/fr/artificial-intelligence/rule-law/mooc-judges"
        )
        is True
    )
    assert (
        agent_service._web_search_url_targets_professional_audience(
            "https://www.unesco.org/fr/articles/intelligence-artificielle-et-etat-de-droit-un-atelier-regional-pour-outiller-les-institutions-de"
        )
        is True
    )
    assert (
        agent_service._web_search_url_is_announcement(
            "https://www.auf.org/lancement-officiel-du-projet-africa-digital-campus-au-benin"
        )
        is True
    )
    assert (
        agent_service._web_search_title_targets_other_nationality(
            "Carnegie Mellon University Artificial Intelligence Certificate for Africa"
        )
        is False
    )
    assert (
        agent_service._web_search_title_targets_other_country_location(
            "Free AI and Tech Training in Nigeria 2026"
        )
        is True
    )
    assert (
        agent_service._web_search_title_targets_other_country_location(
            "Artificial Intelligence Training Course for Students in Benin"
        )
        is False
    )
    assert (
        agent_service._web_search_title_is_explicitly_off_category(
            "Sèmè City recrute 10 stagiaires Fellows du Benin AI Innovation Lab (H/F)",
            {"TRAINING"},
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_explicitly_off_category(
            "Carnegie Mellon University Artificial Intelligence Certificate for Africa",
            {"TRAINING"},
        )
        is False
    )
    assert (
        agent_service._web_search_title_is_explicitly_off_category(
            "Séminaire subrégional sur les compétences numériques et en intelligence artificielle",
            {"TRAINING"},
        )
        is True
    )
    assert (
        agent_service._web_search_title_is_explicitly_off_category(
            "Bachelor of Science in Data Science & Artificial Intelligence | Coursera",
            {"TRAINING"},
        )
        is True
    )


def test_rank_catalog_excludes_non_opportunity_web_pages_and_wrong_audience_titles() -> (
    None
):
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    titles = [
        "UN Innovation Training Library 2026: Explore Courses, Toolkits and Future-Ready Professional Skills",
        "Olympiades internationales de l'Intelligence artificielle 2026 : 02 jeunes Béninois primés",
        "Sèmè City recrute 10 stagiaires Fellows du Benin AI Innovation Lab (H/F)",
        "KNUST-GIZ AI for Professionals Programme: Fully Funded Training for 120 Young Ghanaian Graduates",
        "Free AI and Tech Training in Nigeria 2026 - OpportunityLab",
        "Team4Tech Experience AI Cohort 2026: Free AI Education Training for NGOs in Africa",
        "Unlocking AI for Nonprofits",
        "What Is an AI Boot Camp? How to Choose a Program That Fits Your Career Goals",
        "UNESCO External AI Courses / Formations externes de l'UNESCO sur l'IA",
        "Meilleurs cours et certificats en Deep Learning 2026",
        "RECHERCHE & VEILLE",
        "Prep-AI: Preparing policy-makers and educators for AI and inclusive digital transformation",
        "L'IFIC, acteur incontournable de la formation en ligne dans l'espace francophone",
        "Le Mois de la Francophonie 2025 à l'AUF",
        "À Cotonou, 60 jeunes utilisent déjà l'IA pour résoudre les problèmes de leur ville",
        "La jeunesse gabonaise enthousiaste aux perspectives d’avenir qu’offre l’intelligence artificielle",
        "Lancement officiel du projet Africa Digital Campus lancé au Bénin pour la formation en ligne",
        "Intelligence Artificielle et Systèmes Éducatifs | International Institute for Capacity Building in Africa",
        "Intelligence artificielle et Etat de droit : un atelier régional pour outiller les institutions de",
        "Séminaire subrégional sur les compétences numériques et en intelligence artificielle",
        "Budget 2027 du Bénin : 11,59 milliards FCFA prévus pour accélérer la transformation digitale",
        "Bachelor of Science in Data Science & Artificial Intelligence | Coursera",
        "Carnegie Mellon University Artificial Intelligence Certificate for Africa",
        "Artificial Intelligence Training Course for Students in Benin",
    ]
    leads = [
        agent_service._web_search_result_item(
            {"title": title, "url": f"https://example.org/{index}", "score": 0.9},
            source_id=source_id,
            provider_id="tavily-search-v1",
            retrieved_at="2026-12-30T15:00:00Z",
        )
        for index, title in enumerate(titles)
    ]
    assert all(lead is not None for lead in leads)

    ranked = agent_service._rank_catalog(
        [lead for lead in leads if lead is not None],
        {
            "categories": ["TRAINING"],
            "query_terms": ["artificial intelligence"],
            "benin_preference": True,
            "student_preference": True,
        },
    )

    ranked_titles = {candidate["item"]["title"] for candidate in ranked}
    assert ranked_titles == {
        "Carnegie Mellon University Artificial Intelligence Certificate for Africa",
        "Artificial Intelligence Training Course for Students in Benin",
        "KNUST-GIZ AI for Professionals Programme: Fully Funded Training for 120 Young Ghanaian Graduates",
        "Free AI and Tech Training in Nigeria 2026 - OpportunityLab",
    }
    geographic_candidates = {
        candidate["item"]["title"]: candidate for candidate in ranked
    }
    ghana_candidate = geographic_candidates[
        "KNUST-GIZ AI for Professionals Programme: Fully Funded Training for 120 Young Ghanaian Graduates"
    ]
    nigeria_candidate = geographic_candidates[
        "Free AI and Tech Training in Nigeria 2026 - OpportunityLab"
    ]
    assert any("autre nationalité" in reason for reason in ghana_candidate["reasons"])
    assert any("autre pays" in reason for reason in nigeria_candidate["reasons"])
    assert any(
        "autre nationalité" in signal
        for signal in ghana_candidate["item"]["metadata"]["title_signals"]
    )
    assert any(
        "situe le programme dans un autre pays" in signal
        for signal in nigeria_candidate["item"]["metadata"]["title_signals"]
    )


def test_beninese_search_excludes_explicit_foreign_nationality_only_calls() -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    lead = agent_service._web_search_result_item(
        {
            "title": "Scholarship for Ghanaian students only in Artificial Intelligence",
            "url": "https://example.org/ghanaian-students-only",
            "score": 0.99,
        },
        source_id=source_id,
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-30T15:00:00Z",
    )
    assert lead is not None
    assert lead["metadata"]["_akin_other_nationality_targeted"] is True
    assert lead["metadata"]["_akin_other_nationality_exclusive"] is True

    ranked = agent_service._rank_catalog(
        [lead],
        {
            "categories": ["SCHOLARSHIP"],
            "query_terms": ["artificial intelligence"],
            "benin_preference": True,
            "require_benin_specific_eligibility": True,
        },
    )
    assert ranked == []


def test_rank_catalog_free_ai_training_filters_the_exact_screenshot_results() -> None:
    titles = [
        "The Carnegie Mellon University Artificial Intelligence Certificate for Africa (Free-online course) | Opportunities For Africans",
        "Udacity AWS AI & ML Scholars Program 2026: Free AI & Machine Learning Training for Future Tech Leaders - Opportunities for Youth",
        "Microsoft Founders AI Skills Training 2026: Free",
        "ITU-UNDP Free Online Course 2026: Responsible Digital Transformation, AI and Data Governance Impact Assessments - Opportunities for Youth",
        "IBM SkillsBuild Free AI, Cybersecurity & Data Learning (Courses, Credentials & Virtual Events)",
        "Free UN SDG:Learn Evaluation for Sustainable Development Learning Pathway 2026 | Access Free Courses from UNIDO, World Bank Group, and UNDP",
        "Andela AI Engineering Bootcamp 2026 - Opportunity Desk",
        "Appel à projets AUF 2024-2025 : le réseau LTT met en œuvre sa feuille de route - AUF",
        "AI Security Engineer Bootcamp | Coursera",
        "7-Day Practical AI Bootcamp: Build AI Apps, RAG, and Agents | Coursera",
    ]
    leads = [
        agent_service._web_search_result_item(
            {
                "title": title,
                "url": f"https://example.org/screenshot/{index}",
                "score": 0.95,
            },
            source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
            provider_id="tavily-search-v1",
            retrieved_at="2026-12-30T19:00:00Z",
        )
        for index, title in enumerate(titles)
    ]
    assert all(lead is not None for lead in leads)

    plan = {
        "categories": ["TRAINING"],
        "query_terms": ["artificial intelligence"],
        "benin_preference": True,
        "student_preference": True,
        "free_training_preference": True,
    }
    ranked = agent_service._rank_catalog(
        [lead for lead in leads if lead is not None], plan
    )

    assert {candidate["item"]["title"] for candidate in ranked} == {
        "The Carnegie Mellon University Artificial Intelligence Certificate for Africa (Free-online course) | Opportunities For Africans",
        "Udacity AWS AI & ML Scholars Program 2026: Free AI & Machine Learning Training for Future Tech Leaders - Opportunities for Youth",
        "ITU-UNDP Free Online Course 2026: Responsible Digital Transformation, AI and Data Governance Impact Assessments - Opportunities for Youth",
    }
    assert all(
        any(
            "Le titre annonce une formation gratuite" in reason
            for reason in candidate["reasons"]
        )
        for candidate in ranked
    )


def test_rank_catalog_excludes_professional_mooc_from_student_search_using_url_slug() -> (
    None
):
    lead = agent_service._web_search_result_item(
        {
            "title": "IA et État de droit : renforcement des capacités pour les systèmes",
            "url": "https://www.unesco.org/fr/artificial-intelligence/rule-law/mooc-judges",
        },
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-30T15:00:00Z",
    )
    assert lead is not None
    assert lead["metadata"]["_akin_organization_targeted"] is False
    assert lead["metadata"]["_akin_professional_audience_targeted"] is True
    ranked = agent_service._rank_catalog(
        [lead],
        {
            "categories": ["TRAINING"],
            "query_terms": ["artificial intelligence"],
            "student_preference": True,
            "benin_preference": True,
        },
    )
    assert ranked == []


def test_student_search_excludes_professional_only_titles_but_keeps_mixed_audiences() -> (
    None
):
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    titles = (
        "Artificial Intelligence Training for Judges and Public Officials",
        "Artificial Intelligence Training for Students and Judges",
        "Artificial Intelligence Training for Young Founders",
        "Artificial Intelligence Programme for NGOs and Nonprofit Organizations",
        "Artificial Intelligence Training for NGOs and Graduate Students",
    )
    leads = [
        agent_service._web_search_result_item(
            {
                "title": title,
                "url": f"https://example.org/audience/{index}",
                "score": 0.9,
            },
            source_id=source_id,
            provider_id="tavily-search-v1",
            retrieved_at="2026-12-30T15:00:00Z",
        )
        for index, title in enumerate(titles)
    ]
    assert all(lead is not None for lead in leads)
    leads = [lead for lead in leads if lead is not None]

    assert leads[0]["metadata"]["_akin_professional_audience_targeted"] is True
    assert leads[1]["metadata"]["_akin_professional_audience_targeted"] is False
    assert leads[2]["metadata"]["_akin_professional_audience_targeted"] is False
    assert leads[3]["metadata"]["_akin_organization_targeted"] is True
    assert leads[4]["metadata"]["_akin_organization_targeted"] is False

    ranked = agent_service._rank_catalog(
        leads,
        {
            "categories": ["TRAINING"],
            "query_terms": ["artificial intelligence"],
            "student_preference": True,
        },
    )
    assert {candidate["item"]["title"] for candidate in ranked} == {
        titles[1],
        titles[2],
        titles[4],
    }


def test_web_directory_detection_uses_only_the_discovery_title() -> None:
    directory_titles = [
        "Scholarships for Beninoi Students 2026 - 2027 - Page 4",
        "Germany AI Scholarships 2026/27 | Fully Funded Master’s & PhD Opportunities",
        "15 AI and Machine Learning Internships for Students and Graduates to Apply for in October 2026",
        "Scholarships, grants and fellowships for Beninese applicants 2027",
        "Scholarships in Benin for International students 2026-2027 | ScholarshipTab",
        "Scholarships In Chad for African Students 2026-2027 | ScholarshipTab",
        "AI and Tech Fellowships, Grants and Programmes Open Now",
    ]
    for title in directory_titles:
        assert agent_service._web_search_title_is_directory(title) is True

    individual_titles = [
        "Artificial Intelligence Fellowship for Students",
        "Fully Funded AI Research Fellowship for Students",
        "AI Research Internship at a University Laboratory",
        "AI Fellowship for African Researchers",
    ]
    for title in individual_titles:
        assert agent_service._web_search_title_is_directory(title) is False


def test_tavily_discover_only_results_do_not_analyze_or_retain_original_site_snippets() -> (
    None
):
    lead = agent_service._web_search_result_item(
        {
            "title": "Fully Funded AI Research Fellowship for Students",
            "url": "https://example.org/ai-fellowship",
            "content": (
                "Applicants from Benin are eligible. Fully funded PhD scholarship "
                "with tuition, travel and accommodation."
            ),
        },
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-28T12:00:00Z",
    )
    assert lead is not None
    assert lead["metadata"]["source_use_mode"] == "LINK_ONLY"
    assert lead["metadata"]["origin_host"] == "example.org"
    assert lead["metadata"]["search_excerpt"] is None
    assert lead["metadata"]["eligibility_text"] is None
    assert lead["classification"]["opportunity_type"] == "UNCLASSIFIED"
    assert (
        lead["classification"]["international_individual_eligibility"] == "NOT_STATED"
    )
    assert lead["classification"]["funding_coverage"] == "NOT_SPECIFIED"
    assert lead["metadata"]["applicant_types"] == []

    plan = agent_service.plan_instruction(
        "Trouve des bourses et stages de recherche en intelligence artificielle"
    )
    ranked = agent_service._rank_catalog([lead], plan)
    assert ranked
    result = agent_service._result_item(ranked[0], plan)
    assert result["source_verification_status"] == "WEB_LINK_ONLY"
    assert result["application_status_label"] == (
        "Date limite non examinée : Akin n'a conservé que le lien de la page"
    )
    assert result["source_use_mode"] == "LINK_ONLY"
    assert result["origin_host"] == "example.org"
    assert result["benin_specific_eligibility"] == "NOT_STATED"
    assert result["funding_coverage"] == "NOT_SPECIFIED"
    assert "Thème mentionné : intelligence artificielle." in result["title_signals"]
    assert any(
        "page d'origine n'a pas été consultée" in warning
        for warning in result["warnings"]
    )
    assert result["eligibility_text"] is None


def test_web_search_title_signals_explain_visible_clues_without_claiming_verification() -> (
    None
):
    signals = agent_service._web_search_title_signals(
        "École d’Été sur l’Intelligence Artificielle (EEIA) 2026 : formation gratuite en IA au Bénin",
        "https://setondji.org/eeia-2026",
    )

    assert "Format annoncé : école d’été." in signals
    assert "Thème mentionné : intelligence artificielle." in signals
    assert any("Bénin est cité dans le titre" in signal for signal in signals)
    assert any("Gratuité annoncée dans le titre" in signal for signal in signals)
    assert any("2026" in signal for signal in signals)
    assert "Sigle ou identifiant visible dans le titre : EEIA 2026." in signals
    assert all(
        "confirm" in signal.lower()
        or "mentionné" in signal.lower()
        or "annoncé" in signal.lower()
        or "cité" in signal.lower()
        or "thème" in signal.lower()
        or "format" in signal.lower()
        or "année" in signal.lower()
        or "frais" in signal.lower()
        or "étudiants" in signal.lower()
        or "sigle" in signal.lower()
        for signal in signals
    )

    social_signals = agent_service._web_search_title_signals(
        "Bénin Emploi + on Facebook: FORMATION À ACCÈS GRATUIT SUR L’IA",
        "https://www.facebook.com/beninempli/posts/123",
    )
    assert any("réseau social" in signal for signal in social_signals)
    assert any("Gratuité annoncée dans le titre" in signal for signal in social_signals)


def test_web_course_roundup_title_is_excluded_from_individual_training_leads() -> None:
    assert (
        agent_service._web_search_title_is_directory(
            "Free Machine Learning Courses & Certificates [2026] | Coursera"
        )
        is True
    )


def test_web_source_usage_policy_allows_only_query_scoped_unesco_content_and_blocks_restricted_hosts() -> (
    None
):
    assert agent_service._web_source_usage_mode(
        "https://www.unesco.org/opportunities/fellowship"
    ) == ("LINK_ONLY", "www.unesco.org")
    assert agent_service._web_source_usage_mode(
        "https://twas.org/opportunity/phd-fellowship"
    ) == ("LINK_ONLY", "twas.org")
    assert agent_service._web_source_usage_mode("https://ai.aims.ac.za/apply") == (
        "LINK_ONLY",
        "ai.aims.ac.za",
    )
    assert agent_service._web_source_usage_mode(
        "https://research.university.edu/opportunities"
    ) == ("LINK_ONLY", "research.university.edu")
    assert agent_service._web_source_usage_mode(
        "https://bourses.enseignementsuperieur.gouv.bj/annonce"
    ) == ("BLOCKED", "bourses.enseignementsuperieur.gouv.bj")
    assert agent_service._web_source_usage_mode(
        "https://careers.enseignementsuperieur.gouv.bj/annonce"
    ) == ("BLOCKED", "careers.enseignementsuperieur.gouv.bj")
    assert agent_service._web_source_usage_mode(
        "https://api.tech.ec.europa.eu/search-api"
    ) == ("BLOCKED", "api.tech.ec.europa.eu")
    assert agent_service._web_source_usage_mode(
        "https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/home"
    ) == ("BLOCKED", "ec.europa.eu")
    assert agent_service._web_source_usage_mode(
        "https://european-union.europa.eu/institutions-law-budget/institutions-and-bodies_en"
    ) == ("LINK_ONLY", "european-union.europa.eu")


def test_web_search_lead_from_restricted_dbau_and_eu_hosts_is_omitted() -> None:
    for url in (
        "https://bourses.enseignementsuperieur.gouv.bj/annonce",
        "https://careers.enseignementsuperieur.gouv.bj/annonce",
        "https://api.tech.ec.europa.eu/search-api",
        "https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/home",
    ):
        assert (
            agent_service._web_search_result_item(
                {
                    "title": "Official AI scholarship",
                    "url": url,
                    "content": "A fully funded AI scholarship.",
                },
                source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
                provider_id="tavily-search-v1",
                retrieved_at="2026-12-28T12:00:00Z",
            )
            is None
        )


def test_unesco_search_results_are_link_only_until_a_direct_fetch_path_exists() -> None:
    lead = agent_service._web_search_result_item(
        {
            "title": "UNESCO AI Research Fellowship for African students",
            "url": "https://www.unesco.org/opportunities/ai-research-fellowship",
            "content": (
                "Applicants from Benin may apply. The fellowship is fully funded and "
                "provides a monthly stipend."
            ),
        },
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-28T12:00:00Z",
    )
    assert lead is not None
    assert lead["metadata"]["source_use_mode"] == "LINK_ONLY"
    assert lead["metadata"]["search_excerpt"] is None
    assert lead["metadata"]["eligibility_text"] is None
    assert lead["classification"]["opportunity_type"] == "UNCLASSIFIED"
    assert (
        lead["classification"]["international_individual_eligibility"] == "NOT_STATED"
    )
    assert lead["classification"]["funding_coverage"] == "NOT_SPECIFIED"

    plan = agent_service.plan_instruction(
        "Trouve des bourses en intelligence artificielle accessibles aux étudiants béninois."
    )
    ranked = agent_service._rank_catalog([lead], plan)
    assert ranked
    result = agent_service._result_item(ranked[0], plan)
    assert result["source_verification_status"] == "WEB_LINK_ONLY"
    assert result["attribution"].startswith("Lien découvert via Tavily Search")
    assert result["eligibility_text"] is None
    assert any(
        "page d'origine n'a pas été consultée" in warning
        for warning in result["warnings"]
    )


def test_akin_summary_separates_catalog_fields_from_unanalysed_web_links() -> None:
    plan = {
        "international_preference": True,
        "require_explicit_international_eligibility": False,
    }
    results = [
        {
            "international_individual_eligibility": "NOT_STATED",
            "benin_specific_eligibility": "NOT_STATED",
            "individual_application_eligibility": "NOT_STATED",
            "student_target_eligibility": "NOT_STATED",
            "funding_coverage": "NOT_SPECIFIED",
            "source_verification_status": "WEB_LINK_ONLY",
        },
        {
            "international_individual_eligibility": "EXPLICITLY_ALLOWED",
            "benin_specific_eligibility": "EXPLICITLY_CONFIRMED",
            "individual_application_eligibility": "EXPLICITLY_CONFIRMED",
            "student_target_eligibility": "EXPLICITLY_CONFIRMED",
            "funding_coverage": "FULLY_FUNDED_EXPLICIT",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
        },
    ]
    summary = agent_service._assistant_summary(
        plan=plan,
        raw_count=804,
        results=results,
        catalog_complete=True,
        pages_read=17,
        web_search_count=42,
    )
    assert "2 piste(s) pertinente(s)" in summary
    assert "1 fiche(s) du catalogue et 1 lien(s) Web" in summary
    assert "restent à vérifier sur leur page d’origine" in summary
    assert "admissibilité(s) béninoise(s)" not in summary
    assert len(summary) < 260


def test_student_and_full_funding_preferences_deprioritize_unknown_fields() -> None:
    confirmed = _item(
        title="Artificial Intelligence Student Fellowship",
        opportunity_type="FELLOWSHIP",
        audience="INDIVIDUALS",
        segments=["INDIVIDUALS", "STUDENTS"],
        student_relevance="DIRECT",
    )
    confirmed["classification"]["funding_coverage"] = "FULLY_FUNDED_EXPLICIT"
    unknown = _item(
        title="Artificial Intelligence Research Training Program",
        opportunity_type="TRAINING",
        audience="NOT_SPECIFIED",
        segments=[],
        student_relevance="UNKNOWN",
    )
    unknown["classification"]["funding_coverage"] = "NOT_SPECIFIED"
    unknown["classification"]["audience_segments"] = []
    unknown["metadata"]["applicant_types"] = ["Others"]
    plan = agent_service.plan_instruction(
        "Trouve des bourses, stages de recherche et formations en intelligence artificielle "
        "accessibles aux étudiants béninois ; privilégie les opportunités entièrement financées."
    )

    ranked = agent_service._rank_catalog([unknown, confirmed], plan)

    assert [candidate["item"]["title"] for candidate in ranked] == [
        "Artificial Intelligence Student Fellowship",
        "Artificial Intelligence Research Training Program",
    ]
    assert any(
        "Public cible non déterminé" in reason for reason in ranked[1]["reasons"]
    )
    assert any(
        "Modalités de financement inconnues" in reason
        for reason in ranked[1]["reasons"]
    )


def test_akin_detects_anpe_employment_search_and_keeps_eligibility_unconfirmed() -> (
    None
):
    job = _item(
        title="Responsable du plaidoyer et des campagnes humanitaires",
        opportunity_type="JOB",
        audience="NOT_SPECIFIED",
        student_relevance="UNKNOWN",
    )
    job["metadata"] = {
        "collection": "partner_offers",
        "employer": "Organisation partenaire",
        "location": "Cotonou",
    }
    plan = agent_service.plan_instruction("Trouve des offres d'emploi au Bénin")

    assert plan["categories"] == ["JOB"]
    ranked = agent_service._rank_catalog([job], plan)
    assert len(ranked) == 1
    result = agent_service._result_item(ranked[0], plan)

    assert result["opportunity_type"] == "JOB"
    assert result["match_level"] == "POTENTIAL"
    assert result["employer"] == "Organisation partenaire"
    assert result["location"] == "Cotonou"
    assert any(
        "ne précise pas l'éligibilité internationale" in warning
        for warning in result["warnings"]
    )


def test_catalog_source_display_name_identifies_anpe_sica_partner_offers() -> None:
    anpe_item = {
        "metadata": {
            "collection": "partner_offers",
            "publisher": "ANPE Bénin — SIC@",
        }
    }
    other_catalog_item = {"metadata": {"collection": "grants_gov"}}

    assert agent_service._catalog_source_display_name(anpe_item) == "ANPE SIC@"
    assert (
        agent_service._catalog_source_display_name(other_catalog_item)
        == "Catalogue officiel"
    )


def test_akin_displays_jobicy_remote_job_metadata_without_inventing_benin_eligibility() -> (
    None
):
    job = _item(
        title="Data Engineer — Remote",
        opportunity_type="JOB",
        audience="NOT_SPECIFIED",
        segments=[],
        student_relevance="UNKNOWN",
        international="NOT_STATED",
    )
    job["metadata"] = {
        "provider": "Jobicy",
        "collection": "remote_jobs",
        "provider_job_id": 173747,
        "employer": "Example Remote Inc.",
        "geographic_eligibility": "USA",
        "employment_types": ["Full-Time", "Contract"],
        "seniority": "Midweight",
        "industry_categories": ["Engineering", "Data Science"],
        "salary_min": 50000,
        "salary_max": 70000,
        "salary_currency": "USD",
        "salary_period": "yearly",
        "scheduled_expiry": "2027-01-30T23:59:59+00:00",
        "eligibility_notice": (
            "La zone géographique est reprise telle que publiée par Jobicy. "
            "Elle ne prouve pas à elle seule l'éligibilité d'un candidat au Bénin."
        ),
    }
    plan = agent_service.plan_instruction("Trouve des offres d'emploi à distance")

    assert plan["categories"] == ["JOB"]
    ranked = agent_service._rank_catalog([job], plan)
    result = agent_service._result_item(ranked[0], plan)

    assert result["opportunity_type"] == "JOB"
    assert result["agency"] == "Jobicy"
    assert result["employer"] == "Example Remote Inc."
    assert result["geographic_eligibility"] == "USA"
    assert result["contract_type"] == "Full-Time, Contract"
    assert result["experience"] == "Midweight"
    assert result["professional_fields"] == ["Engineering", "Data Science"]
    assert result["salary_min"] == 50000
    assert result["salary_max"] == 70000
    assert result["salary_currency"] == "USD"
    assert result["salary_period"] == "yearly"
    assert result["eligibility_notice"]
    assert result["benin_specific_eligibility"] == "NOT_STATED"
    assert result["close_date"] is None
    assert any(
        "L'accès depuis le Bénin n'est pas confirmé" in warning
        for warning in result["warnings"]
    )
    assert any(
        "n'est pas une date limite de candidature" in warning
        for warning in result["warnings"]
    )


def test_catalog_source_display_name_identifies_jobicy_remote_jobs() -> None:
    item = {
        "metadata": {
            "provider": "Jobicy",
            "collection": "remote_jobs",
        }
    }
    assert agent_service._catalog_source_display_name(item) == "Jobicy"


def test_akin_displays_remote_ok_metadata_without_inventing_benin_eligibility() -> None:
    job = _item(
        title="Python Engineer",
        opportunity_type="JOB",
        audience="NOT_SPECIFIED",
        segments=[],
        student_relevance="UNKNOWN",
        international="NOT_STATED",
    )
    job["metadata"] = {
        "provider": "Remote OK",
        "collection": "remote_jobs",
        "provider_job_id": "12345",
        "employer": "Example Ltd",
        "location": "US Only",
        "tags": ["python", "backend"],
        "salary_min": 80000,
        "salary_max": 120000,
        "salary_currency": None,
        "salary_period": None,
        "eligibility_notice": (
            "La localisation est reprise telle que publiée. "
            "Elle ne confirme pas à elle seule l'éligibilité d'un candidat au Bénin."
        ),
    }
    plan = agent_service.plan_instruction("Trouve des offres d'emploi à distance")

    ranked = agent_service._rank_catalog([job], plan)
    result = agent_service._result_item(ranked[0], plan)

    assert result["opportunity_type"] == "JOB"
    assert result["agency"] == "Remote OK"
    assert result["employer"] == "Example Ltd"
    assert result["location"] == "US Only"
    assert result["professional_fields"] == ["python", "backend"]
    assert result["salary_min"] == 80000
    assert result["salary_max"] == 120000
    assert result["salary_currency"] is None
    assert result["salary_period"] is None
    assert result["benin_specific_eligibility"] == "NOT_STATED"
    assert any(
        "ne confirme pas à elle seule l'éligibilité depuis le Bénin" in warning
        for warning in result["warnings"]
    )


def test_catalog_source_display_name_identifies_remote_ok_remote_jobs() -> None:
    item = {"metadata": {"provider": "Remote OK", "collection": "remote_jobs"}}
    assert agent_service._catalog_source_display_name(item) == "Remote OK"


def test_distance_search_matches_governed_remote_jobs_catalog_sources() -> None:
    item = _item(
        title="Sales Engineering Director - Emerging Markets",
        opportunity_type="JOB",
        audience="NOT_SPECIFIED",
        segments=[],
        student_relevance="UNKNOWN",
        international="NOT_STATED",
    )
    item["agency"] = "Remote OK"
    item["metadata"] = {
        "provider": "Remote OK",
        "collection": "remote_jobs",
        "employer": "Zscaler",
        "location": "EMEA",
        "tags": ["programming"],
    }
    plan = agent_service.plan_instruction("Trouve des offres d'emploi à distance")

    ranked = agent_service._rank_catalog([item], plan)
    assert len(ranked) == 1
    assert ranked[0]["item"]["agency"] == "Remote OK"
    assert ranked[0]["query_score"] > 0


def test_teletravail_synonyms_match_jobicy_remote_jobs_sources() -> None:
    item = _item(
        title="Data Engineer",
        opportunity_type="JOB",
        audience="NOT_SPECIFIED",
        segments=[],
        student_relevance="UNKNOWN",
        international="NOT_STATED",
    )
    item["agency"] = "Jobicy"
    item["metadata"] = {
        "provider": "Jobicy",
        "collection": "remote_jobs",
        "employer": "Example Inc.",
    }

    plan = agent_service.plan_instruction("Trouve des emplois en télétravail")
    ranked = agent_service._rank_catalog([item], plan)

    assert len(ranked) == 1
    assert ranked[0]["item"]["agency"] == "Jobicy"


def test_remote_job_search_preserves_provider_diversity_in_top_results() -> None:
    items = []
    for provider in ("Jobicy", "Remote OK"):
        for index in range(12):
            item = _item(
                title=f"Remote Support Engineer {provider} {index}",
                opportunity_type="JOB",
                audience="NOT_SPECIFIED",
                segments=[],
                student_relevance="UNKNOWN",
                international="NOT_STATED",
            )
            item["agency"] = provider
            item["published_at"] = (
                "2026-12-31T10:00:00+00:00"
                if provider == "Jobicy"
                else "2026-12-30T10:00:00+00:00"
            )
            item["metadata"] = {
                "provider": provider,
                "collection": "remote_jobs",
                "employer": f"Employer {index}",
                "location": "Worldwide",
            }
            items.append(item)

    plan = agent_service.plan_instruction("Trouve des offres d'emploi à distance")
    ranked = agent_service._rank_catalog(items, plan)
    providers = [
        agent_service._metadata(candidate["item"]).get("provider")
        for candidate in ranked
    ]

    assert len(ranked) == 10
    assert providers.count("Jobicy") >= 2
    assert providers.count("Remote OK") >= 2


def test_edx_learning_resource_matches_training_search_and_reports_audit_limits() -> (
    None
):
    course = _item(
        title="Introduction to Computer Science",
        opportunity_type="LEARNING_RESOURCE",
    )
    course["metadata"] = {
        "provider": "edX",
        "collection": "learning_courses",
        "subjects": ["Computer Science", "Programming"],
        "level": "introductory",
        "course_languages": ["en", "fr"],
        "course_runs": [
            {
                "start": "2027-01-10T00:00:00Z",
                "end": "2027-06-10T00:00:00Z",
                "enrollment_start": "2026-12-01T00:00:00Z",
                "enrollment_end": "2027-03-01T00:00:00Z",
                "language": "en",
                "pacing": "self-paced",
                "min_effort_hours_per_week": 4,
                "max_effort_hours_per_week": 8,
                "seats": [
                    {"type": "audit", "price": "0.00", "currency": "USD"},
                    {"type": "verified", "price": "149.00", "currency": "USD"},
                ],
            }
        ],
        "has_audit_track": True,
        "has_free_audit_track": True,
        "has_paid_or_verified_track": True,
    }
    plan = agent_service.plan_instruction(
        "Trouve des formations gratuites en informatique"
    )

    filtered = agent_service._filter_catalog([course], plan)
    ranked = agent_service._rank_catalog(filtered, plan)
    assert len(ranked) == 1

    result = agent_service._result_item(ranked[0], plan)
    assert result["opportunity_type"] == "LEARNING_RESOURCE"
    assert result["professional_fields"] == ["Computer Science", "Programming"]
    assert result["course_languages"] == ["en", "fr"]
    assert result["course_level"] == "introductory"
    assert result["has_audit_track"] is True
    assert result["has_free_audit_track"] is True
    assert result["has_paid_or_verified_track"] is True
    assert result["course_enrollment_end"] == "2027-03-01T00:00:00Z"
    assert any(
        "formule d'audit au prix de 0" in reason for reason in result["match_reasons"]
    )
    assert any(
        "certificat ou la formule vérifiée peut rester payant" in reason
        for reason in result["match_reasons"]
    )


@pytest.mark.asyncio
async def test_edx_discovery_is_disabled_until_explicitly_enabled(monkeypatch) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_EDX_DISCOVERY_ENABLED", False)
    async with httpx.AsyncClient() as client:
        (
            items,
            warning,
            attempted,
            truncated,
        ) = await agent_service._fetch_edx_courses_on_demand(
            client,
            {"categories": ["TRAINING"], "query_terms": ["artificial intelligence"]},
        )

    assert items == []
    assert warning is None
    assert attempted is False
    assert truncated is False


@pytest.mark.asyncio
async def test_edx_discovery_runs_only_for_training_queries_and_reports_truncation(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_EDX_DISCOVERY_ENABLED", True)
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_BASE_URL", "https://agent.example")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["payload"] = __import__("json").loads(request.content)
        return httpx.Response(
            200,
            headers={"x-edx-discovery-truncated": "true"},
            json={
                "items": [
                    {
                        "title": "Introduction to Data Science",
                        "provider": "edX",
                        "metadata": {
                            "provider": "edX",
                            "collection": "learning_courses",
                        },
                    }
                ],
                "limit": 15,
                "offset": 0,
                "has_more": False,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        (
            items,
            warning,
            attempted,
            truncated,
        ) = await agent_service._fetch_edx_courses_on_demand(
            client,
            {
                "categories": ["TRAINING"],
                "query_terms": ["data science", "statistics"],
            },
        )

    assert seen["method"] == "POST"
    assert seen["path"] == "/api/v1/opportunities/edx/discover"
    assert seen["payload"] == {"query": "data science statistics", "limit": 15}
    assert len(items) == 1
    assert items[0]["provider"] == "edX"
    assert warning and "limite" in warning
    assert attempted is True
    assert truncated is True


@pytest.mark.asyncio
async def test_edx_and_web_discovery_keep_independent_step_statuses(monkeypatch) -> None:
    monkeypatch.setattr(agent_service, "plan_with_gemini", lambda _message: _none())
    monkeypatch.setattr(
        settings,
        "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID",
        "01a29233-74a7-7608-9f93-3483853fa4d5",
    )
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_X_SEARCH_ENABLED", False)
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_EDX_DISCOVERY_ENABLED", True)
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED", False)

    async def fake_catalog(_client):
        return [], True, 1, 0

    async def fake_web_discovery(*_args, **_kwargs):
        return [], "Avertissement Web indépendant.", True, {}

    async def fake_x_discovery(*_args, **_kwargs):
        return [], None, False

    async def fake_edx_discovery(*_args, **_kwargs):
        return [], "Avertissement edX indépendant.", True, False

    monkeypatch.setattr(agent_service, "_fetch_catalog", fake_catalog)
    monkeypatch.setattr(
        agent_service, "_fetch_multi_source_web_discovery", fake_web_discovery
    )
    monkeypatch.setattr(agent_service, "_fetch_x_recent_search_leads", fake_x_discovery)
    monkeypatch.setattr(agent_service, "_fetch_edx_courses_on_demand", fake_edx_discovery)

    result = await agent_service.execute_instruction(
        "Trouve des formations en data science"
    )

    steps = {step["id"]: step for step in result["steps"]}
    assert steps["web_search"]["status"] == "warning"
    assert steps["web_search"]["detail"] == "Avertissement Web indépendant."
    assert steps["edx_course_catalog"]["status"] == "warning"
    assert steps["edx_course_catalog"]["detail"] == "Avertissement edX indépendant."
    assert "web_search.search" in result["tools_used"]
    assert "edx.course_catalog.discover" in result["tools_used"]


@pytest.mark.asyncio
async def test_edx_discovery_skips_non_training_queries_even_when_enabled(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_EDX_DISCOVERY_ENABLED", True)
    async with httpx.AsyncClient() as client:
        (
            items,
            warning,
            attempted,
            truncated,
        ) = await agent_service._fetch_edx_courses_on_demand(
            client,
            {"categories": ["SCHOLARSHIP"], "query_terms": ["data science"]},
        )

    assert items == []
    assert warning is None
    assert attempted is False
    assert truncated is False


def test_plan_instruction_recognizes_french_and_english_public_tenders() -> None:
    french = agent_service.plan_instruction(
        "Trouve des appels d’offres et marchés publics au Bénin"
    )
    english = agent_service.plan_instruction(
        "Find public procurement tenders in South Sudan"
    )
    assert "TENDER" in french["categories"]
    assert "TENDER" in english["categories"]


def test_jubajobs_catalog_item_preserves_provider_attribution_and_listing_link() -> (
    None
):
    item = _item(
        title="WASH Programme Officer",
        opportunity_type="JOB",
        audience="NOT_SPECIFIED",
        segments=[],
        student_relevance="UNKNOWN",
        international="NOT_STATED",
    )
    item["agency"] = "Example Relief Organisation"
    item["publication_url"] = "https://jubajobs.com/listings/401"
    item["metadata"] = {
        "provider": "JubaJobs",
        "source_kind": "provider_partner_rss",
        "source_feed_type": "jobs",
        "collection": "jobs",
        "employer": "Example Relief Organisation",
        "location": "Juba, South Sudan",
        "data_limitations": [
            "Éligibilité au Bénin à confirmer auprès de l’organisateur."
        ],
    }
    item["attribution"] = (
        "Source : JubaJobs. Cette annonce provient du flux partenaire JubaJobs ; "
        "consultez la fiche JubaJobs pour les détails et la candidature."
    )

    plan = agent_service.plan_instruction("Trouve des offres d'emploi WASH")
    ranked = agent_service._rank_catalog([item], plan)
    assert len(ranked) == 1
    result = agent_service._result_item(ranked[0], plan)

    assert result["opportunity_type"] == "JOB"
    assert result["provider"] == "JubaJobs"
    assert result["agency"] == "Example Relief Organisation"
    assert result["publication_url"] == "https://jubajobs.com/listings/401"
    assert result["attribution"] == item["attribution"]


@pytest.mark.parametrize(
    "provider",
    ["Grants.watch", "The Stack", "World Bank Group", "TED"],
)
def test_catalog_source_display_name_identifies_new_free_open_providers(
    provider: str,
) -> None:
    item = {"metadata": {"provider": provider}}
    assert agent_service._catalog_source_display_name(item) == provider


def test_result_item_preserves_the_stack_provider_employer_and_attribution() -> None:
    item = _item(
        title="Machine Learning Engineer",
        opportunity_type="JOB",
        audience="NOT_SPECIFIED",
    )
    item["agency"] = "The Stack"
    item["publication_url"] = "https://jobs.trythestack.co/jobs/ml-engineer-example"
    item["metadata"] = {
        "provider": "The Stack",
        "collection": "remote_jobs",
        "employer": "Example AI",
        "employer_application_url": "https://careers.example.org/jobs/ml-engineer",
        "eligibility_notice": "Postes technologiques en Europe ; vérifier les restrictions.",
    }
    item["attribution"] = "Jobs from The Stack — https://jobs.trythestack.co"
    plan = agent_service.plan_instruction(
        "Trouve des offres d'emploi en intelligence artificielle"
    )
    ranked = agent_service._rank_catalog([item], plan)
    assert ranked
    result = agent_service._result_item(ranked[0], plan)
    assert result["provider"] == "The Stack"
    assert result["agency"] == "Example AI"
    assert result["publication_url"] == item["publication_url"]
    assert result["application_url"] == "https://careers.example.org/jobs/ml-engineer"
    assert result["attribution"] == item["attribution"]


@pytest.mark.asyncio
async def test_catalog_failure_falls_back_to_enabled_web_discovery(monkeypatch) -> None:
    source_id = "01a29233-74a7-7608-9f93-3483853fa4d5"
    monkeypatch.setattr(agent_service, "plan_with_gemini", lambda _message: _none())
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID", source_id)

    class CatalogUnavailableClient:
        search_calls: list[dict] = []

        def __init__(self, **kwargs) -> None:
            type(self).search_calls = []
            self.get_calls = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url: str, *, params: dict, headers: dict):
            self.get_calls += 1
            raise httpx.ConnectError("catalog offline")

        async def post(self, url: str, *, json: dict, headers: dict):
            if url.endswith("/api/v1/search/plan"):
                return FakeUpstreamResponse(
                    {"detail": "planner unavailable"}, status_code=422
                )
            type(self).search_calls.append(json)
            return FakeUpstreamResponse(
                {
                    "source_id": source_id,
                    "provider_id": "tavily-search-v1",
                    "query": json["query"],
                    "retrieved_at": "2027-01-01T00:00:00Z",
                    "persisted": False,
                    "results_are_verified_opportunities": False,
                    "results": (
                        [
                            {
                                "title": "Artificial Intelligence Research Fellowship",
                                "url": "https://example.org/open-fellowship",
                                "score": 0.91,
                            }
                        ]
                        if len(type(self).search_calls) == 1
                        else []
                    ),
                }
            )

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", CatalogUnavailableClient)
    result = await agent_service.execute_instruction(
        "Trouve des bourses en intelligence artificielle"
    )

    catalog_step = next(step for step in result["steps"] if step["id"] == "catalog")
    web_step = next(step for step in result["steps"] if step["id"] == "web_search")
    assert result["status"] == "partial"
    assert result["result_summary"]["catalog_count"] == 0
    assert result["result_summary"]["catalog_complete"] is False
    assert result["result_summary"]["catalog_retry_count"] == 1
    assert result["execution_evaluation"]["summary"]["automatic_retries_executed"] == 1
    assert "catalogue" in result["result_summary"]["catalog_warning"].lower()
    assert "indisponible" in result["result_summary"]["catalog_warning"].lower()
    assert catalog_step["status"] == "warning"
    assert web_step["status"] == "warning"
    assert len(CatalogUnavailableClient.search_calls) == agent_service.MAX_WEB_DISCOVERY_QUERIES
    assert "poursuivi uniquement avec les sources secondaires autorisées" in result["assistant_message"]
    assert len(result["execution_evaluation"]["observations"]) > 0
    catalog_observation = next(
        item for item in result["execution_evaluation"]["observations"]
        if item["task_id"] == "catalog_discovery"
    )
    assert catalog_observation["status"] == "failure"
    catalog_decision = next(
        item for item in result["execution_evaluation"]["decisions"]
        if item["task_id"] == "catalog_discovery"
    )
    assert catalog_decision["decision"] == "continue_with_fallback"
    assert result["result_summary"]["web_search_count"] == 1
    assert len(result["tools_used"]) >= 2


@pytest.mark.asyncio
async def test_transient_catalog_transport_failure_is_retried_once(monkeypatch) -> None:
    monkeypatch.setattr(agent_service, "plan_with_gemini", lambda _message: _none())

    class RetryCatalogClient:
        def __init__(self, **kwargs) -> None:
            self.get_calls = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url: str, *, params: dict, headers: dict):
            self.get_calls += 1
            if self.get_calls == 1:
                raise httpx.ConnectError("temporary connection failure")
            return FakeUpstreamResponse(
                {
                    "items": [_item(title="Artificial Intelligence Fellowship")],
                    "limit": 50,
                    "offset": 0,
                    "has_more": False,
                }
            )

        async def post(self, url: str, *, json: dict, headers: dict):
            raise AssertionError("No secondary provider should be called")

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", RetryCatalogClient)
    result = await agent_service.execute_instruction("Trouve des fellowships en IA")

    assert result["status"] == "completed"
    assert result["result_summary"]["catalog_count"] == 1
    assert result["result_summary"]["catalog_retry_count"] == 1
    assert result["execution_evaluation"]["summary"]["automatic_retries_executed"] == 1
    catalog_observation = next(
        item for item in result["execution_evaluation"]["observations"]
        if item["task_id"] == "catalog_discovery"
    )
    assert catalog_observation["status"] == "success"
    assert catalog_observation["retry_count"] == 1


@pytest.mark.asyncio
async def test_official_page_arbitration_preserves_catalogue_conflicts_and_stale_deadlines() -> None:
    lead = agent_service._web_search_result_item(
        {"title": "Appel à projets", "url": "https://example.test/appel"},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-31T12:00:00Z",
    )
    assert lead is not None
    lead["metadata"]["close_date"] = "2027-04-30"
    payload = {
        "provider_source_id": "01a29233-74a7-7608-9f93-3483853fa4d5",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": "https://example.test/appel",
        "fetched_at": "2027-01-01T08:00:00Z",
        "fields": [
            {
                "field_path": "application.deadline",
                "status": "explicit",
                "facts": [{
                    "value": "2027-03-31",
                    "source_url": "https://example.test/appel",
                    "observed_at": "2027-01-01T08:00:00Z",
                    "locator": "body_text",
                }],
            }
        ],
    }

    class InspectionClient(FakeAsyncClient):
        async def post(self, url: str, *, json: dict, headers: dict):
            return FakeUpstreamResponse(payload)

    await agent_service._inspect_official_page_leads(
        InspectionClient(response=FakeUpstreamResponse({})), [lead]
    )
    metadata = lead["metadata"]
    assert metadata["close_date"] == "2027-04-30"
    assert metadata["official_page_facts"][0]["evidence_status"] == "CONTRADICTORY"
    assert metadata["official_page_field_statuses"][0]["evidence_status"] == "CONTRADICTORY"
    assert metadata["official_page_source_conflicts"] == [{
        "field_path": "application.deadline",
        "existing_record_value": "2027-04-30",
        "official_value": "2027-03-31",
        "existing_record_source_url": "https://example.test/appel",
        "official_source_url": "https://example.test/appel",
    }]
    plan = agent_service.plan_instruction("Trouve cet appel à projets.")
    result = agent_service._result_item(
        agent_service._rank_catalog([lead], plan)[0], plan
    )
    assert any("sources ne donnent pas la même date limite" in warning for warning in result["warnings"])


@pytest.mark.asyncio
async def test_official_benin_country_list_does_not_override_existing_restriction() -> None:
    lead = agent_service._web_search_result_item(
        {"title": "Appel à candidatures", "url": "https://example.test/eligibility"},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-31T12:00:00Z",
    )
    assert lead is not None
    lead["metadata"]["eligibility_text"] = (
        "Applicants from Benin are not eligible to apply."
    )
    payload = {
        "provider_source_id": "01a29233-74a7-7608-9f93-3483853fa4d5",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": "https://example.test/eligibility",
        "fetched_at": "2027-01-01T08:00:00Z",
        "fields": [
            {
                "field_path": "eligibility.countries",
                "status": "explicit",
                "facts": [{
                    "value": "Benin, Ghana and Togo",
                    "source_url": "https://example.test/eligibility",
                    "observed_at": "2027-01-01T08:00:00Z",
                    "locator": "body_text",
                }],
            }
        ],
    }

    class InspectionClient(FakeAsyncClient):
        async def post(self, url: str, *, json: dict, headers: dict):
            return FakeUpstreamResponse(payload)

    await agent_service._inspect_official_page_leads(
        InspectionClient(response=FakeUpstreamResponse({})), [lead]
    )
    metadata = lead["metadata"]
    assert metadata.get("geographic_eligibility") is None
    assert metadata["official_page_facts"][0]["evidence_status"] == "CONTRADICTORY"
    assert metadata["official_page_field_statuses"][0]["evidence_status"] == "CONTRADICTORY"
    assert metadata["official_page_source_conflicts"]
    assert agent_service._benin_eligibility_with_official_evidence(metadata) == "CONFLICTING_SIGNALS"


@pytest.mark.asyncio
async def test_official_page_arbitration_marks_past_deadline_stale() -> None:
    lead = agent_service._web_search_result_item(
        {"title": "Ancien appel", "url": "https://example.test/ancien"},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-31T12:00:00Z",
    )
    assert lead is not None
    payload = {
        "provider_source_id": "01a29233-74a7-7608-9f93-3483853fa4d5",
        "storage_allowed": True,
        "reporting_allowed": True,
        "page_url": "https://example.test/ancien",
        "fetched_at": "2027-01-01T08:00:00Z",
        "fields": [
            {
                "field_path": "application.deadline",
                "status": "explicit",
                "facts": [{
                    "value": "2026-12-31",
                    "source_url": "https://example.test/ancien",
                    "observed_at": "2027-01-01T08:00:00Z",
                    "locator": "body_text",
                }],
            }
        ],
    }

    class InspectionClient(FakeAsyncClient):
        async def post(self, url: str, *, json: dict, headers: dict):
            return FakeUpstreamResponse(payload)

    await agent_service._inspect_official_page_leads(
        InspectionClient(response=FakeUpstreamResponse({})), [lead]
    )
    metadata = lead["metadata"]
    assert metadata.get("close_date") is None
    assert metadata["official_page_facts"][0]["evidence_status"] == "STALE"
    assert metadata["official_page_field_statuses"][0]["evidence_status"] == "STALE"
    plan = agent_service.plan_instruction("Trouve cet ancien appel.")
    result = agent_service._result_item(
        agent_service._rank_catalog([lead], plan)[0], plan
    )
    assert any("date limite déjà passée" in warning for warning in result["warnings"])


def test_official_country_evidence_confirms_benin_without_inventing_exclusion() -> None:
    explicit_benin = {
        "official_page_field_statuses": [{
            "field_path": "eligibility.countries",
            "status": "EXPLICIT",
            "evidence_status": "CONFIRMED",
        }],
        "official_page_facts": [{
            "field_path": "eligibility.countries",
            "status": "EXPLICIT",
            "evidence_status": "CONFIRMED",
            "value": "Bénin, Togo et Sénégal",
        }],
    }
    country_list_without_benin = {
        "official_page_field_statuses": [{
            "field_path": "eligibility.countries",
            "status": "EXPLICIT",
            "evidence_status": "CONFIRMED",
        }],
        "official_page_facts": [{
            "field_path": "eligibility.countries",
            "status": "EXPLICIT",
            "evidence_status": "CONFIRMED",
            "value": "Ghana et Togo",
        }],
    }
    contradictory = {
        "official_page_field_statuses": [{
            "field_path": "eligibility.countries",
            "status": "EXPLICIT",
            "evidence_status": "CONTRADICTORY",
        }],
        "official_page_facts": [{
            "field_path": "eligibility.countries",
            "status": "EXPLICIT",
            "evidence_status": "CONTRADICTORY",
            "value": "Bénin, Togo et Sénégal",
        }],
    }

    assert agent_service._benin_eligibility_with_official_evidence(explicit_benin) == "EXPLICITLY_CONFIRMED"
    # A list that omits Benin does not prove that Beninese applicants are forbidden.
    assert agent_service._benin_eligibility_with_official_evidence(country_list_without_benin) == "NOT_STATED"
    assert agent_service._benin_eligibility_with_official_evidence(contradictory) == "CONFLICTING_SIGNALS"


def test_official_benin_country_list_conflicts_with_explicit_catalogue_restriction() -> None:
    metadata = {
        "eligibility_text": "Applicants from Benin are not eligible to apply.",
        "official_page_field_statuses": [{
            "field_path": "eligibility.countries",
            "status": "EXPLICIT",
            "evidence_status": "CONFIRMED",
        }],
        "official_page_facts": [{
            "field_path": "eligibility.countries",
            "status": "EXPLICIT",
            "evidence_status": "CONFIRMED",
            "value": "Benin, Ghana and Togo",
        }],
    }
    assert agent_service._benin_eligibility_with_official_evidence(metadata) == "CONFLICTING_SIGNALS"


def test_funding_evidence_status_does_not_overstate_amount_or_no_cost_sharing() -> None:
    metadata: dict = {}
    assert agent_service._funding_evidence_status("FULLY_FUNDED_EXPLICIT", metadata) == "CONFIRMED"
    assert agent_service._funding_evidence_status("PARTIAL_FUNDING_EXPLICIT", metadata) == "CONFIRMED"
    assert agent_service._funding_evidence_status("AWARD_AMOUNT_PUBLISHED", metadata) == "CONFIRMED"
    assert agent_service._funding_evidence_status("COST_SHARING_REQUIRED", metadata) == "CONFIRMED"
    assert agent_service._funding_evidence_status("NOT_SPECIFIED", metadata) == "MISSING"
    assert agent_service._funding_evidence_status("NO_COST_SHARING_REPORTED", metadata) == "UNVERIFIED"

    # A future funding assessment from the inspector must take precedence over
    # a stale or conflicting catalogue classification; absence is not a refusal.
    metadata["official_page_field_statuses"] = [{
        "field_path": "funding.description",
        "status": "CONFLICTING",
        "evidence_status": "CONTRADICTORY",
    }]
    assert agent_service._funding_evidence_status("FULLY_FUNDED_EXPLICIT", metadata) == "CONTRADICTORY"
    metadata["official_page_field_statuses"] = [{
        "field_path": "funding.description",
        "status": "MISSING",
        "evidence_status": "MISSING",
    }]
    # Absence on the inspected page does not erase explicit catalogue evidence.
    assert agent_service._funding_evidence_status("FULLY_FUNDED_EXPLICIT", metadata) == "CONFIRMED"


def test_result_exposes_separate_eligibility_and_funding_evidence_states() -> None:
    item = _item(title="Artificial Intelligence Fellowship", international="NOT_STATED")
    item["classification"]["funding_coverage"] = "AWARD_AMOUNT_PUBLISHED"
    candidate = {
        "item": item,
        "score": 10,
        "query_score": 1,
        "category_match": True,
        "related_category": False,
        "reasons": [],
    }
    result = agent_service._result_item(candidate, {})

    assert result["international_eligibility_evidence_status"] == "MISSING"
    assert result["benin_eligibility_evidence_status"] == "MISSING"
    assert result["individual_application_evidence_status"] == "CONFIRMED"
    assert result["student_target_evidence_status"] == "CONFIRMED"
    assert result["funding_evidence_status"] == "CONFIRMED"
    assert result["funding_evidence_source"] == "CATALOGUE_CLASSIFICATION"
    assert result["funding_coverage"] == "AWARD_AMOUNT_PUBLISHED"
    assert any("ne prouve pas un financement intégral" in warning for warning in result["warnings"])



def test_no_cost_sharing_signal_does_not_satisfy_confirmed_funding_preference() -> None:
    item = _item(title="Artificial Intelligence Fellowship")
    item["classification"]["funding_coverage"] = "NO_COST_SHARING_REPORTED"
    candidate = {
        "item": item,
        "score": 5,
        "query_score": 1,
        "category_match": True,
        "related_category": False,
        "reasons": [],
    }
    result = agent_service._result_item(
        candidate,
        {"funding_preference": True},
    )

    assert result["funding_evidence_status"] == "UNVERIFIED"
    assert result["match_level"] == "POTENTIAL"
    assert any("ne prouve pas" in warning for warning in result["warnings"])


def test_conflicting_official_funding_evidence_blocks_strict_full_funding_filter() -> None:
    item = _item(title="Fully funded Artificial Intelligence Fellowship")
    item["classification"]["funding_coverage"] = "FULLY_FUNDED_EXPLICIT"
    item["metadata"]["official_page_field_statuses"] = [{
        "field_path": "funding.description",
        "status": "CONFLICTING",
        "evidence_status": "CONTRADICTORY",
    }]
    plan = {
        "categories": [],
        "query_terms": [],
        "require_explicit_full_funding": True,
    }
    assert item not in agent_service._filter_catalog([item], plan)


def test_inspected_page_without_compact_funding_fact_keeps_funding_unverified() -> None:
    item = agent_service._web_search_result_item(
        {"title": "Bourse de recherche", "url": "https://example.test/bourse"},
        source_id="01a29233-74a7-7608-9f93-3483853fa4d5",
        provider_id="tavily-search-v1",
        retrieved_at="2026-12-31T12:00:00Z",
    )
    assert item is not None
    item["metadata"].update(
        {
            "official_page_inspection_status": "INSPECTED",
            "official_page_field_statuses": [
                {
                    "field_path": "funding.description",
                    "status": "EXPLICIT",
                    "reason": "",
                    "evidence_status": "UNVERIFIED",
                }
            ],
            "official_page_facts": [],
        }
    )
    result = agent_service._result_item(
        {
            "item": item,
            "score": 1,
            "query_score": 1,
            "category_match": True,
            "related_category": False,
            "reasons": [],
        },
        {"funding_preference": True},
    )

    assert result["funding_coverage"] == "NOT_SPECIFIED"
    assert result["funding_evidence_status"] == "UNVERIFIED"
    assert any(
        "aucun fait financier compact" in warning for warning in result["warnings"]
    )
