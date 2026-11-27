package com.hyperpulse.island;

import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.service.voice.VoiceInteractionSession;
import android.service.voice.VoiceInteractionSessionService;

/**
 * Handles power-button / gesture-line assistant invocation and expands the HyperPulse AI Island.
 */
public class PulseAssistSessionService extends VoiceInteractionSessionService {

    @Override
    public VoiceInteractionSession onNewSession(Bundle args) {
        return new PulseSession(this);
    }

    private static final class PulseSession extends VoiceInteractionSession {
        PulseSession(Context context) {
            super(context);
        }

        @Override
        public void onShow(Bundle args, int showFlags) {
            super.onShow(args, showFlags);
            Intent svc = new Intent(getContext(), IslandService.class);
            svc.setAction(IslandCommandReceiver.ACTION_UPDATE);
            svc.putExtra("title", "HyperPulse AI");
            svc.putExtra("state", "done");
            svc.putExtra("expand", true);
            getContext().startForegroundService(svc);
            hide();
        }
    }
}
