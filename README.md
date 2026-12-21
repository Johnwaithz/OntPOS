# ONTPoS Android app

Native Android wrapper (WebView) for the ONTPoS web terminal. Three product flavors
share one codebase:

| Flavor   | App name     | Package                    |
|----------|--------------|----------------------------|
| ontpos   | ONTPoS       | com.ontpos.pos             |
| rosette  | Rosette POS  | com.ontpos.pos.rosette     |
| charlene | Charlene POS | com.ontpos.pos.charlene    |

## Build

    ./build.sh                    # all flavors (needs JDK 17 + Android SDK)
    ./build.sh ontpos https://shop.example.com

or push the folder to GitHub and run **Actions → Build Android APKs**.
See `ONTPoS_Android_APK_Guide.docx` for the full guide (signing, install, MDM, troubleshooting).

Key files: `app/src/main/java/com/ontpos/pos/MainActivity.java`, `app/build.gradle`,
`app/src/main/res/xml/network_security_config.xml`.
