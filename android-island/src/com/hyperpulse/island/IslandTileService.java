package com.hyperpulse.island;

import android.content.Intent;
import android.provider.Settings;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

/**
 * Quick Settings Tile ("HyperPulse AI") in HyperOS Control Center to toggle/expand the AI panel in 1 tap.
 */
public class IslandTileService extends TileService {

    @Override
    public void onStartListening() {
        super.onStartListening();
        Tile tile = getQsTile();
        if (tile != null) {
            tile.setState(IslandService.isRunning() ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
            tile.updateTile();
        }
    }

    @Override
    public void onClick() {
        super.onClick();
        if (!Settings.canDrawOverlays(this)) {
            Intent i = new Intent(this, MainActivity.class);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivityAndCollapse(i);
            return;
        }
        Intent svc = new Intent(this, IslandService.class);
        svc.setAction(IslandCommandReceiver.ACTION_UPDATE);
        svc.putExtra("title", "HyperPulse AI");
        svc.putExtra("state", "done");
        svc.putExtra("expand", true);
        startForegroundService(svc);

        Tile tile = getQsTile();
        if (tile != null) {
            tile.setState(Tile.STATE_ACTIVE);
            tile.updateTile();
        }
    }
}
