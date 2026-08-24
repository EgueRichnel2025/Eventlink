class CommentaireModel {
  final String userId;
  final String texte;
  final DateTime date;

  CommentaireModel({
    required this.userId,
    required this.texte,
    required this.date,
  });

  factory CommentaireModel.fromJson(Map<String, dynamic> json) {
    return CommentaireModel(
      userId: json['user_id'] ?? '',
      texte: json['texte'] ?? '',
      date: DateTime.tryParse(json['date'] ?? '') ?? DateTime.now(),
    );
  }

  Map<String, dynamic> toJson() {
    return {'texte': texte};
  }
}

class EventModel {
  final String id;
  final String groupeId;
  final String lien;
  final String description;
  final String? imageUrl;
  final String ajoutePar;
  final DateTime dateAjout;
  final Map<String, String> statutMembres;
  final List<CommentaireModel> commentaires;

  EventModel({
    required this.id,
    required this.groupeId,
    required this.lien,
    required this.description,
    this.imageUrl,
    required this.ajoutePar,
    required this.dateAjout,
    required this.statutMembres,
    required this.commentaires,
  });

  factory EventModel.fromJson(Map<String, dynamic> json) {
    return EventModel(
      id: json['id'] ?? json['_id'] ?? '',
      groupeId: json['groupe_id'] ?? '',
      lien: json['lien'] ?? '',
      description: json['description'] ?? '',
      imageUrl: json['image_url'],
      ajoutePar: json['ajoute_par'] ?? '',
      dateAjout: DateTime.tryParse(json['date_ajout'] ?? '') ?? DateTime.now(),
      statutMembres: Map<String, String>.from(json['statut_membres'] ?? {}),
      commentaires: (json['commentaires'] as List<dynamic>? ?? [])
          .map((c) => CommentaireModel.fromJson(c as Map<String, dynamic>))
          .toList(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'lien': lien,
      'description': description,
      'image_url': imageUrl,
    };
  }
}