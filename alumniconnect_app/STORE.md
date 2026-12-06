# Alumni Connect store release

Commands are for PowerShell on Windows, run from the app folder:

```powershell
cd "D:\newvolumed\Django Projects\alumniconnect\alumniconnect_app"
```

## 1. Upload key for Google Play (once)

Create the key. keytool asks for a password and your details; keep the
password safe, Google cannot recover it.

```powershell
keytool -genkey -v -keystore "D:\newvolumed\Django Projects\alumniconnect\alumniconnect_app\android\upload-keystore.jks" -storetype JKS -keyalg RSA -keysize 2048 -validity 10000 -alias upload
```

Create `android\key.properties` with the password you typed:

```
storePassword=the password you typed
keyPassword=the password you typed
keyAlias=upload
storeFile=../upload-keystore.jks
```

Both files stay out of Git (`android/.gitignore` already lists them). Keep
a copy of the keystore and the password somewhere safe.

## 2. Signing hash for the app protection

The protection checks that the installed copy was signed by you. With Play
App Signing, Google re-signs the app, so use the **App signing key** from
Play Console, Test and release, App integrity, App signing. Copy its
SHA-256 line and turn it into the Base64 form the protection needs:

```powershell
$hex = Read-Host "Paste the SHA-256 certificate fingerprint"
$hex = $hex.Trim() -replace ":", ""
$bytes = for ($i = 0; $i -lt $hex.Length; $i += 2) { [Convert]::ToByte($hex.Substring($i, 2), 16) }
[Convert]::ToBase64String($bytes)
```

Use the printed value as `AC_CERT_SHA256` below.

## 3. Android bundle

```powershell
flutter clean
flutter pub get
flutter build appbundle --release --obfuscate --split-debug-info=build\symbols --dart-define=AC_CERT_SHA256=PASTE_THE_BASE64_VALUE --dart-define=AC_WATCHER_MAIL=mnassor28@gmail.com
```

The bundle is `build\app\outputs\bundle\release\app-release.aab`. Keep
`build\symbols` for each version; it turns crash reports back into
readable code.

A copy to install on a test phone directly, with the protection off:

```powershell
flutter build apk --release --dart-define=AC_SHIELD=false
```

Before each new upload, raise the version in `pubspec.yaml`, for example
`version: 1.0.1+2`. The number after `+` must always go up.

## 4. iPhone and iPad

iOS builds need a Mac, so they run on Codemagic with `codemagic.yaml`:

1. Sign in to codemagic.io with the GitHub account that holds the app.
2. In Codemagic, Teams, Integrations, add an App Store Connect API key and
   name it `Alumni Connect`.
3. Add an environment group named `alumni` with `AC_CERT_SHA256` (the value
   from step 2), `AC_TEAM_ID` (your Apple team ID from
   developer.apple.com, Membership) and `AC_WATCHER_MAIL`.
4. In App Store Connect, create the app with the bundle ID
   `tz.co.alumniconnect.app`.
5. Start the `ios-testflight` workflow. The build goes to TestFlight.

## 5. Store listings

**Both stores**

- Name: Alumni Connect
- Privacy policy: https://alumniconnect.co.tz/privacy/
- Support email and website from Site settings.
- Account deletion: Me, Close my account (also on the web portal).
- Give reviewers a member account that can sign in with email and
  password, and switch AzamPay to test mode while the app is in review.

**Google Play**

- Data safety: name, email, phone, photos, messages and files you send,
  event registrations, gifts and device identifiers. Collected to run the
  service, encrypted in transit, not sold, not used for ads, and the member
  can delete them.
- Payments: event fees and gifts are paid by mobile money through AzamPay
  outside Google Play billing, for real world events and donations.
- Screenshots: phone, and 7 inch and 10 inch tablets.

**App Store**

- Privacy labels: contact info, user content, identifiers, linked to the
  user, not used for tracking.
- Screenshots: iPhone 6.9 inch and iPad 13 inch.
- Review notes: members sign in with the account given above. Event fees
  and gifts are for real world events and an alumni fund, paid by mobile
  money outside the app.
- The app uses Talsec freeRASP to check for jailbroken phones and changed
  copies of the app. Mention Talsec as a security processor in the
  privacy policy.

## Store listing links and answers

Policy pages on the website (fill these into Play Console and App Store Connect):

- Privacy policy: https://alumniconnect.co.tz/privacy/
- Terms of use (Apple EULA field): https://alumniconnect.co.tz/terms/
- Community rules: https://alumniconnect.co.tz/community-rules/
- Child safety standards (Play, Social apps): https://alumniconnect.co.tz/child-safety/
- Account deletion (Play, Data safety): https://alumniconnect.co.tz/delete-account/

User content (Apple 1.2, Play UGC policy): members can report posts and members, block members from their profile, and manage blocked members in More. Reports reach Management, Members, Reports.

Data safety and privacy labels: name, email, phone, photos, messages and files, gift history, device and app identifiers. Collected for app function and account safety. Not sold, not used for tracking or ads. Encrypted in transit. Members can delete their account in the app.

Notifications: Android asks for the notification permission after sign in. iPhone background checks need Background Modes, Background fetch ticked in Xcode (already in Info.plist).
