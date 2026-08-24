class UserModel {
  final String id;
  final String nom;
  final String email;
  final String? groupeId;

  UserModel({
    required this.id,
    required this.nom,
    required this.email,
    this.groupeId,
  });

  factory UserModel.fromJson(Map<String, dynamic> json) {
    return UserModel(
      id: json['id'] ?? json['_id'] ?? '',
      nom: json['nom'] ?? '',
      email: json['email'] ?? '',
      groupeId: json['groupe_id'],
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'nom': nom,
      'email': email,
    };
  }
}