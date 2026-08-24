import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../providers/event_provider.dart';
import '../../widgets/event_card.dart';
import '../../widgets/loading_indicator.dart';
import '../profil_screen.dart';
import 'add_link_screen.dart';
import 'event_detail_screen.dart';

class EventListScreen extends StatefulWidget {
  final String groupeId;

  const EventListScreen({super.key, required this.groupeId});

  @override
  State<EventListScreen> createState() => _EventListScreenState();
}

class _EventListScreenState extends State<EventListScreen> {
  @override
  void initState() {
    super.initState();
    Future.microtask(() => context.read<EventProvider>().chargerEvents(widget.groupeId));
  }

  Future<void> _allerVersAjout() async {
    await Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => AddLinkScreen(groupeId: widget.groupeId)),
    );
    if (!mounted) return;
    context.read<EventProvider>().chargerEvents(widget.groupeId);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text("EventLink"),
        actions: [
          IconButton(
            icon: const Icon(Icons.person),
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const ProfilScreen()),
            ),
          ),
        ],
      ),
      body: Consumer<EventProvider>(
        builder: (context, eventProvider, _) {
          if (eventProvider.isLoading) {
            return const LoadingIndicator();
          }
          if (eventProvider.events.isEmpty) {
            return const Center(
              child: Padding(
                padding: EdgeInsets.all(24.0),
                child: Text(
                  "Aucun event pour l'instant.\nAppuyez sur + pour en ajouter un.",
                  textAlign: TextAlign.center,
                ),
              ),
            );
          }
          return RefreshIndicator(
            onRefresh: () => eventProvider.chargerEvents(widget.groupeId),
            child: ListView.builder(
              itemCount: eventProvider.events.length,
              itemBuilder: (context, index) {
                final event = eventProvider.events[index];
                return EventCard(
                  event: event,
                  onTap: () async {
                    await Navigator.push(
                      context,
                      MaterialPageRoute(builder: (_) => EventDetailScreen(eventId: event.id)),
                    );
                    if (!mounted) return;
                    eventProvider.chargerEvents(widget.groupeId);
                  },
                );
              },
            ),
          );
        },
      ),
      floatingActionButton: FloatingActionButton(
        onPressed: _allerVersAjout,
        child: const Icon(Icons.add),
      ),
    );
  }
}