package com.hyperpulse.island;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.text.TextUtils;
import android.util.Base64;
import android.util.DisplayMetrics;
import android.util.TypedValue;
import android.view.DisplayCutout;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.lang.reflect.Method;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Standalone zero-root, zero-laptop AI Dynamic Island overlay with MediaProjection screen translation
 * and on-device Shizuku control.
 */
public class IslandService extends Service {

    public static final String PREFS = "hyperpulse_island_prefs";
    public static final String ACTION_SET_PROJECTION = "com.hyperpulse.island.SET_PROJECTION";
    public static final String ACTION_TEST_PROMOTED = "com.hyperpulse.island.TEST_PROMOTED";
    public static final String ACTION_TRANSLATE = "com.hyperpulse.island.TRANSLATE";
    public static final String ACTION_FIX_NOTIF = "com.hyperpulse.island.FIX_NOTIF";

    private static final String CHANNEL_ID = "hyperpulse_island_channel";
    private static final String PROMOTED_CHANNEL_ID = "hyperpulse_island_promoted";
    private static final int NOTIF_ID = 7001;
    private static final int PROMOTED_NOTIF_ID = 7002;

    private static volatile boolean projectionActive = false;
    private static volatile boolean serviceRunning = false;

    private WindowManager wm;
    private WindowManager.LayoutParams lp;
    private LinearLayout rootContainer;
    private LinearLayout pillView;
    private LinearLayout expandedView;
    private View statusDot;
    private TextView pillTitle;
    private TextView cardTitle;
    private TextView cardBody;
    private EditText promptInput;

    private boolean isExpanded = false;
    private boolean isHidden = false;
    private int defaultTopPx = 140;

    private MediaProjection mediaProjection;
    private VirtualDisplay virtualDisplay;
    private ImageReader imageReader;
    private int capWidth = 720;
    private int capHeight = 1600;

    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final ExecutorService executor = Executors.newSingleThreadExecutor();

    public static boolean isProjectionReady() {
        return projectionActive;
    }

    public static boolean isRunning() {
        return serviceRunning;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        serviceRunning = true;
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        createNotificationChannels();
        startAsForeground(false);
        detectSafeAnchorPosition();
        buildOverlayViews();
        attachOverlay();
        syncPillVisibility();
        postPromotedLiveUpdate("HyperPulse AI", "Chạm để mở AI · Dịch màn hình · Fix thông báo", false);
    }

    private void startAsForeground(boolean withMediaProjection) {
        Notification notif = buildBaseNotification(
                "HyperPulse AI",
                withMediaProjection ? "Độc lập 100% (AI + Dịch MH sẵn sàng)" : "Đang chạy trên Super Island"
        );
        if (Build.VERSION.SDK_INT >= 34) {
            int fgsType = ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE;
            if (withMediaProjection) {
                fgsType |= ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION;
            }
            startForeground(NOTIF_ID, notif, fgsType);
        } else {
            startForeground(NOTIF_ID, notif);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        syncPillVisibility();
        if (intent != null && intent.getAction() != null) {
            String action = intent.getAction();
            if (IslandCommandReceiver.ACTION_HIDE.equals(action)) {
                setHidden(true);
            } else if (IslandCommandReceiver.ACTION_SHOW.equals(action)) {
                setHidden(false);
                postPromotedLiveUpdate("HyperPulse AI", "Chạm để mở AI · Dịch màn hình · Fix thông báo", false);
            } else if (IslandCommandReceiver.ACTION_UPDATE.equals(action)) {
                setHidden(false);
                updateIslandContent(
                        intent.getStringExtra("title"),
                        intent.getStringExtra("body"),
                        intent.getStringExtra("state"),
                        intent.getBooleanExtra("expand", false)
                );
            } else if (ACTION_TEST_PROMOTED.equals(action)) {
                postPromotedLiveUpdate(
                        intent.getStringExtra("title") != null ? intent.getStringExtra("title") : "HyperPulse AI",
                        intent.getStringExtra("body") != null ? intent.getStringExtra("body") : "Chạm vào đây để mở khung AI",
                        true
                );
            } else if (ACTION_TRANSLATE.equals(action)) {
                setHidden(false);
                toggleExpand(true);
                runOnDeviceScreenTranslate();
            } else if (ACTION_FIX_NOTIF.equals(action)) {
                setHidden(false);
                toggleExpand(true);
                runOnDeviceNotificationFix();
            } else if (ACTION_SET_PROJECTION.equals(action)) {
                int resultCode = intent.getIntExtra("resultCode", Activity.RESULT_CANCELED);
                Intent data = intent.getParcelableExtra("data");
                if (resultCode == Activity.RESULT_OK && data != null) {
                    setupMediaProjection(resultCode, data);
                }
            }
        }
        return START_STICKY;
    }

    private void setupMediaProjection(int resultCode, Intent data) {
        try {
            releaseProjection();
            startAsForeground(true);
            MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
            mediaProjection = mpm.getMediaProjection(resultCode, data);
            if (mediaProjection == null) {
                updateIslandContent("Lỗi chụp MH", "Không khởi tạo được MediaProjection.", "error", true);
                return;
            }
            mediaProjection.registerCallback(new MediaProjection.Callback() {
                @Override
                public void onStop() {
                    projectionActive = false;
                    releaseProjection();
                }
            }, mainHandler);

            DisplayMetrics dm = new DisplayMetrics();
            wm.getDefaultDisplay().getRealMetrics(dm);
            float scale = Math.min(1.0f, 900f / Math.max(1, dm.widthPixels));
            capWidth = Math.max(360, Math.round(dm.widthPixels * scale));
            capHeight = Math.max(640, Math.round(dm.heightPixels * scale));

            imageReader = ImageReader.newInstance(capWidth, capHeight, PixelFormat.RGBA_8888, 2);
            virtualDisplay = mediaProjection.createVirtualDisplay(
                    "HyperPulseCapture",
                    capWidth,
                    capHeight,
                    dm.densityDpi,
                    DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                    imageReader.getSurface(),
                    null,
                    mainHandler
            );
            projectionActive = true;
            updateIslandContent("Dịch MH sẵn sàng", "Chụp & dịch màn hình trực tiếp trên máy (0 cần laptop).", "done", true);
        } catch (Throwable t) {
            projectionActive = false;
            updateIslandContent("Lỗi MediaProjection", String.valueOf(t.getMessage()), "error", true);
        }
    }

    private void releaseProjection() {
        projectionActive = false;
        try {
            if (virtualDisplay != null) {
                virtualDisplay.release();
                virtualDisplay = null;
            }
            if (imageReader != null) {
                imageReader.close();
                imageReader = null;
            }
            if (mediaProjection != null) {
                mediaProjection.stop();
                mediaProjection = null;
            }
        } catch (Throwable ignored) {
        }
    }

    @Override
    public void onDestroy() {
        super.onDestroy();
        serviceRunning = false;
        releaseProjection();
        if (rootContainer != null && rootContainer.isAttachedToWindow()) {
            wm.removeView(rootContainer);
        }
        executor.shutdownNow();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    private void detectSafeAnchorPosition() {
        int statusTop = dp(44);
        try {
            WindowInsets insets = wm.getCurrentWindowMetrics().getWindowInsets();
            int sb = insets.getInsetsIgnoringVisibility(WindowInsets.Type.statusBars()).top;
            if (sb > 0) {
                statusTop = sb;
            }
            DisplayCutout cutout = insets.getDisplayCutout();
            if (cutout != null) {
                List<Rect> rects = cutout.getBoundingRects();
                if (!rects.isEmpty()) {
                    statusTop = Math.max(statusTop, rects.get(0).bottom);
                }
            }
        } catch (Throwable ignored) {
        }
        // Sit just below the status bar / punch-hole so SystemUI never steals touches
        defaultTopPx = statusTop + dp(6);
    }

    private void createNotificationChannels() {
        NotificationManager nm = getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel(CHANNEL_ID, "HyperPulse Island", NotificationManager.IMPORTANCE_LOW));
        nm.createNotificationChannel(new NotificationChannel(PROMOTED_CHANNEL_ID, "HyperPulse Live Island", NotificationManager.IMPORTANCE_DEFAULT));
    }

    private PendingIntent serviceActionPendingIntent(int reqCode, String action) {
        Intent i = new Intent(this, IslandService.class);
        i.setAction(action);
        return PendingIntent.getForegroundService(this, reqCode, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private PendingIntent expandActivityPendingIntent() {
        Intent i = new Intent(this, AssistActivity.class);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return PendingIntent.getActivity(this, 10, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification buildBaseNotification(String title, String text) {
        Intent openIntent = new Intent(this, MainActivity.class);
        PendingIntent pi = PendingIntent.getActivity(this, 0, openIntent, PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_island)
                .setContentTitle(title)
                .setContentText(text)
                .setContentIntent(pi)
                .setOngoing(true)
                .build();
    }

    public boolean postPromotedLiveUpdate(String title, String body, boolean alsoExpandOverlay) {
        NotificationManager nm = getSystemService(NotificationManager.class);
        Notification.Builder builder = new Notification.Builder(this, PROMOTED_CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_island)
                .setColor(Color.parseColor("#38BDF8"))
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setContentIntent(expandActivityPendingIntent())
                .addAction(new Notification.Action.Builder(null, "✨ Hỏi AI", expandActivityPendingIntent()).build())
                .addAction(new Notification.Action.Builder(null, "📺 Dịch MH", serviceActionPendingIntent(11, ACTION_TRANSLATE)).build())
                .addAction(new Notification.Action.Builder(null, "⚡ Fix TB", serviceActionPendingIntent(12, ACTION_FIX_NOTIF)).build())
                .setOnlyAlertOnce(true)
                .setOngoing(true);
        boolean promotedMethodFound = false;
        try {
            Method m = Notification.Builder.class.getMethod("setRequestPromotedOngoing", boolean.class);
            m.invoke(builder, true);
            promotedMethodFound = true;
        } catch (Throwable ignored) {
        }
        try {
            Method sc = Notification.Builder.class.getMethod("setShortCriticalText", String.class);
            sc.invoke(builder, "⚡ AI");
        } catch (Throwable ignored) {
        }
        nm.notify(PROMOTED_NOTIF_ID, builder.build());
        if (alsoExpandOverlay) {
            updateIslandContent(title, body, "done", true);
        }
        return promotedMethodFound;
    }

    private void buildOverlayViews() {
        rootContainer = new LinearLayout(this);
        rootContainer.setOrientation(LinearLayout.VERTICAL);
        rootContainer.setGravity(Gravity.CENTER_HORIZONTAL);

        // 1. Compact Liquid Glass Draggable Pill
        pillView = new LinearLayout(this);
        pillView.setOrientation(LinearLayout.HORIZONTAL);
        pillView.setGravity(Gravity.CENTER_VERTICAL);
        pillView.setPadding(dp(16), dp(9), dp(18), dp(9));
        pillView.setBackground(GlassUi.glassSurface(this, "#CC131E33", "#A60B1220", "#667DD3FC", 26, 1));
        pillView.setElevation(dp(10));

        statusDot = GlassUi.glowingDot(this, "#38BDF8", 9);
        pillView.addView(statusDot);

        pillTitle = new TextView(this);
        pillTitle.setText("⚡ HyperPulse AI");
        pillTitle.setTextColor(Color.parseColor("#F1F5F9"));
        pillTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        pillTitle.setTypeface(Typeface.DEFAULT_BOLD);
        pillTitle.setMaxLines(1);
        pillTitle.setEllipsize(TextUtils.TruncateAt.END);
        pillView.addView(pillTitle);

        pillView.setOnTouchListener(new View.OnTouchListener() {
            private float downRawX, downRawY;
            private int startX, startY;
            private boolean dragging;

            @Override
            public boolean onTouch(View v, android.view.MotionEvent event) {
                switch (event.getActionMasked()) {
                    case android.view.MotionEvent.ACTION_DOWN:
                        downRawX = event.getRawX();
                        downRawY = event.getRawY();
                        startX = lp.x;
                        startY = lp.y;
                        dragging = false;
                        return true;
                    case android.view.MotionEvent.ACTION_MOVE:
                        float dx = event.getRawX() - downRawX;
                        float dy = event.getRawY() - downRawY;
                        if (Math.abs(dx) > dp(8) || Math.abs(dy) > dp(8)) {
                            dragging = true;
                        }
                        if (dragging) {
                            lp.x = startX + Math.round(dx);
                            lp.y = Math.max(dp(10), startY + Math.round(dy));
                            wm.updateViewLayout(rootContainer, lp);
                        }
                        return true;
                    case android.view.MotionEvent.ACTION_UP:
                        if (dragging) {
                            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                                    .putInt("pill_x", lp.x)
                                    .putInt("pill_y", lp.y)
                                    .apply();
                        } else {
                            toggleExpand(!isExpanded);
                        }
                        return true;
                }
                return false;
            }
        });

        // 2. Expanded Frosted Liquid Glass AI Card
        expandedView = new LinearLayout(this);
        expandedView.setOrientation(LinearLayout.VERTICAL);
        expandedView.setPadding(dp(16), dp(14), dp(16), dp(14));
        expandedView.setVisibility(View.GONE);
        expandedView.setBackground(GlassUi.glassSurface(this, "#CC121D33", "#B80B1221", "#55BAE6FD", 24, 1));
        expandedView.setElevation(dp(14));

        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(dp(344), LinearLayout.LayoutParams.WRAP_CONTENT);
        cardLp.topMargin = dp(8);
        expandedView.setLayoutParams(cardLp);

        cardTitle = new TextView(this);
        cardTitle.setText("⚡ HyperPulse Liquid AI");
        cardTitle.setTextColor(Color.parseColor("#7DD3FC"));
        cardTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        cardTitle.setTypeface(Typeface.DEFAULT_BOLD);
        expandedView.addView(cardTitle);

        ScrollView scroll = new ScrollView(this);
        LinearLayout.LayoutParams scrollLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(136)
        );
        scrollLp.topMargin = dp(8);
        scrollLp.bottomMargin = dp(10);
        scroll.setLayoutParams(scrollLp);

        cardBody = new TextView(this);
        cardBody.setText("Chạy độc lập 100% không cần laptop. Kéo thả nút này ra chỗ dễ bấm hoặc giữ nút nguồn 0.5s.");
        cardBody.setTextColor(Color.parseColor("#E2E8F0"));
        cardBody.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        cardBody.setLineSpacing(dp(2), 1.1f);
        scroll.addView(cardBody);
        expandedView.addView(scroll);

        promptInput = GlassUi.glassInput(this, "Hỏi AI nhanh...", "");
        expandedView.addView(promptInput);

        LinearLayout row1 = new LinearLayout(this);
        row1.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams r1Lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT
        );
        r1Lp.topMargin = dp(10);
        row1.setLayoutParams(r1Lp);

        Button askBtn = makeActionButton("✨ Gửi AI", "#CC0EA5E9", "#B30284C7", "#66BAE6FD", "#F8FAFC");
        askBtn.setOnClickListener(v -> runQuickAiPrompt());

        Button trBtn = makeActionButton("📺 Dịch MH", "#991E293B", "#800F172A", "#4D7DD3FC", "#E0F2FE");
        trBtn.setOnClickListener(v -> runOnDeviceScreenTranslate());

        Button fixBtn = makeActionButton("⚡ Fix TB", "#9914532D", "#80052E16", "#4D4ADE80", "#DCFCE7");
        fixBtn.setOnClickListener(v -> runOnDeviceNotificationFix());

        row1.addView(askBtn);
        row1.addView(trBtn);
        row1.addView(fixBtn);
        expandedView.addView(row1);

        LinearLayout row2 = new LinearLayout(this);
        row2.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams r2Lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT
        );
        r2Lp.topMargin = dp(6);
        row2.setLayoutParams(r2Lp);

        Button collapseBtn = makeActionButton("Thu gọn", "#771E293B", "#660F172A", "#3394A3B8", "#CBD5E1");
        collapseBtn.setOnClickListener(v -> toggleExpand(false));

        Button hideBtn = makeActionButton("Ẩn Island", "#88450A0A", "#772E0808", "#4DFCA5A5", "#FECACA");
        hideBtn.setOnClickListener(v -> setHidden(true));

        row2.addView(collapseBtn);
        row2.addView(hideBtn);
        expandedView.addView(row2);

        rootContainer.addView(pillView);
        rootContainer.addView(expandedView);
    }

    private Button makeActionButton(String text, String topHex, String botHex, String rimHex, String fgHex) {
        Button b = GlassUi.glassButton(this, text, topHex, botHex, rimHex, fgHex, 12);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        b.setPadding(dp(6), dp(4), dp(6), dp(4));
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(0, dp(36), 1f);
        blp.setMarginEnd(dp(5));
        b.setLayoutParams(blp);
        return b;
    }

    private void attachOverlay() {
        SharedPreferences sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        lp = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                        | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT
        );
        lp.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
        lp.x = sp.getInt("pill_x", 0);
        lp.y = sp.getInt("pill_y", defaultTopPx);
        lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS;
        wm.addView(rootContainer, lp);
    }

    private void setDotColor(String hex) {
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(Color.parseColor(hex));
        d.setStroke(dp(1), Color.parseColor("#88FFFFFF"));
        statusDot.setBackground(d);
    }

    private boolean useFloatingPill() {
        return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean("use_floating_pill", false);
    }

    private void syncPillVisibility() {
        if (pillView != null) {
            pillView.setVisibility(useFloatingPill() ? View.VISIBLE : View.GONE);
        }
    }

    private void setHidden(boolean hide) {
        isHidden = hide;
        if (hide) {
            toggleExpand(false);
            rootContainer.setVisibility(View.GONE);
        } else {
            rootContainer.setVisibility(View.VISIBLE);
            syncPillVisibility();
        }
    }

    private void toggleExpand(boolean expand) {
        isExpanded = expand;
        if (expand) {
            rootContainer.setVisibility(View.VISIBLE);
            syncPillVisibility();
            expandedView.setVisibility(View.VISIBLE);
            expandedView.setAlpha(0f);
            expandedView.setScaleX(0.92f);
            expandedView.setScaleY(0.92f);
            expandedView.animate()
                    .alpha(1f)
                    .scaleX(1f)
                    .scaleY(1f)
                    .setDuration(220)
                    .setInterpolator(new android.view.animation.OvershootInterpolator(1.05f))
                    .start();
            lp.flags &= ~WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE;
            GlassUi.applyWindowBlur(lp, 44);
            wm.updateViewLayout(rootContainer, lp);
        } else {
            hideKeyboard();
            expandedView.setVisibility(View.GONE);
            syncPillVisibility();
            lp.flags |= WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE;
            GlassUi.applyWindowBlur(lp, 0);
            wm.updateViewLayout(rootContainer, lp);
        }
    }

    private void hideKeyboard() {
        try {
            InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
            if (imm != null && promptInput != null) {
                imm.hideSoftInputFromWindow(promptInput.getWindowToken(), 0);
            }
        } catch (Throwable ignored) {
        }
    }

    private void updateIslandContent(String title, String body, String state, boolean expand) {
        String t = !TextUtils.isEmpty(title) ? title : "HyperPulse AI";
        String b = !TextUtils.isEmpty(body) ? body : "Chạm để mở AI · Dịch màn hình · Fix thông báo";
        if (!TextUtils.isEmpty(title)) {
            pillTitle.setText(title);
            cardTitle.setText("⚡ " + title);
        }
        if (!TextUtils.isEmpty(body)) {
            cardBody.setText(body);
        }
        if ("thinking".equals(state)) {
            setDotColor("#F59E0B");
        } else if ("running".equals(state)) {
            setDotColor("#38BDF8");
        } else if ("error".equals(state)) {
            setDotColor("#EF4444");
        } else {
            setDotColor("#22C55E");
        }
        postPromotedLiveUpdate(t, b, false);
        if (expand && !isHidden) {
            toggleExpand(true);
        }
    }

    private String postChatCompletions(String baseUrl, String apiKey, JSONObject payload) throws Exception {
        String endpoint = baseUrl.replaceAll("/+$", "") + "/chat/completions";
        HttpURLConnection conn = (HttpURLConnection) new URL(endpoint).openConnection();
        conn.setRequestMethod("POST");
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(30000);
        conn.setDoOutput(true);
        conn.setRequestProperty("Authorization", "Bearer " + apiKey);
        conn.setRequestProperty("Content-Type", "application/json");
        try (OutputStream os = conn.getOutputStream()) {
            os.write(payload.toString().getBytes(StandardCharsets.UTF_8));
        }

        int code = conn.getResponseCode();
        BufferedReader br = new BufferedReader(new InputStreamReader(
                code >= 400 ? conn.getErrorStream() : conn.getInputStream(), StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder();
        String line;
        while ((line = br.readLine()) != null) {
            sb.append(line);
        }
        if (code >= 400) {
            throw new RuntimeException("HTTP " + code + ": " + sb);
        }
        JSONObject resp = new JSONObject(sb.toString());
        return resp.getJSONArray("choices").getJSONObject(0).getJSONObject("message").getString("content").trim();
    }

    private void runQuickAiPrompt() {
        String query = promptInput.getText().toString().trim();
        if (query.isEmpty()) {
            return;
        }
        SharedPreferences sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        String apiKey = sp.getString("api_key", "");
        String baseUrl = sp.getString("base_url", "https://api.groq.com/openai/v1");
        String model = sp.getString("model", "llama-3.3-70b-versatile");

        if (apiKey.isEmpty()) {
            updateIslandContent("Thiếu API Key", "Mở app HyperPulse Island để nhập BYOK API Key trước.", "error", true);
            return;
        }

        updateIslandContent("Đang suy nghĩ...", "Prompt: " + query, "thinking", true);
        promptInput.setText("");
        hideKeyboard();

        executor.submit(() -> {
            try {
                JSONObject payload = new JSONObject();
                payload.put("model", model);
                JSONArray msgs = new JSONArray();
                msgs.put(new JSONObject().put("role", "system").put("content", "Trả lời ngắn gọn, súc tích bằng tiếng Việt cho màn hình nhỏ Dynamic Island."));
                msgs.put(new JSONObject().put("role", "user").put("content", query));
                payload.put("messages", msgs);

                String answer = postChatCompletions(baseUrl, apiKey, payload);
                mainHandler.post(() -> updateIslandContent("AI trả lời", answer, "done", true));
            } catch (Throwable t) {
                mainHandler.post(() -> updateIslandContent("Lỗi AI", String.valueOf(t.getMessage()), "error", true));
            }
        });
    }

    /**
     * Standalone on-device screen capture & translation (0 laptop) via MediaProjection + Vision LLM.
     */
    private void runOnDeviceScreenTranslate() {
        SharedPreferences sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        String apiKey = sp.getString("api_key", "");
        String baseUrl = sp.getString("base_url", "https://api.groq.com/openai/v1");
        String visionModel = sp.getString("vision_model", "meta-llama/llama-4-scout-17b-16e-instruct");

        if (apiKey.isEmpty()) {
            updateIslandContent("Thiếu API Key", "Mở app HyperPulse Island để nhập key Groq trước.", "error", true);
            return;
        }
        if (!projectionActive || imageReader == null) {
            updateIslandContent("Chưa cấp Chụp MH", "Mở app HyperPulse Island -> bấm '📺 Cấp quyền Dịch MH Độc Lập' 1 lần.", "error", true);
            return;
        }

        hideKeyboard();
        rootContainer.setVisibility(View.INVISIBLE);
        mainHandler.postDelayed(() -> executor.submit(() -> {
            byte[] jpegBytes = grabLatestFrameJpeg();
            mainHandler.post(() -> {
                rootContainer.setVisibility(View.VISIBLE);
                if (jpegBytes == null) {
                    updateIslandContent("Chụp thất bại", "Không lấy được khung hình (hoặc màn hình đang bảo mật FLAG_SECURE).", "error", true);
                } else {
                    updateIslandContent("Đang dịch màn hình...", "Đang gửi ảnh trực tiếp từ máy lên " + visionModel, "thinking", true);
                }
            });
            if (jpegBytes == null) {
                return;
            }
            try {
                String b64 = Base64.encodeToString(jpegBytes, Base64.NO_WRAP);
                JSONArray content = new JSONArray();
                content.put(new JSONObject()
                        .put("type", "text")
                        .put("text", "Đây là ảnh chụp màn hình điện thoại. Hãy dịch toàn bộ chữ tiếng Trung/Anh quan trọng trên màn hình sang tiếng Việt ngắn gọn theo từng gạch đầu dòng để đọc nhanh trên Dynamic Island. Nếu màn hình đã là tiếng Việt thì tóm tắt nội dung chính."));
                content.put(new JSONObject()
                        .put("type", "image_url")
                        .put("image_url", new JSONObject().put("url", "data:image/jpeg;base64," + b64)));

                JSONObject payload = new JSONObject();
                payload.put("model", visionModel);
                payload.put("messages", new JSONArray().put(new JSONObject().put("role", "user").put("content", content)));

                String translated = postChatCompletions(baseUrl, apiKey, payload);
                mainHandler.post(() -> updateIslandContent("Dịch màn hình", translated, "done", true));
            } catch (Throwable t) {
                mainHandler.post(() -> updateIslandContent("Lỗi Dịch MH", String.valueOf(t.getMessage()), "error", true));
            }
        }), 220);
    }

    private byte[] grabLatestFrameJpeg() {
        for (int attempt = 0; attempt < 4; attempt++) {
            try (Image img = imageReader.acquireLatestImage()) {
                if (img != null) {
                    Image.Plane[] planes = img.getPlanes();
                    ByteBuffer buffer = planes[0].getBuffer();
                    int pixelStride = planes[0].getPixelStride();
                    int rowStride = planes[0].getRowStride();
                    int rowPadding = rowStride - pixelStride * capWidth;
                    Bitmap raw = Bitmap.createBitmap(
                            capWidth + rowPadding / pixelStride,
                            capHeight,
                            Bitmap.Config.ARGB_8888
                    );
                    raw.copyPixelsFromBuffer(buffer);
                    Bitmap cropped = Bitmap.createBitmap(raw, 0, 0, capWidth, capHeight);
                    raw.recycle();

                    ByteArrayOutputStream bos = new ByteArrayOutputStream();
                    cropped.compress(Bitmap.CompressFormat.JPEG, 78, bos);
                    cropped.recycle();
                    return bos.toByteArray();
                }
            } catch (Throwable ignored) {
            }
            try {
                Thread.sleep(90);
            } catch (InterruptedException ignored) {
                break;
            }
        }
        return null;
    }

    private void runOnDeviceNotificationFix() {
        updateIslandContent("Đang fix thông báo...", "Chạy qua Shizuku UID 2000 ngay trên máy...", "thinking", true);
        executor.submit(() -> {
            String out = ShizukuBridge.fixCommonNotifications(this);
            boolean ok = out.contains("FIXED_ALL");
            mainHandler.post(() -> updateIslandContent(
                    ok ? "Đã fix thông báo!" : "Cần Shizuku",
                    ok ? "Đã mở AutoStart, Doze whitelist, Active bucket & bắn FCM Heartbeat cho Zalo/Mess/Tele/Gmail/GMS." : out,
                    ok ? "done" : "error",
                    true
            ));
        });
    }
}
