import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'app_router.g.dart';

@riverpod
GoRouter appRouter(Ref ref) {
  return GoRouter(
    initialLocation: '/splash',
    debugLogDiagnostics: true,
    routes: [
      // Splash / Onboarding
      GoRoute(path: '/splash', builder: (_, __) => const _PlaceholderPage('Splash')),
      GoRoute(path: '/onboarding', builder: (_, __) => const _PlaceholderPage('Onboarding')),

      // Auth
      GoRoute(path: '/auth/phone', builder: (_, __) => const _PlaceholderPage('Phone Auth')),
      GoRoute(path: '/auth/otp', builder: (_, __) => const _PlaceholderPage('OTP Verify')),

      // Main Shell
      ShellRoute(
        builder: (context, state, child) => _MainShell(child: child),
        routes: [
          // Home
          GoRoute(path: '/home', builder: (_, __) => const _PlaceholderPage('Home')),

          // VTC
          GoRoute(
            path: '/ride',
            builder: (_, __) => const _PlaceholderPage('Ride Request'),
            routes: [
              GoRoute(path: 'tracking/:rideId', builder: (_, state) =>
                  _PlaceholderPage('Ride Tracking ${state.pathParameters['rideId']}')),
              GoRoute(path: 'complete/:rideId', builder: (_, state) =>
                  _PlaceholderPage('Ride Complete')),
            ],
          ),

          // Livraison P2P
          GoRoute(
            path: '/delivery',
            builder: (_, __) => const _PlaceholderPage('Delivery Request'),
            routes: [
              GoRoute(path: 'create', builder: (_, __) => const _PlaceholderPage('Create Delivery')),
              GoRoute(path: 'tracking/:deliveryId', builder: (_, state) =>
                  _PlaceholderPage('Delivery Tracking')),
              GoRoute(path: 'otp/:deliveryId', builder: (_, state) =>
                  _PlaceholderPage('OTP Verification')),
            ],
          ),

          // Covoiturage
          GoRoute(
            path: '/carpool',
            builder: (_, __) => const _PlaceholderPage('Carpool Search'),
            routes: [
              GoRoute(path: 'book/:carpoolId', builder: (_, __) => const _PlaceholderPage('Book Carpool')),
            ],
          ),

          // Profil & Wallet
          GoRoute(path: '/profile', builder: (_, __) => const _PlaceholderPage('Profile')),
          GoRoute(path: '/wallet', builder: (_, __) => const _PlaceholderPage('Wallet')),
          GoRoute(path: '/history', builder: (_, __) => const _PlaceholderPage('History')),
          GoRoute(path: '/support', builder: (_, __) => const _PlaceholderPage('Support Chat')),
        ],
      ),
    ],
  );
}

class _MainShell extends StatelessWidget {
  final Widget child;
  const _MainShell({required this.child});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: child,
      bottomNavigationBar: NavigationBar(
        destinations: const [
          NavigationDestination(icon: Icon(Icons.home), label: 'Accueil'),
          NavigationDestination(icon: Icon(Icons.directions_car), label: 'VTC'),
          NavigationDestination(icon: Icon(Icons.inventory_2), label: 'Livraison'),
          NavigationDestination(icon: Icon(Icons.people), label: 'Covoiturage'),
          NavigationDestination(icon: Icon(Icons.person), label: 'Profil'),
        ],
      ),
    );
  }
}

class _PlaceholderPage extends StatelessWidget {
  final String title;
  const _PlaceholderPage(this.title);

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(title)),
      body: Center(
        child: Text(title, style: Theme.of(context).textTheme.headlineMedium),
      ),
    );
  }
}
