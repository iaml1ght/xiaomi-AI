package com.hyperpulse.island;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.provider.Settings;

/**
 * Handles android.intent.action.ASSIST / SEARCH_LONG_PRESS triggers without stealing screen context.
 */
public class AssistActivity extends Activity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (Settings.canDrawOverlays(this)) {
            Intent svc = new Intent(this, IslandService.class);
            svc.setAction(IslandCommandReceiver.ACTION_UPDATE);
            svc.putExtra("title", "HyperPulse AI");
            svc.putExtra("state", "done");
            svc.putExtra("expand", true);
            startForegroundService(svc);
        } else {
            startActivity(new Intent(this, MainActivity.class));
        }
        finish();
    }
}
