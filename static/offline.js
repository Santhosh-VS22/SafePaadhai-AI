// SafePaadhai AI — offline mode (shared by full-stack and standalone builds;
// the standalone file inlines this exact code).
// What it does, honestly:
//  - Registers the service worker so the app opens without a network.
//  - Shows an online/offline pill with the time data was last saved.
//    Offline data is last-saved demo data — never presented as live.
//  - Persists persona/zone/scenario state on-device and restores it.
//  - Queues SOS/report submissions made offline in localStorage and
//    syncs them when the connection returns (full-stack build). In the
//    standalone build there is no backend, so items stay clearly
//    labelled "saved on this device" — never claimed as sent.
//  - Offers an Install button only when the browser allows installing.
(function () {
  "use strict";
  var QUEUE_KEY = "safepaadhai_offline_queue_v1";
  var STATE_KEY = "safepaadhai_offline_state_v1";
  var opts = { standalone: false, getState: null, applyState: null,
               syncItem: null, onSynced: null };
  var deferredInstall = null;
  var syncing = false;

  function readJSON(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) { return fallback; }
  }
  function writeJSON(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* storage full/blocked */ }
  }
  function fmtTime(ts) {
    if (!ts) return "earlier";
    return new Date(ts).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }

  // ---- submission queue ----
  function getQueue() { return readJSON(QUEUE_KEY, []); }
  function setQueue(q) { writeJSON(QUEUE_KEY, q); renderStatus(); }
  function enqueue(type, payload) {
    var item = {
      id: "q" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7),
      type: type, payload: payload, queued_at: Date.now(), attempts: 0,
    };
    var q = getQueue();
    var dupe = q.find(function (x) {
      return x.type === type && JSON.stringify(x.payload) === JSON.stringify(payload);
    });
    if (dupe) { renderStatus(); return dupe; }
    q.push(item); setQueue(q);
    return item;
  }
  function queueLabel(item) {
    var what = item.type === "sos" ? "🆘 SOS" : "📣 Hazard report";
    var where = item.payload.zone_id || item.payload.zone || "";
    return what + (where ? " (" + where + ")" : "") + " · " + fmtTime(item.queued_at);
  }
  async function syncQueue() {
    if (syncing || opts.standalone || !opts.syncItem || !navigator.onLine) return;
    var q = getQueue();
    if (!q.length) return;
    syncing = true;
    var remaining = [];
    var synced = 0;
    for (var i = 0; i < q.length; i++) {
      try {
        await opts.syncItem(q[i]);   // resolves only when the API confirms
        synced++;
      } catch (e) {
        q[i].attempts = (q[i].attempts || 0) + 1;
        remaining.push(q[i]);        // keep for the next reconnect/retry
      }
    }
    syncing = false;
    setQueue(remaining);
    if (synced && opts.onSynced) opts.onSynced(synced, remaining.length);
  }

  // ---- last-saved state ----
  function saveState() {
    if (!opts.getState) return;
    try {
      var state = opts.getState() || {};
      state.saved_at = Date.now();
      writeJSON(STATE_KEY, state);
    } catch (e) { /* ignore */ }
    renderStatus();
  }
  function loadState() { return readJSON(STATE_KEY, null); }
  function lastSavedAt() {
    var s = loadState();
    return s && s.saved_at ? s.saved_at : null;
  }

  // ---- status pill + queue list + install button ----
  function ensureBar() {
    var bar = document.getElementById("offlineBar");
    if (bar) return bar;
    bar = document.createElement("div");
    bar.id = "offlineBar";
    bar.setAttribute("role", "status");
    bar.style.cssText = "margin:10px 14px 0;padding:10px 14px;border-radius:12px;" +
      "border:1px solid #1e4a6b;background:#0a243d;color:#bfe9ff;font-size:13.5px;line-height:1.5";
    var header = document.querySelector("header");
    if (header && header.parentNode) header.parentNode.insertBefore(bar, header.nextSibling);
    else document.body.insertBefore(bar, document.body.firstChild);
    return bar;
  }
  function renderStatus() {
    if (typeof document === "undefined" || !document.body) return;
    var bar = ensureBar();
    var q = getQueue();
    var html;
    if (navigator.onLine) {
      html = "🟢 <b>Online</b> — this app is saved on your device and will keep working if the network drops during the flood.";
    } else {
      html = "🔴 <b>You are offline</b> — showing last saved data from <b>" + fmtTime(lastSavedAt()) +
        "</b> (demo data, not live). Verdicts, Leave-Now countdown and the what-if simulator still work on-device. " +
        "Map tiles you have not viewed may be unavailable — the location list still works.";
    }
    if (q.length) {
      html += "<br>📥 <b>" + q.length + " item(s) queued</b> — " +
        (opts.standalone
          ? "saved on this device only (this demo has no backend, so nothing has been sent):"
          : "will sync automatically when you are back online. Nothing is marked sent until the server confirms:") +
        "<br>" + q.map(function (item) { return "• " + queueLabel(item); }).join("<br>");
    }
    if (deferredInstall) {
      html += ' <button id="installBtn" type="button" style="margin-left:8px">📲 Install app</button>';
    }
    bar.innerHTML = html;
    var btn = document.getElementById("installBtn");
    if (btn) btn.addEventListener("click", async function () {
      if (!deferredInstall) return;
      deferredInstall.prompt();
      try { await deferredInstall.userChoice; } catch (e) { /* dismissed */ }
      deferredInstall = null;
      renderStatus();
    });
  }

  function registerServiceWorker() {
    if (!("serviceWorker" in navigator)) return;
    if (location.protocol !== "https:" && location.hostname !== "localhost" &&
        location.hostname !== "127.0.0.1") return;  // file:// etc: app still works inline
    navigator.serviceWorker.register("sw.js").catch(function () {
      /* Offline cache unavailable (e.g. opened as a single file).
         The standalone build still runs fully on-device. */
    });
  }

  function init(options) {
    Object.assign(opts, options || {});
    registerServiceWorker();
    renderStatus();
    window.addEventListener("online", function () { renderStatus(); syncQueue(); });
    window.addEventListener("offline", function () { saveState(); renderStatus(); });
    window.addEventListener("beforeinstallprompt", function (e) {
      e.preventDefault();
      deferredInstall = e;
      renderStatus();
    });
    window.addEventListener("appinstalled", function () {
      deferredInstall = null; renderStatus();
    });
    if (navigator.onLine) syncQueue();  // flush anything queued last session
  }

  window.SafeOffline = {
    init: init, enqueue: enqueue, getQueue: getQueue, syncQueue: syncQueue,
    saveState: saveState, loadState: loadState, renderStatus: renderStatus,
    isOnline: function () { return navigator.onLine; },
    _keys: { queue: QUEUE_KEY, state: STATE_KEY },
  };
})();
