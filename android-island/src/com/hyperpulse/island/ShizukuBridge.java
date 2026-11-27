package com.hyperpulse.island;

import android.content.Context;
import android.net.Uri;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Parcel;
import android.os.ParcelFileDescriptor;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

import moe.shizuku.api.BinderContainer;

/**
 * Dependency-free Shizuku UID 2000 Binder client for standalone on-device execution (no laptop).
 */
public final class ShizukuBridge {

    private static final String SHIZUKU_DESC = "moe.shizuku.server.IShizukuService";
    private static final String APP_DESC = "moe.shizuku.server.IShizukuApplication";
    private static final String PROC_DESC = "moe.shizuku.server.IRemoteProcess";
    private static final Uri MANAGER_PROVIDER_URI = Uri.parse("content://moe.shizuku.privileged.api.shizuku");
    private static final String EXTRA_BINDER = "moe.shizuku.privileged.api.intent.extra.BINDER";

    private static final int TX_NEW_PROCESS = 8;
    private static final int TX_REQUEST_PERMISSION = 15;
    private static final int TX_ATTACH_APPLICATION = 18;

    private static final int PROC_TX_GET_INPUT = 2;
    private static final int PROC_TX_GET_ERROR = 3;
    private static final int PROC_TX_WAIT_FOR = 4;

    private static volatile IBinder serviceBinder;
    private static volatile boolean attached = false;
    private static volatile boolean permissionGranted = false;
    private static volatile int serverUid = -1;

    private static final Binder APP_CALLBACK = new Binder() {
        @Override
        protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) {
            if (code >= 1 && code <= 16777215) {
                data.enforceInterface(APP_DESC);
            }
            if (code == INTERFACE_TRANSACTION) {
                reply.writeString(APP_DESC);
                return true;
            }
            if (code == 2) { // bindApplication(Bundle)
                Bundle b = data.readInt() != 0 ? Bundle.CREATOR.createFromParcel(data) : null;
                if (b != null) {
                    serverUid = b.getInt("shizuku:attach-reply-uid", -1);
                    permissionGranted = b.getBoolean("shizuku:attach-reply-permission-granted", false);
                    attached = true;
                }
                return true;
            }
            if (code == 3) { // dispatchRequestPermissionResult(int, Bundle)
                data.readInt();
                Bundle b = data.readInt() != 0 ? Bundle.CREATOR.createFromParcel(data) : null;
                if (b != null) {
                    permissionGranted = b.getBoolean("shizuku:request-permission-reply-allowed", false);
                }
                return true;
            }
            return false;
        }
    };

    private ShizukuBridge() {
    }

    public static synchronized void onBinderReceived(IBinder binder, String packageName) {
        if (binder == null || !binder.pingBinder()) {
            return;
        }
        serviceBinder = binder;
        attachApplication(binder, packageName);
    }

    public static synchronized boolean ensureConnected(Context ctx) {
        if (serviceBinder != null && serviceBinder.pingBinder()) {
            if (!attached) {
                attachApplication(serviceBinder, ctx.getPackageName());
            }
            return true;
        }
        try {
            Bundle res = ctx.getContentResolver().call(MANAGER_PROVIDER_URI, "getBinder", null, new Bundle());
            if (res != null) {
                res.setClassLoader(BinderContainer.class.getClassLoader());
                BinderContainer container = res.getParcelable(EXTRA_BINDER);
                if (container != null && container.binder != null && container.binder.pingBinder()) {
                    onBinderReceived(container.binder, ctx.getPackageName());
                    return true;
                }
            }
        } catch (Throwable ignored) {
        }
        return false;
    }

    private static void attachApplication(IBinder binder, String packageName) {
        Bundle args = new Bundle();
        args.putInt("shizuku:attach-api-version", 13);
        args.putString("shizuku:attach-package-name", packageName);
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(SHIZUKU_DESC);
            data.writeStrongBinder(APP_CALLBACK);
            data.writeInt(1);
            args.writeToParcel(data, 0);
            binder.transact(TX_ATTACH_APPLICATION, data, reply, 0);
            reply.readException();
        } catch (Throwable ignored) {
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    public static boolean isConnected(Context ctx) {
        return ensureConnected(ctx);
    }

    public static boolean hasPermission(Context ctx) {
        ensureConnected(ctx);
        return permissionGranted;
    }

    public static void requestPermission(Context ctx) {
        if (!ensureConnected(ctx)) {
            return;
        }
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(SHIZUKU_DESC);
            data.writeInt(1001);
            serviceBinder.transact(TX_REQUEST_PERMISSION, data, reply, 0);
            reply.readException();
        } catch (Throwable ignored) {
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    public static String exec(Context ctx, String shellCommand) {
        if (!ensureConnected(ctx)) {
            return "ERR: Shizuku chưa chạy (hãy mở app Shizuku -> Start bằng Wireless Debugging).";
        }
        if (!permissionGranted) {
            return "ERR: Chưa cấp quyền Shizuku cho HyperPulse Island.";
        }
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(SHIZUKU_DESC);
            data.writeStringArray(new String[]{"sh", "-c", shellCommand});
            data.writeStringArray(null);
            data.writeString(null);
            serviceBinder.transact(TX_NEW_PROCESS, data, reply, 0);
            reply.readException();
            IBinder procBinder = reply.readStrongBinder();
            if (procBinder == null) {
                return "ERR: Null IRemoteProcess binder";
            }
            String stdout = readStream(procBinder, PROC_TX_GET_INPUT);
            String stderr = readStream(procBinder, PROC_TX_GET_ERROR);
            int code = waitProcess(procBinder);
            if (!stderr.isEmpty() && code != 0) {
                return "exit=" + code + " | " + stderr.trim();
            }
            return stdout.isEmpty() ? "OK (exit=" + code + ")" : stdout.trim();
        } catch (Throwable t) {
            return "ERR: " + t.getMessage();
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private static String readStream(IBinder proc, int tx) {
        Parcel d = Parcel.obtain();
        Parcel r = Parcel.obtain();
        try {
            d.writeInterfaceToken(PROC_DESC);
            proc.transact(tx, d, r, 0);
            r.readException();
            if (r.readInt() == 0) {
                return "";
            }
            try (ParcelFileDescriptor pfd = ParcelFileDescriptor.CREATOR.createFromParcel(r);
                 InputStream is = new ParcelFileDescriptor.AutoCloseInputStream(pfd)) {
                ByteArrayOutputStream bos = new ByteArrayOutputStream();
                byte[] buf = new byte[4096];
                int n;
                while ((n = is.read(buf)) != -1) {
                    bos.write(buf, 0, n);
                }
                return bos.toString(StandardCharsets.UTF_8.name());
            }
        } catch (Throwable ignored) {
            return "";
        } finally {
            r.recycle();
            d.recycle();
        }
    }

    private static int waitProcess(IBinder proc) {
        Parcel d = Parcel.obtain();
        Parcel r = Parcel.obtain();
        try {
            d.writeInterfaceToken(PROC_DESC);
            proc.transact(PROC_TX_WAIT_FOR, d, r, 0);
            r.readException();
            return r.readInt();
        } catch (Throwable ignored) {
            return -1;
        } finally {
            r.recycle();
            d.recycle();
        }
    }

    public static String fixCommonNotifications(Context ctx) {
        String script =
                "for p in com.google.android.gms com.zing.zalo com.facebook.orca org.telegram.messenger com.google.android.gm com.hyperpulse.island; do "
                        + "appops set $p RUN_IN_BACKGROUND allow 2>/dev/null; "
                        + "appops set $p RUN_ANY_IN_BACKGROUND allow 2>/dev/null; "
                        + "appops set $p 10008 allow 2>/dev/null; "
                        + "appops set $p 10021 allow 2>/dev/null; "
                        + "dumpsys deviceidle whitelist +$p >/dev/null 2>&1; "
                        + "am set-standby-bucket $p active >/dev/null 2>&1; "
                        + "done; "
                        + "am broadcast -a com.google.android.intent.action.GTALK_HEARTBEAT >/dev/null 2>&1; "
                        + "am broadcast -a com.google.android.intent.action.MCS_HEARTBEAT >/dev/null 2>&1; "
                        + "echo FIXED_ALL";
        return exec(ctx, script);
    }

    public static String hardenXiaoAIPowerAndPrivacy(Context ctx) {
        String script =
                "settings put system long_press_power_key none; "
                        + "settings put secure gesture_line_wake_up none; "
                        + "appops set com.xiaomi.aicr READ_SMS ignore; "
                        + "appops set com.xiaomi.aicr READ_CLIPBOARD ignore; "
                        + "appops set com.xiaomi.aicr FINE_LOCATION ignore; "
                        + "appops set com.miui.voiceassist READ_CALL_LOG ignore; "
                        + "appops set com.miui.voiceassist READ_CLIPBOARD ignore; "
                        + "echo HARDENED";
        return exec(ctx, script);
    }
}
