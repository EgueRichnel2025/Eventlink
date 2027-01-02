import 'package:eventlink/models/agent_model.dart';
import 'package:eventlink/screens/opportunities/opportunity_list_screen.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets(
    'Akin explains institutional grants without exposing internal codes',
    (tester) async {
      tester.view.physicalSize = const Size(1280, 1200);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      const result = AgentOpportunityResult(
        title: 'BJA FY 2026 Second Chance Act Training and Technical Assistance Program',
        sourceItemId: 'catalog:bja-364463',
        agency: 'Bureau of Justice Assistance',
        publicationUrl: 'https://www.grants.gov/search-results-detail/364463',
        applicationStatusLabel:
            'Candidatures ouvertes selon les dates de la source',
        opportunityType: 'INSTITUTIONAL_FUNDING',
        targetAudience: 'ORGANIZATIONS',
        audienceSegments: ['GOVERNMENTS'],
        studentRelevance: 'INSTITUTIONAL',
        individualApplicationEligibility: 'EXPLICITLY_RESTRICTED',
        studentTargetEligibility: 'NOT_STATED',
        beninSpecificEligibility: 'NOT_STATED',
        internationalEligibility: 'NOT_STATED',
        fundingCoverage: 'AWARD_AMOUNT_PUBLISHED',
        awardFloor: '0',
        awardCeiling: '605,000',
        matchLevel: 'POTENTIAL',
        matchReasons: [
          'Cette annonce finance une organisation, pas une bourse étudiante.',
        ],
        warnings: [
          'La candidature est limitée aux organismes invités par le BJA.',
        ],
        evidence: [
          {
            'field': 'eligibility_text',
            'explanation': 'La source limite les demandes au Council of State Governments.',
          },
        ],
        applicantTypes: ['Others'],
        attribution: 'This product uses the Grants.gov API but is not endorsed or certified by the U.S. Department of Health and Human Services.',
      );

      await tester.pumpWidget(
        const MaterialApp(
          home: OpportunityListScreen(
            navigationArgs: OpportunityListNavigationArgs(
              initialQuery: 'Trouve des bourses pour étudiants béninois.',
              akinResults: [result],
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text(result.title), findsOneWidget);
      await tester.tap(find.text(result.title));
      await tester.pumpAndSettle();

      expect(
        find.textContaining('Ce produit utilise l’API Grants.gov'),
        findsOneWidget,
      );
      expect(find.text('Source de publication : '), findsOneWidget);
      expect(find.text('grants.gov'), findsOneWidget);
      expect(find.text('Public cible : '), findsOneWidget);
      expect(
        find.text(
          'Organisations uniquement — pas une candidature étudiante directe',
        ),
        findsOneWidget,
      );
      expect(find.text('Candidature individuelle : '), findsOneWidget);
      expect(
        find.text(
          'La source indique une candidature réservée aux organisations.',
        ),
        findsOneWidget,
      );
      expect(find.text('Admissibilité au Bénin : '), findsOneWidget);
      expect(
        find.text(
          'Non précisée par la source — ce n’est ni une autorisation ni un refus.',
        ),
        findsWidgets,
      );
      expect(find.text('Montants publiés par la source : '), findsOneWidget);
      expect(find.text('Plancher : 0 · Plafond : 605,000'), findsOneWidget);
      expect(find.text('Pourquoi cette piste apparaît'), findsOneWidget);
      expect(find.text('À vérifier avant de postuler'), findsOneWidget);
      expect(
        find.textContaining('Mention d’attribution du fournisseur :'),
        findsOneWidget,
      );
      expect(find.text('NOT_SPECIFIED'), findsNothing);
      expect(find.text('UNKNOWN'), findsNothing);
    },
  );

  testWidgets(
    'Akin does not imply that a future deadline means applications are open',
    (tester) async {
      tester.view.physicalSize = const Size(1280, 1000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      const result = AgentOpportunityResult(
        title: 'AI fellowship with a future deadline',
        sourceItemId: 'catalog:future-deadline',
        audienceSegments: [],
        evidence: [],
        applicantTypes: [],
        applicationStatus: 'OPEN_UNTIL_DATE',
        applicationStatusLabel: 'Date limite non dépassée communiquée ; ouverture actuelle à confirmer',
        warnings: [
          'Une date limite non dépassée est indiquée, mais aucune date d’ouverture n’est fournie.',
        ],
      );

      await tester.pumpWidget(
        const MaterialApp(
          home: OpportunityListScreen(
            navigationArgs: OpportunityListNavigationArgs(
              initialQuery: 'Trouve des bourses en intelligence artificielle.',
              akinResults: [result],
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(
        find.textContaining('Date limite connue · ouverture à confirmer'),
        findsOneWidget,
      );
      await tester.tap(find.text(result.title));
      await tester.pumpAndSettle();
      expect(
        find.textContaining(
          'Date limite non dépassée communiquée ; ouverture actuelle à confirmer',
        ),
        findsOneWidget,
      );
    },
  );

  testWidgets('Akin labels expanded opportunity source families', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1280, 1200);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    const result = AgentOpportunityResult(
      title: 'Bourse de recherche en intelligence artificielle',
      sourceItemId: 'web-search:tavily:q001',
      audienceSegments: ['STUDENTS', 'INDIVIDUALS'],
      evidence: [],
      applicantTypes: [],
      publicationUrl: 'https://example.org/opportunities/ai',
      applicationStatus: 'DEADLINE_NOT_SPECIFIED',
      applicationStatusLabel:
          "Date limite non examinée : Akin n'a conservé que le lien de la page",
      matchLevel: 'POTENTIAL',
      warnings: [
        'Page d’origine non consultée par Akin. Les indications ci-dessus viennent uniquement du titre et du lien.',
      ],
      titleSignals: [
        'Le titre annonce un appel ou une invitation à candidater ; l’ouverture actuelle et les conditions restent à vérifier.',
        'Thème mentionné : intelligence artificielle.',
        'Format annoncé : cours en ligne.',
        'Gratuité annoncée dans le titre ; frais annexes et frais de certification non vérifiés.',
      ],
      attribution: 'Lien découvert via Tavily. Consulte la source originale.',
      discoveryFamily: 'african_opportunity_aggregators',
    );

    await tester.pumpWidget(
      const MaterialApp(
        home: OpportunityListScreen(
          navigationArgs: OpportunityListNavigationArgs(
            initialQuery: 'Recherche des formations gratuites en intelligence artificielle au Bénin. Mes critères : cours en ligne, certification et inscriptions ouvertes.',
            akinResults: [result],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(
      find.textContaining('Agrégateurs d’opportunités Afrique'),
      findsOneWidget,
    );
    expect(
      find.text(
        'Recherche : des formations gratuites en intelligence artificielle au Bénin.',
      ),
      findsOneWidget,
    );
    expect(
      find.textContaining('Date limite non examinée par Akin'),
      findsOneWidget,
    );
    expect(find.textContaining('Piste à vérifier'), findsOneWidget);

    await tester.tap(find.text(result.title));
    await tester.pumpAndSettle();
    expect(
      find.textContaining(
        "Date limite non examinée : Akin n'a conservé que le lien",
      ),
      findsOneWidget,
    );
    expect(find.text('Ce que le titre annonce (à confirmer)'), findsOneWidget);
    expect(
      find.textContaining(
        'Le titre annonce un appel ou une invitation à candidater',
      ),
      findsOneWidget,
    );
    expect(
      find.textContaining('Gratuité annoncée dans le titre'),
      findsOneWidget,
    );
    expect(find.text('Vérification'), findsOneWidget);
    expect(
      find.textContaining('La page d’origine n’a pas encore été consultée.'),
      findsOneWidget,
    );
    expect(find.text('Public cible : '), findsNothing);
    expect(find.text('Candidature individuelle : '), findsNothing);
    expect(find.text('Pourquoi cette piste apparaît'), findsNothing);
    expect(find.text('À vérifier avant de postuler'), findsNothing);
  });

  testWidgets('Akin displays extracted official-page facts with attribution', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1280, 1200);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    const result = AgentOpportunityResult(
      title: 'École d’été sur l’intelligence artificielle',
      sourceItemId: 'web-search:tavily:eeia001',
      audienceSegments: [],
      evidence: [],
      applicantTypes: [],
      publicationUrl: 'https://eeia.bj/programme',
      matchLevel: 'POTENTIAL',
      attribution: 'Page fournisseur consultée le 30 décembre 2026.',
      discoveryFamily: 'benin_west_africa_opportunity_portals',
      officialPageInspectionStatus: 'INSPECTED',
      officialPageTitle: 'EEIA 2026',
      officialPageUrl: 'https://eeia.bj/programme',
      fundingCoverage: 'NOT_SPECIFIED',
      fundingEvidenceStatus: 'CONFIRMED',
      fundingEvidenceSource: 'OFFICIAL_PAGE_FIELD_ASSESSMENT',
      officialPageFacts: [
        {
          'field_path': 'opportunity.organizer',
          'value': 'Fondation Vallet',
          'quote': 'Organisé par : Fondation Vallet.',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'application.opening_date',
          'value': '2026-01-15',
          'quote': 'Ouverture des candidatures : 15 janvier 2026.',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'application.deadline',
          'value': '2026-03-31',
          'quote': 'Date limite : 31 mars 2026.',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'opportunity.program_start_date',
          'value': '20 juillet 2026',
          'quote': 'Début du programme : 20 juillet 2026.',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'opportunity.program_end_date',
          'value': '14 août 2026',
          'quote': 'Fin du programme : 14 août 2026.',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'opportunity.cohort_dates',
          'value': 'Septembre 2026 à juin 2027',
          'quote': 'Dates de la cohorte : septembre 2026 à juin 2027.',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'application.url',
          'value': 'https://eeia.bj/candidature',
          'quote': 'Déposer sa candidature',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'opportunity.location',
          'value': 'Godomey, Bénin',
          'quote': 'Lieu : Godomey, Bénin.',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'opportunity.duration',
          'value': '4 semaines',
          'quote': 'Durée : 4 semaines.',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'contact.details',
          'value': 'eeia@beninexcellence.org',
          'quote': 'Contact : eeia@beninexcellence.org.',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'funding.description',
          'value': 'USD 5,000.50 / month; tuition support stated; stipend support stated',
          'source_url': 'https://eeia.bj/programme',
        },
        {
          'field_path': 'application.requirements',
          'value': 'CV à jour ; Relevés de notes ; Lettre de motivation',
          'quote': 'Pièces à fournir : CV à jour ; Relevés de notes ; Lettre de motivation.',
          'source_url': 'https://eeia.bj/programme',
        },
      ],
    );

    await tester.pumpWidget(
      const MaterialApp(
        home: OpportunityListScreen(
          navigationArgs: OpportunityListNavigationArgs(
            initialQuery: 'EEIA 2026',
            akinResults: [result],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text(result.title));
    await tester.pumpAndSettle();

    expect(find.text('Faits relevés sur la page officielle'), findsOneWidget);
    expect(find.text('Organisateur indiqué'), findsOneWidget);
    expect(find.text('Ouverture des candidatures'), findsOneWidget);
    expect(find.text('Début du programme'), findsOneWidget);
    expect(find.text('20 juillet 2026'), findsOneWidget);
    expect(find.text('Fin du programme'), findsOneWidget);
    expect(find.text('14 août 2026'), findsOneWidget);
    expect(find.text('Dates de cohorte'), findsOneWidget);
    expect(find.text('Septembre 2026 à juin 2027'), findsOneWidget);
    expect(find.text('Lieu'), findsOneWidget);
    expect(find.text('Godomey, Bénin'), findsOneWidget);
    expect(find.text('Durée'), findsOneWidget);
    expect(find.text('4 semaines'), findsOneWidget);
    expect(find.text('Contact'), findsOneWidget);
    expect(find.text('eeia@beninexcellence.org'), findsOneWidget);
    expect(find.text('Financement annoncé'), findsOneWidget);
    expect(find.text('Interprétation du financement'), findsOneWidget);
    expect(find.textContaining('USD 5,000.50 / month'), findsOneWidget);
    expect(
      find.textContaining('ne prouvent pas que tous les frais sont couverts'),
      findsOneWidget,
    );
    expect(find.text('Documents à fournir'), findsOneWidget);
    expect(find.textContaining('• CV à jour'), findsOneWidget);
    expect(find.textContaining('• Relevés de notes'), findsOneWidget);
    expect(find.textContaining('• Lettre de motivation'), findsOneWidget);
    expect(find.text('Accéder au portail AUF'), findsOneWidget);
    expect(find.text('Fondation Vallet'), findsOneWidget);
    expect(find.text('Source : eeia.bj'), findsNWidgets(12));
    expect(find.text('Vérification'), findsNothing);
    expect(find.text('Ce que le titre annonce (à confirmer)'), findsNothing);
  });

  testWidgets(
    'Akin distinguishes unverified official mentions from missing fields',
    (tester) async {
      tester.view.physicalSize = const Size(1280, 1200);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      const result = AgentOpportunityResult(
        title: 'Bourse de recherche en intelligence artificielle',
        sourceItemId: 'web-search:tavily:funding-unverified',
        audienceSegments: [],
        evidence: [],
        applicantTypes: [],
        publicationUrl: 'https://example.org/fellowship',
        matchLevel: 'POTENTIAL',
        officialPageInspectionStatus: 'INSPECTED',
        officialPageUrl: 'https://example.org/fellowship',
        officialPageFieldStatuses: [
          {
            'field_path': 'funding.description',
            'status': 'EXPLICIT',
            'reason': '',
            'evidence_status': 'UNVERIFIED',
          },
          {
            'field_path': 'eligibility.countries',
            'status': 'MISSING',
            'reason': 'No country list was found.',
            'evidence_status': 'MISSING',
          },
        ],
      );

      await tester.pumpWidget(
        const MaterialApp(
          home: OpportunityListScreen(
            navigationArgs: OpportunityListNavigationArgs(
              initialQuery: 'Trouve une bourse de recherche.',
              akinResults: [result],
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text(result.title));
      await tester.pumpAndSettle();

      expect(find.text('Page officielle consultée'), findsOneWidget);
      expect(
        find.textContaining(
          'certaines mentions ne contiennent pas de fait structuré',
        ),
        findsOneWidget,
      );
      expect(
        find.text('Informations non précisées par la page'),
        findsOneWidget,
      );
      expect(
        find.textContaining('Pays ou nationalités admissibles'),
        findsOneWidget,
      );
      expect(
        find.textContaining(
          'aucun des champs recherchés n’y était explicitement indiqué',
        ),
        findsNothing,
      );
    },
  );

  testWidgets('Akin displays regional source family and closed status', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1280, 1200);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    const result = AgentOpportunityResult(
      title: 'Formation en intelligence artificielle',
      sourceItemId: 'web-search:tavily:closed001',
      audienceSegments: ['STUDENTS', 'INDIVIDUALS'],
      evidence: [],
      applicantTypes: [],
      publicationUrl: 'https://example.org/formation-ia',
      applicationStatus: 'CLOSED',
      applicationStatusLabel:
          'Candidatures clôturées selon les informations de la source',
      discoveryFamily: 'benin_west_africa_opportunity_portals',
      matchLevel: 'POTENTIAL',
      warnings: [
        'Piste découverte par recherche Web, pas encore vérifiée auprès de l’organisateur.',
      ],
      attribution: 'Lien découvert via Tavily. Consulte la source originale.',
    );

    await tester.pumpWidget(
      const MaterialApp(
        home: OpportunityListScreen(
          navigationArgs: OpportunityListNavigationArgs(
            initialQuery: 'Formations IA au Bénin',
            akinResults: [result],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text(result.title), findsOneWidget);
    expect(
      find.textContaining('Sources régionales et spécialisées · non vérifiée'),
      findsOneWidget,
    );

    await tester.tap(find.text(result.title));
    await tester.pumpAndSettle();

    expect(
      find.text('Candidatures clôturées selon les informations de la source'),
      findsOneWidget,
    );
    expect(
      find.textContaining('Piste découverte par recherche Web'),
      findsOneWidget,
    );
    expect(find.textContaining('Consulte la source originale'), findsOneWidget);
  });

  testWidgets(
    'Akin separates The Stack attribution, listing and employer application links',
    (tester) async {
      tester.view.physicalSize = const Size(1280, 1000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      const result = AgentOpportunityResult(
        title: 'Machine Learning Engineer',
        sourceItemId: 'catalog:the-stack:machine-learning-engineer',
        externalId: 'machine-learning-engineer-example-ai',
        provider: 'The Stack',
        agency: 'Example AI',
        employer: 'Example AI',
        publicationUrl: 'https://jobs.trythestack.co/jobs/machine-learning-engineer-example-ai',
        applicationUrl: 'https://careers.example.org/jobs/ml-engineer',
        attribution: 'Jobs from The Stack',
        audienceSegments: ['INDIVIDUALS'],
        evidence: [],
        applicantTypes: ['Individuals'],
      );

      await tester.pumpWidget(
        const MaterialApp(
          home: OpportunityListScreen(
            navigationArgs: OpportunityListNavigationArgs(
              initialQuery: 'Machine Learning Engineer',
              akinResults: [result],
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text(result.title), findsOneWidget);
      await tester.tap(find.text(result.title));
      await tester.pumpAndSettle();

      expect(find.text('Source de publication : '), findsOneWidget);
      expect(find.text('The Stack'), findsOneWidget);
      expect(
        find.widgetWithText(TextButton, 'Jobs from The Stack'),
        findsOneWidget,
      );
      expect(find.text('Consulter l’annonce officielle'), findsOneWidget);
      expect(
        find.widgetWithText(FilledButton, 'Candidater auprès de l’employeur'),
        findsOneWidget,
      );
      final applicationButton = tester.widget<FilledButton>(
        find.widgetWithText(FilledButton, 'Candidater auprès de l’employeur'),
      );
      expect(applicationButton.onPressed, isNotNull);
    },
  );
}
