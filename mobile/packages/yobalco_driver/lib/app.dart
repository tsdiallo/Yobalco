import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'app.g.dart';

class YobalcoDriverApp extends ConsumerWidget {
  const YobalcoDriverApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(driverRouterProvider);
    return MaterialApp.router(
      title: 'YobalCo Driver',
      debugShowCheckedModeBanner: false,
      theme: _driverTheme,
      routerConfig: router,
    );
  }
}

ThemeData get _driverTheme => ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(
        seedColor: const Color(0xFF1B4332),  // Vert foncé pour driver
        brightness: Brightness.light,
      ),
      textTheme: GoogleFonts.poppinsTextTheme(),
    );

@riverpod
GoRouter driverRouter(Ref ref) {
  return GoRouter(
    initialLocation: '/driver/home',
    routes: [
      GoRoute(path: '/driver/auth', builder: (_, __) => const _Placeholder('Auth')),
      ShellRoute(
        builder: (_, __, child) => _DriverShell(child: child),
        routes: [
          GoRoute(path: '/driver/home', builder: (_, __) => const _Placeholder('Dashboard Driver')),
          GoRoute(
            path: '/driver/ride/:rideId',
            builder: (_, state) => _Placeholder('Ride ${state.pathParameters['rideId']}'),
          ),
          GoRoute(
            path: '/driver/delivery/:deliveryId',
            builder: (_, state) => _Placeholder('Delivery ${state.pathParameters['deliveryId']}'),
          ),
          GoRoute(path: '/driver/earnings', builder: (_, __) => const _Placeholder('Earnings')),
          GoRoute(path: '/driver/profile', builder: (_, __) => const _Placeholder('Profile Driver')),
        ],
      ),
    ],
  );
}

class _DriverShell extends StatelessWidget {
  final Widget child;
  const _DriverShell({required this.child});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: child,
      bottomNavigationBar: NavigationBar(
        destinations: const [
          NavigationDestination(icon: Icon(Icons.home), label: 'Tableau de bord'),
          NavigationDestination(icon: Icon(Icons.map), label: 'Carte'),
          NavigationDestination(icon: Icon(Icons.account_balance_wallet), label: 'Gains'),
          NavigationDestination(icon: Icon(Icons.person), label: 'Profil'),
        ],
      ),
    );
  }
}

class _Placeholder extends StatelessWidget {
  final String title;
  const _Placeholder(this.title);

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(title)),
        body: Center(child: Text(title)),
      );
}
