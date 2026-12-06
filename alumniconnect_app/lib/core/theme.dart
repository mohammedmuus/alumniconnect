import 'package:cupertino_ui/cupertino_ui.dart' show CupertinoPageTransitionsBuilder;
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

/// The portal's colours: maroon and brass on warm ivory.
class Brand {
  Brand._();

  static const maroon = Color(0xFF6E1423);
  static const deep = Color(0xFF3D0A14);
  static const ink = Color(0xFF1C1718);
  static const ivory = Color(0xFFFAF6F0);
  static const brass = Color(0xFFB98A3E);
  static const gold = Color(0xFFE9C98F);
  static const muted = Color(0xFF6B5F5C);
  static const text2 = Color(0xFF4A403E);
  static const grey = Color(0xFF8C7E78);
  static const line = Color(0xFFE7DDD2);
  static const field = Color(0xD9FFFFFF);
  static const teal = Color(0xFF2E5E63);
  static const red = Color(0xFF9B1C2E);
  static const cream = Color(0xFFFBF5EE);
}

class AppTheme {
  AppTheme._();

  static ThemeData light() {
    final scheme = ColorScheme.fromSeed(
      seedColor: Brand.maroon,
      primary: Brand.maroon,
      onPrimary: Colors.white,
      secondary: Brand.brass,
      surface: Brand.ivory,
      onSurface: Brand.ink,
      error: Brand.red,
    );
    final border = OutlineInputBorder(
      borderRadius: BorderRadius.circular(12),
      borderSide: BorderSide(color: Brand.line.withValues(alpha: .9)),
    );
    const body = TextStyle(fontFamily: 'Bricolage', color: Brand.ink);
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: Brand.ivory,
      fontFamily: 'Bricolage',
      visualDensity: VisualDensity.compact,
      materialTapTargetSize: MaterialTapTargetSize.padded,
      textTheme: const TextTheme(
        headlineMedium: TextStyle(fontFamily: 'Marcellus', fontSize: 26, height: 1.2, color: Brand.ink),
        headlineSmall: TextStyle(fontFamily: 'Marcellus', fontSize: 22, height: 1.25, color: Brand.ink),
        titleLarge: TextStyle(fontFamily: 'Marcellus', fontSize: 19, color: Brand.ink),
        titleMedium: TextStyle(fontFamily: 'Bricolage', fontSize: 15.5, fontWeight: FontWeight.w600, color: Brand.ink),
        titleSmall: TextStyle(fontFamily: 'Bricolage', fontSize: 14, fontWeight: FontWeight.w600, color: Brand.ink),
        bodyLarge: TextStyle(fontFamily: 'Bricolage', fontSize: 15, height: 1.45, color: Brand.ink),
        bodyMedium: TextStyle(fontFamily: 'Bricolage', fontSize: 14, height: 1.45, color: Brand.ink),
        bodySmall: TextStyle(fontFamily: 'Bricolage', fontSize: 12.5, height: 1.4, color: Brand.muted),
        labelLarge: TextStyle(fontFamily: 'Bricolage', fontSize: 14.5, fontWeight: FontWeight.w600),
      ),
      appBarTheme: const AppBarThemeData(
        backgroundColor: Brand.ivory,
        foregroundColor: Brand.ink,
        elevation: 0,
        scrolledUnderElevation: 0.5,
        centerTitle: false,
        titleTextStyle: TextStyle(fontFamily: 'Marcellus', fontSize: 20, color: Brand.ink),
        systemOverlayStyle: SystemUiOverlayStyle.dark,
      ),
      inputDecorationTheme: InputDecorationThemeData(
        filled: true,
        fillColor: Brand.field,
        isDense: true,
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
        border: border,
        enabledBorder: border,
        focusedBorder: border.copyWith(borderSide: const BorderSide(color: Brand.maroon, width: 1.4)),
        errorBorder: border.copyWith(borderSide: const BorderSide(color: Brand.red)),
        focusedErrorBorder: border.copyWith(borderSide: const BorderSide(color: Brand.red, width: 1.4)),
        labelStyle: body.copyWith(color: Brand.muted, fontSize: 14),
        floatingLabelStyle: body.copyWith(color: Brand.maroon, fontSize: 14),
        hintStyle: body.copyWith(color: Brand.grey, fontSize: 14),
        errorStyle: body.copyWith(color: Brand.red, fontSize: 12.5),
        helperStyle: body.copyWith(color: Brand.muted, fontSize: 12.5),
        helperMaxLines: 3,
        errorMaxLines: 3,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: Brand.maroon,
          foregroundColor: Colors.white,
          disabledBackgroundColor: Brand.maroon.withValues(alpha: .55),
          disabledForegroundColor: Colors.white,
          minimumSize: const Size(120, 46),
          padding: const EdgeInsets.symmetric(horizontal: 20),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          textStyle: const TextStyle(fontFamily: 'Bricolage', fontSize: 15, fontWeight: FontWeight.w600),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: Brand.maroon,
          minimumSize: const Size(110, 44),
          side: const BorderSide(color: Brand.line),
          backgroundColor: Colors.white.withValues(alpha: .7),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          textStyle: const TextStyle(fontFamily: 'Bricolage', fontSize: 14.5, fontWeight: FontWeight.w600),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: Brand.maroon,
          textStyle: const TextStyle(fontFamily: 'Bricolage', fontSize: 14, fontWeight: FontWeight.w600),
        ),
      ),
      cardTheme: CardThemeData(
        color: Colors.white.withValues(alpha: .8),
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16), side: const BorderSide(color: Brand.line)),
      ),
      dividerTheme: const DividerThemeData(color: Brand.line, thickness: 1, space: 1),
      snackBarTheme: SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        backgroundColor: Brand.ink,
        contentTextStyle: body.copyWith(color: Colors.white),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: Colors.transparent,
        elevation: 0,
        surfaceTintColor: Colors.transparent,
        indicatorColor: Brand.maroon.withValues(alpha: .1),
        height: 64,
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
        iconTheme: WidgetStateProperty.resolveWith(
          (s) => IconThemeData(size: 22, color: s.contains(WidgetState.selected) ? Brand.maroon : Brand.grey),
        ),
        labelTextStyle: WidgetStateProperty.resolveWith(
          (s) => TextStyle(
            fontFamily: 'Bricolage',
            fontSize: 11.5,
            fontWeight: s.contains(WidgetState.selected) ? FontWeight.w700 : FontWeight.w500,
            color: s.contains(WidgetState.selected) ? Brand.maroon : Brand.grey,
          ),
        ),
      ),
      navigationRailTheme: NavigationRailThemeData(
        backgroundColor: Colors.transparent,
        indicatorColor: Brand.maroon.withValues(alpha: .1),
        selectedIconTheme: const IconThemeData(size: 22, color: Brand.maroon),
        unselectedIconTheme: const IconThemeData(size: 22, color: Brand.grey),
        selectedLabelTextStyle: const TextStyle(fontFamily: 'Bricolage', fontSize: 12, fontWeight: FontWeight.w700, color: Brand.maroon),
        unselectedLabelTextStyle: const TextStyle(fontFamily: 'Bricolage', fontSize: 12, color: Brand.grey),
      ),
      checkboxTheme: CheckboxThemeData(
        fillColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.selected) ? Brand.maroon : Colors.white),
        side: const BorderSide(color: Brand.grey, width: 1.4),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(5)),
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.selected) ? Colors.white : Brand.grey),
        trackColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.selected) ? Brand.maroon : Brand.line),
        trackOutlineColor: WidgetStateProperty.all(Colors.transparent),
      ),
      progressIndicatorTheme: const ProgressIndicatorThemeData(color: Brand.maroon),
      pageTransitionsTheme: const PageTransitionsTheme(builders: {
        TargetPlatform.android: FadeForwardsPageTransitionsBuilder(),
        TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
      }),
    );
  }
}
