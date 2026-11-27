package com.hyperpulse.island;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/**
 * Receives ADB/local broadcast updates to control the Dynamic Island state without root.
 */
public class IslandCommandReceiver extends BroadcastReceiver {

    public static final String ACTION_UPDATE = "com.hyperpulse.island.UPDATE";
    public static final String ACTION_SHOW = "com.hyperpulse.island.SHOW";
    public static final String ACTION_HIDE = "com.hyperpulse.island.HIDE";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || intent.getAction() == null) {
            return;
        }
        String action = intent.getAction();
        Intent svc = new Intent(context, IslandService.class);
        svc.setAction(action);
        if (intent.hasExtra("title")) {
            svc.putExtra("title", intent.getStringExtra("title"));
        }
        if (intent.hasExtra("body")) {
            svc.putExtra("body", intent.getStringExtra("body"));
        }
        if (intent.hasExtra("state")) {
            svc.putExtra("state", intent.getStringExtra("state"));
        }
        if (intent.hasExtra("expand")) {
            svc.putExtra("expand", intent.getBooleanExtra("expand", false));
        }
        context.startForegroundService(svc);
    }
}
