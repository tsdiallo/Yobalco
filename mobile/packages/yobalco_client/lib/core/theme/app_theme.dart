import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

/// Thème YobalCo — couleurs inspirées de l'Afrique de l'Ouest (terracotta + or + vert)
class AppTheme {
  static const _primaryColor = Color(0xFFE85D04);    // Terracotta / Orange vif
  static const _secondaryColor = Color(0xFFF48C06);  // Or ambré
  static const _tertiaryColor = Color(0xFF2D6A4F);   // Vert savane

  static const _surfaceColor = Color(0xFFFFFBF7);
  static const _backgroundDark = Color(0xFF1A1A2E);

  static ThemeData get light => ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: _primaryColor,
          secondary: _secondaryColor,
          tertiary: _tertiaryColor,
          surface: _surfaceColor,
          brightness: Brightness.light,
        ),
        textTheme: GoogleFonts.poppinsTextTheme(),
        appBarTheme: const AppBarTheme(
          centerTitle: true,
          elevation: 0,
          scrolledUnderElevation: 2,
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            backgroundColor: _primaryColor,
            foregroundColor: Colors.white,
            minimumSize: const Size(double.infinity, 52),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
        ),
        cardTheme: CardTheme(
          elevation: 0,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: BorderSide(color: Colors.grey.shade200),
          ),
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.grey.shade100,
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide: BorderSide.none,
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide: const BorderSide(color: _primaryColor, width: 2),
          ),
        ),
      );

  static ThemeData get dark => ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: _primaryColor,
          secondary: _secondaryColor,
          surface: _backgroundDark,
          brightness: Brightness.dark,
        ),
        textTheme: GoogleFonts.poppinsTextTheme(
          ThemeData.dark().textTheme,
        ),
      );
}

/// Formatage des prix en FCFA
extension PriceFormatter on int {
  String get fcfa {
    if (this == 0) return '0 FCFA';
    final xof = this ~/ 100;
    return '${xof.toString().replaceAllMapped(
      RegExp(r'(\d{1,3})(?=(\d{3})+(?!\d))'),
      (m) => '${m[1]} ',
    )} FCFA';
  }
}
