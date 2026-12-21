# ONTPoS Android app (standalone server)

The whole POS runs **inside the app**: Django, the SQLite database and the web server are
packaged in the APK (embedded Python via [Chaquopy](https://chaquo.com/chaquopy/)). No other
server is needed. Other devices on the same Wi-Fi can use the tablet as their POS server.

| Flavor   | App name     | Package                    |
|----------|--------------|----------------------------|
| ontpos   | ONTPoS       | com.ontpos.pos             |
| rosette  | Rosette POS  | com.ontpos.pos.rosette     |
| charlene | Charlene POS | com.ontpos.pos.charlene    |

Layout

- `app/src/<flavor>/python/` - that variant's Django project (generated from the web build)
- `app/src/main/python/ontpos_android/` - on-device server: settings, runner, first-run setup page, backup/restore
- `app/src/main/java/com/ontpos/pos/` - `ServerService` (foreground service running the server) and `MainActivity` (WebView + settings)
- `app/requirements-android.txt` - Python packages bundled in the APK

Build (needs JDK 17, Android SDK, Python 3.12, internet):

    ./build.sh                # all flavors
    ./build.sh ontpos

or push to GitHub and run **Actions -> Build Android APKs**. Supports 64-bit devices only
(arm64-v8a, x86_64) because Django 6 needs Python 3.12. See `ONTPoS_Android_APK_Guide.docx`.
