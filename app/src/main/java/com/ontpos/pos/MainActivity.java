package com.ontpos.pos;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.print.PrintAttributes;
import android.print.PrintDocumentAdapter;
import android.print.PrintManager;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.JsResult;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;

/**
 * ONTPoS Android app.
 *
 * Default ("server") mode: the whole POS - Django, its database and the web
 * server - runs inside this app (see ServerService / the ontpos_android Python
 * package) and the screen is a WebView on http://127.0.0.1:PORT. Other devices
 * on the same Wi-Fi can use this device as their POS server by opening
 * http://THIS-DEVICE-IP:PORT in a browser, or by installing this app and
 * switching it to "client" mode.
 *
 * Client mode: the app is only a full-screen window onto another ONTPoS server
 * (another tablet running this app, or a Linux/Windows/Docker server).
 */
public class MainActivity extends Activity {

    static final String PREFS = "ontpos_shell";
    static final String KEY_MODE = "mode";
    static final String KEY_URL = "server_url";
    static final String KEY_SHARE = "share_lan";
    static final String KEY_PORT = "port";
    static final String MODE_LOCAL = "local";
    static final String MODE_REMOTE = "remote";
    private static final String ACTION_SETTINGS = "com.ontpos.pos.SETTINGS";

    private static final int REQ_FILE_CHOOSER = 4101;
    private static final int REQ_BACKUP_SAVE = 4102;
    private static final int REQ_RESTORE_PICK = 4103;
    private static final int REQ_NOTIFICATIONS = 4104;

    private static final Pattern LOCAL_HOST = Pattern.compile(
            "^(localhost|127\\.\\d+\\.\\d+\\.\\d+|10\\.\\d+\\.\\d+\\.\\d+|192\\.168\\.\\d+\\.\\d+"
                    + "|172\\.(1[6-9]|2\\d|3[01])\\.\\d+\\.\\d+|[^.]+|.+\\.(local|lan|home|internal))(:\\d+)?$");

    private final Handler handler = new Handler(Looper.getMainLooper());

    private FrameLayout root;
    private WebView web;
    private ProgressBar progress;
    private View startingView;
    private TextView startingText;
    private View settingsView;
    private View errorView;
    private TextView errorText;
    private Button errorRetry;

    // settings widgets
    private RadioButton rbLocal;
    private RadioButton rbRemote;
    private EditText urlInput;
    private CheckBox cbShare;
    private EditText portInput;
    private TextView statusText;
    private TextView settingsMessage;
    private View localOptions;
    private View remoteOptions;

    private String currentUrl = "";
    private ValueCallback<Uri[]> filePathCallback;
    private File pendingBackupFile;

    // ------------------------------------------------------------------
    // lifecycle
    // ------------------------------------------------------------------

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        root = new FrameLayout(this);
        root.setBackgroundColor(getColor(R.color.brand_primary));
        setContentView(root);

        buildWebView();
        buildStartingView();
        buildSettingsView();
        buildErrorView();

        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIFICATIONS);
        }
        begin();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (ACTION_SETTINGS.equals(intent.getAction())) {
            showSettings(null);
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
        web.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        if (web != null) {
            root.removeView(web);
            web.destroy();
        }
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (settingsView.getVisibility() == View.VISIBLE && web.getUrl() != null) {
            hideAll();
            web.setVisibility(View.VISIBLE);
            return;
        }
        if (web.getVisibility() == View.VISIBLE && web.canGoBack()) {
            web.goBack();
            return;
        }
        super.onBackPressed(); // leaves the app; the server keeps running in the background
    }

    // ------------------------------------------------------------------
    // preferences
    // ------------------------------------------------------------------

    private SharedPreferences prefs() {
        return getSharedPreferences(PREFS, MODE_PRIVATE);
    }

    private String mode() {
        return prefs().getString(KEY_MODE, MODE_LOCAL);
    }

    private String remoteUrl() {
        String saved = prefs().getString(KEY_URL, "");
        if (saved.isEmpty() && BuildConfig.DEFAULT_SERVER_URL != null) {
            return BuildConfig.DEFAULT_SERVER_URL.trim();
        }
        return saved;
    }

    private int port() {
        return prefs().getInt(KEY_PORT, 8000);
    }

    // ------------------------------------------------------------------
    // startup flow
    // ------------------------------------------------------------------

    private void begin() {
        if (ACTION_SETTINGS.equals(getIntent().getAction())) {
            showSettings(null);
            return;
        }
        if (MODE_LOCAL.equals(mode())) {
            startLocal();
        } else if (remoteUrl().isEmpty()) {
            showSettings("Enter the address of your POS server.");
        } else {
            currentUrl = remoteUrl();
            loadCurrent();
        }
    }

    private void startLocal() {
        showStarting("Starting your POS\u2026");
        if (ServerService.state == ServerService.State.ERROR) {
            // allow a fresh attempt; otherwise the poller would see the old error immediately
            ServerService.state = ServerService.State.STOPPED;
            ServerService.error = "";
        }
        ServerService.start(this);
        handler.removeCallbacks(pollServer);
        handler.post(pollServer);
    }

    private final Runnable pollServer = new Runnable() {
        @Override
        public void run() {
            switch (ServerService.state) {
                case READY:
                    currentUrl = "http://127.0.0.1:" + ServerService.port;
                    loadCurrent();
                    break;
                case ERROR:
                    showError("The POS server could not start.\n\n" + ServerService.error, true);
                    break;
                default:
                    startingText.setText("Starting your POS\u2026\nThe first start can take up to a minute.");
                    handler.postDelayed(this, 400);
            }
        }
    };

    private void loadCurrent() {
        hideAll();
        web.setVisibility(View.VISIBLE);
        web.loadUrl(currentUrl);
    }

    // ------------------------------------------------------------------
    // views
    // ------------------------------------------------------------------

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private Button brandButton(String label) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextColor(Color.BLACK);
        b.setBackgroundColor(getColor(R.color.brand_accent));
        b.setPadding(dp(24), dp(12), dp(24), dp(12));
        return b;
    }

    private Button plainButton(String label) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setBackgroundColor(0x33FFFFFF);
        b.setPadding(dp(24), dp(10), dp(24), dp(10));
        return b;
    }

    private TextView label(String text, int sizeSp, boolean bold) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(Color.WHITE);
        t.setTextSize(sizeSp);
        if (bold) {
            t.setTypeface(null, Typeface.BOLD);
        }
        return t;
    }

    private LinearLayout.LayoutParams lp(int topDp) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(topDp);
        return p;
    }

    private void hideAll() {
        startingView.setVisibility(View.GONE);
        settingsView.setVisibility(View.GONE);
        errorView.setVisibility(View.GONE);
        web.setVisibility(View.GONE);
    }

    private void buildWebView() {
        web = new WebView(this);
        web.setVisibility(View.GONE);
        root.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        progress.setVisibility(View.GONE);
        root.addView(progress, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(3), Gravity.TOP));

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setAllowFileAccess(false);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setUserAgentString(s.getUserAgentString() + " ONTPoSAndroid/" + BuildConfig.VERSION_NAME);

        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(web, false);

        web.addJavascriptInterface(new PrintBridge(), "AndroidPOS");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return handleNavigation(request.getUrl());
            }

            @Override
            public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                progress.setVisibility(View.VISIBLE);
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                progress.setVisibility(View.GONE);
                // WebView has no window.print(); route it to the Android print framework.
                view.evaluateJavascript(
                        "window.print=function(){try{AndroidPOS.print();}catch(e){}};", null);
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    showError(currentUrl + "\n\n" + error.getDescription()
                            + "\n\nCheck that this device is on the same network as the server "
                            + "and that the server is running.", false);
                }
            }

            @Override
            public void onReceivedSslError(WebView view, android.webkit.SslErrorHandler handler,
                                           android.net.http.SslError error) {
                handler.cancel();
                showError("The server's security certificate is not trusted by this device. "
                        + "Install your CA certificate (see the deployment guide) or use a trusted certificate.",
                        false);
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                progress.setProgress(newProgress);
                progress.setVisibility(newProgress >= 100 ? View.GONE : View.VISIBLE);
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                }
                filePathCallback = callback;
                try {
                    startActivityForResult(params.createIntent(), REQ_FILE_CHOOSER);
                } catch (ActivityNotFoundException e) {
                    filePathCallback = null;
                    Toast.makeText(MainActivity.this, "No file picker available", Toast.LENGTH_LONG).show();
                    return false;
                }
                return true;
            }

            @Override
            public boolean onJsAlert(WebView view, String url, String message, final JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setPositiveButton(android.R.string.ok, (d, w) -> result.confirm())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView view, String url, String message, final JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setPositiveButton(android.R.string.ok, (d, w) -> result.confirm())
                        .setNegativeButton(android.R.string.cancel, (d, w) -> result.cancel())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }
        });

        // Reports (PDF / Excel) and any other attachment download.
        web.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> {
            try {
                DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
                String cookies = CookieManager.getInstance().getCookie(url);
                if (cookies != null) {
                    req.addRequestHeader("Cookie", cookies);
                }
                req.addRequestHeader("User-Agent", userAgent);
                req.setMimeType(mimeType);
                String name = URLUtil.guessFileName(url, contentDisposition, mimeType);
                req.setTitle(name);
                req.setNotificationVisibility(
                        DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                req.setDestinationInExternalPublicDir(android.os.Environment.DIRECTORY_DOWNLOADS, name);
                DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
                dm.enqueue(req);
                Toast.makeText(this, "Downloading " + name, Toast.LENGTH_SHORT).show();
            } catch (Exception e) {
                Toast.makeText(this, "Download failed: " + e.getMessage(), Toast.LENGTH_LONG).show();
            }
        });
    }

    private void buildStartingView() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setPadding(dp(28), dp(28), dp(28), dp(28));
        box.setBackgroundColor(getColor(R.color.brand_primary));
        box.setClickable(true);

        TextView title = label(getString(R.string.app_name), 30, true);
        title.setTextColor(getColor(R.color.brand_accent));
        box.addView(title);

        ProgressBar spinner = new ProgressBar(this);
        box.addView(spinner, lp(24));

        startingText = label("", 15, false);
        startingText.setGravity(Gravity.CENTER);
        box.addView(startingText, lp(16));

        startingView = box;
        startingView.setVisibility(View.GONE);
        root.addView(startingView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void buildSettingsView() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(getColor(R.color.brand_primary));
        scroll.setFillViewport(true);

        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(24), dp(24), dp(32));
        scroll.addView(box);

        TextView title = label("Server settings", 26, true);
        title.setTextColor(getColor(R.color.brand_accent));
        box.addView(title);

        settingsMessage = label("", 14, false);
        box.addView(settingsMessage, lp(6));

        statusText = label("", 14, false);
        statusText.setBackgroundColor(0x22FFFFFF);
        statusText.setPadding(dp(12), dp(10), dp(12), dp(10));
        box.addView(statusText, lp(14));

        RadioGroup group = new RadioGroup(this);
        rbLocal = new RadioButton(this);
        rbLocal.setText("This device is the POS server");
        rbLocal.setTextColor(Color.WHITE);
        rbRemote = new RadioButton(this);
        rbRemote.setText("Connect to another POS server");
        rbRemote.setTextColor(Color.WHITE);
        group.addView(rbLocal);
        group.addView(rbRemote);
        group.setOnCheckedChangeListener((g, id) -> updateOptionVisibility());
        box.addView(group, lp(16));

        // --- local server options
        LinearLayout local = new LinearLayout(this);
        local.setOrientation(LinearLayout.VERTICAL);
        cbShare = new CheckBox(this);
        cbShare.setText("Let other devices on this Wi-Fi connect to this server");
        cbShare.setTextColor(Color.WHITE);
        local.addView(cbShare);
        TextView portLabel = label("Port", 13, false);
        local.addView(portLabel, lp(8));
        portInput = new EditText(this);
        portInput.setInputType(InputType.TYPE_CLASS_NUMBER);
        portInput.setTextColor(Color.WHITE);
        portInput.setSingleLine(true);
        local.addView(portInput);
        localOptions = local;
        box.addView(local, lp(4));

        // --- remote server options
        LinearLayout remote = new LinearLayout(this);
        remote.setOrientation(LinearLayout.VERTICAL);
        TextView urlLabel = label("Server address, e.g. http://192.168.1.50:8000 or https://shop.example.com", 13, false);
        remote.addView(urlLabel);
        urlInput = new EditText(this);
        urlInput.setHint("Server address");
        urlInput.setHintTextColor(Color.LTGRAY);
        urlInput.setTextColor(Color.WHITE);
        urlInput.setSingleLine(true);
        urlInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        remote.addView(urlInput);
        remoteOptions = remote;
        box.addView(remote, lp(4));

        Button save = brandButton("Save and restart app");
        save.setOnClickListener(v -> saveSettings());
        box.addView(save, lp(20));

        box.addView(label("Backup", 18, true), lp(28));
        TextView backupHint = label("Your sales and stock live only on this device. Back them up regularly "
                + "and keep the file somewhere safe (uninstalling the app erases the data).", 13, false);
        box.addView(backupHint, lp(4));
        Button backup = plainButton("Back up data now");
        backup.setOnClickListener(v -> startBackup());
        box.addView(backup, lp(10));
        Button restore = plainButton("Restore from a backup");
        restore.setOnClickListener(v -> startRestore());
        box.addView(restore, lp(8));

        Button battery = plainButton("Battery settings (keep the server running)");
        battery.setOnClickListener(v -> openBatterySettings());
        box.addView(battery, lp(24));

        Button back = plainButton("Back");
        back.setOnClickListener(v -> onBackPressed());
        box.addView(back, lp(8));

        settingsView = scroll;
        settingsView.setVisibility(View.GONE);
        root.addView(settingsView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void buildErrorView() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setPadding(dp(28), dp(28), dp(28), dp(28));
        box.setBackgroundColor(getColor(R.color.brand_primary));
        box.setClickable(true);

        TextView title = label("Something went wrong", 22, true);
        title.setTextColor(getColor(R.color.brand_accent));
        title.setGravity(Gravity.CENTER);
        box.addView(title);

        errorText = label("", 14, false);
        errorText.setGravity(Gravity.CENTER);
        errorText.setPadding(0, dp(12), 0, dp(24));
        box.addView(errorText);

        errorRetry = brandButton("Retry");
        box.addView(errorRetry);

        Button settings = brandButton("Server settings");
        settings.setOnClickListener(v -> showSettings(null));
        box.addView(settings, lp(12));

        errorView = box;
        errorView.setVisibility(View.GONE);
        root.addView(errorView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    // ------------------------------------------------------------------
    // screens
    // ------------------------------------------------------------------

    private void showStarting(String text) {
        hideAll();
        startingText.setText(text);
        startingView.setVisibility(View.VISIBLE);
    }

    private void showError(String detail, boolean localServer) {
        handler.removeCallbacks(pollServer);
        hideAll();
        errorText.setText(detail);
        errorRetry.setOnClickListener(v -> {
            if (localServer) {
                startLocal();
            } else {
                loadCurrent();
            }
        });
        errorView.setVisibility(View.VISIBLE);
    }

    private void showSettings(String message) {
        hideAll();
        boolean local = MODE_LOCAL.equals(mode());
        rbLocal.setChecked(local);
        rbRemote.setChecked(!local);
        cbShare.setChecked(prefs().getBoolean(KEY_SHARE, true));
        portInput.setText(String.valueOf(port()));
        urlInput.setText(remoteUrl());
        updateOptionVisibility();
        settingsMessage.setText(message == null ? "" : message);

        StringBuilder st = new StringBuilder();
        if (local) {
            st.append("Server on this device: ").append(ServerService.state.name().toLowerCase(Locale.ROOT));
            st.append("\nThis device: http://127.0.0.1:").append(port());
            if (prefs().getBoolean(KEY_SHARE, true)) {
                List<String> ips = ServerService.lanAddresses();
                if (ips.isEmpty()) {
                    st.append("\nOther devices: connect to Wi-Fi to share");
                }
                for (String ip : ips) {
                    st.append("\nOther devices: http://").append(ip).append(':').append(port());
                }
            } else {
                st.append("\nSharing with other devices is off");
            }
        } else {
            st.append("Connected to another server:\n").append(remoteUrl().isEmpty() ? "(not set)" : remoteUrl());
        }
        statusText.setText(st.toString());
        settingsView.setVisibility(View.VISIBLE);
    }

    private void updateOptionVisibility() {
        boolean local = rbLocal.isChecked();
        localOptions.setVisibility(local ? View.VISIBLE : View.GONE);
        remoteOptions.setVisibility(local ? View.GONE : View.VISIBLE);
    }

    private void saveSettings() {
        SharedPreferences.Editor e = prefs().edit();
        if (rbLocal.isChecked()) {
            int p;
            try {
                p = Integer.parseInt(portInput.getText().toString().trim());
            } catch (NumberFormatException ex) {
                p = -1;
            }
            if (p < 1024 || p > 65535) {
                settingsMessage.setText("Port must be a number between 1024 and 65535.");
                return;
            }
            e.putString(KEY_MODE, MODE_LOCAL).putBoolean(KEY_SHARE, cbShare.isChecked()).putInt(KEY_PORT, p);
        } else {
            String normalized = normalizeUrl(urlInput.getText().toString());
            if (normalized == null) {
                settingsMessage.setText("That doesn't look like a valid address. "
                        + "Try http://192.168.1.50:8000 or https://shop.example.com");
                return;
            }
            e.putString(KEY_MODE, MODE_REMOTE).putString(KEY_URL, normalized);
        }
        e.commit();
        exitApp("Saved. Open the app again to apply the changes.");
    }

    /** Ends the process (so the embedded server stops too); the user reopens the app. */
    private void exitApp(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
        finishAffinity();
        handler.postDelayed(() -> android.os.Process.killProcess(android.os.Process.myPid()), 1200);
    }

    private void openBatterySettings() {
        try {
            startActivity(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
        } catch (ActivityNotFoundException ex) {
            startActivity(new Intent(Settings.ACTION_SETTINGS));
        }
    }

    // ------------------------------------------------------------------
    // backup / restore
    // ------------------------------------------------------------------

    private void startBackup() {
        if (!MODE_LOCAL.equals(mode()) || ServerService.state != ServerService.State.READY) {
            settingsMessage.setText("Backups are available while this device is running as the server.");
            return;
        }
        settingsMessage.setText("Preparing backup\u2026");
        final File out = new File(getCacheDir(), "backup.zip");
        new Thread(() -> {
            try {
                ServerService.python(this).getModule("ontpos_android.runner").callAttr(
                        "make_backup", ServerService.dataDir(this).getAbsolutePath(), out.getAbsolutePath());
                runOnUiThread(() -> {
                    pendingBackupFile = out;
                    Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                            .addCategory(Intent.CATEGORY_OPENABLE)
                            .setType("application/zip")
                            .putExtra(Intent.EXTRA_TITLE, "ontpos-backup-"
                                    + new SimpleDateFormat("yyyyMMdd-HHmm", Locale.US).format(new Date()) + ".zip");
                    startActivityForResult(i, REQ_BACKUP_SAVE);
                });
            } catch (Throwable t) {
                runOnUiThread(() -> settingsMessage.setText("Backup failed: " + t.getMessage()));
            }
        }, "ontpos-backup").start();
    }

    private void startRestore() {
        new AlertDialog.Builder(this)
                .setTitle("Restore from backup")
                .setMessage("This will REPLACE all data on this device (sales, stock, users) with the "
                        + "contents of the backup file. The app will close afterwards.")
                .setPositiveButton("Choose backup file", (d, w) -> {
                    Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                            .addCategory(Intent.CATEGORY_OPENABLE)
                            .setType("*/*");
                    startActivityForResult(i, REQ_RESTORE_PICK);
                })
                .setNegativeButton(android.R.string.cancel, null)
                .show();
    }

    private static void copy(InputStream in, OutputStream out) throws java.io.IOException {
        byte[] buf = new byte[64 * 1024];
        int n;
        while ((n = in.read(buf)) > 0) {
            out.write(buf, 0, n);
        }
        out.flush();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQ_FILE_CHOOSER) {
            if (filePathCallback != null) {
                Uri[] result = null;
                if (resultCode == RESULT_OK) {
                    result = WebChromeClient.FileChooserParams.parseResult(resultCode, data);
                }
                filePathCallback.onReceiveValue(result);
                filePathCallback = null;
            }
            return;
        }
        if (requestCode == REQ_BACKUP_SAVE) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null && pendingBackupFile != null) {
                final Uri dest = data.getData();
                final File src = pendingBackupFile;
                new Thread(() -> {
                    try (InputStream in = new java.io.FileInputStream(src);
                         OutputStream out = getContentResolver().openOutputStream(dest)) {
                        copy(in, out);
                        runOnUiThread(() -> settingsMessage.setText("Backup saved."));
                    } catch (Exception ex) {
                        runOnUiThread(() -> settingsMessage.setText("Could not save backup: " + ex.getMessage()));
                    } finally {
                        //noinspection ResultOfMethodCallIgnored
                        src.delete();
                    }
                }, "ontpos-backup-save").start();
            } else {
                settingsMessage.setText("");
            }
            return;
        }
        if (requestCode == REQ_RESTORE_PICK) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                final Uri source = data.getData();
                final File staged = new File(getCacheDir(), "restore_in.zip");
                settingsMessage.setText("Checking backup\u2026");
                new Thread(() -> {
                    try (InputStream in = getContentResolver().openInputStream(source);
                         OutputStream out = new java.io.FileOutputStream(staged)) {
                        copy(in, out);
                        ServerService.python(this).getModule("ontpos_android.runner").callAttr(
                                "stage_restore", ServerService.dataDir(this).getAbsolutePath(),
                                staged.getAbsolutePath());
                        runOnUiThread(() -> exitApp("Backup accepted. Open the app again to finish restoring."));
                    } catch (Throwable t) {
                        runOnUiThread(() -> settingsMessage.setText("Restore failed: " + t.getMessage()));
                    } finally {
                        //noinspection ResultOfMethodCallIgnored
                        staged.delete();
                    }
                }, "ontpos-restore").start();
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    // ------------------------------------------------------------------
    // navigation helpers
    // ------------------------------------------------------------------

    /** Turns user input into a full URL, or returns null if it can't be one. */
    private static String normalizeUrl(String input) {
        String v = input == null ? "" : input.trim();
        if (v.isEmpty() || v.contains(" ")) {
            return null;
        }
        if (!v.contains("://")) {
            String hostPart = v.split("/")[0];
            v = (LOCAL_HOST.matcher(hostPart).matches() ? "http://" : "https://") + v;
        }
        Uri u = Uri.parse(v);
        String scheme = u.getScheme();
        if (u.getHost() == null || scheme == null
                || !(scheme.equals("http") || scheme.equals("https"))) {
            return null;
        }
        while (v.endsWith("/")) {
            v = v.substring(0, v.length() - 1);
        }
        return v;
    }

    /** Returns true if the app handled the navigation itself (WebView should not load it). */
    private boolean handleNavigation(Uri uri) {
        String scheme = uri.getScheme();
        if (scheme == null) {
            return false;
        }
        if (scheme.equals("http") || scheme.equals("https")) {
            Uri server = Uri.parse(currentUrl);
            if (uri.getHost() != null && uri.getHost().equalsIgnoreCase(server.getHost())) {
                return false; // stay inside the app
            }
            openExternally(uri); // other websites open in the browser
            return true;
        }
        openExternally(uri); // tel:, mailto:, sms:, whatsapp:, etc.
        return true;
    }

    private void openExternally(Uri uri) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "No app can open this link", Toast.LENGTH_SHORT).show();
        }
    }

    /** Exposed to the page as window.AndroidPOS; window.print() is routed here. */
    private class PrintBridge {
        @JavascriptInterface
        public void print() {
            runOnUiThread(() -> {
                try {
                    PrintManager pm = (PrintManager) getSystemService(Context.PRINT_SERVICE);
                    String job = getString(R.string.app_name) + " receipt";
                    PrintDocumentAdapter adapter = web.createPrintDocumentAdapter(job);
                    pm.print(job, adapter, new PrintAttributes.Builder().build());
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "Printing unavailable: " + e.getMessage(),
                            Toast.LENGTH_LONG).show();
                }
            });
        }
    }
}
