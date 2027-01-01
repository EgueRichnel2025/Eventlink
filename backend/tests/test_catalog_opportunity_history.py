from app.services.catalog_opportunity_history import (
    build_catalog_opportunity_follow_up,
    collect_catalog_opportunities_from_history,
    project_catalog_opportunity_for_history,
)

OBSERVED_AT = "2027-01-01T08:00:00Z"


def _result(**overrides):
    result = {
        "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
        "source_item_id": "catalog:opportunity-123",
        "title": "AI Research Fellowship",
        "publication_url": "https://funding.example.test/fellowship",
        "application_url": "https://funding.example.test/apply",
        "agency": "Research Foundation",
        "location": "Accra, Ghana",
        "close_date": "15 March 2027",
        "application_status": "OPEN_UNTIL_DATE",
        "application_status_label": "Date limite non dépassée communiquée ; ouverture actuelle à confirmer",
        "publication_freshness": "RECENT_PUBLICATION",
        "international_individual_eligibility": "EXPLICITLY_ALLOWED",
        "international_eligibility_evidence_status": "CONFIRMED",
        "benin_specific_eligibility": "NOT_STATED",
        "benin_eligibility_evidence_status": "MISSING",
        "individual_application_eligibility": "EXPLICITLY_CONFIRMED",
        "individual_application_evidence_status": "CONFIRMED",
        "student_target_eligibility": "EXPLICITLY_CONFIRMED",
        "student_target_evidence_status": "CONFIRMED",
        "target_audience": "INDIVIDUALS",
        "audience_segments": ["STUDENTS", "RESEARCHERS"],
        "funding_coverage": "AWARD_AMOUNT_PUBLISHED",
        "funding_evidence_status": "CONFIRMED",
        "funding_benefits": [
            "Accommodation",
            "Travel support",
            "RAW_SOURCE_TEXT_NOT_ALLOWED",
        ],
        "award_floor": 2500,
        "salary_min": 32000,
        "salary_max": 48000,
        "salary_currency": "USD",
        "salary_period": "year",
        "award_ceiling": 5000,
        "professional_fields": ["Artificial Intelligence", "Data Science"],
        "education_levels": ["UNDERGRADUATE", "GRADUATE"],
        "confidence": "HIGH",
        "match_level": "STRONG",
        "evidence": [{"explanation": "RAW_EVIDENCE_PROSE_MUST_NOT_ENTER_MEMORY"}],
        "warnings": ["RAW_WARNING_MUST_NOT_ENTER_MEMORY"],
        "eligibility_text": "RAW_ELIGIBILITY_PROSE_MUST_NOT_ENTER_MEMORY",
        "official_page_description": "RAW_PAGE_DESCRIPTION_MUST_NOT_ENTER_MEMORY",
        "attribution": "RAW_ATTRIBUTION_TEXT_MUST_NOT_ENTER_MEMORY",
    }
    result.update(overrides)
    return result


def _history(*results):
    snapshots = [
        project_catalog_opportunity_for_history(item, observed_at=OBSERVED_AT)
        for item in results
    ]
    return [{"catalog_opportunity_memory": [item for item in snapshots if item]}]


def test_projection_keeps_only_compact_allowlisted_catalogue_fields():
    projected = project_catalog_opportunity_for_history(
        _result(), observed_at=OBSERVED_AT
    )

    assert projected is not None
    assert projected["title"] == "AI Research Fellowship"
    assert projected["funding_benefits"] == ["Accommodation", "Travel support"]
    assert projected["salary_currency"] == "USD"
    assert projected["observed_at"] == OBSERVED_AT
    stored = repr(projected)
    assert "RAW_EVIDENCE_PROSE_MUST_NOT_ENTER_MEMORY" not in stored
    assert "RAW_WARNING_MUST_NOT_ENTER_MEMORY" not in stored
    assert "RAW_ELIGIBILITY_PROSE_MUST_NOT_ENTER_MEMORY" not in stored
    assert "RAW_PAGE_DESCRIPTION_MUST_NOT_ENTER_MEMORY" not in stored
    assert "RAW_ATTRIBUTION_TEXT_MUST_NOT_ENTER_MEMORY" not in stored
    assert "RAW_SOURCE_TEXT_NOT_ALLOWED" not in stored


def test_projection_rejects_web_leads_unclassified_items_and_invalid_sources():
    assert (
        project_catalog_opportunity_for_history(
            _result(source_item_id="web-search:source-id"), observed_at=OBSERVED_AT
        )
        is None
    )
    assert (
        project_catalog_opportunity_for_history(
            _result(source_verification_status="WEB_LINK_ONLY"), observed_at=OBSERVED_AT
        )
        is None
    )
    assert (
        project_catalog_opportunity_for_history(
            _result(publication_url="http://unsafe.example.test/fellowship"),
            observed_at=OBSERVED_AT,
        )
        is None
    )
    assert (
        project_catalog_opportunity_for_history(
            _result(title=""), observed_at=OBSERVED_AT
        )
        is None
    )
    assert (
        project_catalog_opportunity_for_history(_result(), observed_at="not-a-time")
        is None
    )


def test_collector_reads_only_deduplicated_bounded_memory_snapshots():
    first = _result()
    second = _result(
        source_item_id="catalog:opportunity-456",
        title="Climate Research Grant",
        publication_url="https://funding.example.test/climate",
    )
    history = _history(first, second)
    history.append({"results": [_result(source_item_id="legacy-raw-result")]})
    history.append(
        {"catalog_opportunity_memory": [history[0]["catalog_opportunity_memory"][0]]}
    )

    collected = collect_catalog_opportunities_from_history(history)

    assert [item["source_item_id"] for item in collected] == [
        "catalog:opportunity-123",
        "catalog:opportunity-456",
    ]
    assert "legacy-raw-result" not in repr(collected)


def test_collector_caps_memory_at_five_unique_items():
    results = [
        _result(
            source_item_id=f"catalog:{index}",
            publication_url=f"https://funding.example.test/{index}",
            title=f"Opportunity {index}",
        )
        for index in range(7)
    ]
    collected = collect_catalog_opportunities_from_history(_history(*results))

    assert len(collected) == 5


def test_follow_up_answers_catalogue_deadline_with_historical_context():
    response = build_catalog_opportunity_follow_up(
        "Et pour la date limite ?", _history(_result())
    )

    assert response is not None
    assert response["intent"] == "REFERENCE_PRIOR_CATALOG_OPPORTUNITY"
    assert response["result_summary"]["new_search_performed"] is False
    assert "15 March 2027" in response["assistant_message"]
    assert "date limite non dépassée" in response["assistant_message"].lower()
    assert OBSERVED_AT[:10] in response["assistant_message"]
    assert "funding.example.test/fellowship" in response["assistant_message"]


def test_follow_up_does_not_claim_published_amount_means_fully_funded():
    response = build_catalog_opportunity_follow_up(
        "Et pour le financement ?", _history(_result())
    )

    assert response is not None
    assert (
        "Montant d’aide publié ; prise en charge intégrale non démontrée"
        in response["assistant_message"]
    )
    assert "Hébergement" in response["assistant_message"]
    assert "Fourchette de montant : 2,500 – 5,000" in response["assistant_message"]
    assert "Financement intégralement garanti" not in response["assistant_message"]


def test_follow_up_answers_benefits_without_inventing_missing_items():
    response = build_catalog_opportunity_follow_up(
        "Et le logement ?", _history(_result())
    )
    no_benefit = build_catalog_opportunity_follow_up(
        "Et le logement ?", _history(_result(funding_benefits=["Travel support"]))
    )

    assert response is not None and "Hébergement" in response["assistant_message"]
    assert no_benefit is not None
    assert "Aucun avantage relatif au logement" in no_benefit["assistant_message"]


def test_follow_up_keeps_unknown_benin_eligibility_unknown():
    response = build_catalog_opportunity_follow_up(
        "Et pour les Béninois ?", _history(_result())
    )

    assert response is not None
    assert (
        "Admissibilité spécifique au Bénin : Non précisée dans les informations examinées"
        in response["assistant_message"]
    )
    assert "État de preuve : non précisé" in response["assistant_message"]


def test_new_discovery_request_never_reuses_catalogue_memory():
    response = build_catalog_opportunity_follow_up(
        "Trouve d'autres bourses similaires", _history(_result())
    )

    assert response is None


def test_unrelated_message_does_not_trigger_catalogue_memory():
    response = build_catalog_opportunity_follow_up(
        "Explique-moi le système universitaire", _history(_result())
    )

    assert response is None


def test_stale_catalogue_snapshot_is_marked_as_historical():
    old_result = _result()
    old_history = [
        {
            "catalog_opportunity_memory": [
                project_catalog_opportunity_for_history(
                    old_result, observed_at="2026-10-01T08:00:00Z"
                )
            ]
        }
    ]
    response = build_catalog_opportunity_follow_up(
        "Et pour la date limite ?", old_history
    )

    assert response is not None
    assert "plus de 30 jours" in response["assistant_message"]


def test_invalid_stored_memory_shape_is_ignored():
    history = [
        {
            "catalog_opportunity_memory": [
                {"source_verification_status": "CATALOG_SOURCE_CLASSIFICATION"},
                None,
            ]
        }
    ]

    assert collect_catalog_opportunities_from_history(history) == []


def test_follow_up_answers_salary_without_losing_currency_or_period():
    response = build_catalog_opportunity_follow_up(
        "Et pour le salaire ?", _history(_result())
    )

    assert response is not None
    assert (
        "Rémunération enregistrée : 32,000 – 48,000 USD / year"
        in response["assistant_message"]
    )


def test_follow_up_answers_programme_dates_and_study_level():
    result = _result(
        program_start_date="2027-06-01",
        program_end_date="2027-08-30",
        study_level="UNDERGRADUATE",
    )
    dates = build_catalog_opportunity_follow_up(
        "Et les dates du programme ?", _history(result)
    )
    level = build_catalog_opportunity_follow_up(
        "Et le niveau d'études ?", _history(result)
    )

    assert dates is not None and "2027-06-01" in dates["assistant_message"]
    assert dates is not None and "2027-08-30" in dates["assistant_message"]
    assert (
        level is not None
        and "Premier cycle universitaire" in level["assistant_message"]
    )


def test_projection_rebuilds_display_status_from_allowed_enum():
    projected = project_catalog_opportunity_for_history(
        _result(
            application_status="UNTRUSTED_STATUS",
            application_status_label="INJECTED_STATUS_LABEL",
            funding_coverage="CLAIMED_FULL_FUNDING",
            confidence="CERTAIN_ALWAYS",
            match_level="PERFECT",
        ),
        observed_at=OBSERVED_AT,
    )

    assert projected is not None
    assert "application_status" not in projected
    assert "funding_coverage" not in projected
    assert "confidence" not in projected
    assert "match_level" not in projected
    assert "INJECTED_STATUS_LABEL" not in repr(projected)


def test_vague_follow_up_does_not_trigger_catalogue_memory():
    response = build_catalog_opportunity_follow_up("Et alors ?", _history(_result()))

    assert response is None


def test_follow_up_returns_application_url_and_audit_language():
    application = build_catalog_opportunity_follow_up(
        "Et comment postuler ?", _history(_result())
    )
    language = build_catalog_opportunity_follow_up(
        "Et quelles langues ?",
        _history(_result(course_languages=["English", "French"])),
    )

    assert application is not None
    assert "https://funding.example.test/apply" in application["assistant_message"]
    assert language is not None
    assert "English, French" in language["assistant_message"]


def test_duration_question_does_not_infer_exact_duration_from_dates():
    response = build_catalog_opportunity_follow_up(
        "Et la durée ?",
        _history(
            _result(program_start_date="2027-06-01", program_end_date="2027-08-30")
        ),
    )

    assert response is not None
    assert "La durée exacte n’était pas enregistrée" in response["assistant_message"]


def test_international_follow_up_includes_source_geography():
    response = build_catalog_opportunity_follow_up(
        "Et pour l'international ?",
        _history(_result(geographic_eligibility="Worldwide; remote participation")),
    )

    assert response is not None
    assert "Worldwide; remote participation" in response["assistant_message"]


def test_benefit_projection_does_not_turn_negated_source_text_into_a_benefit():
    response = build_catalog_opportunity_follow_up(
        "Et le logement ?",
        _history(_result(funding_benefits=["No accommodation support is provided"])),
    )

    assert response is not None
    assert "Aucun avantage relatif au logement" in response["assistant_message"]


def test_partial_award_range_formats_missing_bound_without_crashing():
    response = build_catalog_opportunity_follow_up(
        "Et pour le financement ?",
        _history(_result(award_floor=2500, award_ceiling=None)),
    )

    assert response is not None
    assert (
        "Fourchette de montant : 2,500 – non précisé" in response["assistant_message"]
    )


def test_salary_decimals_are_preserved_in_follow_up():
    response = build_catalog_opportunity_follow_up(
        "Et pour le salaire ?",
        _history(_result(salary_min=32000.5, salary_max=48000.75)),
    )

    assert response is not None
    assert (
        "Rémunération enregistrée : 32,000.5 – 48,000.75 USD / year"
        in response["assistant_message"]
    )
