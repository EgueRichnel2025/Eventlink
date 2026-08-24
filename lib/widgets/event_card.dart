import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/event_model.dart';
import '../providers/auth_provider.dart';
import 'status_badge.dart';

class EventCard extends StatelessWidget {
  final EventModel event;
  final VoidCallback onTap;

  const EventCard({super.key, required this.event, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final userId = context.watch<AuthProvider>().utilisateurConnecte?.id ?? '';
    final statut = event.statutMembres[userId] ?? "a_voir";

    return Card(
      margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      child: ListTile(
        onTap: onTap,
        leading: event.imageUrl != null
            ? ClipRRect(
                borderRadius: BorderRadius.circular(8),
                child: Image.network(event.imageUrl!, width: 56, height: 56, fit: BoxFit.cover),
              )
            : const CircleAvatar(child: Icon(Icons.link)),
        title: Text(
          event.description,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
        subtitle: Text(event.lien, maxLines: 1, overflow: TextOverflow.ellipsis),
        trailing: StatusBadge(statut: statut),
      ),
    );
  }
}