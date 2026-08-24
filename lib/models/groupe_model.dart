class GroupeModel {
  final String id;
  final String nom;
  final String codeInvitation;
  final List<String> membres;

  GroupeModel({
    required this.id,
    required this.nom,
    required this.codeInvitation,
    required this.membres,
  });

  factory GroupeModel.fromJson(Map<String, dynamic> json) {
    return GroupeModel(
      id: json['id'] ?? json['_id'] ?? '',
      nom: json['nom'] ?? '',
      codeInvitation: json['code_invitation'] ?? '',
      membres: List<String>.from(json['membres'] ?? []),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'nom': nom,
      'code_invitation': codeInvitation,
      'membres': membres,
    };
  }
}