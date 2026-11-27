package com.hyperpulse.island;

import android.Manifest;
import android.app.Activity;
import android.app.role.RoleManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.media.projection.MediaProjectionManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Liquid Glass Standalone HyperPulse Dashboard (Zero Laptop, Zero Root, Zero AccessibilityService).
 */
public class MainActivity extends Activity {

    private static final int REQ_MEDIA_PROJECTION = 2001;

    private TextView statusView;
    private TextView logView;
    private EditText apiKeyInput;
    private EditText baseUrlInput;
    private EditText modelInput;
    private EditText visionModelInput;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        Window window = getWindow();
        window.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
        window.setStatusBarColor(Color.TRANSPARENT);
        window.setNavigationBarColor(Color.parseColor("#040711"));

        ScrollView scroll = new ScrollView(this);
        scroll.setBackground(GlassUi.ambientBackdrop());

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(18), dp(44), dp(18), dp(32));
        scroll.addView(root);

        // Hero Glass Header
        LinearLayout hero = GlassUi.glassCard(this);
        hero.setBackground(GlassUi.glassSurface(this, "#B3172744", "#880D1628", "#557DD3FC", 24, 1));
        TextView title = new TextView(this);
        title.setText("⚡ HyperPulse Liquid AI");
        title.setTextColor(Color.parseColor("#F8FAFC"));
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        hero.addView(title);

        TextView sub = new TextView(this);
        sub.setText("Độc lập 100% trên máy · 0 Laptop · 0 Root · An toàn Bank & VNeID");
        sub.setTextColor(Color.parseColor("#93C5FD"));
        sub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        sub.setPadding(0, dp(4), 0, dp(10));
        hero.addView(sub);

        statusView = new TextView(this);
        statusView.setTextColor(Color.parseColor("#E2E8F0"));
        statusView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        statusView.setLineSpacing(dp(3), 1.08f);
        hero.addView(statusView);
        root.addView(hero);

        SharedPreferences sp = getSharedPreferences(IslandService.PREFS, MODE_PRIVATE);

        // Card 1: Native Super Island & Triggers
        LinearLayout triggerCard = GlassUi.glassCard(this);
        triggerCard.addView(GlassUi.sectionTitle(this, "1. Super Island (Thanh trên cùng) & Phím gọi"));

        Button startBtn = GlassUi.glassButton(this, "🚀 Bật AI lên Super Island (Trên cùng)", "#CC0EA5E9", "#B30284C7", "#77BAE6FD", "#F8FAFC", 16);
        startBtn.setOnClickListener(v -> {
            if (!Settings.canDrawOverlays(this)) {
                requestNeededPermissions();
                return;
            }
            Intent svc = new Intent(this, IslandService.class);
            svc.setAction(IslandCommandReceiver.ACTION_SHOW);
            startForegroundService(svc);
            refreshStatus();
            log("Đã bật AI lên Super Island thật ở thanh trên cùng (không còn cục nổi thừa)!");
        });
        addSpaced(triggerCard, startBtn);

        LinearLayout triggerRow = new LinearLayout(this);
        triggerRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams trLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT
        );
        trLp.topMargin = dp(8);
        triggerRow.setLayoutParams(trLp);

        Button assistBtn = GlassUi.glassButton(this, "🔘 Gán Nút Nguồn 0.5s", "#991E293B", "#880F172A", "#4D7DD3FC", "#E0F2FE", 14);
        assistBtn.setOnClickListener(v -> openAssistantPicker());
        LinearLayout.LayoutParams abLp = new LinearLayout.LayoutParams(0, dp(42), 1f);
        abLp.setMarginEnd(dp(6));
        assistBtn.setLayoutParams(abLp);

        Button pillToggleBtn = GlassUi.glassButton(this, "🫧 Nút nổi phụ: Bật/Tắt", "#991E293B", "#880F172A", "#4D94A3B8", "#E2E8F0", 14);
        pillToggleBtn.setOnClickListener(v -> {
            boolean cur = sp.getBoolean("use_floating_pill", false);
            boolean next = !cur;
            sp.edit().putBoolean("use_floating_pill", next).apply();
            Intent svc = new Intent(this, IslandService.class);
            svc.setAction(IslandCommandReceiver.ACTION_SHOW);
            startForegroundService(svc);
            log(next ? "Đã BẬT thêm nút nổi phụ." : "Đã TẮT nút nổi phụ — chỉ dùng Super Island trên thanh trên cùng.");
        });
        pillToggleBtn.setLayoutParams(new LinearLayout.LayoutParams(0, dp(42), 1f));

        triggerRow.addView(assistBtn);
        triggerRow.addView(pillToggleBtn);
        triggerCard.addView(triggerRow);

        Button stopBtn = GlassUi.glassButton(this, "🛑 Tắt Nút Nổi", "#88450A0A", "#772E0808", "#4DFCA5A5", "#FECACA", 14);
        stopBtn.setOnClickListener(v -> {
            stopService(new Intent(this, IslandService.class));
            refreshStatus();
        });
        addSpaced(triggerCard, stopBtn);
        root.addView(triggerCard);

        // Card 2: Permissions & Shizuku
        LinearLayout permCard = GlassUi.glassCard(this);
        permCard.addView(GlassUi.sectionTitle(this, "2. Quyền Độc Lập & Shizuku (0 Laptop)"));

        Button permBtn = GlassUi.glassButton(this, "🔓 Cấp quyền Overlay & Notification", "#991E293B", "#880F172A", "#4D7DD3FC", "#BAE6FD", 14);
        permBtn.setOnClickListener(v -> requestNeededPermissions());
        addSpaced(permCard, permBtn);

        Button capBtn = GlassUi.glassButton(this, "📺 Bật Dịch Màn Hình Độc Lập (MediaProjection)", "#991E293B", "#880F172A", "#4D7DD3FC", "#BAE6FD", 14);
        capBtn.setOnClickListener(v -> requestScreenCapture());
        addSpaced(permCard, capBtn);

        Button shizukuBtn = GlassUi.glassButton(this, "🛠️ Kết nối & Cấp quyền Shizuku", "#99132A24", "#880C1F1A", "#4D6EE7B7", "#A7F3D0", 14);
        shizukuBtn.setOnClickListener(v -> {
            if (!ShizukuBridge.isConnected(this)) {
                log("Shizuku chưa chạy. Mở app Shizuku -> Start bằng Wireless Debugging rồi quay lại đây.");
                return;
            }
            if (!ShizukuBridge.hasPermission(this)) {
                ShizukuBridge.requestPermission(this);
                log("Đã gửi yêu cầu Shizuku — bấm Cho phép trên popup.");
            } else {
                log("Shizuku đã sẵn sàng (UID 2000)!");
            }
            refreshStatus();
        });
        addSpaced(permCard, shizukuBtn);
        root.addView(permCard);

        // Card 3: HyperOS Fixes
        LinearLayout fixCard = GlassUi.glassCard(this);
        fixCard.addView(GlassUi.sectionTitle(this, "3. HyperOS Tweaks (1 Chạm)"));

        Button fixNotifBtn = GlassUi.glassButton(this, "⚡ Fix Trễ Thông Báo (Zalo / Mess / Tele / Gmail)", "#AA14532D", "#99052E16", "#554ADE80", "#DCFCE7", 14);
        fixNotifBtn.setOnClickListener(v -> executor.submit(() -> {
            String res = ShizukuBridge.fixCommonNotifications(this);
            runOnUiThread(() -> log("Fix Thông Báo: " + res));
        }));
        addSpaced(fixCard, fixNotifBtn);

        Button hardenBtn = GlassUi.glassButton(this, "🔕 Tắt XiaoAI Nút Nguồn/Đáy & Chặn aicr Đọc Ngầm", "#992A1522", "#881C0E17", "#4DFCA5A5", "#FECACA", 14);
        hardenBtn.setOnClickListener(v -> executor.submit(() -> {
            String res = ShizukuBridge.hardenXiaoAIPowerAndPrivacy(this);
            runOnUiThread(() -> log("HyperOS Harden: " + res));
        }));
        addSpaced(fixCard, hardenBtn);

        Button testPromotedBtn = GlassUi.glassButton(this, "🧪 Test Super Island Gốc (Promoted Live Update)", "#9929200C", "#881A1407", "#4DFCD34D", "#FEF08A", 14);
        testPromotedBtn.setOnClickListener(v -> {
            if (!Settings.canDrawOverlays(this)) {
                requestNeededPermissions();
                return;
            }
            Intent svc = new Intent(this, IslandService.class);
            svc.setAction(IslandService.ACTION_TEST_PROMOTED);
            svc.putExtra("title", "HyperPulse AI");
            svc.putExtra("body", "Thử đẩy Live Update lên Super Island HyperOS 4");
            startForegroundService(svc);
        });
        addSpaced(fixCard, testPromotedBtn);
        root.addView(fixCard);

        // Card 4: Groq / BYOK AI Config
        LinearLayout aiCard = GlassUi.glassCard(this);
        aiCard.addView(GlassUi.sectionTitle(this, "4. Cấu hình AI (Groq / OpenAI BYOK)"));

        apiKeyInput = addField(aiCard, "API Key", "gsk_...", sp.getString("api_key", ""));
        baseUrlInput = addField(aiCard, "Base URL", "https://api.groq.com/openai/v1", sp.getString("base_url", "https://api.groq.com/openai/v1"));
        modelInput = addField(aiCard, "Text Model", "llama-3.3-70b-versatile", sp.getString("model", "llama-3.3-70b-versatile"));
        visionModelInput = addField(aiCard, "Vision Model (Dịch MH)", "meta-llama/llama-4-scout-17b-16e-instruct", sp.getString("vision_model", "meta-llama/llama-4-scout-17b-16e-instruct"));

        Button saveBtn = GlassUi.glassButton(this, "💾 Lưu cấu hình AI", "#CC0EA5E9", "#B30284C7", "#66BAE6FD", "#F8FAFC", 14);
        saveBtn.setOnClickListener(v -> {
            sp.edit()
                    .putString("api_key", apiKeyInput.getText().toString().trim())
                    .putString("base_url", baseUrlInput.getText().toString().trim())
                    .putString("model", modelInput.getText().toString().trim())
                    .putString("vision_model", visionModelInput.getText().toString().trim())
                    .apply();
            Toast.makeText(this, "Đã lưu cấu hình AI!", Toast.LENGTH_SHORT).show();
        });
        addSpaced(aiCard, saveBtn);
        root.addView(aiCard);

        // Card 5: Live Log
        LinearLayout logCard = GlassUi.glassCard(this);
        logCard.addView(GlassUi.sectionTitle(this, "Nhật ký hệ thống"));
        logView = new TextView(this);
        logView.setTextColor(Color.parseColor("#CBD5E1"));
        logView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        logView.setText("Sẵn sàng. Tip: Kéo Control Center xuống -> Edit -> thêm ô 'HyperPulse AI' để gọi bằng 1 chạm.");
        logCard.addView(logView);
        root.addView(logCard);

        setContentView(scroll);
        refreshStatus();
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshStatus();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        executor.shutdownNow();
    }

    private void openAssistantPicker() {
        try {
            RoleManager rm = getSystemService(RoleManager.class);
            if (rm != null && rm.isRoleAvailable(RoleManager.ROLE_ASSISTANT) && !rm.isRoleHeld(RoleManager.ROLE_ASSISTANT)) {
                startActivityForResult(rm.createRequestRoleIntent(RoleManager.ROLE_ASSISTANT), 2002);
                return;
            }
        } catch (Throwable ignored) {
        }
        try {
            startActivity(new Intent(Settings.ACTION_VOICE_INPUT_SETTINGS));
            log("Chọn 'HyperPulse AI' làm Trợ lý mặc định -> giữ nút nguồn 0.5s là bung AI!");
        } catch (Throwable t) {
            log("Mở cài đặt trợ lý thất bại: " + t.getMessage());
        }
    }

    private void log(String msg) {
        logView.setText(msg);
    }

    private void refreshStatus() {
        boolean canOverlay = Settings.canDrawOverlays(this);
        boolean canNotif = Build.VERSION.SDK_INT < 33 || checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED;
        boolean hasCap = IslandService.isProjectionReady();
        boolean shizOk = ShizukuBridge.isConnected(this);
        boolean shizPerm = shizOk && ShizukuBridge.hasPermission(this);

        statusView.setText(
                "• Nút nổi Overlay: " + (canOverlay ? "✅ OK" : "❌ Chưa cấp")
                        + "\n• Thông báo: " + (canNotif ? "✅ OK" : "❌ Chưa cấp")
                        + "\n• Dịch MH độc lập: " + (hasCap ? "✅ Sẵn sàng" : "⚠️ Chưa bật")
                        + "\n• Shizuku (0 Laptop): " + (shizPerm ? "✅ Đã kết nối" : (shizOk ? "⚠️ Chưa cấp quyền" : "❌ Chưa Start"))
        );
    }

    private void requestNeededPermissions() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 101);
        }
        if (!Settings.canDrawOverlays(this)) {
            startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName())));
        }
    }

    private void requestScreenCapture() {
        if (!Settings.canDrawOverlays(this)) {
            requestNeededPermissions();
            return;
        }
        Intent svc = new Intent(this, IslandService.class);
        svc.setAction(IslandCommandReceiver.ACTION_SHOW);
        startForegroundService(svc);

        MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        startActivityForResult(mpm.createScreenCaptureIntent(), REQ_MEDIA_PROJECTION);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_MEDIA_PROJECTION) {
            if (resultCode == RESULT_OK && data != null) {
                Intent svc = new Intent(this, IslandService.class);
                svc.setAction(IslandService.ACTION_SET_PROJECTION);
                svc.putExtra("resultCode", resultCode);
                svc.putExtra("data", data);
                startForegroundService(svc);
                log("Đã kích hoạt Dịch Màn Hình độc lập!");
            } else {
                log("Đã hủy cấp quyền chụp màn hình.");
            }
            refreshStatus();
        }
    }

    private EditText addField(LinearLayout parent, String label, String hint, String value) {
        TextView tv = new TextView(this);
        tv.setText(label);
        tv.setTextColor(Color.parseColor("#94A3B8"));
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        tv.setPadding(0, dp(8), 0, dp(4));
        parent.addView(tv);

        EditText et = GlassUi.glassInput(this, hint, value);
        parent.addView(et);
        return et;
    }

    private void addSpaced(LinearLayout parent, Button b) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(44)
        );
        lp.topMargin = dp(8);
        b.setLayoutParams(lp);
        parent.addView(b);
    }

    private int dp(int v) {
        return GlassUi.dp(this, v);
    }
}
