package com.hyperpulse.island;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Shared Liquid Glass / Frosted Glassmorphism UI builders for HyperPulse Android views.
 */
public final class GlassUi {

    private GlassUi() {
    }

    public static int dp(Context ctx, int value) {
        return (int) TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, value, ctx.getResources().getDisplayMetrics()
        );
    }

    /**
     * Deep ambient midnight mesh backdrop so translucent glass cards visibly refract light.
     */
    public static Drawable ambientBackdrop() {
        GradientDrawable base = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[]{
                        Color.parseColor("#040711"),
                        Color.parseColor("#0B162C"),
                        Color.parseColor("#071D28"),
                        Color.parseColor("#050812")
                }
        );
        GradientDrawable topGlow = new GradientDrawable();
        topGlow.setGradientType(GradientDrawable.RADIAL_GRADIENT);
        topGlow.setGradientRadius(900f);
        topGlow.setGradientCenter(0.18f, 0.10f);
        topGlow.setColors(new int[]{Color.parseColor("#3838BDF8"), Color.TRANSPARENT});

        GradientDrawable rightGlow = new GradientDrawable();
        rightGlow.setGradientType(GradientDrawable.RADIAL_GRADIENT);
        rightGlow.setGradientRadius(820f);
        rightGlow.setGradientCenter(0.86f, 0.42f);
        rightGlow.setColors(new int[]{Color.parseColor("#2A818CF8"), Color.TRANSPARENT});

        return new LayerDrawable(new Drawable[]{base, topGlow, rightGlow});
    }

    /**
     * Builds a layered translucent Liquid Glass surface with a subtle inner specular highlight.
     */
    public static Drawable glassSurface(
            Context ctx,
            String topColorHex,
            String bottomColorHex,
            String rimColorHex,
            int cornerDp,
            int strokeDp
    ) {
        int radius = dp(ctx, cornerDp);
        GradientDrawable fill = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.parseColor(topColorHex), Color.parseColor(bottomColorHex)}
        );
        fill.setCornerRadius(radius);
        fill.setStroke(dp(ctx, strokeDp), Color.parseColor(rimColorHex));

        // Top specular sheen simulating curved liquid glass refraction
        GradientDrawable sheen = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.parseColor("#24FFFFFF"), Color.parseColor("#05FFFFFF"), Color.TRANSPARENT}
        );
        sheen.setCornerRadius(radius);

        return new LayerDrawable(new Drawable[]{fill, sheen});
    }

    public static LinearLayout glassCard(Context ctx) {
        LinearLayout card = new LinearLayout(ctx);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(ctx, 16), dp(ctx, 14), dp(ctx, 16), dp(ctx, 14));
        card.setBackground(glassSurface(ctx, "#A8131E33", "#880C1322", "#3D94A3B8", 22, 1));
        card.setElevation(dp(ctx, 6));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT
        );
        lp.bottomMargin = dp(ctx, 12);
        card.setLayoutParams(lp);
        return card;
    }

    public static TextView sectionTitle(Context ctx, String text) {
        TextView tv = new TextView(ctx);
        tv.setText(text);
        tv.setTextColor(Color.parseColor("#BAE6FD"));
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        tv.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        tv.setPadding(0, 0, 0, dp(ctx, 8));
        return tv;
    }

    public static EditText glassInput(Context ctx, String hint, String value) {
        EditText et = new EditText(ctx);
        et.setHint(hint);
        et.setText(value);
        et.setHintTextColor(Color.parseColor("#64748B"));
        et.setTextColor(Color.parseColor("#F8FAFC"));
        et.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        et.setPadding(dp(ctx, 12), dp(ctx, 10), dp(ctx, 12), dp(ctx, 10));
        et.setBackground(glassSurface(ctx, "#880A101D", "#990F172A", "#3364748B", 14, 1));
        return et;
    }

    public static Button glassButton(
            Context ctx,
            String text,
            String topHex,
            String bottomHex,
            String rimHex,
            String textHex,
            int cornerDp
    ) {
        Button b = new Button(ctx);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(Color.parseColor(textHex));
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        b.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        b.setGravity(Gravity.CENTER);
        b.setPadding(dp(ctx, 12), dp(ctx, 8), dp(ctx, 12), dp(ctx, 8));

        Drawable content = glassSurface(ctx, topHex, bottomHex, rimHex, cornerDp, 1);
        RippleDrawable ripple = new RippleDrawable(
                ColorStateList.valueOf(Color.parseColor("#44FFFFFF")),
                content,
                null
        );
        b.setBackground(ripple);
        b.setElevation(dp(ctx, 4));
        return b;
    }

    public static View glowingDot(Context ctx, String colorHex, int sizeDp) {
        View dot = new View(ctx);
        int px = dp(ctx, sizeDp);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(px, px);
        lp.setMarginEnd(dp(ctx, 8));
        dot.setLayoutParams(lp);
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(Color.parseColor(colorHex));
        d.setStroke(dp(ctx, 1), Color.parseColor("#88FFFFFF"));
        dot.setBackground(d);
        return dot;
    }

    public static void applyWindowBlur(WindowManager.LayoutParams lp, int radiusPx) {
        if (Build.VERSION.SDK_INT >= 31) {
            try {
                if (radiusPx > 0) {
                    lp.flags |= WindowManager.LayoutParams.FLAG_BLUR_BEHIND;
                    lp.setBlurBehindRadius(radiusPx);
                } else {
                    lp.flags &= ~WindowManager.LayoutParams.FLAG_BLUR_BEHIND;
                    lp.setBlurBehindRadius(0);
                }
            } catch (Throwable ignored) {
            }
        }
    }
}
