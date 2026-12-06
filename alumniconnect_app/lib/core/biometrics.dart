import 'package:local_auth/local_auth.dart';

/// Fingerprint or face unlock. Any failure simply counts as "not unlocked",
/// and the person can always sign in with their password instead.
class Biometrics {
  final LocalAuthentication _auth = LocalAuthentication();

  Future<bool> available() async {
    try {
      if (!await _auth.isDeviceSupported()) return false;
      final kinds = await _auth.getAvailableBiometrics();
      return kinds.isNotEmpty;
    } catch (_) {
      return false;
    }
  }

  Future<bool> check() async {
    try {
      return await _auth.authenticate(
        localizedReason: 'Unlock Alumni Connect',
        biometricOnly: true,
      );
    } catch (_) {
      return false;
    }
  }
}
