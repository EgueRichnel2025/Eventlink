import 'package:material_ui/material_ui.dart';

import '../screens/events/calendar_screen.dart';
import '../screens/events/create_event_screen.dart';
import '../screens/events/event_detail_screen.dart';
import '../screens/events/event_list_screen.dart';
import '../screens/opportunities/opportunity_list_screen.dart';
import '../screens/agent/akin_agent_screen.dart';
import '../screens/groups/group_administrators_screen.dart';
import '../screens/groups/group_leave_screen.dart';
import '../screens/groups/group_manage_members_screen.dart';
import '../screens/groups/group_members_screen.dart';
import '../screens/groups/group_settings_screen.dart';
import '../screens/groups/groupe_choice_screen.dart';
import '../screens/groups/groupes_screen.dart';
import '../screens/notifications/notifications_screen.dart';
import '../screens/profile/profile_screen.dart';
import '../screens/splash/splash_screen.dart';
import '../screens/auth/account_selection_screen.dart';
import '../screens/auth/login_screen.dart';
import '../screens/auth/profil_setup_screen.dart';
import '../screens/auth/password_recovery/password_recovery_code_screen.dart';
import '../screens/auth/password_recovery/password_recovery_email_screen.dart';
import '../screens/auth/password_recovery/password_recovery_new_password_screen.dart';
import '../screens/onboarding/onboarding_screen.dart';
import 'app_routes.dart';

/// Génère les routes nommées de l'application.
///
/// La navigation utilise la pile Navigator standard afin que
/// chaque écran puisse revenir naturellement à l'écran précédent.
class AppRouter {
  AppRouter._();

  static Route<dynamic> onGenerateRoute(
    RouteSettings settings,
  ) {
    switch (settings.name) {
      case AppRoutes.splash:
        return _page(
          const SplashScreen(),
        );

      case AppRoutes.onboarding:
        return _page(
          const OnboardingScreen(),
        );

      case AppRoutes.profilSetup:
        return _page(
          const ProfilSetupScreen(),
        );

      case AppRoutes.login:
        return _page(
          const LoginScreen(),
        );

      case AppRoutes.accountSelection:
        return _page(
          const AccountSelectionScreen(),
        );

      case AppRoutes.passwordRecoveryEmail:
        return _page(
          const PasswordRecoveryEmailScreen(),
        );

      case AppRoutes.passwordRecoveryCode:
        final email = settings.arguments as String;

        return _page(
          PasswordRecoveryCodeScreen(
            email: email,
          ),
        );

      case AppRoutes.passwordRecoveryNewPassword:
        final resetToken = settings.arguments as String;

        return _page(
          PasswordRecoveryNewPasswordScreen(
            resetToken: resetToken,
          ),
        );

      case AppRoutes.groupeChoice:
        final depuisGroupes = settings.arguments as bool? ?? false;

        return _page(
          GroupeChoiceScreen(
            depuisGroupesScreen: depuisGroupes,
          ),
        );

      case AppRoutes.groupesScreen:
        return _page(
          const GroupesScreen(),
        );

      case AppRoutes.eventList:
        return _page(
          const EventListScreen(),
        );

      case AppRoutes.opportunities:
        final arguments = settings.arguments;
        return _page(
          OpportunityListScreen(
            navigationArgs:
                arguments is OpportunityListNavigationArgs ? arguments : null,
          ),
        );

      case AppRoutes.agent:
        return _page(
          const AkinAgentScreen(),
        );

      case AppRoutes.eventDetail:
        final eventId = settings.arguments as String;

        return _page(
          EventDetailScreen(
            eventId: eventId,
          ),
        );

      case AppRoutes.createEvent:
        return _page(
          const CreateEventScreen(),
        );

      case AppRoutes.profile:
        return _page(
          const ProfileScreen(),
        );

      case AppRoutes.notifications:
        return _page(
          const NotificationsScreen(),
        );

      case AppRoutes.groupMembers:
        return _page(
          const GroupMembersScreen(),
        );

      case AppRoutes.groupSettings:
        return _page(
          const GroupSettingsScreen(),
        );

      case AppRoutes.groupManageMembers:
        return _page(
          const GroupManageMembersScreen(),
        );

      case AppRoutes.groupAdministrators:
        return _page(
          const GroupAdministratorsScreen(),
        );

      case AppRoutes.groupLeave:
        return _page(
          const GroupLeaveScreen(),
        );

      case AppRoutes.calendar:
        return _page(
          const CalendarScreen(),
        );

      default:
        return _page(
          Scaffold(
            body: Center(
              child: Text(
                'Route inconnue : ${settings.name}',
              ),
            ),
          ),
        );
    }
  }

  static MaterialPageRoute _page(
    Widget child,
  ) {
    return MaterialPageRoute(
      builder: (_) => child,
    );
  }
}
