const state = {
  db: null,
  system: null,
  activeTab: "monitor",
  editingVideoId: null,
};

const TAB_TITLES = {
  monitor: ["Canlı İzleme & Operasyon Merkezi", "Gerçek zamanlı işlem akışı • Canlı Minecraft gözü • Harita algılama • Sunucu plugin zekası"],
  habitat: ["Yaşam Alanı, Shader & 27×27 Radar", "QLineSoft & MakeUp Shader • Kod Kilitli QLineBotLauncher • 27×27 Harita Radarı • 7/24 Otopilot"],
  overview: ["Genel Bakış & 5×3 Kanal Matrisi", "QLineMC için TikTok, Instagram Reels ve YouTube Shorts 15 kanallı AI içerik komuta merkezi"],
  channels: ["15 Kanal Yönetimi", "Tüm kanalların kullanıcı adları, URL, e-posta, kasa referansı, biyografi ve canlı metrikleri"],
  studio: ["AI Video Stüdyosu", "Gemini ile senaryo oluşturun, resmi QLINE logonuz ve 3.8 TTS ile 9:16 MP4 render alın"],
  eye: ["Canlı Göz, RCON Kamera & AI Yönetmen", "Gerçek Minecraft (PrismLauncher + Shaders) penceresini görün, RCON ile kamerayı yönetin, AI ile saniye saniye kurgulayın"],
  calendar: ["İçerik Takvimi & Dağıtım", "15 kanala atanan senaryolar, render çıktıları ve paylaşım durumları"],
  competitor: ["Viral Strateji & Kanca Kütüphanesi", "Yüksek izlenmeli Minecraft Shorts/Reels formatları, tempo kuralları ve QLineMC kanca şablonları"],
  infra: ["Altyapı, Repolar & Sub-Skill", "Yerel video üretim motoru, klonlanan açık kaynak repolar ve QLineMC özel becerisi"],
};

function fmtNum(n) {
  return new Intl.NumberFormat("tr-TR").format(Number(n || 0));
}

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
}

async function copyText(txt, label = "Kopyalandı") {
  try {
    await navigator.clipboard.writeText(txt);
    toast(`✓ ${label}`);
  } catch {
    toast("Kopyalama başarısız");
  }
}

function platformBadge(p) {
  if (p === "TikTok") return `<span class="badge badge-tt">TikTok</span>`;
  if (p === "Instagram") return `<span class="badge badge-ig">Instagram</span>`;
  return `<span class="badge badge-yt">YouTube</span>`;
}

function statusBadge(st) {
  if (st === "Aktif" || st === "Yayınlandı" || st === "Render Hazır") {
    return `<span class="badge badge-emerald">${escapeHtml(st)}</span>`;
  }
  if (st === "Hazır" || st === "Planlandı" || st === "Senaryo Hazır") {
    return `<span class="badge badge-gold">${escapeHtml(st)}</span>`;
  }
  return `<span class="badge badge-muted">${escapeHtml(st)}</span>`;
}

function switchTab(tab) {
  state.activeTab = tab;
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tab}`));
  const [title, sub] = TAB_TITLES[tab] || ["QLineMC Social Hub", ""];
  document.getElementById("pageTitle").textContent = title;
  document.getElementById("pageSubtitle").textContent = sub;
  if (tab === "eye" && !window.__eyeLoadedOnce) {
    window.__eyeLoadedOnce = true;
    loadEyeStatus();
  }
}

async function loadState() {
  const res = await fetch("/api/state");
  if (res.status === 401) {
    window.location.href = "/login";
    return;
  }
  const data = await res.json();
  state.db = data.db;
  state.system = data.system;
  renderAll();
  renderMonitorLatestVideo();
  if (state.activeTab === "eye") loadEyeStatus();
  loadHabitatStatus();
  loadAutopilotStatus();
  loadMapAdapter();
  loadPluginIntel();
  loadSocialApis();
  loadAutoDiscoverMc(true);
}

let countdownSec = null;
function fmtCountdown(sec) {
  if (sec === null || sec === undefined || Number.isNaN(sec)) return "--:--:--";
  const s = Math.max(0, Math.floor(sec));
  const h = String(Math.floor(s / 3600)).padStart(2, "0");
  const m = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  const r = String(s % 60).padStart(2, "0");
  return `${h}:${m}:${r}`;
}

async function loadAutopilotStatus() {
  try {
    const res = await fetch("/api/autopilot");
    const ap = await res.json();
    const hrsStr = (ap.scheduleHours || [12, 17, 21]).join(", ");
    if (document.getElementById("apHours")) document.getElementById("apHours").value = hrsStr;
    if (document.getElementById("apWebhook")) document.getElementById("apWebhook").value = ap.discordWebhookUrl || "";
    if (document.getElementById("apEnabled")) document.getElementById("apEnabled").checked = Boolean(ap.enabled);
    const badge = document.getElementById("apBadge");
    if (badge) badge.textContent = ap.enabled ? "OTOPİLOT AKTİF" : "DURAKLATILDI";

    // Master Switch Hero & Live Countdown Timer
    const hero = document.getElementById("masterHeroBox");
    const mBtn = document.getElementById("btnMasterToggle");
    const mMode = document.getElementById("masterMode");
    const mHrs = document.getElementById("masterHours");
    const mPub = document.getElementById("masterAutoPub");
    const mMeta = document.getElementById("masterNextMeta");
    if (hero) hero.classList.toggle("paused", !ap.enabled);
    if (mBtn) {
      mBtn.className = `switch-big ${ap.enabled ? "on" : "off"}`;
      mBtn.dataset.enabled = ap.enabled ? "1" : "0";
      mBtn.textContent = ap.enabled ? "🟢 OTONOM SİSTEM AÇIK" : "⏸️ OTONOM SİSTEM KAPALI (AÇ)";
    }
    if (mMode && ap.productionMode) mMode.value = ap.productionMode;
    if (mHrs) mHrs.value = hrsStr;
    if (mPub) mPub.checked = ap.autoPublish !== false;
    countdownSec = ap.enabled ? (ap.timer?.secondsUntil ?? null) : null;
    const cdEl = document.getElementById("masterCountdown");
    if (cdEl) cdEl.textContent = ap.enabled ? fmtCountdown(countdownSec) : "DURAKLATILDI";
    if (mMeta) {
      mMeta.textContent = ap.enabled
        ? `Sıradaki: ${ap.timer?.nextSlotLabel || "-"} • Panel RAM: ${ap.panelRssMB || "?"} MB (Düşük Kaynak)`
        : `Açıldığında ${hrsStr} TR saatlerinde otomatik çalışır • Panel RAM: ${ap.panelRssMB || "?"} MB`;
    }

    const list = document.getElementById("apNotifList");
    const items = ap.notifications || [];
    if (list) {
      list.innerHTML = items.slice(0, 6).map((n) => `
        <div class="hook-item">
          <div><strong>${escapeHtml(n.title)}</strong><div class="muted">${escapeHtml(n.message)}</div></div>
          <span class="badge ${n.level === "error" ? "badge-yt" : n.level === "success" ? "badge-emerald" : "badge-gold"}">${escapeHtml((n.time || "").slice(11, 16))}</span>
        </div>
      `).join("") || `<p class="muted">Henüz bildirim yok.</p>`;
    }
  } catch {}
}

async function loadHabitatStatus() {
  try {
    const res = await fetch("/api/habitat/status");
    const d = await res.json();
    const l = d.launcher || {};
    const hw = l.hardware || {};
    const opt = d.optimization || {};
    document.getElementById("habitatKpis").innerHTML = `
      <div class="kpi"><div class="kpi-label">Sunucu / Makine</div><div class="kpi-val" style="font-size:19px">${escapeHtml(d.hostname || "VDS")}</div><div class="kpi-sub">${d.cpus || 0} CPU • ${escapeHtml(d.os || "")}</div></div>
      <div class="kpi"><div class="kpi-label">Bellek (RAM)</div><div class="kpi-val">${d.ramUsedGB} / ${d.ramTotalGB} GB</div><div class="kpi-sub">Kullanım: %${d.ramPct}</div></div>
      <div class="kpi"><div class="kpi-label">Ekran Kartı / VDS Modu</div><div class="kpi-val" style="font-size:16px">${hw.vds_gpu_less_detected ? "GPU'suz VDS" : "Yerel GPU"}</div><div class="kpi-sub">Mesa3D: ${hw.mesa_llvmpipe_ready ? "HAZIR" : "VDS Scriptle Kurulur"}</div></div>
      <div class="kpi"><div class="kpi-label">Özel Shader</div><div class="kpi-val" style="font-size:20px">${escapeHtml(l.shader_name || "QLineSoft v1.0")}</div><div class="kpi-sub">${l.shader_zip_ready ? "Paket Hazır & Kilitli" : "Derlenmeyi Bekliyor"}</div></div>
      <div class="kpi"><div class="kpi-label">Performans Motoru</div><div class="kpi-val" style="font-size:18px">${opt.gzipEnabled ? "Gzip + Cache" : "Standart"}</div><div class="kpi-sub">Önbellek İsabet: ${opt.cacheHits || 0} • Atomik IO</div></div>
    `;
    const shSel = document.getElementById("shaderSelect");
    const availSh = l.available_shaders || [];
    if (shSel && availSh.length) {
      shSel.innerHTML = availSh.map((s) => `<option value="${escapeHtml(s)}" ${s === l.shader_name ? "selected" : ""}>${escapeHtml(s)}</option>`).join("");
    }
    const shBadge = document.getElementById("activeShaderBadge");
    if (shBadge) shBadge.textContent = l.shader_name || "Shader Yok";
    document.getElementById("launcherStatus").textContent = l.runtime_state?.running
      ? `✓ Bağımsız QLineBotLauncher v2 Aktif (PID ${l.runtime_state.pid}) • ${l.runtime_state.server} • ${l.runtime_state.shader}`
      : `Bağımsız Launcher v2 Hazır (0 Prism • ${l.fabric_version || "1.21.4"} • Token #${l.token_fingerprint || "-"})`;
    const chipMc = document.getElementById("chipMc");
    if (chipMc) chipMc.textContent = l.runtime_state?.running ? `AÇIK (PID ${l.runtime_state.pid})` : "Beklemede";
    const monMcBadge = document.getElementById("monMcStateBadge");
    if (monMcBadge) monMcBadge.textContent = l.runtime_state?.running ? `MC AÇIK • ${l.shader_name || ""}` : `MC BEKLEMEDE • ${l.shader_name || ""}`;
    if (hw.vds_gpu_less_detected) {
      document.getElementById("lSoftGl").checked = true;
    }
  } catch {}
}

async function loadEyeStatus() {
  try {
    const res = await fetch("/api/eye/status");
    const data = await res.json();
    const cfg = data.config || {};
    document.getElementById("rconHost").value = cfg.host || "127.0.0.1";
    document.getElementById("rconPort").value = cfg.port || 25575;
    if (cfg.password) document.getElementById("rconPass").value = cfg.password;
    document.getElementById("rconCam").value = cfg.cameraAccount || "QLineCam";

    const sel = document.getElementById("mcWinSelect");
    const wins = data.windows || [];
    sel.innerHTML = wins.length
      ? wins.map((w) => `<option value="${escapeHtml(w.title)}">${escapeHtml(w.title)} (${w.width}×${w.height})</option>`).join("")
      : `<option value="">Minecraft penceresi açık değil (Masaüstü yakalanabilir)</option>`;

    const rawList = document.getElementById("rawClipsList");
    const clips = data.rawClips || [];
    rawList.innerHTML = clips.length
      ? clips
          .map(
            (c) => `<div class="hook-item">
              <div><strong>${escapeHtml(c.name)}</strong><div class="muted">${c.sizeMB} MB</div></div>
              <div style="display:flex;gap:8px">
                <button class="btn btn-primary btn-sm" data-direct-raw="${escapeHtml(c.name)}">👁️ İzle & Kurgula</button>
                <a class="btn btn-ghost btn-sm" href="${c.url}" target="_blank">▶</a>
              </div>
            </div>`
          )
          .join("")
      : `<p class="muted">Henüz ham klip yok. Yukarıdan Minecraft kaydı alın veya OBS/ReplayMod klibini <code>assets/raw_captures/</code> klasörüne atın.</p>`;

    document.querySelectorAll("[data-direct-raw]").forEach((btn) => {
      btn.addEventListener("click", () => directRawClip(btn.dataset.directRaw));
    });
  } catch {}
}

async function rconAction(action, extra = {}) {
  const st = document.getElementById("rconStatus");
  const badge = document.getElementById("rconBadge");
  st.textContent = `⏳ RCON komutu gönderiliyor (${action})...`;
  try {
    const res = await fetch("/api/eye/rcon", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        action,
        host: document.getElementById("rconHost").value.trim(),
        port: Number(document.getElementById("rconPort").value || 25575),
        password: document.getElementById("rconPass").value,
        cam: document.getElementById("rconCam").value.trim(),
        ...extra,
      }),
    });
    const data = await res.json();
    if (!res.ok || data.ok === false) throw new Error(data.error || "RCON hatası");
    badge.textContent = "RCON BAĞLI";
    st.textContent = `✓ Başarılı: ${data.list || (data.responses || []).join(" | ") || JSON.stringify(data)}`;
    toast("RCON komutu çalıştı!");
  } catch (err) {
    badge.textContent = "Bağlı Değil";
    st.textContent = `Hata: ${err.message}`;
  }
}

async function takeLiveSnapshot() {
  const st = document.getElementById("eyeStatus");
  const box = document.getElementById("eyeVisionBox");
  st.textContent = "👁️ Ekran görüntüsü alınıyor ve Gemini 4 Neon ile analiz ediliyor...";
  try {
    const res = await fetch("/api/eye/snapshot", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: document.getElementById("mcWinSelect").value, analyze: true }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Snapshot hatası");
    box.innerHTML = `
      ${data.snapshotUrl ? `<img src="${data.snapshotUrl}?t=${Date.now()}" style="width:100%;border-radius:10px;border:1px solid var(--border);margin-bottom:10px" />` : ""}
      <div style="white-space:pre-line;color:var(--text);font-size:13px;line-height:1.55">${escapeHtml(data.ai_vision || "Görüntü alındı.")}</div>
    `;
    st.textContent = "✓ Canlı göz görüntüsü alındı ve AI tarafından analiz edildi!";
  } catch (err) {
    st.textContent = `Hata: ${err.message}`;
  }
}

async function recordMinecraft(autoDirect) {
  const st = document.getElementById("eyeStatus");
  const dur = Number(document.getElementById("recDuration").value || 15);
  st.textContent = autoDirect
    ? `🔴 ${dur} sn Minecraft kaydı başladı → bitince AI Yönetmen videoyu izleyip kurgulayacak...`
    : `🔴 ${dur} sn ham Minecraft kaydı alınıyor...`;
  try {
    const res = await fetch("/api/eye/record", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: document.getElementById("mcWinSelect").value,
        duration: dur,
        autoDirect,
        gameMode: "TrapPvP",
        voice: document.getElementById("eyeVoice").value,
        hint: document.getElementById("eyeHint").value.trim(),
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Kayıt hatası");
    if (data.directed?.videoUrl) {
      st.textContent = `✓ Kayıt + AI Yönetmen kurgusu bitti! (${data.directed.fileName})`;
      toast("Canlı kayıt AI Yönetmen tarafından kurgulandı!");
      await loadState();
      switchTab("studio");
      showPreviewVideo(data.directed.videoUrl, `AI Yönetmen: ${data.directed.plan?.title || data.directed.fileName}`);
    } else {
      st.textContent = `✓ Ham klip kaydedildi: ${data.recording?.file_name} (${data.recording?.size_mb} MB)`;
      toast("Ham Minecraft klibi kaydedildi!");
      await loadEyeStatus();
    }
  } catch (err) {
    st.textContent = `Hata: ${err.message}`;
  }
}

async function directRawClip(rawFile) {
  const st = document.getElementById("eyeStatus");
  st.textContent = `👁️ AI Yönetmen '${rawFile}' klibini izliyor, en iyi anları kesip seslendiriyor (30-60 sn)...`;
  try {
    const res = await fetch("/api/eye/direct", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        rawFile,
        gameMode: "TrapPvP",
        voice: document.getElementById("eyeVoice").value,
        hint: document.getElementById("eyeHint").value.trim(),
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Kurgu hatası");
    st.textContent = `✓ AI Yönetmen kurgusu tamamlandı: ${data.fileName} — "${data.plan?.visual_summary || ""}"`;
    toast("AI Yönetmen videosu hazır!");
    await loadState();
    switchTab("studio");
    showPreviewVideo(data.videoUrl, `AI Yönetmen: ${data.plan?.title || data.fileName}`);
  } catch (err) {
    st.textContent = `Kurgu hatası: ${err.message}`;
  }
}

function renderAll() {
  if (!state.db) return;
  renderSidebarStatus();
  renderOverview();
  renderChannelFilters();
  renderChannels();
  renderCalendar();
  renderCompetitor();
  renderInfra();
}

function renderSidebarStatus() {
  const sys = state.system;
  document.getElementById("sidebarEnvStatus").innerHTML = `
    <div>Gemini API: <strong style="color:${sys.geminiApiKeySet ? "#10d98a" : "#facc15"}">${sys.geminiApiKeySet ? "BAĞLI" : "YOK"}</strong></div>
    <div>Render Çıktı: <strong>${sys.outputs.length} MP4</strong> • Repolar: <strong>${sys.repos.length}</strong></div>
  `;
}

function renderOverview() {
  const { channels, pillars, videos, serverInfo } = state.db;
  const activeCount = channels.filter((c) => c.status === "Aktif").length;
  const readyCount = channels.filter((c) => c.status === "Hazır").length;
  const totalFollowers = channels.reduce((s, c) => s + Number(c.metrics?.followers || 0), 0);
  const totalViews = channels.reduce((s, c) => s + Number(c.metrics?.views || 0), 0);
  const renderedCount = state.system.outputs.length;

  document.getElementById("kpiGrid").innerHTML = `
    <div class="kpi"><div class="kpi-label">Toplam Kanal Ağı</div><div class="kpi-val">${channels.length}</div><div class="kpi-sub">5 Konsept × 3 Platform</div></div>
    <div class="kpi"><div class="kpi-label">Aktif / Hazır Kanal</div><div class="kpi-val">${activeCount} / ${readyCount}</div><div class="kpi-sub">${channels.length - activeCount - readyCount} kurulum bekliyor</div></div>
    <div class="kpi"><div class="kpi-label">Toplam Takipçi</div><div class="kpi-val">${fmtNum(totalFollowers)}</div><div class="kpi-sub">15 kanal kümülatif</div></div>
    <div class="kpi"><div class="kpi-label">Toplam İzlenme</div><div class="kpi-val">${fmtNum(totalViews)}</div><div class="kpi-sub">TikTok + Reels + Shorts</div></div>
    <div class="kpi"><div class="kpi-label">İçerik Kuyruğu</div><div class="kpi-val">${videos.length}</div><div class="kpi-sub">${renderedCount} render edilmiş MP4</div></div>
  `;

  // 5x3 Matrix
  const platforms = ["TikTok", "Instagram", "YouTube"];
  let html = `<table class="matrix-table"><thead><tr><th>İçerik Konsepti (5)</th>${platforms.map((p) => `<th>${p}</th>`).join("")}</tr></thead><tbody>`;
  for (const pillar of pillars) {
    html += `<tr><td class="pillar-cell">
      <div class="pillar-title"><span class="pillar-dot" style="background:${pillar.color}"></span>${escapeHtml(pillar.name)}</div>
      <div class="pillar-desc">${escapeHtml(pillar.description)}</div>
    </td>`;
    for (const plat of platforms) {
      const ch = channels.find((c) => c.pillarId === pillar.id && c.platform === plat);
      if (ch) {
        html += `<td class="matrix-ch" data-edit-ch="${ch.id}">
          <div class="matrix-ch-top">
            <span class="handle">${escapeHtml(ch.handle)}</span>
            ${statusBadge(ch.status)}
          </div>
          <div class="matrix-ch-meta">
            <span>🕒 ${escapeHtml(ch.postingSchedule)}</span>
            <span>👁 ${fmtNum(ch.metrics?.views || 0)}</span>
          </div>
          <div class="matrix-ch-meta">
            <span>${ch.ownerEmail ? "✉ " + escapeHtml(ch.ownerEmail) : "✉ E-posta atanmadı"}</span>
            <span>${ch.apiConnected ? "🔗 API" : "Manuel"}</span>
          </div>
        </td>`;
      } else {
        html += `<td class="matrix-ch"><span class="muted">Kanal eklenmemiş</span></td>`;
      }
    }
    html += `</tr>`;
  }
  html += `</tbody></table>`;
  document.getElementById("matrixGrid").innerHTML = html;

  document.querySelectorAll("[data-edit-ch]").forEach((el) => {
    el.addEventListener("click", () => openChannelModal(el.dataset.editCh));
  });

  // Recent outputs
  const outputs = state.system.outputs;
  document.getElementById("recentOutputs").innerHTML = outputs.length
    ? outputs
        .slice(0, 5)
        .map(
          (o) => `<div class="hook-item">
            <div><strong>${escapeHtml(o.name)}</strong><div class="muted">${o.sizeMB} MB</div></div>
            <div style="display:flex;gap:8px">
              <button class="btn btn-ghost btn-sm" data-play-url="${o.url}">▶ İzle</button>
              <a class="btn btn-primary btn-sm" href="${o.url}" download>⬇</a>
            </div>
          </div>`
        )
        .join("")
    : `<p class="muted">Henüz render edilmiş MP4 yok. AI Video Stüdyosu sekmesinden ilk 9:16 videoyu hemen üretebilirsiniz.</p>`;

  document.querySelectorAll("[data-play-url]").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab("studio");
      showPreviewVideo(btn.dataset.playUrl, "Kayıtlı çıktı önizleniyor.");
    });
  });

  document.getElementById("serverIdentityBox").innerHTML = `
    <div class="ch-info-list" style="gap:9px;font-size:13px">
      <div><strong>Sunucu IP:</strong> <code>${escapeHtml(serverInfo.ip)}</code></div>
      <div><strong>Web Sitesi:</strong> ${escapeHtml(serverInfo.website)}</div>
      <div><strong>Sürümler:</strong> ${escapeHtml(serverInfo.versions)}</div>
      <div><strong>Oyun Modları:</strong> ${serverInfo.modes.map((m) => `<span class="badge badge-emerald" style="margin:2px">${escapeHtml(m)}</span>`).join("")}</div>
      <div class="muted" style="margin-top:4px">${escapeHtml(serverInfo.tagline)}</div>
    </div>
  `;
}

function renderChannelFilters() {
  const sel = document.getElementById("chFilterPillar");
  const cur = sel.value || "all";
  sel.innerHTML =
    `<option value="all">Tüm Konseptler (${state.db.pillars.length})</option>` +
    state.db.pillars.map((p) => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("");
  sel.value = cur;

  const mPillar = document.getElementById("mPillar");
  mPillar.innerHTML = state.db.pillars.map((p) => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("");
}

function renderChannels() {
  const q = document.getElementById("chSearch").value.trim().toLowerCase();
  const fp = document.getElementById("chFilterPlatform").value;
  const fpil = document.getElementById("chFilterPillar").value;
  const fst = document.getElementById("chFilterStatus").value;
  const pillarMap = Object.fromEntries(state.db.pillars.map((p) => [p.id, p]));

  const list = state.db.channels.filter((c) => {
    if (fp !== "all" && c.platform !== fp) return false;
    if (fpil !== "all" && c.pillarId !== fpil) return false;
    if (fst !== "all" && c.status !== fst) return false;
    if (q) {
      const hay = `${c.name} ${c.handle} ${c.ownerEmail} ${c.notes} ${c.bio}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  document.getElementById("channelCards").innerHTML = list
    .map((c) => {
      const pil = pillarMap[c.pillarId];
      return `<div class="ch-card">
        <div class="ch-card-head">
          <div>
            <div class="ch-name">${escapeHtml(c.name)}</div>
            <div class="ch-handle">${escapeHtml(c.handle)}</div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end">
            ${platformBadge(c.platform)}
            ${statusBadge(c.status)}
          </div>
        </div>

        <div class="ch-stats">
          <div><b>${fmtNum(c.metrics?.followers)}</b><span>Takipçi</span></div>
          <div><b>${fmtNum(c.metrics?.views)}</b><span>İzlenme</span></div>
          <div><b>${fmtNum(c.metrics?.likes)}</b><span>Beğeni</span></div>
          <div><b>${fmtNum(c.metrics?.videosPublished)}</b><span>Video</span></div>
        </div>

        <div class="ch-info-list">
          <div><strong>Konsept:</strong> ${escapeHtml(pil?.name || c.pillarId)}</div>
          <div><strong>E-Posta:</strong> ${escapeHtml(c.ownerEmail || "Henüz atanmadı")}</div>
          <div><strong>Kasa Ref:</strong> ${escapeHtml(c.credentialRef || "-")} • <strong>API:</strong> ${c.apiConnected ? "Bağlı" : "Manuel"}</div>
          <div><strong>Takvim:</strong> ${escapeHtml(c.postingSchedule)}</div>
          <div><strong>URL:</strong> <a href="${escapeHtml(c.url)}" target="_blank" style="color:#38bdf8">${escapeHtml(c.url)}</a></div>
        </div>

        <div class="bio-box">${escapeHtml(c.bio)}</div>

        <div class="ch-actions">
          <button class="btn btn-primary btn-sm" data-open-edit="${c.id}">✎ Düzenle</button>
          <button class="btn btn-ghost btn-sm" data-copy-bio="${c.id}">📋 Bio Kopyala</button>
          <button class="btn btn-ghost btn-sm" data-copy-tags="${c.id}"># Etiket</button>
        </div>
      </div>`;
    })
    .join("");

  document.querySelectorAll("[data-open-edit]").forEach((b) => {
    b.addEventListener("click", () => openChannelModal(b.dataset.openEdit));
  });
  document.querySelectorAll("[data-copy-bio]").forEach((b) => {
    b.addEventListener("click", () => {
      const ch = state.db.channels.find((x) => x.id === b.dataset.copyBio);
      if (ch) copyText(ch.bio, `${ch.handle} biyografisi kopyalandı`);
    });
  });
  document.querySelectorAll("[data-copy-tags]").forEach((b) => {
    b.addEventListener("click", () => {
      const ch = state.db.channels.find((x) => x.id === b.dataset.copyTags);
      if (ch) copyText((ch.hashtags || []).join(" "), `${ch.handle} etiketleri kopyalandı`);
    });
  });
}

function openChannelModal(id = null) {
  const modal = document.getElementById("channelModal");
  const delBtn = document.getElementById("btnDeleteChannel");
  if (id) {
    const ch = state.db.channels.find((c) => c.id === id);
    if (!ch) return;
    document.getElementById("modalTitle").textContent = `Kanalı Düzenle — ${ch.handle}`;
    document.getElementById("mId").value = ch.id;
    document.getElementById("mPlatform").value = ch.platform;
    document.getElementById("mPillar").value = ch.pillarId;
    document.getElementById("mName").value = ch.name;
    document.getElementById("mHandle").value = ch.handle;
    document.getElementById("mUrl").value = ch.url;
    document.getElementById("mStatus").value = ch.status;
    document.getElementById("mSchedule").value = ch.postingSchedule;
    document.getElementById("mEmail").value = ch.ownerEmail || "";
    document.getElementById("mCredRef").value = ch.credentialRef || "";
    document.getElementById("mFollowers").value = ch.metrics?.followers || 0;
    document.getElementById("mViews").value = ch.metrics?.views || 0;
    document.getElementById("mLikes").value = ch.metrics?.likes || 0;
    document.getElementById("mVideos").value = ch.metrics?.videosPublished || 0;
    document.getElementById("mBio").value = ch.bio || "";
    document.getElementById("mTags").value = (ch.hashtags || []).join(", ");
    document.getElementById("mNotes").value = ch.notes || "";
    document.getElementById("mApi").checked = Boolean(ch.apiConnected);
    delBtn.classList.remove("hidden");
  } else {
    document.getElementById("modalTitle").textContent = "Yeni Kanal Ekle";
    document.getElementById("mId").value = "";
    document.getElementById("mPlatform").value = "TikTok";
    document.getElementById("mPillar").value = state.db.pillars[0]?.id || "main";
    document.getElementById("mName").value = "QLineMC Yeni Kanal";
    document.getElementById("mHandle").value = "@qlinemc.yeni";
    document.getElementById("mUrl").value = "";
    document.getElementById("mStatus").value = "Kurulum Bekliyor";
    document.getElementById("mSchedule").value = "Her gün 19:00";
    document.getElementById("mEmail").value = "";
    document.getElementById("mCredRef").value = "";
    document.getElementById("mFollowers").value = 0;
    document.getElementById("mViews").value = 0;
    document.getElementById("mLikes").value = 0;
    document.getElementById("mVideos").value = 0;
    document.getElementById("mBio").value = "🎮 play.qlinemc.net";
    document.getElementById("mTags").value = "#minecraft, #qlinemc";
    document.getElementById("mNotes").value = "";
    document.getElementById("mApi").checked = false;
    delBtn.classList.add("hidden");
  }
  modal.classList.remove("hidden");
}

function closeChannelModal() {
  document.getElementById("channelModal").classList.add("hidden");
}

async function saveChannel() {
  const id = document.getElementById("mId").value;
  const payload = {
    platform: document.getElementById("mPlatform").value,
    pillarId: document.getElementById("mPillar").value,
    name: document.getElementById("mName").value.trim(),
    handle: document.getElementById("mHandle").value.trim(),
    url: document.getElementById("mUrl").value.trim(),
    status: document.getElementById("mStatus").value,
    postingSchedule: document.getElementById("mSchedule").value.trim(),
    ownerEmail: document.getElementById("mEmail").value.trim(),
    credentialRef: document.getElementById("mCredRef").value.trim(),
    bio: document.getElementById("mBio").value,
    hashtags: document.getElementById("mTags").value.split(",").map((s) => s.trim()).filter(Boolean),
    notes: document.getElementById("mNotes").value.trim(),
    apiConnected: document.getElementById("mApi").checked,
    metrics: {
      followers: Number(document.getElementById("mFollowers").value || 0),
      views: Number(document.getElementById("mViews").value || 0),
      likes: Number(document.getElementById("mLikes").value || 0),
      videosPublished: Number(document.getElementById("mVideos").value || 0),
    },
  };

  const url = id ? `/api/channels/${encodeURIComponent(id)}` : "/api/channels";
  const method = id ? "PUT" : "POST";
  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) return toast("Kaydetme hatası!");
  closeChannelModal();
  toast(id ? "Kanal güncellendi" : "Yeni kanal eklendi");
  await loadState();
}

async function deleteChannel() {
  const id = document.getElementById("mId").value;
  if (!id || !confirm("Bu kanalı listeden silmek istediğinize emin misiniz?")) return;
  await fetch(`/api/channels/${encodeURIComponent(id)}`, { method: "DELETE" });
  closeChannelModal();
  toast("Kanal silindi");
  await loadState();
}

function showPreviewVideo(url, metaText = "") {
  const player = document.getElementById("previewPlayer");
  const empty = document.getElementById("previewEmpty");
  const dl = document.getElementById("downloadVideoBtn");
  player.src = `${url}?t=${Date.now()}`;
  player.classList.remove("hidden");
  empty.classList.add("hidden");
  dl.href = url;
  dl.classList.remove("hidden");
  document.getElementById("renderMeta").textContent = metaText;
}

function loadVideoIntoStudio(v) {
  state.editingVideoId = v.id;
  document.getElementById("stTopic").value = v.title || "";
  document.getElementById("stFormat").value = v.format || "skit";
  document.getElementById("stGameMode").value = v.gameMode || "Skyblock";
  document.getElementById("stTitle").value = v.title || "";
  document.getElementById("stBadgeTop").value = v.badgeTop || "PLAY.QLINEMC.NET";
  document.getElementById("stBadgeSub").value = v.badgeSub || "QLINEMC SKYBLOCK";
  document.getElementById("stScript").value = v.scriptText || "";
  document.getElementById("stCaption").value = v.caption || "";
  document.getElementById("stCanlandirma").checked = Boolean(v.canlandirma);
  document.getElementById("stAiPrompt").value = v.videoPrompt || "";
  if (v.outputFile) showPreviewVideo(v.outputFile, `Kayıtlı video: ${v.title}`);
  switchTab("studio");
  toast("İçerik stüdyoya yüklendi");
}

function renderCalendar() {
  const chMap = Object.fromEntries(state.db.channels.map((c) => [c.id, c]));
  document.getElementById("calendarList").innerHTML = state.db.videos
    .map((v) => {
      const targets = (v.targetChannels || [])
        .map((id) => chMap[id])
        .filter(Boolean)
        .map((c) => `${platformBadge(c.platform)} <span class="muted">${escapeHtml(c.handle)}</span>`)
        .join(" ");
      return `<div class="vid-item">
        <div class="vid-main">
          <div class="vid-title">${escapeHtml(v.title)}</div>
          <div class="vid-tags">
            ${statusBadge(v.status)}
            <span class="badge badge-emerald">${escapeHtml(v.gameMode)}</span>
            <span class="badge badge-muted">${escapeHtml(v.format)}</span>
            ${v.scheduledFor ? `<span class="badge badge-muted">🕒 ${escapeHtml(v.scheduledFor)}</span>` : ""}
          </div>
          <p class="vid-script">${escapeHtml(v.scriptText)}</p>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">${targets || '<span class="muted">Kanal atanmadı</span>'}</div>
        </div>
        <div class="vid-controls">
          <select class="select" data-vid-status="${v.id}">
            ${["Fikir", "Senaryo Hazır", "Render Hazır", "Planlandı", "Yayınlandı"]
              .map((s) => `<option value="${s}" ${v.status === s ? "selected" : ""}>${s}</option>`)
              .join("")}
          </select>
          <button class="btn btn-primary btn-sm" data-open-studio="${v.id}">✦ Stüdyoda Aç / Render</button>
          <button class="btn btn-ghost btn-sm" data-copy-cap="${v.id}">📋 Açıklama + Etiket</button>
          ${v.outputFile ? `<a class="btn btn-gold btn-sm" href="${v.outputFile}" target="_blank">▶ MP4 Aç / İndir</a>` : ""}
        </div>
      </div>`;
    })
    .join("");

  document.querySelectorAll("[data-vid-status]").forEach((sel) => {
    sel.addEventListener("change", async () => {
      await fetch(`/api/videos/${encodeURIComponent(sel.dataset.vidStatus)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: sel.value }),
      });
      toast("Video durumu güncellendi");
      await loadState();
    });
  });

  document.querySelectorAll("[data-open-studio]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const v = state.db.videos.find((x) => x.id === btn.dataset.openStudio);
      if (v) loadVideoIntoStudio(v);
    });
  });

  document.querySelectorAll("[data-copy-cap]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const v = state.db.videos.find((x) => x.id === btn.dataset.copyCap);
      if (v) copyText(v.caption || v.title, "Açıklama & etiketler kopyalandı");
    });
  });
}

function renderCompetitor() {
  const c = state.db.competitorAnalysis;
  document.getElementById("competitorSummary").innerHTML = `
    <div class="card-head">
      <div>
        <h3>QLineMC Viral İçerik Stratejisi & Format Rehberi</h3>
        <p class="muted">TikTok • Instagram Reels (%100 Linksiz) • YouTube Shorts için kanıtlanmış kısa video kuralları</p>
      </div>
      <span class="badge badge-gold">Hedef: 50K–100K+ İzlenme</span>
    </div>
    <p style="margin:0;line-height:1.6;color:#d6ebe2">${escapeHtml(c.keyInsight)}</p>
  `;

  document.getElementById("competitorTopTable").innerHTML = `
    <table class="table">
      <thead><tr><th>Video</th><th>Süre</th><th>İzlenme</th><th>Format</th></tr></thead>
      <tbody>
        ${c.topVideos
          .map(
            (v) => `<tr>
              <td><strong>${escapeHtml(v.title)}</strong></td>
              <td>${escapeHtml(v.duration)}</td>
              <td><span class="badge badge-emerald">${escapeHtml(v.views)}</span></td>
              <td class="muted">${escapeHtml(v.format)}</td>
            </tr>`
          )
          .join("")}
      </tbody>
    </table>
  `;

  document.getElementById("hookLibrary").innerHTML = c.hookTemplates
    .map(
      (h) => `<div class="hook-item">
        <span>${escapeHtml(h)}</span>
        <button class="btn btn-ghost btn-sm" data-use-hook="${escapeHtml(h)}">Stüdyoda Kullan</button>
      </div>`
    )
    .join("");

  document.querySelectorAll("[data-use-hook]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("stTopic").value = btn.dataset.useHook;
      switchTab("studio");
      toast("Kanca şablonu stüdyoya aktarıldı");
    });
  });
}

function renderInfra() {
  const sys = state.system;
  document.getElementById("infraDetails").innerHTML = `
    <div class="ch-info-list" style="gap:10px;font-size:13px">
      <div><strong>Proje Dizini:</strong> <code>${escapeHtml(sys.rootDir)}</code></div>
      <div><strong>GEMINI_API_KEY:</strong> ${sys.geminiApiKeySet ? '<span class="badge badge-emerald">Ayarlı (Hazır)</span>' : '<span class="badge badge-muted">Eksik</span>'}</div>
      <div><strong>Klonlanan Açık Kaynak Repolar:</strong> ${sys.repos.map((r) => `<span class="badge badge-gold" style="margin:2px">${escapeHtml(r)}</span>`).join("") || "Yok"}</div>
      <div><strong>assets/gameplay Klipleri:</strong> ${sys.gameplayClips.length ? sys.gameplayClips.join(", ") : "Henüz klip eklenmedi (Demo Sinematik veya Gemini Omni AI modu kullanılabilir)"}</div>
      <div><strong>Üretilen MP4 Sayısı:</strong> ${sys.outputs.length}</div>
      <div><strong>Sub-Skill Dosyaları:</strong><br/>${sys.skillPaths.map((p) => `<code style="display:inline-block;margin-top:4px">${escapeHtml(p)}</code>`).join("<br/>")}</div>
    </div>
  `;
}

async function generateScript(offline = false) {
  const statusEl = document.getElementById("studioStatus");
  const btn = document.getElementById("btnGenScript");
  btn.disabled = true;
  statusEl.textContent = offline ? "Şablon dolduruluyor..." : "Gemini API ile QLineMC viral senaryosu yazılıyor...";
  try {
    const res = await fetch("/api/generate-script", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        topic: document.getElementById("stTopic").value,
        format: document.getElementById("stFormat").value,
        gameMode: document.getElementById("stGameMode").value,
        platform: "TikTok",
        offline,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Senaryo üretilemedi");
    document.getElementById("stTitle").value = data.title || "";
    document.getElementById("stBadgeTop").value = data.badge_top || "PLAY.QLINEMC.NET";
    document.getElementById("stBadgeSub").value = data.badge_sub || "QLINEMC SKYBLOCK";
    document.getElementById("stScript").value = data.script_text || "";
    document.getElementById("stCaption").value = data.caption || "";
    document.getElementById("stCanlandirma").checked = Boolean(data.canlandirma);
    document.getElementById("stAiPrompt").value = data.video_prompt || "";
    statusEl.textContent = `✓ Senaryo hazır (${data.source || "AI"}). İsterseniz metni düzenleyip "9:16 MP4 Video Render Et" butonuna basın.`;
    toast("Senaryo oluşturuldu!");
  } catch (err) {
    statusEl.textContent = `Hata: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}

async function renderVideo() {
  const scriptText = document.getElementById("stScript").value.trim();
  if (!scriptText) {
    await generateScript(true);
  }
  const statusEl = document.getElementById("studioStatus");
  const btn = document.getElementById("btnRenderVideo");
  btn.disabled = true;
  statusEl.textContent = "⏳ PRO Stüdyo çalışıyor: Gemini 3.8 TTS ses + Whisper altyazı + Gemini Omni 1.2 3D Minecraft sahneleri + Lyria müzik renderlanıyor (1-2 dk sürebilir)...";
  try {
    const res = await fetch("/api/render-video", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        videoId: state.editingVideoId,
        title: document.getElementById("stTitle").value || document.getElementById("stTopic").value,
        scriptText: document.getElementById("stScript").value.trim(),
        renderMode: document.getElementById("stRenderMode").value,
        gameMode: document.getElementById("stGameMode").value,
        badgeTop: document.getElementById("stBadgeTop").value,
        badgeSub: document.getElementById("stBadgeSub").value,
        hookHeader: document.getElementById("stHookHeader").value,
        canlandirma: document.getElementById("stCanlandirma").checked,
        voice: document.getElementById("stVoice").value,
        resolution: document.getElementById("stRate").value,
        videoPrompt: document.getElementById("stAiPrompt").value,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Render başarısız");
    showPreviewVideo(
      data.videoUrl,
      `${data.fileName} • ${data.resolution} • ${data.duration}s • Mod: ${data.mode_used}`
    );
    statusEl.textContent = `✓ Video hazır: ${data.fileName} (${data.duration} sn, 1080×1920). Sağdan izleyip indirebilirsiniz.`;
    toast("9:16 MP4 render tamamlandı!");
    await loadState();
  } catch (err) {
    statusEl.textContent = `Render hatası: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}

async function saveStudioToCalendar() {
  const title = document.getElementById("stTitle").value.trim() || document.getElementById("stTopic").value.trim();
  const fmt = document.getElementById("stFormat").value;
  const gameMode = document.getElementById("stGameMode").value;
  const pillarByFmt = { skit: "trappvp", pvp_promo: "pvp", record_story: "main", rich_vs_poor: "stories", guide: "guides" };
  const pillarId = pillarByFmt[fmt] || "main";
  const targetChannels = state.db.channels.filter((c) => c.pillarId === pillarId).map((c) => c.id);

  const res = await fetch("/api/videos", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title,
      pillarId,
      format: fmt,
      gameMode,
      status: "Senaryo Hazır",
      targetChannels,
      scriptText: document.getElementById("stScript").value.trim(),
      caption: document.getElementById("stCaption").value.trim(),
      badgeTop: document.getElementById("stBadgeTop").value,
      badgeSub: document.getElementById("stBadgeSub").value,
      canlandirma: document.getElementById("stCanlandirma").checked,
      videoPrompt: document.getElementById("stAiPrompt").value.trim(),
    }),
  });
  if (res.ok) {
    toast("İçerik takvimine ve 3 platform kanalına eklendi!");
    await loadState();
  }
}

// Event bindings
document.querySelectorAll(".nav-btn").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
document.querySelectorAll("[data-goto]").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.goto)));
document.getElementById("btnRefresh").addEventListener("click", () => loadState().then(() => toast("Güncellendi")));
document.getElementById("btnQuickStudio").addEventListener("click", () => switchTab("studio"));
document.getElementById("btnAddChannel").addEventListener("click", () => openChannelModal(null));
document.getElementById("closeModal").addEventListener("click", closeChannelModal);
document.getElementById("btnCancelModal").addEventListener("click", closeChannelModal);
document.getElementById("btnSaveChannel").addEventListener("click", saveChannel);
document.getElementById("btnDeleteChannel").addEventListener("click", deleteChannel);
document.getElementById("btnGenScript").addEventListener("click", () => generateScript(false));
document.getElementById("btnGenOffline").addEventListener("click", () => generateScript(true));
document.getElementById("btnRenderVideo").addEventListener("click", renderVideo);
document.getElementById("btnSaveToCalendar").addEventListener("click", saveStudioToCalendar);
document.getElementById("btnSaveRcon").addEventListener("click", async () => {
  await fetch("/api/eye/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      host: document.getElementById("rconHost").value.trim(),
      port: Number(document.getElementById("rconPort").value || 25575),
      password: document.getElementById("rconPass").value,
      cameraAccount: document.getElementById("rconCam").value.trim(),
    }),
  });
  toast("RCON ayarları kaydedildi");
});
document.getElementById("btnTestRcon").addEventListener("click", () => rconAction("test"));
document.getElementById("btnPrepCam").addEventListener("click", () => rconAction("prep_cam"));
document.getElementById("btnOrbitCam").addEventListener("click", () =>
  rconAction("orbit", { x: 0, y: -29, z: 0, duration: 10 })
);
document.getElementById("btnScanTerrain").addEventListener("click", async () => {
  const st = document.getElementById("rconStatus");
  st.textContent = "🗺️ QLineScout botu 3D blok dünyasını tarayıp tuzak/köprü/lav/kamera noktalarını tanımlıyor...";
  try {
    const res = await fetch("/api/eye/scan-terrain", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ zone: "winter_citadel" }),
    });
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error(d.error || "Tarama hatası");
    const p = d.profile;
    st.textContent = `✓ Arazi Tanımlandı: ${p.terrain_class} • Tuzak Blok: ${p.stats.trap_blocks} • Köprü: ${p.stats.bridge_tiles} • Lav Tehlikesi: ${p.stats.lava_hazards} • Açık Kamera Açısı: ${p.stats.clear_camera_angles}`;
    toast(`3D Arazi tanımlandı: ${p.terrain_class}`);
  } catch (err) {
    st.textContent = `Tarama hatası: ${err.message}`;
  }
});
document.getElementById("btnFollowPlayer").addEventListener("click", () =>
  rconAction("follow", { target: document.getElementById("rconTarget").value.trim() })
);
document.getElementById("btnScanWin").addEventListener("click", () => loadEyeStatus().then(() => toast("Pencereler tarandı")));
document.getElementById("btnLiveSnapshot").addEventListener("click", takeLiveSnapshot);
document.getElementById("btnAutoShoot").addEventListener("click", async () => {
  const st = document.getElementById("eyeStatus");
  st.textContent = "🤖 Tam otonom çekim başladı: ZenginPvP & TuzakciPRO aktör botları sunucuya giriyor, tuzak patlıyor, kayıt + AI kurgu çalışıyor...";
  try {
    const res = await fetch("/api/eye/autonomous", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ duration: Number(document.getElementById("recDuration").value || 18), autoEdit: true }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Otonom çekim hatası");
    st.textContent = `✓ Otonom çekim tamamlandı! ${data.directed_output || data.recording?.file_name || ""}`;
    toast("Tam otonom sahne tamamlandı!");
    await loadState();
  } catch (err) {
    st.textContent = `Hata: ${err.message}`;
  }
});
document.getElementById("btnRecAndDirect").addEventListener("click", () => recordMinecraft(true));
document.getElementById("btnRecOnly").addEventListener("click", () => recordMinecraft(false));

// Yaşam Alanı (Habitat) Shader & Launcher Kontrolleri
[
  ["shWarmth", "shWarmthVal"],
  ["shBloom", "shBloomVal"],
  ["shSat", "shSatVal"],
  ["shVig", "shVigVal"],
].forEach(([inId, outId]) => {
  const el = document.getElementById(inId);
  if (el) el.addEventListener("input", () => (document.getElementById(outId).textContent = Number(el.value).toFixed(2)));
});

document.getElementById("btnSwitchShader").addEventListener("click", async () => {
  const shader = document.getElementById("shaderSelect").value;
  const st = document.getElementById("shaderStatus");
  st.textContent = `⏳ Shader değiştiriliyor -> ${shader}...`;
  const res = await fetch("/api/habitat/set-shader", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ shader }),
  });
  const d = await res.json();
  if (res.ok) {
    st.textContent = `✓ Aktif shader değiştirildi: ${d.active_shader} (Gölge mesafesi: ${d.shadow_distance})`;
    toast(`Shader değişti: ${d.active_shader}`);
    loadHabitatStatus();
  } else {
    st.textContent = `Hata: ${d.error}`;
  }
});

document.getElementById("btnBuildShader").addEventListener("click", async () => {
  const st = document.getElementById("shaderStatus");
  st.textContent = "⏳ QLineSoft v1.0 GLSL shader güncellenip paketleniyor...";
  const res = await fetch("/api/habitat/shader", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      warmth: Number(document.getElementById("shWarmth").value),
      bloom: Number(document.getElementById("shBloom").value),
      saturation: Number(document.getElementById("shSat").value),
      vignette: Number(document.getElementById("shVig").value),
    }),
  });
  const d = await res.json();
  if (res.ok) {
    st.textContent = `✓ ${d.shader} yeniden derlendi ve kamera profiline kilitlendi! (Warmth=${d.warmth}, Bloom=${d.bloom})`;
    toast("QLineSoft v1.0 Shader güncellendi!");
    loadHabitatStatus();
  } else {
    st.textContent = `Hata: ${d.error}`;
  }
});

document.getElementById("btnLaunchBot").addEventListener("click", async () => {
  const st = document.getElementById("launcherStatus");
  st.textContent = "⏳ QLineBotLauncher yetkili token ile başlatılıyor...";
  const res = await fetch("/api/habitat/launcher", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      action: "launch",
      server: document.getElementById("lServer").value.trim(),
      profile: document.getElementById("lProfile").value.trim(),
      softwareGl: document.getElementById("lSoftGl").checked,
    }),
  });
  const d = await res.json();
  st.textContent = res.ok ? `✓ Kamera başlatıldı (PID ${d.pid}, Shader: ${d.shader})` : `Hata: ${d.error}`;
  if (res.ok) toast("QLineBotLauncher başlatıldı!");
  loadHabitatStatus();
});

document.getElementById("btnStopBot").addEventListener("click", async () => {
  const res = await fetch("/api/habitat/launcher", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "stop" }),
  });
  if (res.ok) {
    toast("QLineBotLauncher durduruldu");
    loadHabitatStatus();
  }
});

document.getElementById("btnOsWin")?.addEventListener("click", () => {
  document.getElementById("vdsCmdBox").textContent = 'powershell -ExecutionPolicy Bypass -File ".\\install.ps1" -AutoLaunch';
  document.getElementById("vdsCmdDesc").innerHTML =
    "<strong>Windows PC / Server VDS:</strong> Çift tıkla <code>QLineMC-TekTik-Kurulum.bat</code> veya yukarıdaki PowerShell komutu; donanımı algılar, VDS ise Mesa3D kurar, masaüstü kısayolu ekler.";
});
document.getElementById("btnOsUbuntu")?.addEventListener("click", () => {
  document.getElementById("vdsCmdBox").textContent = "chmod +x install-ubuntu.sh && sudo ./install-ubuntu.sh";
  document.getElementById("vdsCmdDesc").innerHTML =
    "<strong>Ubuntu 22.04 / 24.04 Headless VDS:</strong> Xvfb 9:16 sanal ekran (:99) + yerleşik Mesa llvmpipe + FFmpeg x11grab + xdotool + 3 adet 7/24 systemd servisi (Xvfb, Panel:3845, Otopilot) tek komutla kurulur!";
});
document.getElementById("btnCopyVdsCmd").addEventListener("click", () => {
  copyText(document.getElementById("vdsCmdBox").textContent.trim(), "Tek-tık kurulum komutu kopyalandı");
});

document.getElementById("btnAutoBalance").addEventListener("click", async () => {
  toast("⚖️ Sistem donanımına göre otomatik dengeleniyor...");
  const res = await fetch("/api/habitat/balance", { method: "POST" });
  const d = await res.json();
  if (res.ok) {
    toast(`✓ Profil: ${d.mode} (${d.settings?.fps}fps, RD=${d.settings?.render_distance})`);
    document.getElementById("shaderStatus").textContent = d.settings?.reason || "Ortam dengelendi!";
    loadHabitatStatus();
  }
});

document.getElementById("btnOptimizeSystem")?.addEventListener("click", async () => {
  toast("⚡ RAM, önbellek ve eski medya dosyaları optimize ediliyor...");
  const res = await fetch("/api/habitat/optimize", { method: "POST" });
  const d = await res.json();
  if (res.ok) {
    const cl = d.governor?.cleanup || {};
    toast(`✓ Optimizasyon bitti! ${cl.freed_mb || 0} MB temizlendi • Boş disk: ${cl.disk_free_gb || "?"} GB`);
    document.getElementById("shaderStatus").textContent = `✓ Sistem Optimize Edildi (${d.governor?.mode}): ${cl.temp_dirs_cleaned || 0} geçici klasör, ${cl.stale_media_pruned || 0} eski ham klip temizlendi (${cl.freed_mb || 0} MB).`;
    loadHabitatStatus();
  }
});

document.getElementById("btnGenEmails")?.addEventListener("click", async () => {
  const mode = document.getElementById("emMode").value;
  const granularity = document.getElementById("emGranularity").value;
  const domOrMail = document.getElementById("emDomain").value.trim();
  const forwardTo = document.getElementById("emForwardTo").value.trim();
  const st = document.getElementById("emGenStatus");
  st.textContent = "⏳ 15 kanala e-posta adresleri atanıyor...";
  try {
    const res = await fetch("/api/channels/generate-emails", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode,
        granularity,
        domain: mode === "domain_alias" ? domOrMail : "qlinemc.net",
        baseEmail: mode === "gmail_plus" ? domOrMail : forwardTo,
        forwardTo: forwardTo || (mode === "gmail_plus" ? domOrMail : ""),
      }),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || "E-posta atama hatası");
    st.textContent = `✓ ${d.count} kanala e-posta atandı! (${d.generated.slice(0, 3).map((x) => x.email).join(", ")} ...) — Cloudflare/cPanel CSV indirebilirsin.`;
    toast(`✓ 15 kanala e-posta matrisi atandı!`);
    await loadState();
  } catch (err) {
    st.textContent = `Hata: ${err.message}`;
  }
});

document.getElementById("btnCopyMailList")?.addEventListener("click", () => {
  const lines = (state.db?.channels || []).map((c) => `${c.platform.padEnd(10)} | ${c.handle.padEnd(20)} | ${c.ownerEmail || "(boş)"}`);
  copyText(lines.join("\n"), "15 kanal e-posta listesi kopyalandı");
});

document.getElementById("btnBuildArena").addEventListener("click", async () => {
  toast("🏔️ QLineMC Kış Kalesi & TrapPvP Kanyon arazisi inşa ediliyor...");
  const res = await fetch("/api/habitat/build-arena", { method: "POST" });
  const d = await res.json();
  if (res.ok) {
    toast(`✓ ${d.arena} kuruldu (${d.commands_executed} komut)!`);
  } else {
    toast(`Hata: ${d.error}`);
  }
});

document.getElementById("btnApSave").addEventListener("click", async () => {
  const res = await fetch("/api/autopilot/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      enabled: document.getElementById("apEnabled").checked,
      scheduleHours: document.getElementById("apHours").value,
      discordWebhookUrl: document.getElementById("apWebhook").value.trim(),
    }),
  });
  if (res.ok) {
    toast("✓ Otopilot zamanlayıcı ayarları kaydedildi!");
    loadAutopilotStatus();
  }
});

document.getElementById("btnApTestNotify").addEventListener("click", async () => {
  const res = await fetch("/api/autopilot/test-notify", { method: "POST" });
  const d = await res.json();
  if (res.ok) {
    toast(`✓ Test bildirimi işlendi (Discord: ${d.discord?.sent ? "Gönderildi" : "URL yok — sadece panel"})`);
    loadAutopilotStatus();
  }
});

document.getElementById("btnApRunNow").addEventListener("click", async () => {
  const res = await fetch("/api/autopilot/run-now", { method: "POST" });
  if (res.ok) {
    toast("🎬 Otopilot video çekim döngüsü başlatıldı!");
    setTimeout(loadAutopilotStatus, 2000);
  }
});

["chSearch", "chFilterPlatform", "chFilterPillar", "chFilterStatus"].forEach((id) => {
  document.getElementById(id).addEventListener("input", renderChannels);
  document.getElementById(id).addEventListener("change", renderChannels);
});

loadState();

/* =========================================================
   SOFT-FLOW STUDIO UX v2.0 — Radar, Themes, Ctrl+K, Lightbox
   ========================================================= */
let mapAdapterData = null;

function applyTheme(theme) {
  const t = ["aurora", "midnight", "gold"].includes(theme) ? theme : "aurora";
  if (t === "aurora") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.setAttribute("data-theme", t);
  localStorage.setItem("qline_theme", t);
  document.querySelectorAll(".theme-dot").forEach((b) => b.classList.toggle("active", b.dataset.setTheme === t));
}
document.querySelectorAll(".theme-dot").forEach((b) =>
  b.addEventListener("click", () => {
    applyTheme(b.dataset.setTheme);
    toast(`✦ Soft tema güncellendi: ${b.title}`);
  })
);
applyTheme(localStorage.getItem("qline_theme") || "aurora");

function drawRadarCanvas(profile) {
  const canvas = document.getElementById("mapRadarCanvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const W = canvas.width;
  const H = canvas.height;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#040908";
  ctx.fillRect(0, 0, W, H);

  if (!profile || !profile.radar || !profile.radar.rows) {
    ctx.fillStyle = "#8faea0";
    ctx.font = "13px Inter, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Harita verisi yok — 'Tara' butonuna basın", W / 2, H / 2);
    return;
  }

  const rows = profile.radar.rows;
  const n = rows.length;
  const cell = W / n;
  const palette = {
    S: "rgba(16, 217, 138, 0.52)",
    B: "rgba(56, 189, 248, 0.85)",
    T: "#facc15",
    L: "rgba(244, 63, 94, 0.78)",
    C: "#fb923c",
    K: "rgba(192, 132, 252, 0.88)",
    W: "rgba(148, 163, 184, 0.25)",
    V: "rgba(15, 23, 42, 0.28)",
  };

  for (let gz = 0; gz < n; gz++) {
    const row = rows[gz];
    for (let gx = 0; gx < n; gx++) {
      const ch = row[gx];
      ctx.fillStyle = palette[ch] || palette.V;
      const x = gx * cell + 1;
      const y = gz * cell + 1;
      const s = Math.max(2, cell - 2);
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, y, s, s, 3);
      else ctx.rect(x, y, s, s);
      ctx.fill();
    }
  }

  ctx.strokeStyle = "rgba(16, 217, 138, 0.18)";
  ctx.lineWidth = 1;
  [W * 0.22, W * 0.38, W * 0.48].forEach((r) => {
    ctx.beginPath();
    ctx.arc(W / 2, H / 2, r, 0, Math.PI * 2);
    ctx.stroke();
  });

  ctx.strokeStyle = "#facc15";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(W / 2, H / 2, 7, 0, Math.PI * 2);
  ctx.stroke();
}

function renderSelectedMapZone(zoneKey) {
  if (!mapAdapterData || !mapAdapterData.zones) return;
  const z = mapAdapterData.zones[zoneKey] || Object.values(mapAdapterData.zones)[0];
  if (!z) return;
  const plan = mapAdapterData.adaptation_plans?.[z.zone_name] || {};
  const st = z.stats || {};
  const tac = z.tactics || {};

  const badge = document.getElementById("mapClassBadge");
  if (badge) badge.textContent = z.terrain_class || "ADAPTE EDİLDİ";

  const metricsEl = document.getElementById("mapAdaptMetrics");
  if (metricsEl) {
    metricsEl.innerHTML = `
      <div class="adapt-stat"><small>Güvenli Zemin</small><strong style="color:#10d98a">${fmtNum(st.safe_tiles || 0)}</strong></div>
      <div class="adapt-stat"><small>Köprü / Tuzak</small><strong style="color:#facc15">${fmtNum((st.bridge_tiles || 0) + (st.trap_blocks || 0))}</strong></div>
      <div class="adapt-stat"><small>Lav / Tehlike</small><strong style="color:#f43f5e">${fmtNum(st.lava_hazards || 0)}</strong></div>
      <div class="adapt-stat"><small>Açık Kamera LOS</small><strong style="color:#c084fc">${fmtNum(st.clear_camera_angles || 0)}</strong></div>
    `;
  }

  const sumEl = document.getElementById("mapAdaptSummary");
  if (sumEl) {
    sumEl.innerHTML = `<strong>Strateji (${escapeHtml(tac.combat_style || "adaptive")}):</strong> ${escapeHtml(tac.summary_tr || "Harita profili yüklendi.")}<br/><span class="muted">Önerilen Senaryo: <strong>${escapeHtml(plan.recommended_scenario || tac.recommended_scenario || "bridge_trap")}</strong> • Kamera Spline: <strong>${escapeHtml(plan.recommended_cam_path || "orbit")}</strong> • Sunucu: <code>${escapeHtml(z.server || "127.0.0.1:25565")}</code></span>`;
  }
  const chipMap = document.getElementById("chipMap");
  if (chipMap) chipMap.textContent = `${z.zone_name} (${st.clear_camera_angles || 0} LOS)`;
  const monMapBadge = document.getElementById("monMapBadge");
  if (monMapBadge) monMapBadge.textContent = `✓ ${z.terrain_class || "ALGILANDI"}`;
  const monMapSum = document.getElementById("monMapSummary");
  if (monMapSum) {
    monMapSum.innerHTML = `<strong>Aktif Harita:</strong> ${escapeHtml(z.zone_name)} → <span style="color:var(--emerald)">${escapeHtml(z.terrain_class)}</span><br/>Güvenli Zemin: <strong>${fmtNum(st.safe_tiles || 0)}</strong> • Köprü/Tuzak: <strong>${fmtNum((st.bridge_tiles || 0) + (st.trap_blocks || 0))}</strong> • Lav: <strong>${fmtNum(st.lava_hazards || 0)}</strong> • Açık Kamera Açısı: <strong>${st.clear_camera_angles || 0}</strong>`;
  }

  drawRadarCanvas(z);
}

async function loadMapAdapter() {
  try {
    const res = await fetch("/api/map-adapter/summary");
    if (!res.ok) return;
    mapAdapterData = await res.json();
    const sel = document.getElementById("mapZoneSelect");
    const zones = Object.keys(mapAdapterData.zones || {});
    if (sel) {
      sel.innerHTML = zones.length
        ? zones
            .map(
              (k) =>
                `<option value="${escapeHtml(k)}" ${k === mapAdapterData.active_zone ? "selected" : ""}>${escapeHtml(k)} (${escapeHtml(mapAdapterData.zones[k].terrain_class)})</option>`
            )
            .join("")
        : `<option value="">Henüz taranmış harita yok</option>`;
    }
    if (zones.length) {
      renderSelectedMapZone(mapAdapterData.active_zone || zones[0]);
    } else {
      drawRadarCanvas(null);
    }
  } catch {}
}

document.getElementById("mapZoneSelect")?.addEventListener("change", async (e) => {
  const zone = e.target.value;
  if (!zone) return;
  renderSelectedMapZone(zone);
  await fetch("/api/map-adapter/set-active", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ zone }),
  });
  toast(`✓ Aktif harita adaptasyonu değişti: ${zone}`);
});

document.getElementById("btnScanCustomMap")?.addEventListener("click", async () => {
  const hostRaw = (document.getElementById("mapScanHost").value || "127.0.0.1").trim();
  const [host, portStr] = hostRaw.split(":");
  const port = Number(portStr || 25565);
  const zone = (document.getElementById("mapScanZone").value || "custom_arena").trim();
  const sumEl = document.getElementById("mapAdaptSummary");
  sumEl.textContent = `⏳ QLineScout botu ${host}:${port} sunucusuna bağlanıp 3D haritayı tarıyor...`;
  try {
    const res = await fetch("/api/map-adapter/scan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ host, port, zone }),
    });
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error(d.error || "Tarama başarısız");
    toast(`✓ Haritaya adapte olundu: ${d.profile.terrain_class}`);
    await loadMapAdapter();
  } catch (err) {
    sumEl.textContent = `Hata: ${err.message}`;
  }
});

document.getElementById("btnScanAllStudio")?.addEventListener("click", async () => {
  const sumEl = document.getElementById("mapAdaptSummary");
  sumEl.textContent = "⏳ 3 Stüdyo bölgesi (Kış Kalesi, Gladyatör Kolezyumu, Zengin vs Fakir) 3D taranıyor...";
  try {
    const res = await fetch("/api/map-adapter/scan-all-studio", { method: "POST" });
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error(d.error || "Çoklu tarama hatası");
    toast(`✓ ${d.total} stüdyo haritası başarıyla adapte edildi!`);
    await loadMapAdapter();
  } catch (err) {
    sumEl.textContent = `Hata: ${err.message}`;
  }
});

document.getElementById("btnCopyCamPlan")?.addEventListener("click", () => {
  const sel = document.getElementById("mapZoneSelect")?.value;
  const plan = mapAdapterData?.adaptation_plans?.[sel];
  if (!plan) return toast("Önce bir harita seçin");
  copyText(
    `/${plan.qcam_command}\n` + (plan.spectator_keyframes || []).map((c) => `/${c}`).join("\n"),
    "Adaptif kamera planı kopyalandı"
  );
});

function openVideoLightbox(url, title, meta = "", ttCap = "", igCap = "") {
  const modal = document.getElementById("videoLightboxModal");
  const vid = document.getElementById("vlVideo");
  document.getElementById("vlTitle").textContent = title || "9:16 Video Önizleme";
  document.getElementById("vlMeta").textContent = meta || "1080×1920 • 30 FPS • QLineMC Studio";
  document.getElementById("vlTiktokCap").textContent =
    ttCap || `${title}\n\n🎮 IP: play.qlinemc.net\n⚔️ Mod: TrapPvP\n#minecraft #qlinemc #trappvp #minecrafttürkiye`;
  document.getElementById("vlInstaCap").textContent =
    igCap || `${title}\n\n🎮 Sunucu: QLineMC (TrapPvP)\n#minecraft #qlinemc #trappvp #minecrafttuzak`;
  document.getElementById("vlDownload").href = url;
  vid.src = url;
  modal.classList.remove("hidden");
  vid.play().catch(() => {});
}
window.openVideoLightbox = openVideoLightbox;

function closeVideoLightbox() {
  const modal = document.getElementById("videoLightboxModal");
  const vid = document.getElementById("vlVideo");
  vid.pause();
  vid.removeAttribute("src");
  modal.classList.add("hidden");
}
document.getElementById("closeVideoLightbox")?.addEventListener("click", closeVideoLightbox);
document.getElementById("videoLightboxModal")?.addEventListener("click", (e) => {
  if (e.target.id === "videoLightboxModal") closeVideoLightbox();
});
document.getElementById("btnVlCopyTt")?.addEventListener("click", () =>
  copyText(document.getElementById("vlTiktokCap").textContent, "TikTok açıklaması kopyalandı")
);
document.getElementById("btnVlCopyIg")?.addEventListener("click", () =>
  copyText(document.getElementById("vlInstaCap").textContent, "Linksiz Instagram açıklaması kopyalandı")
);

document.addEventListener("click", (e) => {
  const a = e.target.closest('a[href^="/outputs/"]');
  if (a && !a.hasAttribute("download")) {
    e.preventDefault();
    const url = a.getAttribute("href");
    const name = decodeURIComponent(url.split("/").pop() || "QLineMC Video");
    const matched = (state.db?.videos || []).find((v) => v.outputFile === url);
    openVideoLightbox(
      url,
      matched?.title || name,
      `${name} • 9:16 Dikey Master`,
      matched?.caption || "",
      matched?.captionInstagram || ""
    );
  }
});

const CMDK_ACTIONS = [
  { label: "✦ Yaşam Alanı (VDS Core & Radar)", hint: "Sekme", run: () => switchTab("habitat") },
  { label: "◈ Genel Bakış & 5×3 Kanal Matrisi", hint: "Sekme", run: () => switchTab("overview") },
  { label: "▤ 15 Kanal Yönetimi", hint: "Sekme", run: () => switchTab("channels") },
  { label: "🎬 AI Video Stüdyosu (9:16 Render)", hint: "Sekme", run: () => switchTab("studio") },
  { label: "👁 Canlı Göz, RCON Kamera & Botlar", hint: "Sekme", run: () => switchTab("eye") },
  { label: "◷ İçerik Takvimi", hint: "Sekme", run: () => switchTab("calendar") },
  { label: "◎ Viral Strateji & Kancalar", hint: "Sekme", run: () => switchTab("competitor") },
  { label: "⚖️ Ortamı Otomatik Dengele (Governor)", hint: "Eylem", run: () => document.getElementById("btnAutoBalance")?.click() },
  { label: "🌐 Tüm 3 Stüdyo Haritasını 3D Tara", hint: "MapAdapter", run: () => { switchTab("habitat"); document.getElementById("btnScanAllStudio")?.click(); } },
  { label: "🔔 Otopilot Bildirim Testi Gönder", hint: "Otopilot", run: () => document.getElementById("btnApTestNotify")?.click() },
  { label: "🎨 Tema: Emerald Aurora", hint: "Tema", run: () => applyTheme("aurora") },
  { label: "🎨 Tema: Midnight Sky", hint: "Tema", run: () => applyTheme("midnight") },
  { label: "🎨 Tema: Obsidian Gold", hint: "Tema", run: () => applyTheme("gold") },
];

function renderCmdk(query = "") {
  const q = query.trim().toLowerCase();
  const items = CMDK_ACTIONS.filter((a) => !q || a.label.toLowerCase().includes(q) || a.hint.toLowerCase().includes(q));
  const list = document.getElementById("cmdkList");
  list.innerHTML = items
    .map(
      (a, i) => `<button class="cmdk-item" data-cmdk-idx="${i}">
        <span>${escapeHtml(a.label)}</span>
        <span class="badge badge-muted">${escapeHtml(a.hint)}</span>
      </button>`
    )
    .join("");
  list.querySelectorAll("[data-cmdk-idx]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.cmdkIdx);
      closeCmdk();
      items[idx]?.run();
    });
  });
}

function openCmdk() {
  const modal = document.getElementById("cmdkModal");
  const inp = document.getElementById("cmdkInput");
  inp.value = "";
  renderCmdk("");
  modal.classList.remove("hidden");
  setTimeout(() => inp.focus(), 20);
}
function closeCmdk() {
  document.getElementById("cmdkModal")?.classList.add("hidden");
}

document.getElementById("btnOpenCmdk")?.addEventListener("click", openCmdk);
document.getElementById("cmdkInput")?.addEventListener("input", (e) => renderCmdk(e.target.value));
document.getElementById("cmdkModal")?.addEventListener("click", (e) => {
  if (e.target.id === "cmdkModal") closeCmdk();
});
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    openCmdk();
  } else if (e.key === "Escape") {
    closeCmdk();
    closeVideoLightbox();
  }
});

document.getElementById("btnLogout")?.addEventListener("click", async () => {
  await fetch("/api/auth/logout", { method: "POST" });
  window.location.href = "/login";
});

/* =========================================================
   MISSION CONTROL v2.1 — Live SSE Stream, MC Preview, Plugins
   ========================================================= */
function renderLiveOps(data) {
  if (!data) return;
  const job = data.activeJob || {};
  const dot = document.getElementById("missionDot");
  const titleEl = document.getElementById("missionTitle");
  const stageEl = document.getElementById("missionStage");
  const progEl = document.getElementById("missionProgress");

  if (dot) {
    dot.className = `mission-dot ${job.status === "running" ? "running" : job.status === "error" ? "error" : ""}`;
  }
  if (titleEl) titleEl.textContent = job.title || "Sistem hazır — beklemede";
  if (stageEl) stageEl.textContent = job.status === "running" ? `${job.stage} (${job.progress || 0}%)` : (job.stage || "Boşta");
  if (progEl) progEl.style.width = `${Math.max(0, Math.min(100, Number(job.progress || 0)))}%`;

  const feed = document.getElementById("liveLogFeed");
  if (feed && Array.isArray(data.logs)) {
    feed.innerHTML = data.logs
      .map(
        (l) => `<div class="log-line ${escapeHtml(l.level || "info")}">
          <span class="log-ts">${escapeHtml((l.ts || "").slice(11, 19))}</span>
          <span class="log-stage">[${escapeHtml(l.stage || "Sistem")}]</span>
          <span class="log-text">${escapeHtml(l.text || "")}</span>
        </div>`
      )
      .join("");
  }

  if (job.status === "done" && job.resultUrl && window.__lastShownJobId !== job.id) {
    window.__lastShownJobId = job.id;
    toast(`✓ Video hazır: ${job.title}`);
    loadState();
  }
}

function connectLiveOpsStream() {
  if (window.__opsSse) return;
  try {
    const es = new EventSource("/api/live/stream");
    window.__opsSse = es;
    const badge = document.getElementById("sseStatusBadge");
    es.addEventListener("ops", (ev) => {
      try {
        renderLiveOps(JSON.parse(ev.data));
        if (badge) badge.textContent = "● CANLI BAĞLI";
      } catch {}
    });
    es.onerror = () => {
      if (badge) badge.textContent = "○ YENİDEN BAĞLANIYOR";
    };
  } catch {}
}

function renderMonitorLatestVideo() {
  const frame = document.getElementById("monLatestVideoFrame");
  const meta = document.getElementById("monLatestVideoMeta");
  const outputs = state.system?.outputs || [];
  if (!frame) return;
  if (!outputs.length) {
    frame.innerHTML = `<div class="phone-empty"><div class="phone-icon">▶</div><span>Henüz kurgulu video yok. "Canlı Test Videosu Üret" tuşuna basın.</span></div>`;
    if (meta) meta.textContent = "";
    return;
  }
  const latest = outputs[0];
  frame.innerHTML = `<video src="${latest.url}" controls playsinline preload="metadata" style="width:100%;height:100%;object-fit:cover"></video>`;
  if (meta) meta.innerHTML = `<strong>${escapeHtml(latest.name)}</strong> (${latest.sizeMB} MB) • <a href="${latest.url}" style="color:var(--emerald)">Büyüt & Metinleri Kopyala</a>`;
}

async function loadPluginIntel() {
  try {
    const res = await fetch("/api/plugins/status");
    if (!res.ok) return;
    const d = await res.json();
    const inp = document.getElementById("pluginDirInput");
    if (inp && !inp.value && d.plugins_dir) inp.value = d.plugins_dir;
    const badge = document.getElementById("pluginCountBadge");
    if (badge) badge.textContent = `${d.plugin_count || 0} Plugin • ${d.command_count || 0} Komut`;
    const chip = document.getElementById("chipPlugins");
    if (chip) chip.textContent = `${d.plugin_count || 0} Okundu`;

    const insBox = document.getElementById("pluginInsightsBox");
    if (insBox) {
      insBox.innerHTML = (d.insights || [])
        .map(
          (i) => `<div class="insight-row ${i.level === "warn" ? "warn" : ""}">
            <strong>${i.level === "warn" ? "⚠️" : "✅"} ${escapeHtml(i.title)}</strong>
            <div class="muted" style="margin-top:2px">${escapeHtml(i.detail)}</div>
          </div>`
        )
        .join("");
    }

    const grid = document.getElementById("pluginListGrid");
    if (grid) {
      grid.innerHTML =
        (d.plugins || [])
          .map(
            (p) => `<div class="plugin-item">
              <div class="plugin-head">
                <strong style="font-size:13px">${escapeHtml(p.name)}</strong>
                <span class="badge badge-emerald">${escapeHtml(p.category || "Genel")}</span>
              </div>
              <div class="muted" style="font-size:11px">v${escapeHtml(p.version)} • ${p.size_kb} KB</div>
              ${p.description ? `<div style="font-size:12px;color:#cfe2d9">${escapeHtml(p.description)}</div>` : ""}
              <div class="plugin-cmds">${(p.commands || []).slice(0, 6).map((c) => `<code>${escapeHtml(c)}</code>`).join("")}</div>
            </div>`
          )
          .join("") || `<p class="muted">Henüz plugin taranmadı.</p>`;
    }
  } catch {}
}

document.getElementById("btnScanPlugins")?.addEventListener("click", async () => {
  const dir = document.getElementById("pluginDirInput").value.trim();
  toast("🔍 Sunucu pluginleri okunuyor ve analiz ediliyor...");
  const res = await fetch("/api/plugins/scan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ dir }),
  });
  const d = await res.json();
  if (res.ok && d.ok) {
    toast(`✓ ${d.plugin_count} plugin ve ${d.command_count} komut okundu!`);
    loadPluginIntel();
  } else {
    toast(`Hata: ${d.error || "Tarama başarısız"}`);
  }
});

document.getElementById("btnImportMap")?.addEventListener("click", async () => {
  const source = document.getElementById("impMapSource").value.trim();
  const zone = document.getElementById("impMapZone").value.trim() || "qlinemc_real_map";
  if (!source) return toast("Önce yukarıdan bulunan bir haritaya tıklayın veya yol yazın!");
  toast("📦 Gerçek sunucu haritası içe aktarılıyor...");
  const res = await fetch("/api/map-adapter/import-map", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source, zone, scan: true }),
  });
  const d = await res.json();
  if (res.ok && d.ok) {
    toast(`✓ Harita aktarıldı (${d.region_files} region)!`);
    loadMapAdapter();
  } else {
    toast(`Hata: ${d.error || "Aktarım başarısız"}`);
  }
});

let discoveredMcServers = [];

function renderSelectedServerMaps() {
  const sel = document.getElementById("mcServerSelect");
  const mapsBox = document.getElementById("autoDiscoveredMapsBox");
  const infoEl = document.getElementById("mcSelectedServerInfo");
  const hideDims = document.getElementById("mcFilterHideDims")?.checked !== false;
  const q = (document.getElementById("mcServerSearch")?.value || "").trim().toLowerCase();
  if (!mapsBox) return;

  const pickedId = sel?.value || "";
  const srv = discoveredMcServers.find((s) => s.id === pickedId) || discoveredMcServers[0];
  if (!srv) {
    if (infoEl) infoEl.textContent = "";
    mapsBox.innerHTML = `<div class="muted" style="font-size:12px">Filtreye uyan sunucu bulunamadı.</div>`;
    return;
  }

  if (infoEl) {
    const tags = (srv.pluginTags || []).length ? ` • Pluginler: ${srv.pluginTags.join(", ")}` : "";
    infoEl.innerHTML = `<strong>${srv.running ? "🟢 ÇALIŞIYOR" : "⚪ KAPALI"}</strong> • Dizin: <code>${escapeHtml(srv.serverDir)}</code>${srv.port ? ` • Port: <b>${escapeHtml(srv.port)}</b>` : ""}${escapeHtml(tags)}`;
  }

  const worlds = (srv.worlds || []).filter((w) => {
    if (hideDims && w.isNetherOrEnd) return false;
    if (q && !w.name.toLowerCase().includes(q) && !srv.name.toLowerCase().includes(q)) return false;
    return true;
  });

  if (!worlds.length) {
    mapsBox.innerHTML = `<div class="muted" style="font-size:12px">Bu sunucuda filtreye uyan harita yok ("Nether/End Gizle" tikini kaldırmayı veya başka sunucu seçmeyi dene).</div>`;
    return;
  }

  mapsBox.innerHTML = worlds
    .map(
      (w) => `<div class="hook-item" style="padding:8px 10px">
        <div style="min-width:0">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            <strong>🗺️ ${escapeHtml(w.name)}</strong>
            <span class="badge ${w.isNetherOrEnd ? "badge-muted" : "badge-emerald"}">${escapeHtml(w.dimension || "Ana Dünya")}</span>
            <span class="badge badge-gold">${w.sizeMB || 0} MB • ${w.regionCount} region</span>
          </div>
          <div class="muted" style="font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escapeHtml(w.path)}</div>
        </div>
        <button class="btn btn-primary btn-sm" style="white-space:nowrap" data-pick-world="${escapeHtml(w.path)}" data-pick-zone="${escapeHtml(srv.name + "_" + w.name)}">📥 Seç & Aktar</button>
      </div>`
    )
    .join("");

  mapsBox.querySelectorAll("[data-pick-world]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const src = btn.dataset.pickWorld;
      const zn = (btn.dataset.pickZone || "qlinemc_real_map").replace(/[^a-zA-Z0-9_-]/g, "_").slice(0, 40);
      if (document.getElementById("impMapSource")) document.getElementById("impMapSource").value = src;
      if (document.getElementById("impMapZone")) document.getElementById("impMapZone").value = zn;
      document.getElementById("btnImportMap")?.click();
    });
  });
}

function renderServerDropdown() {
  const sel = document.getElementById("mcServerSelect");
  const runningOnly = Boolean(document.getElementById("mcFilterRunningOnly")?.checked);
  const q = (document.getElementById("mcServerSearch")?.value || "").trim().toLowerCase();
  if (!sel) return;

  const prevVal = sel.value;
  const filtered = discoveredMcServers.filter((s) => {
    if (runningOnly && !s.running) return false;
    if (!q) return true;
    const hay = `${s.name} ${s.serverDir} ${s.port} ${(s.pluginTags || []).join(" ")} ${(s.worlds || []).map((w) => w.name).join(" ")}`.toLowerCase();
    return hay.includes(q);
  });

  if (!filtered.length) {
    sel.innerHTML = `<option value="">Eşleşen sunucu yok (${discoveredMcServers.length} toplam)</option>`;
    renderSelectedServerMaps();
    return;
  }

  sel.innerHTML = filtered
    .map((s) => {
      const mainWorlds = (s.worlds || []).filter((w) => !w.isNetherOrEnd).length;
      const portStr = s.port ? `:${s.port}` : "";
      const tagStr = s.pluginTags?.length ? ` • ${s.pluginTags.slice(0, 2).join(", ")}` : "";
      return `<option value="${escapeHtml(s.id)}">${s.running ? "🟢" : "⚪"} ${escapeHtml(s.name)} ${portStr} (${mainWorlds} ana harita • ${s.pluginJarCount} plugin${tagStr})</option>`;
    })
    .join("");

  if (prevVal && filtered.some((s) => s.id === prevVal)) sel.value = prevVal;
  renderSelectedServerMaps();
}

async function loadAutoDiscoverMc(silent = false) {
  const mapsBox = document.getElementById("autoDiscoveredMapsBox");
  const plugsBox = document.getElementById("autoDiscoveredPluginsBox");
  if (!mapsBox && !plugsBox) return;
  if (!silent && mapsBox) mapsBox.innerHTML = `<div class="muted" style="font-size:12px">🔍 Sunucudaki Minecraft sunucuları (MCSManager / çalışan süreçler) taranıyor...</div>`;
  try {
    const res = await fetch("/api/auto-discover/mc-servers");
    if (!res.ok) return;
    const d = await res.json();
    discoveredMcServers = d.servers || [];
    if (!discoveredMcServers.length) {
      if (document.getElementById("mcServerSelect")) document.getElementById("mcServerSelect").innerHTML = `<option value="">Sunucu bulunamadı</option>`;
      if (mapsBox) mapsBox.innerHTML = `<div class="muted" style="font-size:12px">Otomatik taramada aktif MC sunucusu bulunamadı (farklı diskteyse aşağıdan yol girebilirsin).</div>`;
      if (plugsBox) plugsBox.innerHTML = "";
      return;
    }

    renderServerDropdown();

    if (plugsBox) {
      const withPlugins = discoveredMcServers.filter((s) => s.pluginsDir && s.pluginJarCount > 0);
      plugsBox.innerHTML = withPlugins.length
        ? withPlugins
            .map(
              (s) => `<button class="btn ${s.running ? "btn-gold" : "btn-ghost"} btn-sm" data-pick-plugins="${escapeHtml(s.pluginsDir)}" title="${escapeHtml(s.pluginsDir)}">
                ${s.running ? "🟢" : "🧩"} ${escapeHtml(s.name)} ${s.port ? ":" + escapeHtml(s.port) : ""} (${s.pluginJarCount} JAR)
              </button>`
            )
            .join("")
        : "";
      plugsBox.querySelectorAll("[data-pick-plugins]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const dir = btn.dataset.pickPlugins;
          if (document.getElementById("pluginDirInput")) document.getElementById("pluginDirInput").value = dir;
          document.getElementById("btnScanPlugins")?.click();
        });
      });
    }
    if (!silent) toast(`✓ ${discoveredMcServers.length} Minecraft sunucusu bulundu! Yukarıdan sunucunu seç.`);
  } catch {}
}

document.getElementById("btnAutoDiscoverMaps")?.addEventListener("click", () => loadAutoDiscoverMc(false));
document.getElementById("mcServerSelect")?.addEventListener("change", renderSelectedServerMaps);
document.getElementById("mcServerSearch")?.addEventListener("input", renderServerDropdown);
document.getElementById("mcFilterHideDims")?.addEventListener("change", renderSelectedServerMaps);
document.getElementById("mcFilterRunningOnly")?.addEventListener("change", renderServerDropdown);
document.getElementById("btnScanSelectedServerPlugins")?.addEventListener("click", () => {
  const pickedId = document.getElementById("mcServerSelect")?.value;
  const srv = discoveredMcServers.find((s) => s.id === pickedId) || discoveredMcServers[0];
  if (!srv || !srv.pluginsDir) return toast("Seçili sunucuda plugins/ klasörü bulunamadı.");
  if (document.getElementById("pluginDirInput")) document.getElementById("pluginDirInput").value = srv.pluginsDir;
  document.getElementById("btnScanPlugins")?.click();
});

document.getElementById("btnMonTestVideo")?.addEventListener("click", async () => {
  const res = await fetch("/api/live/test-video", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ gameMode: "TrapPvP" }),
  });
  const d = await res.json();
  if (res.ok) toast("🎬 Canlı test videosu başladı — aşağıdan saniye saniye izleyebilirsin!");
  else toast(`Uyarı: ${d.error || "Başlatılamadı"}`);
});

document.getElementById("btnMonPreviewMc")?.addEventListener("click", async () => {
  const vp = document.getElementById("monMcViewport");
  vp.innerHTML = `<div class="muted">📸 Canlı Minecraft / Xvfb ekranı yakalanıyor...</div>`;
  const res = await fetch("/api/live/mc-preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  const d = await res.json();
  if (res.ok && d.snapshotUrl) {
    vp.innerHTML = `<img src="${d.snapshotUrl}" alt="Canlı MC" /><div class="muted" style="margin-top:6px;font-size:11px">Kaynak: ${escapeHtml(d.source || d.platform || "ekran")} • Açık MC: ${(d.windows || []).length}</div>`;
    toast("✓ Canlı ekran görüntüsü güncellendi");
  } else {
    vp.innerHTML = `<div class="muted">Görüntü alınamadı: ${escapeHtml(d.error || "MC kapalı")}</div>`;
  }
});

document.getElementById("btnMonLaunchMc")?.addEventListener("click", () => document.getElementById("btnLaunchBot")?.click());
document.getElementById("btnMonStopMc")?.addEventListener("click", () => document.getElementById("btnStopBot")?.click());
document.getElementById("btnMonScanAll")?.addEventListener("click", () => document.getElementById("btnScanAllStudio")?.click());

async function loadSocialApis() {
  try {
    const res = await fetch("/api/social-apis/config");
    if (!res.ok) return;
    const d = await res.json();
    if (document.getElementById("apiPublicBase")) document.getElementById("apiPublicBase").value = d.publicBaseUrl || "";
    if (document.getElementById("apiGeminiState")) {
      document.getElementById("apiGeminiState").textContent = d.geminiConfigured ? `✓ Aktif (${d.geminiKeyMasked || "OK"})` : "Eksik";
    }
    if (document.getElementById("apiGeminiKey") && d.geminiKeyMasked) {
      document.getElementById("apiGeminiKey").placeholder = `Kayıtlı: ${d.geminiKeyMasked}`;
    }
    if (document.getElementById("apiDcChannelId")) document.getElementById("apiDcChannelId").value = d.discord?.channelId || "";
    if (document.getElementById("apiDcWebhook")) document.getElementById("apiDcWebhook").value = d.discord?.webhookUrl || "";
    if (document.getElementById("apiDcBotToken") && d.discord?.botTokenMasked) {
      document.getElementById("apiDcBotToken").placeholder = `Kayıtlı Bot Token: ${d.discord.botTokenMasked}`;
    }
    if (document.getElementById("apiDiscordState")) {
      document.getElementById("apiDiscordState").textContent = d.discord?.botConfigured
        ? "✓ Aktif Bot Bağlı"
        : d.discord?.webhookConfigured
          ? "✓ Webhook Bağlı"
          : "Ayarlanmadı";
    }
    if (document.getElementById("apiYtEnabled")) document.getElementById("apiYtEnabled").checked = Boolean(d.youtube?.enabled);
    if (document.getElementById("apiYtPrivacy")) document.getElementById("apiYtPrivacy").value = d.youtube?.privacy || "public";
    if (document.getElementById("apiYtState")) document.getElementById("apiYtState").textContent = d.youtube?.configured ? "✓ Hazır" : "Token Bekliyor";
    if (document.getElementById("apiIgEnabled")) document.getElementById("apiIgEnabled").checked = Boolean(d.instagram?.enabled);
    if (document.getElementById("apiIgUserId")) document.getElementById("apiIgUserId").value = d.instagram?.igUserId || "";
    if (document.getElementById("apiIgToken") && d.instagram?.accessTokenMasked) document.getElementById("apiIgToken").placeholder = d.instagram.accessTokenMasked;
    if (document.getElementById("apiIgState")) document.getElementById("apiIgState").textContent = d.instagram?.configured ? "✓ Hazır" : "Token Bekliyor";
    if (document.getElementById("apiTtEnabled")) document.getElementById("apiTtEnabled").checked = Boolean(d.tiktok?.enabled);
    if (document.getElementById("apiTtMode")) document.getElementById("apiTtMode").value = d.tiktok?.postMode || "direct";
    if (document.getElementById("apiTtToken") && d.tiktok?.accessTokenMasked) document.getElementById("apiTtToken").placeholder = d.tiktok.accessTokenMasked;
    if (document.getElementById("apiTtState")) document.getElementById("apiTtState").textContent = d.tiktok?.configured ? "✓ Hazır" : "Token Bekliyor";
    const ab = document.getElementById("apiActiveChannelsBadge");
    if (ab) {
      const m = d.activeChannelsByPlatform || {};
      ab.textContent = `${d.totalActiveChannels || 0} Aktif Hesap (TT:${m.TikTok || 0} • IG:${m.Instagram || 0} • YT:${m.YouTube || 0})`;
    }
  } catch {}
}

document.getElementById("btnMasterToggle")?.addEventListener("click", async () => {
  const btn = document.getElementById("btnMasterToggle");
  const nextEnabled = btn.dataset.enabled !== "1";
  const res = await fetch("/api/autopilot/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      enabled: nextEnabled,
      productionMode: document.getElementById("masterMode")?.value || "auto_smart",
      scheduleHours: document.getElementById("masterHours")?.value || "12, 17, 21",
      autoPublish: document.getElementById("masterAutoPub")?.checked !== false,
      lowResourceMode: true,
    }),
  });
  if (res.ok) {
    toast(nextEnabled ? "🟢 Otonom Sistem AÇILDI! Zamanlayıcı devrede." : "⏸️ Otonom Sistem durduruldu.");
    loadAutopilotStatus();
  }
});

document.getElementById("btnMasterSave")?.addEventListener("click", async () => {
  const btn = document.getElementById("btnMasterToggle");
  const res = await fetch("/api/autopilot/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      enabled: btn?.dataset.enabled === "1",
      productionMode: document.getElementById("masterMode")?.value || "auto_smart",
      scheduleHours: document.getElementById("masterHours")?.value || "12, 17, 21",
      autoPublish: document.getElementById("masterAutoPub")?.checked !== false,
      lowResourceMode: true,
    }),
  });
  if (res.ok) {
    toast("✓ Zamanlayıcı ve üretim sistemi kaydedildi!");
    loadAutopilotStatus();
  }
});

document.getElementById("btnSaveSocialApis")?.addEventListener("click", async () => {
  const payload = {
    geminiApiKey: document.getElementById("apiGeminiKey")?.value.trim() || "",
    publicBaseUrl: document.getElementById("apiPublicBase").value.trim(),
    discord: {
      botToken: document.getElementById("apiDcBotToken")?.value.trim() || "",
      channelId: document.getElementById("apiDcChannelId")?.value.trim() || "",
      webhookUrl: document.getElementById("apiDcWebhook")?.value.trim() || "",
    },
    youtube: {
      enabled: document.getElementById("apiYtEnabled").checked,
      privacy: document.getElementById("apiYtPrivacy").value,
      clientSecretJson: document.getElementById("apiYtSecretJson").value.trim(),
    },
    instagram: {
      enabled: document.getElementById("apiIgEnabled").checked,
      igUserId: document.getElementById("apiIgUserId").value.trim(),
      accessToken: document.getElementById("apiIgToken").value.trim(),
    },
    tiktok: {
      enabled: document.getElementById("apiTtEnabled").checked,
      postMode: document.getElementById("apiTtMode").value,
      accessToken: document.getElementById("apiTtToken").value.trim(),
    },
  };
  const res = await fetch("/api/social-apis/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    if (document.getElementById("apiGeminiKey")) document.getElementById("apiGeminiKey").value = "";
    if (document.getElementById("apiDcBotToken")) document.getElementById("apiDcBotToken").value = "";
    document.getElementById("apiIgToken").value = "";
    document.getElementById("apiTtToken").value = "";
    document.getElementById("apiYtSecretJson").value = "";
    toast("✓ Platform API & Discord ayarları güvenli kasaya kaydedildi!");
    loadSocialApis();
    loadAutopilotStatus();
  } else {
    toast("API kaydetme hatası");
  }
});

document.getElementById("btnTestDiscordFromApi")?.addEventListener("click", async () => {
  toast("🔔 Discord test bildirimi gönderiliyor...");
  const res = await fetch("/api/autopilot/test-notify", { method: "POST" });
  const d = await res.json();
  if (res.ok && d.discord?.sent) {
    toast(`✓ Discord'a gönderildi! (${d.discord.via === "bot" ? "Aktif Botun üzerinden" : "Webhook üzerinden"})`);
  } else {
    toast(`Discord uyarısı: ${d.discord?.reason || d.error || "Önce Bot Token+Kanal ID veya Webhook kaydedin"}`);
  }
  loadAutopilotStatus();
});

async function triggerPublishLatest(dryRun) {
  toast(dryRun ? "🧪 Aktif hesap paylaşım simülasyonu çalışıyor..." : "🚀 Son video tüm aktif hesaplara gönderiliyor...");
  const res = await fetch("/api/social-apis/publish-latest", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ dryRun }),
  });
  const d = await res.json();
  if (res.ok) {
    toast(`✓ Sonuç: ${d.published_count || 0}/${d.active_channels_found || 0} aktif hesap (${dryRun ? "Simülasyon" : "Canlı"})`);
    loadState();
  } else {
    toast(`Hata: ${d.error || "Paylaşılamadı"}`);
  }
}
document.getElementById("btnPublishLatestDry")?.addEventListener("click", () => triggerPublishLatest(true));
document.getElementById("btnPublishLatestReal")?.addEventListener("click", () => triggerPublishLatest(false));

connectLiveOpsStream();

// Sıfır sunucu yüküyle istemci tarafı 1 sn geri sayım
setInterval(() => {
  if (countdownSec !== null && countdownSec > 0) {
    countdownSec -= 1;
    const el = document.getElementById("masterCountdown");
    if (el) el.textContent = fmtCountdown(countdownSec);
  }
}, 1000);

// Ultra-düşük kaynaklı arka plan yenileme (45 sn — sekme gizliyse çalışmaz!)
setInterval(() => {
  if (!document.hidden && (state.activeTab === "habitat" || state.activeTab === "monitor")) {
    loadHabitatStatus();
    loadAutopilotStatus();
  }
}, 45000);
