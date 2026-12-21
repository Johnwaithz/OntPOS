package com.ontpos.pos;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

import com.chaquo.python.PyException;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Foreground service that runs the ONTPoS Django server (embedded Python via
 * Chaquopy) on this device. Keeping it a foreground service means Android
 * does not kill the server when the screen is closed, so other tills on the
 * Wi-Fi can keep connecting to it.
 */
public class ServerService extends Service {

    public enum State { STOPPED, STARTING, READY, ERROR }

    static final String ACTION_STOP = "com.ontpos.pos.STOP_SERVER";
    private static final String CHANNEL_ID = "ontpos_server";
    private static final int NOTIF_ID = 1;

    // Shared with MainActivity (same process).
    public static volatile State state = State.STOPPED;
    public static volatile String error = "";
    public static volatile int port = 8000;
    public static volatile boolean shared = true;

    private PowerManager.WakeLock wakeLock;
    private WifiManager.WifiLock wifiLock;

    // ------------------------------------------------------------------
    // helpers used by the activity
    // ------------------------------------------------------------------

    public static void start(Context c) {
        Intent i = new Intent(c, ServerService.class);
        if (Build.VERSION.SDK_INT >= 26) {
            c.startForegroundService(i);
        } else {
            c.startService(i);
        }
    }

    public static synchronized Python python(Context c) {
        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(c.getApplicationContext()));
        }
        return Python.getInstance();
    }

    public static File dataDir(Context c) {
        return new File(c.getFilesDir(), "ontpos");
    }

    /** Private IPv4 addresses of this device, e.g. "192.168.1.50". */
    public static List<String> lanAddresses() {
        List<String> out = new ArrayList<>();
        try {
            for (NetworkInterface nif : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!nif.isUp() || nif.isLoopback()) {
                    continue;
                }
                for (InetAddress a : Collections.list(nif.getInetAddresses())) {
                    if (a instanceof Inet4Address && !a.isLoopbackAddress() && a.isSiteLocalAddress()) {
                        out.add(a.getHostAddress());
                    }
                }
            }
        } catch (Exception ignored) {
            // no network interfaces available
        }
        return out;
    }

    // ------------------------------------------------------------------
    // service
    // ------------------------------------------------------------------

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            // "Stop server" from the notification: end the whole process so Python stops too.
            stopForeground(true);
            stopSelf();
            android.os.Process.killProcess(android.os.Process.myPid());
            return START_NOT_STICKY;
        }

        goForeground("Starting server\u2026");

        synchronized (ServerService.class) {
            if (state == State.READY) {
                updateNotification(describeAddress());
                return START_STICKY;
            }
            if (state == State.STARTING) {
                return START_STICKY;
            }
            state = State.STARTING;
            error = "";
        }

        SharedPreferences prefs = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE);
        shared = prefs.getBoolean(MainActivity.KEY_SHARE, true);
        port = prefs.getInt(MainActivity.KEY_PORT, 8000);
        acquireLocks();

        new Thread(() -> {
            try {
                Python py = python(this);
                py.getModule("ontpos_android.runner").callAttr(
                        "start",
                        dataDir(this).getAbsolutePath(),
                        shared ? "0.0.0.0" : "127.0.0.1",
                        port,
                        BuildConfig.VERSION_CODE,
                        getString(R.string.app_name),
                        BuildConfig.BRAND_PRIMARY,
                        BuildConfig.BRAND_ACCENT);
                state = State.READY;
                updateNotification(describeAddress());
            } catch (PyException e) {
                error = String.valueOf(e.getMessage());
                state = State.ERROR;
                updateNotification("Server failed to start");
            } catch (Throwable t) {
                error = String.valueOf(t);
                state = State.ERROR;
                updateNotification("Server failed to start");
            }
        }, "ontpos-server-start").start();

        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        releaseLocks();
        super.onDestroy();
    }

    // ------------------------------------------------------------------
    // notification / locks
    // ------------------------------------------------------------------

    private String describeAddress() {
        if (!shared) {
            return "Serving this device only (127.0.0.1:" + port + ")";
        }
        List<String> ips = lanAddresses();
        if (ips.isEmpty()) {
            return "Serving on port " + port + " (connect to Wi-Fi to share)";
        }
        return "Other devices: http://" + ips.get(0) + ":" + port;
    }

    private Notification buildNotification(String text) {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL_ID, "POS server", NotificationManager.IMPORTANCE_LOW);
            ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).createNotificationChannel(ch);
        }
        Intent open = new Intent(this, MainActivity.class)
                .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent openPi = PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE);
        Intent stop = new Intent(this, ServerService.class).setAction(ACTION_STOP);
        PendingIntent stopPi = PendingIntent.getService(this, 1, stop, PendingIntent.FLAG_IMMUTABLE);

        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, CHANNEL_ID)
                : new Notification.Builder(this);
        b.setContentTitle(getString(R.string.app_name) + " server")
                .setContentText(text)
                .setSmallIcon(android.R.drawable.stat_notify_sync)
                .setContentIntent(openPi)
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(
                        null, "Stop server", stopPi).build());
        return b.build();
    }

    private void goForeground(String text) {
        Notification n = buildNotification(text);
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(NOTIF_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(NOTIF_ID, n);
        }
    }

    private void updateNotification(String text) {
        ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).notify(NOTIF_ID, buildNotification(text));
    }

    private void acquireLocks() {
        try {
            PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ontpos:server");
            wakeLock.setReferenceCounted(false);
            wakeLock.acquire();
            WifiManager wm = (WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE);
            if (wm != null) {
                wifiLock = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "ontpos:wifi");
                wifiLock.setReferenceCounted(false);
                wifiLock.acquire();
            }
        } catch (Exception ignored) {
            // locks are best-effort
        }
    }

    private void releaseLocks() {
        try {
            if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
            if (wifiLock != null && wifiLock.isHeld()) wifiLock.release();
        } catch (Exception ignored) {
            // best-effort
        }
    }
}
