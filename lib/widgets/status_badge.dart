import 'package:flutter/material.dart';

class StatusBadge extends StatelessWidget {
  final String statut;

  const StatusBadge({super.key, required this.statut});

  Color _couleur() {
    switch (statut) {
      case "inscrit":
        return Colors.green;
      case "passe":
        return Colors.grey;
      default:
        return Colors.orange;
    }
  }

  String _texte() {
    switch (statut) {
      case "inscrit":
        return "Inscrit";
      case "passe":
        return "Passé";
      default:
        return "À voir";
    }
  }

  @override
  Widget build(BuildContext context) {
    return Chip(
      label: Text(_texte(), style: const TextStyle(color: Colors.white, fontSize: 12)),
      backgroundColor: _couleur(),
      padding: EdgeInsets.zero,
      materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
    );
  }
}