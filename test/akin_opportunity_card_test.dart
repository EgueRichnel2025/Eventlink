import 'package:eventlink/models/agent_model.dart';
import 'package:eventlink/screens/opportunities/opportunity_list_screen.dart';
import 'package:flutter/material.dart';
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

  testWidgets('Akin labels new institution-focused Web search families', (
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
      matchLevel: 'POTENTIAL',
      warnings: [
        'Piste découverte par recherche Web, pas encore vérifiée auprès de l’organisateur.',
      ],
      attribution: 'Lien découvert via Tavily. Consulte la source originale.',
      discoveryFamily: 'african_science_institution_links',
    );

    await tester.pumpWidget(
      const MaterialApp(
        home: OpportunityListScreen(
          navigationArgs: OpportunityListNavigationArgs(
            initialQuery: 'Bourses IA en Afrique',
            akinResults: [result],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(
      find.textContaining('Institutions africaines et francophones'),
      findsOneWidget,
    );
  });
}
