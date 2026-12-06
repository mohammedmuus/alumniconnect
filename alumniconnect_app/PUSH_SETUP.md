# Push notifications: Firebase and Apple

Push works without extra files in the app. The server sends through
Firebase. Android phones get the push from Firebase; iPhones get it from
Apple, which Firebase reaches with your Apple key. Until these steps are
done the apps keep checking for new things in the background, as now.

Values used below:

- Android package: `tz.co.alumniconnect.app`
- iPhone bundle ID: `tz.co.alumniconnect.app`
- Backend folder: `D:\newvolumed\Django Projects\alumniconnect\alumniconnect_backend`

## 1. Create the Firebase project

1. Open https://console.firebase.google.com and sign in with the Google account that should own the project.
2. Click **Create a project**. Name it `Alumni Connect`. Google Analytics is not needed; turn it off and click **Create project**.

## 2. Add the Android app

1. In the project, click the Android icon (**Add app**).
2. Android package name: `tz.co.alumniconnect.app`. App nickname: `Alumni Connect Android`. Click **Register app**.
3. Firebase offers `google-services.json`. Download it and keep it safe; the app does not need it in the project, but it holds the values for step 5.
4. Skip the remaining Gradle steps (click **Next** until **Continue to console**).

## 3. Add the iPhone app

1. Click **Add app**, then the Apple icon.
2. Apple bundle ID: `tz.co.alumniconnect.app`. App nickname: `Alumni Connect iPhone`. Click **Register app**.
3. Download `GoogleService-Info.plist` and keep it with the Android file. Skip the rest of the steps.

## 4. Connect Apple to Firebase (APNs key)

1. Open https://developer.apple.com/account, then **Certificates, Identifiers & Profiles**.
2. **Identifiers**: open `tz.co.alumniconnect.app`, tick **Push Notifications**, click **Save**.
3. **Keys**: click **+**. Key name: `Alumni Connect Push`. Tick **Apple Push Notifications service (APNs)**. Click **Continue**, then **Register**.
4. Download the `.p8` file. Apple lets you download it only once. Note the **Key ID** shown on the page and your **Team ID** (top right of the developer site).
5. Back in Firebase: **Project settings** (gear icon), **Cloud Messaging** tab, **Apple app configuration**, **APNs Authentication Key**, **Upload**. Choose the `.p8` file and type the Key ID and Team ID.
6. On Codemagic, open the app, **Code signing identities**, and delete the old App Store provisioning profile for `tz.co.alumniconnect.app` so the next build makes a new one that includes push.

## 5. Values the app is built with

Open the two downloaded files and copy these values:

| Value | Where to find it |
|---|---|
| `AC_FB_API_KEY` | `google-services.json`: `client[0].api_key[0].current_key` |
| `AC_FB_SENDER_ID` | `google-services.json`: `project_info.project_number` |
| `AC_FB_PROJECT_ID` | `google-services.json`: `project_info.project_id` |
| `AC_FB_ANDROID_APP_ID` | `google-services.json`: `client[0].client_info.mobilesdk_app_id` (starts with `1:` and has `:android:`) |
| `AC_FB_IOS_APP_ID` | `GoogleService-Info.plist`: `GOOGLE_APP_ID` (has `:ios:`) |

The API key in these files is not a secret; Firebase limits it to your apps. Still, keep it out of Git.

### Android build (PowerShell, from the app folder)

```
cd "D:\newvolumed\Django Projects\alumniconnect\alumniconnect_app"
flutter pub get
flutter build appbundle --release --obfuscate --split-debug-info=build\symbols --dart-define=AC_CERT_SHA256=PASTE_THE_BASE64_VALUE --dart-define=AC_WATCHER_MAIL=mnassor28@gmail.com --dart-define=AC_FB_API_KEY=PASTE --dart-define=AC_FB_SENDER_ID=PASTE --dart-define=AC_FB_PROJECT_ID=PASTE --dart-define=AC_FB_ANDROID_APP_ID=PASTE
```

### iPhone build on Codemagic

In Codemagic, **Environment variables**, group `alumni`, add `AC_FB_API_KEY`, `AC_FB_SENDER_ID`, `AC_FB_PROJECT_ID` and `AC_FB_IOS_APP_ID` with the values above. `codemagic.yaml` already passes them to the build. The project already has the Push Notifications entitlement and the remote notification background mode.

## 6. Switch push on in the server

1. Firebase **Project settings**, **Service accounts** tab, **Generate new private key**, **Generate key**. A JSON file downloads. This one is a secret.
2. Copy it to the server outside the website folder, for example `/home/USER/keys/alumni-firebase.json`, readable only by your account (`chmod 600`). On your PC for testing, for example `D:\newvolumed\keys\alumni-firebase.json`.
3. Add to `.env` (use the real path):

```
FIREBASE_CREDENTIALS=/home/USER/keys/alumni-firebase.json
```

4. Restart the site. The apps read `push: true` from the server the next time they open, ask the member for permission once, and register the phone.

## 7. Check it works

1. Install the new build on a phone and sign in. Allow notifications when asked.
2. From another account, send that member a message. The phone shows it within seconds, also when the app is closed.
3. Tap it: the app opens the chat.

If nothing arrives: check the server log for "Firebase refused a push". A wrong APNs key affects only iPhones; a wrong service account file stops both.
