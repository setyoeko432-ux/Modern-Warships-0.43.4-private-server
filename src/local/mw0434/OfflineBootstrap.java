package local.mw0434;

import android.content.Context;
import android.content.res.AssetManager;
import android.util.Log;
import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.EOFException;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.security.MessageDigest;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.zip.GZIPInputStream;
import java.util.zip.InflaterInputStream;
import org.json.JSONArray;
import org.json.JSONObject;

public class OfflineBootstrap {
    private static final String TAG = "MWOffline";
    private static final long OBB_SIZE = 191607761L;

    private static ServerSocket listener;
    private static File root;
    private static JSONObject title;
    private static JSONObject collection;
    private static JSONObject seed;
    private static JSONArray catalog;
    private static JSONObject players;
    private static final Map<String, String> sessions = new HashMap<String, String>();

    public static synchronized void start(Context context) {
        if (listener != null) {
            return;
        }
        try {
            Context app = context.getApplicationContext();
            root = new File(app.getFilesDir(), "offline0434");
            root.mkdirs();

            title = asset(app, "title-data.json");
            collection = new JSONObject(title.getString("Version_0.43.4"));
            seed = asset(app, "player-seed.json");

            InputStream catIn = app.getAssets().open("offline/catalog.json");
            try {
                catalog = new JSONArray(new String(bytes(catIn), "UTF-8"));
            } finally {
                catIn.close();
            }

            File playersFile = new File(root, "players.json");
            if (playersFile.exists()) {
                FileInputStream fis = new FileInputStream(playersFile);
                try {
                    players = new JSONObject(new String(bytes(fis), "UTF-8"));
                } finally {
                    fis.close();
                }
            } else {
                try {
                    players = asset(app, "players.json");
                } catch (IOException missingPlayersAsset) {
                    Log.w(TAG, "offline/players.json not bundled in assets; starting with empty players map");
                    players = new JSONObject();
                }
            }

            Iterator<String> it = players.keys();
            while (it.hasNext()) {
                String pid = it.next();
                JSONObject p = players.getJSONObject(pid);
                maxItems(p.getJSONArray("inventory"));
                ensureCurrencies(p);
                ensureConsumables(p);
                syncPlayerRankAndStats(p, "startup");
            }
            maxItems(seed.getJSONArray("inventory"));
            ensureCurrencies(seed);
            ensureConsumables(seed);
            save();

            File obbDir = app.getObbDir();
            obbDir.mkdirs();
            File obbFile = new File(obbDir, "main.172.local.mw0434.offline.obb");
            if (!obbFile.exists() || obbFile.length() != OBB_SIZE) {
                File tmpObb = new File(obbFile.getPath() + ".tmp");
                InputStream obbIn = app.getAssets().open("offline/main.172.local.mw0434.offline.obb");
                FileOutputStream obbOut = new FileOutputStream(tmpObb);
                try {
                    byte[] buf = new byte[262144];
                    int n;
                    while ((n = obbIn.read(buf)) != -1) {
                        obbOut.write(buf, 0, n);
                    }
                    obbOut.getFD().sync();
                } finally {
                    obbOut.close();
                    obbIn.close();
                }
                if (!tmpObb.renameTo(obbFile)) {
                    throw new IOException("OBB installation failed");
                }
            }

            listener = new ServerSocket();
            listener.setReuseAddress(true);
            listener.setReceiveBufferSize(65536);
            listener.bind(new InetSocketAddress("127.0.0.1", 18080), 128);
            final ExecutorService pool = new ThreadPoolExecutor(
                    2,
                    8,
                    60L,
                    TimeUnit.SECONDS,
                    new ArrayBlockingQueue<Runnable>(64),
                    new ThreadFactory() {
                        @Override
                        public Thread newThread(Runnable r) {
                            Thread t = new Thread(r, "MW-local-request");
                            t.setDaemon(true);
                            return t;
                        }
                    },
                    new ThreadPoolExecutor.CallerRunsPolicy()
            );
            Thread serverThread = new Thread(new Runnable() {
                @Override
                public void run() {
                    while (true) {
                        try {
                            final Socket s = listener.accept();
                            pool.execute(new Runnable() {
                                @Override
                                public void run() {
                                    serve(s);
                                }
                            });
                        } catch (Exception e) {
                            Log.e(TAG, "Accept failed", e);
                            break;
                        }
                    }
                }
            }, "MW-local-server");
            serverThread.setDaemon(true);
            serverThread.start();

            Log.i(TAG, "Embedded backend ready; OBB installed; shop & currency enabled");
        } catch (Exception e) {
            Log.e(TAG, "Bootstrap failed", e);
            throw new RuntimeException(e);
        }
    }

    private static void serve(Socket socket) {
        String path = "";
        String fnName = "";
        try {
            socket.setTcpNoDelay(true);
            socket.setReceiveBufferSize(65536);
            socket.setSendBufferSize(65536);
            socket.setSoTimeout(15000);
            BufferedInputStream in = new BufferedInputStream(socket.getInputStream(), 8192);
            String requestLine = line(in);
            String[] parts = requestLine.split(" ");
            if (parts.length < 2) {
                throw new IOException("Malformed HTTP request line");
            }
            path = parts[1].split("\\?")[0];

            Map<String, String> headers = new HashMap<String, String>();
            while (true) {
                String hdr = line(in);
                if (hdr.isEmpty()) {
                    break;
                }
                int colon = hdr.indexOf(':');
                if (colon > 0) {
                    String k = hdr.substring(0, colon).toLowerCase(Locale.US);
                    String v = hdr.substring(colon + 1).trim();
                    headers.put(k, v);
                }
            }

            int contentLength = headers.containsKey("content-length")
                    ? Integer.parseInt(headers.get("content-length"))
                    : 0;
            if (contentLength < 0 || contentLength > 1048576) {
                throw new IOException("Invalid body length");
            }

            byte[] body = new byte[contentLength];
            new DataInputStream(in).readFully(body);

            String encoding = headers.get("content-encoding");
            if ("gzip".equalsIgnoreCase(encoding)
                    || (contentLength > 1 && (body[0] & 0xFF) == 0x1F && (body[1] & 0xFF) == 0x8B)) {
                body = bytes(new GZIPInputStream(new ByteArrayInputStream(body)));
            } else if ("deflate".equalsIgnoreCase(encoding)) {
                body = bytes(new InflaterInputStream(new ByteArrayInputStream(body)));
            }

            int httpCode = 200;
            JSONObject responseObj;
            try {
                JSONObject req = new JSONObject(body.length == 0 ? "{}" : new String(body, "UTF-8"));
                fnName = req.optString("FunctionName");
                JSONObject data;
                if ("/health".equals(path)) {
                    data = obj("status", "ok", "embedded", Boolean.TRUE);
                } else {
                    data = dispatch(path, req, headers.get("x-authorization"));
                }
                responseObj = obj("code", Integer.valueOf(200), "status", "OK", "data", data);
            } catch (Exception e) {
                if (e instanceof UnsupportedOperationException) {
                    httpCode = 501;
                } else {
                    httpCode = 400;
                }
                String errName = httpCode == 501 ? "NotImplemented" : "InvalidParams";
                int errCode = 1000;
                if ("InsufficientFunds".equals(e.getMessage())) {
                    errName = "InsufficientFunds";
                    errCode = 1059;
                }
                responseObj = obj(
                        "code", Integer.valueOf(httpCode),
                        "status", "Error",
                        "error", errName,
                        "errorCode", Integer.valueOf(errCode),
                        "errorMessage", e.toString()
                );
                Log.e(TAG, path, e);
            }

            byte[] respBytes = responseObj.toString().getBytes("UTF-8");
            BufferedOutputStream out = new BufferedOutputStream(socket.getOutputStream(), 8192);
            String statusText = httpCode == 200 ? "OK" : "Error";
            String header = "HTTP/1.1 " + httpCode + " " + statusText
                    + "\r\nContent-Type: application/json; charset=utf-8"
                    + "\r\nContent-Length: " + respBytes.length
                    + "\r\nConnection: close\r\n\r\n";
            out.write(header.getBytes("UTF-8"));
            out.write(respBytes);
            out.flush();
        } catch (Exception e) {
            Log.e(TAG, "HTTP " + path, e);
        } finally {
            try {
                socket.close();
            } catch (Exception ignored) {
            }
        }
    }

    private static synchronized JSONObject dispatch(String path, JSONObject req, String auth) throws Exception {
        String op = path.substring(path.lastIndexOf('/') + 1);

        if (op.startsWith("LoginWith") || "RegisterPlayFabUser".equals(op)) {
            String identity = req.optString("CustomId",
                    req.optString("AndroidDeviceId", req.optString("DeviceId")));
            if (identity.length() == 0) {
                identity = "local-default-device";
            }
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] digest = md.digest(identity.getBytes("UTF-8"));
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < 8; i++) {
                sb.append(String.format(Locale.US, "%02X", Integer.valueOf(digest[i] & 0xFF)));
            }
            String pid = sb.toString();
            boolean newlyCreated = !players.has(pid);
            if (newlyCreated) {
                JSONObject fresh = obj(
                        "id", pid,
                        "name", "Offline Captain",
                        "created", now(),
                        "inventory", new JSONArray(),
                        "currency", new JSONObject(),
                        "data", new JSONObject(),
                        "readonly", new JSONObject(),
                        "statistics", new JSONArray(),
                        "version", Integer.valueOf(0)
                );
                Iterator<String> sit = seed.keys();
                while (sit.hasNext()) {
                    String sk = sit.next();
                    fresh.put(sk, seed.get(sk));
                }
                JSONObject cloned = new JSONObject(fresh.toString());
                cloned.put("id", pid);
                ensureConsumables(cloned);
                syncPlayerRankAndStats(cloned, "account_created");
                players.put(pid, cloned);
                save();
            }
            String ticket = UUID.randomUUID().toString();
            sessions.put(ticket, pid);
            JSONObject player = players.getJSONObject(pid);
            return obj(
                    "PlayFabId", pid,
                    "SessionTicket", ticket,
                    "NewlyCreated", Boolean.valueOf(newlyCreated),
                    "LastLoginTime", now(),
                    "InfoResultPayload", combined(player),
                    "EntityToken", obj(
                            "Entity", obj("Id", pid, "Type", "title_player_account"),
                            "EntityToken", ticket,
                            "TokenExpiration", "2099-01-01T00:00:00Z"
                    ),
                    "SettingsForUser", obj(
                            "NeedsAttribution", Boolean.FALSE,
                            "GatherDeviceInfo", Boolean.FALSE,
                            "GatherFocusInfo", Boolean.FALSE
                    )
            );
        }

        if ("GetTime".equals(op)) {
            return obj("Time", now());
        }

        if ("GetTitleData".equals(op)) {
            return obj("Data", filter(title, req.optJSONArray("Keys")));
        }

        if ("GetCatalogItems".equals(op)) {
            return obj("Catalog", catalog);
        }

        if ("GetStoreItems".equals(op)) {
            JSONArray store = new JSONArray();
            for (int i = 0; i < catalog.length(); i++) {
                JSONObject catItem = catalog.getJSONObject(i);
                JSONObject entry = new JSONObject();
                entry.put("ItemId", catItem.getString("ItemId"));
                if (catItem.has("VirtualCurrencyPrices")) {
                    entry.put("VirtualCurrencyPrices", catItem.getJSONObject("VirtualCurrencyPrices"));
                }
                if (catItem.has("CustomData")) {
                    entry.put("CustomData", catItem.get("CustomData"));
                }
                store.put(entry);
            }
            return obj(
                    "Store", store,
                    "CatalogVersion", req.optString("CatalogVersion", "Development"),
                    "StoreId", req.optString("StoreId", "Default"),
                    "Source", "Admin"
            );
        }

        if ("GetTitleNews".equals(op)) {
            return obj("News", new JSONArray());
        }

        if ("GetPublisherData".equals(op)) {
            return obj("Data", new JSONObject());
        }

        if ("GetContentDownloadUrl".equals(op)) {
            return obj("URL", "");
        }

        if ("OfflineBattleReward".equals(op)) {
            String rewardPid = auth != null ? sessions.get(auth) : null;
            if (rewardPid == null && !sessions.isEmpty()) {
                for (String sPid : sessions.values()) {
                    rewardPid = sPid;
                }
            }
            if (rewardPid == null) {
                Iterator<String> pk = players.keys();
                if (pk.hasNext()) {
                    rewardPid = pk.next();
                }
            }
            if (rewardPid == null || !players.has(rewardPid)) {
                return obj("Rewarded", Boolean.FALSE);
            }
            JSONObject rp = players.getJSONObject(rewardPid);
            JSONObject cur = rp.getJSONObject("currency");
            JSONObject pData = rp.getJSONObject("data");
            JSONArray stats = rp.getJSONArray("statistics");
            int addSf = req.optInt("sf", 250000);
            int addHd = req.optInt("hd", 150);
            int addExp = req.optInt("exp", 15000);
            int addDamage = req.optInt("damage", 0);
            int addKills = req.optInt("kills", 0);
            boolean isVictory = req.optBoolean("victory", true);

            cur.put("SF", cur.optInt("SF", 0) + addSf);
            cur.put("HD", cur.optInt("HD", 0) + addHd);

            int curExp = getPlayerExp(rp);
            int prevRank = computeRankForExp(curExp);
            int newExp = curExp + addExp;
            pData.put("Experiences", record(Integer.toString(newExp)));
            upsertStatistic(stats, "Experiences", newExp);

            int battles = getStatValue(stats, "Battles") + 1;
            int victories = getStatValue(stats, "Victories") + (isVictory ? 1 : 0);
            upsertStatistic(stats, "Battles", battles);
            upsertStatistic(stats, "Victories", victories);
            if (addDamage > 0) {
                upsertStatistic(stats, "Damage", getStatValue(stats, "Damage") + addDamage);
            }
            if (addKills > 0) {
                upsertStatistic(stats, "Destroyed", getStatValue(stats, "Destroyed") + addKills);
            }

            int newRank = syncPlayerRankAndStats(rp, "offline_battle");
            boolean rankedUp = newRank > prevRank;
            rp.put("version", rp.optInt("version") + 1);
            save();
            Log.i(TAG, "OfflineBattleReward granted: +" + addSf + " SF, +" + addHd + " HD, +" + addExp
                    + " EXP -> " + newExp + " | Rank " + prevRank + " -> " + newRank
                    + " | Battles=" + battles + " Victories=" + victories);
            return obj(
                    "Rewarded", Boolean.TRUE,
                    "SF", Integer.valueOf(cur.getInt("SF")),
                    "HD", Integer.valueOf(cur.getInt("HD")),
                    "Experiences", Integer.valueOf(newExp),
                    "PreviousRank", Integer.valueOf(prevRank),
                    "Rank", Integer.valueOf(newRank),
                    "RankedUp", Boolean.valueOf(rankedUp),
                    "NextRankExp", Integer.valueOf(nextRankThreshold(newRank)),
                    "Battles", Integer.valueOf(battles),
                    "Victories", Integer.valueOf(victories)
            );
        }

        String pid = auth != null ? sessions.get(auth) : null;
        if (pid == null) {
            throw new IllegalArgumentException("Local login required");
        }
        JSONObject player = players.getJSONObject(pid);

        if ("GetPlayerCombinedInfo".equals(op)) {
            return obj("PlayFabId", pid, "InfoResultPayload", combined(player));
        }

        if ("GetUserInventory".equals(op)) {
            return obj(
                    "Inventory", player.getJSONArray("inventory"),
                    "VirtualCurrency", player.getJSONObject("currency"),
                    "VirtualCurrencyRechargeTimes", new JSONObject()
            );
        }

        if ("GetUserData".equals(op) || "GetUserReadOnlyData".equals(op)) {
            JSONObject src = op.contains("ReadOnly")
                    ? player.getJSONObject("readonly")
                    : player.getJSONObject("data");
            return obj(
                    "Data", filter(src, req.optJSONArray("Keys")),
                    "DataVersion", Integer.valueOf(player.optInt("version"))
            );
        }

        if ("GetUserPublisherData".equals(op) || "GetUserPublisherReadOnlyData".equals(op)) {
            return obj("Data", new JSONObject(), "DataVersion", Integer.valueOf(0));
        }

        if ("UpdateUserData".equals(op)) {
            JSONObject pData = player.getJSONObject("data");
            JSONObject updates = req.optJSONObject("Data");
            if (updates != null) {
                Iterator<String> uit = updates.keys();
                while (uit.hasNext()) {
                    String k = uit.next();
                    String val = updates.getString(k);
                    pData.put(k, record(val));
                    if ("Experiences".equals(k)) {
                        try {
                            upsertStatistic(player.getJSONArray("statistics"), "Experiences", Integer.parseInt(val));
                            syncPlayerRankAndStats(player, "UpdateUserData");
                        } catch (NumberFormatException ignored) {
                        }
                    }
                }
            }
            JSONArray removals = req.optJSONArray("KeysToRemove");
            if (removals != null) {
                for (int i = 0; i < removals.length(); i++) {
                    pData.remove(removals.getString(i));
                }
            }
            player.put("version", player.optInt("version") + 1);
            save();
            return obj("DataVersion", Integer.valueOf(player.getInt("version")));
        }

        if ("GetPlayerProfile".equals(op)) {
            return obj("PlayerProfile", profile(player));
        }

        if ("GetAccountInfo".equals(op)) {
            return obj("AccountInfo", combined(player).getJSONObject("AccountInfo"));
        }

        if ("GetPhotonAuthenticationToken".equals(op)) {
            return obj("PhotonCustomAuthenticationToken", "local-only-" + pid);
        }

        if ("GetPlayerStatistics".equals(op)) {
            syncPlayerRankAndStats(player, "GetPlayerStatistics");
            return obj("Statistics", player.getJSONArray("statistics"));
        }

        if ("GetRankStatus".equals(op)) {
            int exp = getPlayerExp(player);
            int rank = syncPlayerRankAndStats(player, "GetRankStatus");
            return obj(
                    "PlayFabId", pid,
                    "Experiences", Integer.valueOf(exp),
                    "Rank", Integer.valueOf(rank),
                    "NextRankExp", Integer.valueOf(nextRankThreshold(rank)),
                    "Statistics", player.getJSONArray("statistics"),
                    "RankHistory", player.optJSONArray("rankHistory") != null ? player.optJSONArray("rankHistory") : new JSONArray()
            );
        }

        if ("UpdatePlayerStatistics".equals(op)) {
            JSONArray incoming = req.optJSONArray("Statistics");
            if (incoming != null) {
                JSONArray stats = player.getJSONArray("statistics");
                for (int i = 0; i < incoming.length(); i++) {
                    JSONObject st = incoming.getJSONObject(i);
                    String name = st.optString("StatisticName", "");
                    int val = st.optInt("Value", 0);
                    if (!name.isEmpty()) {
                        upsertStatistic(stats, name, val);
                        if ("Experiences".equals(name)) {
                            player.getJSONObject("data").put("Experiences", record(Integer.toString(val)));
                            syncPlayerRankAndStats(player, "UpdatePlayerStatistics");
                        }
                    }
                }
                player.put("version", player.optInt("version") + 1);
                save();
            }
            return new JSONObject();
        }

        if ("GetFriendsList".equals(op)) {
            return obj("Friends", new JSONArray());
        }

        if (op.startsWith("GetLeaderboard") || op.startsWith("GetFriendLeaderboard")) {
            return obj("Leaderboard", new JSONArray(), "Version", Integer.valueOf(0));
        }

        if ("UpdateUserTitleDisplayName".equals(op)) {
            String name = req.getString("DisplayName");
            if (name.trim().length() == 0 || name.length() > 25) {
                throw new IllegalArgumentException("Invalid name");
            }
            player.put("name", name);
            save();
            return obj("DisplayName", name);
        }

        if ("PurchaseItem".equals(op)) {
            String itemId = req.getString("ItemId");
            String vc = req.optString("VirtualCurrency", "SF");
            JSONObject catItem = find(catalog, "ItemId", itemId);
            if (catItem == null) {
                throw new IllegalArgumentException("Item not found: " + itemId);
            }
            int price = req.optInt("Price", -1);
            if (catItem.has("VirtualCurrencyPrices")) {
                JSONObject prices = catItem.getJSONObject("VirtualCurrencyPrices");
                if (prices.has(vc)) {
                    price = prices.getInt(vc);
                }
            }
            if (price < 0) {
                price = 0;
            }
            JSONObject currency = player.getJSONObject("currency");
            int balance = currency.optInt(vc, 0);
            if (balance < price) {
                throw new IllegalArgumentException("InsufficientFunds");
            }
            currency.put(vc, balance - price);

            String itemClass = catItem.optString("ItemClass", "Item");
            String catVer = catItem.optString("CatalogVersion", "Development");
            JSONObject newItem = createInventoryItem(itemId, itemClass, catVer, null, -1, vc, price);
            player.getJSONArray("inventory").put(newItem);
            player.put("version", player.optInt("version") + 1);
            save();

            JSONArray bought = new JSONArray();
            bought.put(newItem);
            return obj("Items", bought);
        }

        if ("AddUserVirtualCurrency".equals(op)) {
            String vc = req.getString("VirtualCurrency");
            int amount = req.getInt("Amount");
            JSONObject currency = player.getJSONObject("currency");
            int next = Math.max(0, currency.optInt(vc, 0) + amount);
            currency.put(vc, next);
            save();
            return obj(
                    "PlayFabId", pid,
                    "VirtualCurrency", vc,
                    "BalanceChange", Integer.valueOf(amount),
                    "Balance", Integer.valueOf(next)
            );
        }

        if ("SubtractUserVirtualCurrency".equals(op)) {
            String vc = req.getString("VirtualCurrency");
            int amount = req.getInt("Amount");
            JSONObject currency = player.getJSONObject("currency");
            int cur = currency.optInt(vc, 0);
            if (cur < amount) {
                throw new IllegalArgumentException("InsufficientFunds");
            }
            int next = cur - amount;
            currency.put(vc, next);
            save();
            return obj(
                    "PlayFabId", pid,
                    "VirtualCurrency", vc,
                    "BalanceChange", Integer.valueOf(-amount),
                    "Balance", Integer.valueOf(next)
            );
        }

        if ("ConsumeItem".equals(op)) {
            String instId = req.getString("ItemInstanceId");
            int count = req.optInt("ConsumeCount", 1);
            JSONArray inv = player.getJSONArray("inventory");
            int remaining = 0;
            for (int i = 0; i < inv.length(); i++) {
                JSONObject it = inv.getJSONObject(i);
                if (instId.equals(it.optString("ItemInstanceId"))) {
                    if (it.has("RemainingUses")) {
                        remaining = Math.max(0, it.getInt("RemainingUses") - count);
                        it.put("RemainingUses", remaining);
                        if (remaining <= 0) {
                            inv.remove(i);
                        }
                    }
                    break;
                }
            }
            save();
            return obj("ItemInstanceId", instId, "RemainingUses", Integer.valueOf(remaining));
        }

        if ("WritePlayerEvent".equals(op)
                || "WriteTitleEvent".equals(op)
                || "WriteCharacterEvent".equals(op)
                || "ReportDeviceInfo".equals(op)
                || "AttributeInstall".equals(op)
                || "ReportAdActivity".equals(op)) {
            return new JSONObject();
        }

        if ("RewardAdActivity".equals(op)) {
            return obj("RewardResults", new JSONObject());
        }

        if ("ExecuteCloudScript".equals(op)) {
            String fn = req.getString("FunctionName");
            JSONObject params = req.optJSONObject("FunctionParameter");
            if (params == null) {
                params = new JSONObject();
            }
            Object fnResult = handleCloudScript(fn, params, player);
            return obj(
                    "FunctionName", fn,
                    "FunctionResult", fnResult,
                    "Revision", Integer.valueOf(1),
                    "Logs", new JSONArray()
            );
        }

        Log.w(TAG, "Unhandled PlayFab endpoint, returning empty OK: " + path);
        return new JSONObject();
    }

    private static Object handleCloudScript(String fn, JSONObject params, JSONObject player) throws Exception {
        if ("CheckGameEnterAllowed".equals(fn)) {
            return obj("allowLogin", Boolean.TRUE);
        }
        if ("GetServerTimestamp".equals(fn)) {
            return Long.valueOf(System.currentTimeMillis() / 1000L);
        }
        if ("UpdateLastActivity".equals(fn)) {
            return obj("success", Boolean.TRUE);
        }
        if ("GetCurrentStarterOffer".equals(fn)) {
            return new JSONObject();
        }
        if ("GetStarterOfferState".equals(fn)) {
            return obj("active", Boolean.FALSE, "offerName", "", "timeRemained", Integer.valueOf(0));
        }
        if ("TriggerAdsOfferUpdated".equals(fn)) {
            return obj("success", Boolean.TRUE);
        }

        JSONArray inv = player.getJSONArray("inventory");

        if ("ChangePlayerShip".equals(fn) || "ChangePlayerShipItem".equals(fn)) {
            JSONObject ship = find(inv, "ItemInstanceId", params.getString("shipInstanceId"));
            if (ship == null || !"Ship".equals(ship.optString("ItemClass"))) {
                throw new IllegalArgumentException("Ship not owned");
            }
            if ("ChangePlayerShip".equals(fn)) {
                player.getJSONObject("data").put("CurrentShip", record(ship.getString("ItemInstanceId")));
            } else {
                JSONObject item = find(inv, "ItemInstanceId", params.getString("itemInstanceId"));
                int slot = params.getInt("slot");
                JSONObject shipDef = find(collection.getJSONArray("ships"), "resourceName", ship.getString("ItemId"));
                JSONObject hp = shipDef == null ? null
                        : find(shipDef.getJSONArray("hardpoints"), "index", Integer.toString(slot));
                JSONObject subDef = item == null ? null
                        : find(collection.getJSONArray("subsystems"), "resourceName", item.getString("ItemId"));
                if (item == null || !"Item".equals(item.optString("ItemClass"))
                        || hp == null || subDef == null) {
                    throw new IllegalArgumentException("Equipment does not match slot");
                }
                String shipInstId = ship.getString("ItemInstanceId");
                String slotStr = Integer.toString(slot);
                for (int i = 0; i < inv.length(); i++) {
                    JSONObject cd = inv.getJSONObject(i).optJSONObject("CustomData");
                    if (cd != null
                            && shipInstId.equals(cd.optString("EquippedInstanceId"))
                            && slotStr.equals(cd.optString("EquippedSlot"))) {
                        cd.remove("EquippedInstanceId");
                        cd.remove("EquippedSlot");
                    }
                }
                JSONObject itemCd = item.optJSONObject("CustomData");
                if (itemCd == null) {
                    itemCd = new JSONObject();
                    item.put("CustomData", itemCd);
                }
                itemCd.put("EquippedInstanceId", shipInstId);
                itemCd.put("EquippedSlot", slotStr);
            }
            player.put("version", player.optInt("version") + 1);
            save();
            return obj("success", Boolean.TRUE);
        }

        if ("BuyShipUpdated".equals(fn)) {
            String shipId = params.getString("shipId");
            String vc = params.optString("requestedVcType", "SF");
            if (vc.isEmpty()) {
                vc = "SF";
            }
            JSONObject catItem = find(catalog, "ItemId", shipId);
            int price = 0;
            if (catItem != null && catItem.has("VirtualCurrencyPrices")) {
                JSONObject prices = catItem.getJSONObject("VirtualCurrencyPrices");
                if (prices.has(vc)) {
                    price = prices.getInt(vc);
                } else if (prices.has("SF")) {
                    vc = "SF";
                    price = prices.getInt("SF");
                } else if (prices.has("HD")) {
                    vc = "HD";
                    price = prices.getInt("HD");
                }
            }
            JSONObject currency = player.getJSONObject("currency");
            int balance = currency.optInt(vc, 0);
            if (balance < price) {
                throw new IllegalArgumentException("InsufficientFunds");
            }
            currency.put(vc, balance - price);

            JSONObject shipItem = createInventoryItem(shipId, "Ship", "Development", null, -1, vc, price);
            String shipInstId = shipItem.getString("ItemInstanceId");
            inv.put(shipItem);

            JSONObject shipDef = find(collection.getJSONArray("ships"), "resourceName", shipId);
            if (shipDef != null && shipDef.has("hardpoints")) {
                JSONArray hps = shipDef.getJSONArray("hardpoints");
                for (int i = 0; i < hps.length(); i++) {
                    JSONObject hp = hps.getJSONObject(i);
                    String defItem = hp.optString("defaultItem", "");
                    int slotIdx = hp.optInt("index", i);
                    if (!defItem.isEmpty()) {
                        inv.put(createInventoryItem(defItem, "Item", "Development", shipInstId, slotIdx, null, 0));
                    }
                }
            }

            player.put("version", player.optInt("version") + 1);
            save();
            return obj(
                    "success", Boolean.TRUE,
                    "shipId", shipId,
                    "shipInstanceId", shipInstId,
                    "virtualCurrency", vc,
                    "price", Integer.valueOf(price),
                    "balance", Integer.valueOf(currency.getInt(vc))
            );
        }

        if ("SellItemUpdated".equals(fn)) {
            String soldInstId = params.getString("soldItemInstanceId");
            int foundIdx = -1;
            JSONObject soldItem = null;
            for (int i = 0; i < inv.length(); i++) {
                JSONObject it = inv.getJSONObject(i);
                if (soldInstId.equals(it.optString("ItemInstanceId"))) {
                    foundIdx = i;
                    soldItem = it;
                    break;
                }
            }
            if (soldItem == null) {
                throw new IllegalArgumentException("Item not owned");
            }
            String itemId = soldItem.getString("ItemId");
            JSONObject catItem = find(catalog, "ItemId", itemId);
            String vc = "SF";
            int refund = 0;
            if (catItem != null && catItem.has("VirtualCurrencyPrices")) {
                JSONObject prices = catItem.getJSONObject("VirtualCurrencyPrices");
                if (prices.has("SF")) {
                    vc = "SF";
                    refund = prices.getInt("SF") / 2;
                } else if (prices.has("HD")) {
                    vc = "HD";
                    refund = prices.getInt("HD") / 2;
                }
            }
            inv.remove(foundIdx);
            if ("Ship".equals(soldItem.optString("ItemClass"))) {
                for (int i = 0; i < inv.length(); i++) {
                    JSONObject cd = inv.getJSONObject(i).optJSONObject("CustomData");
                    if (cd != null && soldInstId.equals(cd.optString("EquippedInstanceId"))) {
                        cd.remove("EquippedInstanceId");
                        cd.remove("EquippedSlot");
                    }
                }
            }
            JSONObject currency = player.getJSONObject("currency");
            int next = currency.optInt(vc, 0) + refund;
            currency.put(vc, next);
            player.put("version", player.optInt("version") + 1);
            save();
            return obj(
                    "success", Boolean.TRUE,
                    "soldItemInstanceId", soldInstId,
                    "virtualCurrency", vc,
                    "refund", Integer.valueOf(refund),
                    "balance", Integer.valueOf(next)
            );
        }

        if ("UpgradeItemUpdated".equals(fn)) {
            String instId = params.optString("itemInstanceId", params.optString("ItemInstanceId"));
            String upgradeKey = params.optString("upgradeKey", "Upgrade_Damage");
            JSONObject item = find(inv, "ItemInstanceId", instId);
            if (item == null) {
                throw new IllegalArgumentException("Item not owned");
            }
            JSONObject cd = item.optJSONObject("CustomData");
            if (cd == null) {
                cd = new JSONObject();
                item.put("CustomData", cd);
            }
            int curLvl = 0;
            try {
                curLvl = Integer.parseInt(cd.optString(upgradeKey, "0"));
            } catch (NumberFormatException ignored) {
            }
            int nextLvl = Math.min(10, curLvl + 1);
            cd.put(upgradeKey, Integer.toString(nextLvl));
            player.put("version", player.optInt("version") + 1);
            save();
            return obj("success", Boolean.TRUE, "upgradeKey", upgradeKey, "level", Integer.valueOf(nextLvl));
        }

        if ("BuyCamoufalgeUpdated".equals(fn) || "BuyFlagUpdated".equals(fn)) {
            String itemId = "BuyCamoufalgeUpdated".equals(fn)
                    ? params.optString("camoufalgeId", params.optString("camouflageId"))
                    : params.optString("flagId");
            String vc = params.optString("requestedVcType", "HD");
            if (vc.isEmpty()) {
                vc = "HD";
            }
            JSONObject catItem = itemId.isEmpty() ? null : find(catalog, "ItemId", itemId);
            int price = 0;
            if (catItem != null && catItem.has("VirtualCurrencyPrices")) {
                JSONObject prices = catItem.getJSONObject("VirtualCurrencyPrices");
                if (prices.has(vc)) {
                    price = prices.getInt(vc);
                }
            }
            JSONObject currency = player.getJSONObject("currency");
            int bal = currency.optInt(vc, 0);
            if (bal < price) {
                throw new IllegalArgumentException("InsufficientFunds");
            }
            currency.put(vc, bal - price);
            if (!itemId.isEmpty()) {
                inv.put(createInventoryItem(itemId, "Item", "Development", null, -1, vc, price));
            }
            player.put("version", player.optInt("version") + 1);
            save();
            return obj("success", Boolean.TRUE);
        }

        Log.w(TAG, "Unhandled CloudScript function, returning empty OK: " + fn);
        return obj("success", Boolean.TRUE);
    }

    private static JSONObject createInventoryItem(
            String itemId, String itemClass, String catalogVersion,
            String equippedShipInstId, int equippedSlot,
            String unitCurrency, int unitPrice) throws Exception {
        String prefix = "Ship".equals(itemClass) ? "local-ship-" : "local-item-";
        String instId = prefix + UUID.randomUUID().toString().replace("-", "").substring(0, 16);
        JSONObject item = new JSONObject();
        item.put("ItemId", itemId);
        item.put("ItemInstanceId", instId);
        item.put("ItemClass", itemClass);
        item.put("CatalogVersion", catalogVersion);
        item.put("PurchaseDate", now());
        if (unitCurrency != null) {
            item.put("UnitCurrency", unitCurrency);
            item.put("UnitPrice", unitPrice);
        }
        JSONObject cd = new JSONObject();
        cd.put("Level", "0");
        if ("Item".equals(itemClass)) {
            cd.put("Upgrade_Damage", "0");
            cd.put("Upgrade_Range", "0");
            cd.put("Upgrade_ReloadTime", "0");
            if (equippedShipInstId != null && equippedSlot >= 0) {
                cd.put("EquippedInstanceId", equippedShipInstId);
                cd.put("EquippedSlot", Integer.toString(equippedSlot));
            }
        }
        item.put("CustomData", cd);
        return item;
    }

    private static JSONObject combined(JSONObject player) throws Exception {
        return obj(
                "AccountInfo", obj(
                        "PlayFabId", player.getString("id"),
                        "Created", player.getString("created"),
                        "TitleInfo", obj(
                                "DisplayName", player.getString("name"),
                                "Created", player.getString("created"),
                                "Origination", "CustomId"
                        )
                ),
                "PlayerProfile", profile(player),
                "TitleData", title,
                "UserData", player.getJSONObject("data"),
                "UserReadOnlyData", player.getJSONObject("readonly"),
                "UserInventory", player.getJSONArray("inventory"),
                "UserVirtualCurrency", player.getJSONObject("currency"),
                "UserVirtualCurrencyRechargeTimes", new JSONObject(),
                "PlayerStatistics", player.getJSONArray("statistics"),
                "UserDataVersion", Integer.valueOf(player.optInt("version")),
                "UserReadOnlyDataVersion", Integer.valueOf(0)
        );
    }

    private static JSONObject profile(JSONObject player) throws Exception {
        return obj(
                "PlayerId", player.getString("id"),
                "DisplayName", player.getString("name"),
                "Created", player.getString("created")
        );
    }

    private static JSONObject record(String value) throws Exception {
        return obj(
                "Value", value,
                "Permission", "Private",
                "LastUpdated", now()
        );
    }

    private static JSONObject filter(JSONObject src, JSONArray keys) throws Exception {
        if (keys == null || keys.length() == 0) {
            return new JSONObject(src.toString());
        }
        JSONObject out = new JSONObject();
        for (int i = 0; i < keys.length(); i++) {
            String k = keys.getString(i);
            if (src.has(k)) {
                out.put(k, src.get(k));
            }
        }
        return out;
    }

    private static JSONObject find(JSONArray arr, String key, String value) throws Exception {
        if (arr == null || value == null) {
            return null;
        }
        for (int i = 0; i < arr.length(); i++) {
            JSONObject item = arr.getJSONObject(i);
            if (value.equals(item.optString(key))) {
                return item;
            }
        }
        return null;
    }

    private static void upsertStatistic(JSONArray stats, String name, int value) throws Exception {
        for (int i = 0; i < stats.length(); i++) {
            JSONObject st = stats.getJSONObject(i);
            if (name.equals(st.optString("StatisticName"))) {
                st.put("Value", value);
                return;
            }
        }
        JSONObject entry = new JSONObject();
        entry.put("StatisticName", name);
        entry.put("Value", value);
        entry.put("Version", 0);
        stats.put(entry);
    }

    private static void ensureCurrencies(JSONObject player) throws Exception {
        JSONObject cur = player.optJSONObject("currency");
        if (cur == null) {
            cur = new JSONObject();
            player.put("currency", cur);
        }
        String[] codes = new String[] { "SF", "HD", "RS", "DT", "PL", "UP" };
        for (String code : codes) {
            if (cur.optInt(code, 0) < 999999999) {
                cur.put(code, 999999999);
            }
        }
        JSONObject pData = player.optJSONObject("data");
        if (pData == null) {
            pData = new JSONObject();
            player.put("data", pData);
        }
        pData.put("HeroStatus", record("2"));
    }

    private static void ensureConsumables(JSONObject player) throws Exception {
        JSONArray inv = player.optJSONArray("inventory");
        if (inv == null) {
            inv = new JSONArray();
            player.put("inventory", inv);
        }
        String[] consIds = new String[] { "RepairKit", "MissileDecoy" };
        for (String cid : consIds) {
            JSONObject existing = find(inv, "ItemId", cid);
            if (existing == null) {
                JSONObject item = createInventoryItem(cid, "Consumable", "Development", null, -1, "SF", 0);
                item.put("RemainingUses", 999);
                inv.put(item);
            } else if (existing.optInt("RemainingUses", 0) < 999) {
                existing.put("RemainingUses", 999);
            }
        }
    }

    private static void maxItems(JSONArray inv) throws Exception {
        for (int i = 0; i < inv.length(); i++) {
            JSONObject item = inv.getJSONObject(i);
            if (!"Item".equals(item.optString("ItemClass"))) {
                continue;
            }
            JSONObject cd = item.optJSONObject("CustomData");
            if (cd == null) {
                cd = new JSONObject();
                item.put("CustomData", cd);
            }
            String[] stats = new String[] { "Damage", "Range", "ReloadTime" };
            for (String stat : stats) {
                String uKey = "Upgrade_" + stat;
                if (!cd.has(uKey)) {
                    cd.put(uKey, "0");
                }
            }
        }
    }

    private static int getStatValue(JSONArray stats, String name) {
        if (stats == null) return 0;
        for (int i = 0; i < stats.length(); i++) {
            JSONObject st = stats.optJSONObject(i);
            if (st != null && name.equals(st.optString("StatisticName", ""))) {
                return st.optInt("Value", 0);
            }
        }
        return 0;
    }

    private static int getPlayerExp(JSONObject player) {
        int exp = 0;
        JSONObject pData = player.optJSONObject("data");
        if (pData != null) {
            JSONObject expRec = pData.optJSONObject("Experiences");
            if (expRec != null) {
                try {
                    exp = Integer.parseInt(expRec.optString("Value", "0"));
                } catch (NumberFormatException ignored) {
                }
            }
        }
        int statExp = getStatValue(player.optJSONArray("statistics"), "Experiences");
        return Math.max(exp, statExp);
    }

    private static int computeRankForExp(int exp) {
        if (collection == null) return 1;
        JSONArray ranking = collection.optJSONArray("ranking");
        if (ranking == null || ranking.length() == 0) return 1;
        int rank = 1;
        for (int i = 0; i < ranking.length(); i++) {
            JSONObject entry = ranking.optJSONObject(i);
            if (entry != null && exp >= entry.optInt("value", 0)) {
                rank = i + 1;
            }
        }
        return rank;
    }

    private static int nextRankThreshold(int currentRank) {
        if (collection == null) return 0;
        JSONArray ranking = collection.optJSONArray("ranking");
        if (ranking == null || ranking.length() == 0) return 0;
        if (currentRank < ranking.length()) {
            JSONObject nextEntry = ranking.optJSONObject(currentRank);
            if (nextEntry != null) {
                return nextEntry.optInt("value", 0);
            }
        }
        JSONObject lastEntry = ranking.optJSONObject(ranking.length() - 1);
        return lastEntry != null ? lastEntry.optInt("value", 0) : 0;
    }

    private static int syncPlayerRankAndStats(JSONObject player, String source) throws Exception {
        JSONArray stats = player.optJSONArray("statistics");
        if (stats == null) {
            stats = new JSONArray();
            player.put("statistics", stats);
        }
        JSONObject pData = player.optJSONObject("data");
        if (pData == null) {
            pData = new JSONObject();
            player.put("data", pData);
        }

        int exp = getPlayerExp(player);
        int newRank = computeRankForExp(exp);
        int prevRank = getStatValue(stats, "Rank");
        if (prevRank <= 0) {
            JSONObject rankRec = pData.optJSONObject("Rank");
            if (rankRec != null) {
                try {
                    prevRank = Integer.parseInt(rankRec.optString("Value", "1"));
                } catch (NumberFormatException ignored) {
                    prevRank = 1;
                }
            } else {
                prevRank = 1;
            }
        }

        pData.put("Experiences", record(Integer.toString(exp)));
        pData.put("Rank", record(Integer.toString(newRank)));
        pData.put("Level", record(Integer.toString(newRank)));

        upsertStatistic(stats, "Experiences", exp);
        upsertStatistic(stats, "Rank", newRank);
        upsertStatistic(stats, "Level", newRank);
        if (getStatValue(stats, "Battles") == 0) {
            upsertStatistic(stats, "Battles", 0);
        }
        if (getStatValue(stats, "Victories") == 0) {
            upsertStatistic(stats, "Victories", 0);
        }

        if (newRank != prevRank && newRank > prevRank) {
            JSONArray history = player.optJSONArray("rankHistory");
            if (history == null) {
                history = new JSONArray();
                player.put("rankHistory", history);
            }
            JSONObject evt = obj(
                    "ts", now(),
                    "fromRank", Integer.valueOf(prevRank),
                    "toRank", Integer.valueOf(newRank),
                    "exp", Integer.valueOf(exp),
                    "battles", Integer.valueOf(getStatValue(stats, "Battles")),
                    "victories", Integer.valueOf(getStatValue(stats, "Victories")),
                    "source", source
            );
            history.put(evt);
            Log.i(TAG, "RANK UP (" + source + "): " + prevRank + " -> " + newRank + " (EXP=" + exp + ")");
            appendRankLog(player.optString("id", "unknown"), prevRank, newRank, exp, source);
        }
        return newRank;
    }

    private static void appendRankLog(String pid, int fromRank, int toRank, int exp, String source) {
        if (root == null) return;
        try {
            File logFile = new File(root, "rank-history.log");
            String line = now() + " pid=" + pid + " rank=" + fromRank + "->" + toRank
                    + " exp=" + exp + " source=" + source + "\n";
            FileOutputStream fos = new FileOutputStream(logFile, true);
            try {
                fos.write(line.getBytes("UTF-8"));
            } finally {
                fos.close();
            }
        } catch (Exception ignored) {
        }
    }

    private static void save() throws Exception {
        write(new File(root, "players.json"), players.toString());
    }

    private static void write(File target, String content) throws Exception {
        File tmp = new File(target.getPath() + ".tmp");
        FileOutputStream fos = new FileOutputStream(tmp);
        try {
            fos.write(content.getBytes("UTF-8"));
        } finally {
            fos.close();
        }
        if (!tmp.renameTo(target)) {
            throw new IOException("Cannot save " + target);
        }
    }

    private static JSONObject asset(Context context, String name) throws Exception {
        AssetManager am = context.getAssets();
        InputStream in = am.open("offline/" + name);
        try {
            return new JSONObject(new String(bytes(in), "UTF-8"));
        } finally {
            in.close();
        }
    }

    private static byte[] bytes(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) != -1) {
            out.write(buf, 0, n);
        }
        return out.toByteArray();
    }

    private static String line(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        int b;
        while ((b = in.read()) != -1) {
            if (b == '\n') {
                break;
            }
            if (b != '\r') {
                out.write(b);
            }
        }
        if (b == -1 && out.size() == 0) {
            throw new EOFException("Header too long");
        }
        return new String(out.toByteArray(), "UTF-8");
    }

    private static String now() {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", Locale.US);
        sdf.setTimeZone(TimeZone.getTimeZone("UTC"));
        return sdf.format(new Date());
    }

    private static JSONObject obj(Object... kv) throws Exception {
        JSONObject o = new JSONObject();
        for (int i = 0; i < kv.length; i += 2) {
            o.put((String) kv[i], kv[i + 1]);
        }
        return o;
    }
}
