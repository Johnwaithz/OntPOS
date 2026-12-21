package com.ontpos.pos;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.print.PrintAttributes;
import android.print.PrintDocumentAdapter;
import android.print.PrintManager;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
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
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import java.util.regex.Pattern;

/**
 * ONTPoS Android shell.
 *
 * A thin, hardened WebView wrapper around the ONTPoS web terminal. The
 * server address is entered once (or baked in at build time through
 * DEFAULT_SERVER_URL) and remembered. Everything else - catalogue, cart,
 * M-Pesa, eTIMS, offline queue - is the same web app that Chrome would run.
 *
 * Native extras that a plain browser tab does not give you:
 *   - full-screen, keeps the screen awake at the till
 *   - file upload (product images) via the system file picker
 *   - JavaScript alert()/confirm() dialogs (WebView ignores them by default)
 *   - report downloads (PDF / Excel) through DownloadManager
 *   - window.print() routed to the Android print framework (receipts)
 *   - friendly offline/error screen with Retry and "Change server"
 */
public class MainActivity extends Activity {

    private static final String PREFS = "ontpos_shell";
    private static final String KEY_SERVER_URL = "server_url";
    private static final String ACTION_CHANGE_SERVER = "com.ontpos.pos.CHANGE_SERVER";
    private static final int REQ_FILE_CHOOSER = 4101;

    private static final Pattern LOCAL_HOST = Pattern.compile(
            "^(localhost|127\\.\\d+\\.\\d+\\.\\d+|10\\.\\d+\\.\\d+\\.\\d+|192\\.168\\.\\d+\\.\\d+"
                    + "|172\\.(1[6-9]|2\\d|3[01])\\.\\d+\\.\\d+|[^.]+|.+\\.(local|lan|home|internal))(:\\d+)?$");

    private FrameLayout root;
    private WebView web;
    private ProgressBar progress;
    private View setupView;
    private View errorView;
    private TextView errorText;
    private EditText urlInput;
    private TextView setupMessage;

    private String serverUrl = "";
    private ValueCallback<Uri[]> filePathCallback;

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
        buildSetupView();
        buildErrorView();

        serverUrl = getSavedUrl();
        if (serverUrl.isEmpty()) {
            serverUrl = BuildConfig.DEFAULT_SERVER_URL == null ? "" : BuildConfig.DEFAULT_SERVER_URL.trim();
        }

        if (ACTION_CHANGE_SERVER.equals(getIntent().getAction()) || serverUrl.isEmpty()) {
            showSetup(null);
        } else {
            loadServer();
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (ACTION_CHANGE_SERVER.equals(intent.getAction())) {
            showSetup(null);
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
        if (web != null) {
            root.removeView(web);
            web.destroy();
        }
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (setupView.getVisibility() == View.VISIBLE && !getSavedUrl().isEmpty()) {
            // leaving the setup screen without changing anything
            setupView.setVisibility(View.GONE);
            web.setVisibility(View.VISIBLE);
            return;
        }
        if (web.getVisibility() == View.VISIBLE && web.canGoBack()) {
            web.goBack();
            return;
        }
        super.onBackPressed();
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

    private void buildWebView() {
        web = new WebView(this);
        web.setVisibility(View.GONE);
        root.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        progress.setVisibility(View.GONE);
        FrameLayout.LayoutParams plp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(3), Gravity.TOP);
        root.addView(progress, plp);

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
                    showError(String.valueOf(error.getDescription()));
                }
            }

            @Override
            public void onReceivedSslError(WebView view, android.webkit.SslErrorHandler handler,
                                           android.net.http.SslError error) {
                handler.cancel();
                showError("The server's security certificate is not trusted by this device. "
                        + "Install your CA certificate (see the deployment guide) or use a trusted certificate.");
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

    private void buildSetupView() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER_VERTICAL);
        box.setPadding(dp(28), dp(28), dp(28), dp(28));
        box.setBackgroundColor(getColor(R.color.brand_primary));
        box.setClickable(true);

        TextView title = new TextView(this);
        title.setText(getString(R.string.app_name));
        title.setTextColor(getColor(R.color.brand_accent));
        title.setTextSize(30);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        box.addView(title);

        setupMessage = new TextView(this);
        setupMessage.setTextColor(Color.WHITE);
        setupMessage.setTextSize(15);
        setupMessage.setPadding(0, dp(8), 0, dp(20));
        setupMessage.setText("Enter the address of your POS server, e.g.\n"
                + "https://shop.example.com\nor  http://192.168.1.50");
        box.addView(setupMessage);

        urlInput = new EditText(this);
        urlInput.setHint("Server address");
        urlInput.setHintTextColor(Color.LTGRAY);
        urlInput.setTextColor(Color.WHITE);
        urlInput.setSingleLine(true);
        urlInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        urlInput.setImeOptions(EditorInfo.IME_ACTION_GO);
        urlInput.setOnEditorActionListener((v, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_GO) {
                onConnectClicked();
                return true;
            }
            return false;
        });
        box.addView(urlInput);

        Button connect = brandButton("Connect");
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        blp.topMargin = dp(20);
        connect.setOnClickListener(v -> onConnectClicked());
        box.addView(connect, blp);

        setupView = box;
        setupView.setVisibility(View.GONE);
        root.addView(setupView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void buildErrorView() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setPadding(dp(28), dp(28), dp(28), dp(28));
        box.setBackgroundColor(getColor(R.color.brand_primary));
        box.setClickable(true);

        TextView title = new TextView(this);
        title.setText("Can't reach the POS server");
        title.setTextColor(getColor(R.color.brand_accent));
        title.setTextSize(22);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        title.setGravity(Gravity.CENTER);
        box.addView(title);

        errorText = new TextView(this);
        errorText.setTextColor(Color.WHITE);
        errorText.setTextSize(14);
        errorText.setGravity(Gravity.CENTER);
        errorText.setPadding(0, dp(12), 0, dp(24));
        box.addView(errorText);

        Button retry = brandButton("Retry");
        retry.setOnClickListener(v -> loadServer());
        box.addView(retry);

        Button change = brandButton("Change server");
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        clp.topMargin = dp(12);
        change.setOnClickListener(v -> showSetup(null));
        box.addView(change, clp);

        errorView = box;
        errorView.setVisibility(View.GONE);
        root.addView(errorView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    // ------------------------------------------------------------------
    // state transitions
    // ------------------------------------------------------------------

    private void showSetup(String problem) {
        errorView.setVisibility(View.GONE);
        web.setVisibility(View.GONE);
        setupView.setVisibility(View.VISIBLE);
        urlInput.setText(serverUrl);
        urlInput.setSelection(urlInput.getText().length());
        if (problem != null) {
            setupMessage.setText(problem);
        }
    }

    private void showError(String detail) {
        setupView.setVisibility(View.GONE);
        web.setVisibility(View.GONE);
        errorText.setText(serverUrl + "\n\n" + detail
                + "\n\nCheck that this device is on the same network as the server "
                + "(or has internet access) and that the server is running.");
        errorView.setVisibility(View.VISIBLE);
    }

    private void loadServer() {
        errorView.setVisibility(View.GONE);
        setupView.setVisibility(View.GONE);
        web.setVisibility(View.VISIBLE);
        web.loadUrl(serverUrl);
    }

    private void onConnectClicked() {
        String normalized = normalizeUrl(urlInput.getText().toString());
        if (normalized == null) {
            setupMessage.setText("That doesn't look like a valid address.\n"
                    + "Try  https://shop.example.com  or  http://192.168.1.50");
            return;
        }
        serverUrl = normalized;
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(KEY_SERVER_URL, serverUrl).apply();
        loadServer();
    }

    // ------------------------------------------------------------------
    // helpers
    // ------------------------------------------------------------------

    private String getSavedUrl() {
        SharedPreferences p = getSharedPreferences(PREFS, MODE_PRIVATE);
        return p.getString(KEY_SERVER_URL, "");
    }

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
        // trim trailing slash so relative paths join cleanly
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
            Uri server = Uri.parse(serverUrl);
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
        super.onActivityResult(requestCode, resultCode, data);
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
