/// Images éditoriales associées à une annonce uniquement par son URL officielle.
///
/// Aucune opportunité n'est créée ici. Le raccord CYAC reste volontairement
/// inactif tant que la fiche source, les droits de l'asset et la revue humaine
/// n'ont pas reçu leurs validations explicites.
class OpportunityIllustrations {
  OpportunityIllustrations._();

  static const continentalYouthAiChallenge =
      'assets/images/opportunities/TI-OPP-005_CYAC_2026-2027_V3.png';

  /// Gate fermé jusqu'à validation de publication dans un changement dédié.
  static const bool cyacPublicationApproved = false;

  static bool matchesOfficialSourceUrl(String? rawUrl) {
    if (rawUrl == null || rawUrl.trim().isEmpty) return false;
    final uri = Uri.tryParse(rawUrl.trim());
    return uri != null &&
        uri.scheme.toLowerCase() == 'https' &&
        uri.host.toLowerCase() == 'cyaclive.quiviveglobal.org' &&
        uri.port == 443 &&
        uri.userInfo.isEmpty;
  }

  static String? assetForPublicationUrl(String? rawUrl) {
    if (!cyacPublicationApproved || !matchesOfficialSourceUrl(rawUrl)) {
      return null;
    }
    return continentalYouthAiChallenge;
  }
}
