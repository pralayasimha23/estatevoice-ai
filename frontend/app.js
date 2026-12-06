/**
 * EstateVoice AI — 30/70 Split Simli Neural Lip-Sync Video + Gemini Live Client
 * Streams Gemini Live's 24kHz PCM audio (downsampled to 16kHz PCM) into Simli WebRTC
 * for real-time photorealistic human lip-sync, blinks, and facial expressions.
 */
import { SimliClient, LogLevel } from "https://cdn.jsdelivr.net/npm/simli-client/+esm";

const avatarStage = document.getElementById("avatarStage");
const avatarPhoto = document.getElementById("avatarPhoto");
const simliVideo = document.getElementById("simliVideo");
const simliAudio = document.getElementById("simliAudio");
const waveCanvas = document.getElementById("voiceWaveCanvas");
const waveCtx = waveCanvas.getContext("2d");
const liveBadge = document.getElementById("liveBadge");
const liveStatusText = document.getElementById("liveStatusText");
const emptyHero = document.getElementById("emptyHero");
const conversationFeed = document.getElementById("conversationFeed");
const micBtn = document.getElementById("micBtn");
const micBtnLabel = document.getElementById("micBtnLabel");
const interruptBtn = document.getElementById("interruptBtn");
const endBtn = document.getElementById("endBtn");
const resetBtn = document.getElementById("resetBtn");
const noticeBanner = document.getElementById("noticeBanner");
const noiseFilterToggle = document.getElementById("noiseFilterToggle");
const textChatForm = document.getElementById("textChatForm");
const textChatInput = document.getElementById("textChatInput");
const textChatSendBtn = document.getElementById("textChatSendBtn");
const demoChips = document.getElementById("demoChips");
const assetFileInput = document.getElementById("assetFileInput");
const assetUploadBtn = document.getElementById("assetUploadBtn");
const chatPanelEl = document.querySelector(".chat-panel");
const libraryBtn = document.getElementById("libraryBtn");
const commandLibraryModal = document.getElementById("commandLibraryModal");
const libBackdrop = document.getElementById("libBackdrop");
const libCloseBtn = document.getElementById("libCloseBtn");
const libSearchInput = document.getElementById("libSearchInput");
const libContent = document.getElementById("libContent");

let beepCtx = null;
function playInteractiveBeep(kind = "tick") {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    if (!beepCtx) beepCtx = new Ctx();
    if (beepCtx.state === "suspended") beepCtx.resume();
    const notes = kind === "execute" ? [523.25, 659.25, 783.99] : [660, 880];
    notes.forEach((freq, idx) => {
      const osc = beepCtx.createOscillator();
      const gain = beepCtx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      const start = beepCtx.currentTime + idx * 0.065;
      gain.gain.setValueAtTime(0.001, start);
      gain.gain.exponentialRampToValueAtTime(0.11, start + 0.015);
      gain.gain.exponentialRampToValueAtTime(0.001, start + 0.11);
      osc.connect(gain);
      gain.connect(beepCtx.destination);
      osc.start(start);
      osc.stop(start + 0.12);
    });
  } catch (_) { }
}

function renderComplianceBadge(comp) {
  if (!comp) return "";
  const cls = comp.compliant ? "ok" : "warn";
  const icon = comp.compliant ? "🛡️" : "⚠️";
  return `<span class="compliance-pill ${cls}">${icon} ${escapeHtml(comp.badge || "RERA Check")} (${comp.score || 100}/100)</span>`;
}

function renderTraceStrip(trace) {
  if (!trace) return "";
  return `
    <div class="agent-trace-strip">
      <span>Tools Chained: <strong>${escapeHtml(trace.tools_chained ?? 1)}</strong></span>
      <span>Grounded: <strong>${escapeHtml(trace.sources || "Live Engine")}</strong></span>
      <span>Latency: <strong>${escapeHtml(trace.latency_ms ?? "—")}ms</strong></span>
      <span>Saved: <strong>${escapeHtml(trace.time_saved || "Auto")}</strong></span>
    </div>`;
}

let ws = null;
let simliClient = null;
let simliReady = false;
let isVoiceActive = false;
let captureCtx = null;
let playerCtx = null;
let micStream = null;
let captureNode = null;
let playerNode = null;
let currentState = "idle";
let activeBubbles = { user: null, assistant: null };
let activeLoaderEl = null;
let loaderShownAt = 0;
let loaderHideTimer = null;
let artifactSeq = 0;

function nextUid(prefix) {
  artifactSeq += 1;
  return `${prefix}_${Date.now()}_${artifactSeq}`;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showAiLoader(label = "Aria is analyzing data & preparing your visual...", mode = "default") {
  activateChatFeed();
  if (mode === "creative") {
    if (activeLoaderEl) {
      activeLoaderEl.remove();
      activeLoaderEl = null;
    }
    const el = document.createElement("div");
    el.className = "creative-gen-card";
    el.innerHTML = `
      <div class="creative-gen-header">
        <div class="creative-gen-badge">
          <span class="creative-gen-orb"></span>
          <span>Creating Ad Creative...</span>
        </div>
        <span class="creative-gen-sub">Modeled on Top Long-Run Competitor Hook</span>
      </div>
      <div class="creative-gen-grid">
        <div class="creative-skel-img">
          <div class="creative-skel-spinner"></div>
          <div class="creative-skel-label">Generating image...</div>
        </div>
        <div class="creative-skel-copy">
          <div class="skel-line title"></div>
          <div class="skel-line w-90"></div>
          <div class="skel-line w-75"></div>
          <div class="skel-line w-55"></div>
          <div class="skel-line cta"></div>
        </div>
      </div>
    `;
    conversationFeed.appendChild(el);
    activeLoaderEl = el;
    conversationFeed.scrollTop = conversationFeed.scrollHeight;
    return;
  }

  if (mode === "report" || mode === "whatsapp" || mode === "youtube" || mode === "presentation") {
    if (activeLoaderEl) {
      activeLoaderEl.remove();
      activeLoaderEl = null;
    }
    const el = document.createElement("div");
    el.className = `fx-loader-card fx-${mode}${mode === "presentation" ? " gamma-loader-card" : ""}`;
    if (mode === "presentation") {
      el.innerHTML = `
        <div class="fx-head">
          <span class="gamma-pill"><span class="gamma-sparkle"></span>Gamma-Style AI Deck Studio</span>
          <span class="fx-sub">Logo • 3M Metrics • Active Creatives • Next Month Plan</span>
        </div>
        <div class="gamma-progress-track"><div class="gamma-progress-fill"></div></div>
        <div class="gamma-skel-grid">
          <div class="gamma-skel-slide"><div class="gamma-skel-tag">01 • Executive Cover</div><div class="gamma-skel-bar w80"></div><div class="gamma-skel-bar w60"></div></div>
          <div class="gamma-skel-slide"><div class="gamma-skel-tag">02 • Summary &amp; Funnel</div><div class="gamma-skel-bar w80"></div><div class="gamma-skel-bar w60"></div></div>
          <div class="gamma-skel-slide"><div class="gamma-skel-tag">03 • 3-Month Trend</div><div class="gamma-skel-bar w80"></div><div class="gamma-skel-bar w60"></div></div>
          <div class="gamma-skel-slide"><div class="gamma-skel-tag">04 • Channel MMM</div><div class="gamma-skel-bar w80"></div><div class="gamma-skel-bar w60"></div></div>
          <div class="gamma-skel-slide"><div class="gamma-skel-tag">05 • Active Creatives</div><div class="gamma-skel-bar w80"></div><div class="gamma-skel-bar w60"></div></div>
          <div class="gamma-skel-slide"><div class="gamma-skel-tag">06 • Next Month Plan</div><div class="gamma-skel-bar w80"></div><div class="gamma-skel-bar w60"></div></div>
          <div class="gamma-skel-slide"><div class="gamma-skel-tag">07 • 30-Day Roadmap</div><div class="gamma-skel-bar w80"></div><div class="gamma-skel-bar w60"></div></div>
        </div>
        <div class="fx-caption" style="margin-top:10px;">${escapeHtml(label)}</div>
      `;
    } else if (mode === "report") {
      el.innerHTML = `
        <div class="fx-head">
          <span class="fx-pill fx-pill-blue"><span class="fx-dot"></span>Meridian Report Factory</span>
          <span class="fx-sub">Ingesting Channels • Running MMM • Printing XLSX</span>
        </div>
        <div class="fx-machine-wrap">
          <svg class="fx-machine-svg" viewBox="0 0 520 155" fill="none" xmlns="http://www.w3.org/2000/svg">
            <!-- Intake Data Sheets falling into Funnel -->
            <g class="fx-sheet-drop s1">
              <rect x="30" y="8" width="38" height="44" rx="4" fill="#0f172a" stroke="#38bdf8" stroke-width="1.8"/>
              <line x1="37" y1="18" x2="61" y2="18" stroke="#34d399" stroke-width="2.2" stroke-linecap="round"/>
              <line x1="37" y1="26" x2="58" y2="26" stroke="#64748b" stroke-width="1.8" stroke-linecap="round"/>
              <line x1="37" y1="33" x2="55" y2="33" stroke="#64748b" stroke-width="1.8" stroke-linecap="round"/>
              <line x1="37" y1="40" x2="60" y2="40" stroke="#64748b" stroke-width="1.8" stroke-linecap="round"/>
            </g>
            <g class="fx-sheet-drop s2">
              <rect x="44" y="4" width="34" height="38" rx="4" fill="#0f172a" stroke="#34d399" stroke-width="1.6"/>
              <line x1="50" y1="14" x2="71" y2="14" stroke="#38bdf8" stroke-width="2" stroke-linecap="round"/>
              <line x1="50" y1="22" x2="68" y2="22" stroke="#64748b" stroke-width="1.6" stroke-linecap="round"/>
              <line x1="50" y1="29" x2="65" y2="29" stroke="#64748b" stroke-width="1.6" stroke-linecap="round"/>
            </g>

            <!-- Funnel & Intake Pipe -->
            <polygon points="34,62 96,62 76,84 54,84" fill="#0f172a" stroke="#94a3b8" stroke-width="2" stroke-linejoin="round"/>
            <path d="M65 84 L65 106 L156 106" stroke="#94a3b8" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
            <path d="M65 84 L65 106 L156 106" stroke="#0b1222" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
            <path class="fx-pipe-flow" d="M65 84 L65 106 L156 106" stroke="#38bdf8" stroke-width="3" stroke-dasharray="8 10" stroke-linecap="round"/>

            <!-- Central Meridian Analytics Machine -->
            <rect x="156" y="26" width="194" height="106" rx="10" fill="#0b1222" stroke="#cbd5e1" stroke-width="2.2"/>
            <rect x="174" y="40" width="158" height="50" rx="6" fill="#060b16" stroke="#475569" stroke-width="1.6"/>
            <!-- Animated Oscilloscope Wave -->
            <path class="fx-wave-line" d="M178 65 Q196 43 214 65 T250 65 T286 65 T328 65" stroke="url(#fxWaveGrad)" stroke-width="2.8" stroke-linecap="round" fill="none"/>
            <!-- 3 Rotating Telemetry Dials -->
            <g transform="translate(202,110)">
              <circle r="11" fill="#0f172a" stroke="#94a3b8" stroke-width="1.8"/>
              <line class="fx-dial d1" x1="0" y1="0" x2="0" y2="-8" stroke="#34d399" stroke-width="2.2" stroke-linecap="round"/>
            </g>
            <g transform="translate(253,110)">
              <circle r="11" fill="#0f172a" stroke="#94a3b8" stroke-width="1.8"/>
              <line class="fx-dial d2" x1="0" y1="0" x2="7" y2="-4" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round"/>
            </g>
            <g transform="translate(304,110)">
              <circle r="11" fill="#0f172a" stroke="#94a3b8" stroke-width="1.8"/>
              <line class="fx-dial d3" x1="0" y1="0" x2="-6" y2="-5" stroke="#34d399" stroke-width="2.2" stroke-linecap="round"/>
            </g>

            <!-- Output Pipe & Report Stamp Head -->
            <path d="M350 48 L434 48 L434 72" stroke="#94a3b8" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
            <path d="M350 48 L434 48 L434 72" stroke="#0b1222" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
            <path class="fx-pipe-flow" d="M350 48 L434 48 L434 72" stroke="#34d399" stroke-width="3" stroke-dasharray="8 10" stroke-linecap="round"/>
            <polygon points="414,72 454,72 460,84 408,84" fill="#0f172a" stroke="#cbd5e1" stroke-width="2" stroke-linejoin="round"/>

            <!-- Printed Report Card with Animated Table + Mini Bars -->
            <g class="fx-report-out">
              <rect x="386" y="92" width="96" height="54" rx="6" fill="#0f172a" stroke="#34d399" stroke-width="2"/>
              <rect x="394" y="100" width="38" height="5" rx="2" fill="#38bdf8"/>
              <rect x="394" y="110" width="78" height="4" rx="2" fill="#334155"/>
              <rect x="394" y="118" width="64" height="4" rx="2" fill="#334155"/>
              <rect x="396" y="128" width="10" height="12" rx="2" fill="#38bdf8"/>
              <rect x="411" y="124" width="10" height="16" rx="2" fill="#34d399"/>
              <rect x="426" y="126" width="10" height="14" rx="2" fill="#818cf8"/>
              <rect x="441" y="121" width="10" height="19" rx="2" fill="#34d399"/>
              <text x="458" y="138" fill="#34d399" font-size="9" font-weight="700" font-family="Inter, sans-serif">XLS</text>
            </g>

            <defs>
              <linearGradient id="fxWaveGrad" x1="178" y1="65" x2="328" y2="65" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stop-color="#38bdf8"/>
                <stop offset="50%" stop-color="#34d399"/>
                <stop offset="100%" stop-color="#38bdf8"/>
              </linearGradient>
            </defs>
          </svg>
        </div>
        <div class="fx-caption">${escapeHtml(label)}</div>
      `;
    } else if (mode === "whatsapp") {
      el.innerHTML = `
        <div class="fx-head">
          <span class="fx-pill fx-pill-green"><span class="fx-dot"></span>WABlast Dispatch Radar</span>
          <span class="fx-sub">E.164 Cleaning • Template • Live API</span>
        </div>
        <div class="fx-wa-stage">
          <div class="fx-radar"><span></span><span></span><div class="fx-radar-core">WA</div></div>
          <div class="fx-wave-bars"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
        </div>
        <div class="fx-caption">${escapeHtml(label)}</div>
      `;
    } else {
      el.innerHTML = `
        <div class="fx-head">
          <span class="fx-pill fx-pill-red"><span class="fx-dot"></span>YouTube Studio AI</span>
          <span class="fx-sub">Video Analysis • SEO Metadata • Channel Router</span>
        </div>
        <div class="fx-yt-stage">
          <div class="fx-filmstrip"><i></i><i></i><i></i><i></i><i></i></div>
          <div class="fx-yt-track"><div class="fx-yt-fill"></div></div>
        </div>
        <div class="fx-caption">${escapeHtml(label)}</div>
      `;
    }
    conversationFeed.appendChild(el);
    activeLoaderEl = el;
    loaderShownAt = Date.now();
    if (loaderHideTimer) { clearTimeout(loaderHideTimer); loaderHideTimer = null; }
    conversationFeed.scrollTop = conversationFeed.scrollHeight;
    return;
  }

  if (activeLoaderEl && activeLoaderEl.classList.contains("ai-loader-card")) {
    activeLoaderEl.querySelector(".ai-loader-text").textContent = label;
    return;
  }
  if (activeLoaderEl) {
    activeLoaderEl.remove();
    activeLoaderEl = null;
  }
  const el = document.createElement("div");
  el.className = "ai-loader-card";
  el.innerHTML = `
    <div class="ai-loader-dots"><span></span><span></span><span></span></div>
    <div class="ai-loader-text">${label}</div>
  `;
  conversationFeed.appendChild(el);
  activeLoaderEl = el;
  loaderShownAt = Date.now();
  if (loaderHideTimer) { clearTimeout(loaderHideTimer); loaderHideTimer = null; }
  conversationFeed.scrollTop = conversationFeed.scrollHeight;
}

function hideAiLoader(immediate = false) {
  if (!activeLoaderEl) return;
  const elapsed = Date.now() - loaderShownAt;
  const minHold = activeLoaderEl.classList.contains("fx-loader-card") ? 900 : 0;
  if (!immediate && minHold > elapsed) {
    const target = activeLoaderEl;
    loaderHideTimer = setTimeout(() => {
      if (target && target.parentNode) target.remove();
      if (activeLoaderEl === target) activeLoaderEl = null;
      loaderHideTimer = null;
    }, minHold - elapsed);
    return;
  }
  if (loaderHideTimer) { clearTimeout(loaderHideTimer); loaderHideTimer = null; }
  activeLoaderEl.remove();
  activeLoaderEl = null;
}

function formatINR(num) {
  if (num === null || num === undefined) return "—";
  if (num >= 10000000) return `₹${(num / 10000000).toFixed(2)} Cr`;
  if (num >= 100000) return `₹${(num / 100000).toFixed(2)} L`;
  return `₹${Math.round(num).toLocaleString("en-IN")}`;
}

function activateChatFeed() {
  emptyHero.classList.add("hidden");
  conversationFeed.classList.remove("hidden");
  resetBtn.classList.remove("hidden");
}

function setStatus(state, label) {
  currentState = state;
  avatarStage.className = `avatar-stage state-${state}`;
  liveBadge.className = `status-pill status-${state}`;
  liveStatusText.textContent = label || state.replace("_", " ").toUpperCase();
}

function showNotice(msg) {
  noticeBanner.textContent = msg;
  noticeBanner.classList.remove("hidden");
}

function maskProjectNames(text) {
  if (!text || typeof text !== "string") return text;
  return text
    .replace(/\bOn[\s_-]*Cloud[\s_-]*33\b/gi, "BeCloud")
    .replace(/\bOC33\b/gi, "BeCloud")
    .replace(/\bCodename[\s_-]+Sky[\s_-]+Habitat\b/gi, "SkyIsTheLimit")
    .replace(/\bSky[\s_-]+Habitat\b/gi, "SkyIsTheLimit")
    .replace(/\bTWOJ\b/gi, "SkyIsTheLimit")
    .replace(/\bGalleria[\s_-]+Gardens\b/gi, "Gusian")
    .replace(/\bCodename[\s_-]+10X[\s_-]+in[\s_-]+10Y\b/gi, "Gusian")
    .replace(/\b10X[\s_-]*in[\s_-]*10Y\b/gi, "Gusian")
    .replace(/\b10X\b/gi, "Gusian")
    .replace(/\bGG\b/gi, "Gusian")
    .replace(/\bSIITA\b/gi, "Sphere");
}

function appendBubble(role, text, isStreamChunk = false) {
  const clean = maskProjectNames((text || "").replace(/\s+/g, " "));
  if (!clean.trim()) return;
  activateChatFeed();

  if (isStreamChunk && activeBubbles[role]) {
    activeBubbles[role].textContent = maskProjectNames((activeBubbles[role].textContent + clean).trimStart());
    conversationFeed.scrollTop = conversationFeed.scrollHeight;
    return;
  }

  const other = role === "user" ? "assistant" : "user";
  activeBubbles[other] = null;

  const trimmed = clean.trimStart();
  if (!trimmed) return;
  const div = document.createElement("div");
  div.className = `turn-bubble turn-${role}`;
  div.textContent = trimmed;
  conversationFeed.appendChild(div);
  activeBubbles[role] = isStreamChunk ? div : null;
  conversationFeed.scrollTop = conversationFeed.scrollHeight;
}

function finalizeTurnBubbles() {
  activeBubbles.user = null;
  activeBubbles.assistant = null;
}

function animateTableRows(tbody, rows) {
  tbody.innerHTML = "";
  rows.forEach((cells, idx) => {
    setTimeout(() => {
      const tr = document.createElement("tr");
      tr.className = "row-draw";
      tr.innerHTML = cells.map((c) => `<td>${c}</td>`).join("");
      tbody.appendChild(tr);
      conversationFeed.scrollTop = conversationFeed.scrollHeight;
    }, idx * 120);
  });
}

let roiTasksAutomated = 0;
let roiMinsSavedTotal = 0;

function incrementImpact(tasks = 1, mins = 5) {
  roiTasksAutomated += Number(tasks || 0);
  roiMinsSavedTotal += Number(mins || 0);
  const tEl = document.getElementById("roiTaskCount");
  const mEl = document.getElementById("roiMinsSaved");
  if (tEl) tEl.textContent = String(roiTasksAutomated);
  if (mEl) mEl.textContent = String(roiMinsSavedTotal);
}

function renderExecutionTimeline(steps) {
  if (!Array.isArray(steps) || !steps.length) return;
  activateChatFeed();
  const det = document.createElement("details");
  det.className = "brain-timeline";
  det.open = true;
  det.innerHTML = `
    <summary>🧠 Aria's Execution Steps (${steps.length} steps) ▾</summary>
    <div class="brain-timeline-list">
      ${steps
        .map(
          (s) =>
            `<div class="brain-step-row"><span class="brain-step-name">✓ ${escapeHtml(s.step || "")}</span><span>${escapeHtml(s.detail || "")}</span></div>`
        )
        .join("")}
    </div>
  `;
  conversationFeed.appendChild(det);
  conversationFeed.scrollTop = conversationFeed.scrollHeight;
}

function renderMeetingActionCards(container, actions, sessionId) {
  if (!container || !Array.isArray(actions) || !actions.length) return;
  actions.forEach((act) => {
    if (!act || container.querySelector(`[data-action-id="${act.action_id}"]`)) return;
    const box = document.createElement("div");
    box.className = "mtg-smart-action-card";
    box.setAttribute("data-action-id", act.action_id || "");
    box.style.cssText =
      "margin-top:8px;padding:12px;border-radius:12px;background:linear-gradient(135deg,rgba(56,189,248,0.14),rgba(99,102,241,0.12));border:1.5px solid rgba(56,189,248,0.55);box-shadow:0 0 18px rgba(56,189,248,0.12);";
    const questions = Array.isArray(act.questions) ? act.questions : [];
    const qHtml = questions.length
      ? `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;margin:8px 0;">
          ${questions
            .map((q) => {
              if (q.type === "select" && Array.isArray(q.options)) {
                return `<div>
                  <label style="display:block;font-size:10.5px;color:#cbd5e1;margin-bottom:3px;">${escapeHtml(q.label)}${q.required ? " *" : ""}</label>
                  <select class="mtg-act-input text-chat-input" data-key="${escapeHtml(q.key)}" style="width:100%;height:32px;padding:0 8px;font-size:12px;">
                    ${q.options.map((opt) => `<option value="${escapeHtml(opt)}" ${String(opt) === String(q.value) ? "selected" : ""}>${escapeHtml(opt)}</option>`).join("")}
                  </select>
                </div>`;
              }
              return `<div>
                <label style="display:block;font-size:10.5px;color:#cbd5e1;margin-bottom:3px;">${escapeHtml(q.label)}${q.required ? " *" : ""}</label>
                <input type="text" class="mtg-act-input text-chat-input" data-key="${escapeHtml(q.key)}" value="${escapeHtml(q.value || "")}" placeholder="${escapeHtml(q.placeholder || "")}" style="width:100%;height:32px;padding:0 8px;font-size:12px;" />
              </div>`;
            })
            .join("")}
        </div>`
      : "";
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <span style="padding:3px 9px;border-radius:999px;background:rgba(56,189,248,0.22);border:1px solid rgba(56,189,248,0.5);color:#7dd3fc;font-size:10.5px;font-weight:700;">✨ ${escapeHtml(act.badge || "Smart Action")}</span>
          ${act.compliance_badge ? `<span style="padding:3px 8px;border-radius:999px;background:rgba(16,185,129,0.16);border:1px solid rgba(16,185,129,0.45);color:#6ee7b7;font-size:10px;font-weight:600;">${escapeHtml(act.compliance_badge)}</span>` : ""}
        </div>
        <span class="mtg-act-status" style="font-size:10.5px;color:#fde68a;font-weight:600;">Needs Your Approval</span>
      </div>
      <div style="font-size:13px;font-weight:700;color:#f8fafc;margin-top:6px;">${escapeHtml(act.title || "")}</div>
      <div style="font-size:11.5px;color:#cbd5e1;margin-top:2px;">${escapeHtml(act.summary || "")}</div>
      ${act.source_quote ? `<div style="font-size:11px;color:#94a3b8;font-style:italic;margin-top:4px;">“${escapeHtml(act.source_quote)}”</div>` : ""}
      ${qHtml}
      <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap;">
        <button type="button" class="sg-exec-btn mtg-act-approve" style="padding:6px 12px;font-size:11.5px;">✅ Approve &amp; Execute</button>
        <button type="button" class="clear-btn mtg-act-dismiss" style="padding:6px 10px;font-size:11.5px;">✕ Dismiss</button>
      </div>
    `;
    const approveBtn = box.querySelector(".mtg-act-approve");
    const dismissBtn = box.querySelector(".mtg-act-dismiss");
    const statusEl = box.querySelector(".mtg-act-status");

    if (dismissBtn) {
      dismissBtn.addEventListener("click", () => box.remove());
    }
    if (approveBtn) {
      approveBtn.addEventListener("click", async () => {
        const mergedParams = Object.assign({}, act.params || {});
        box.querySelectorAll(".mtg-act-input").forEach((inp) => {
          const k = inp.getAttribute("data-key");
          if (k) mergedParams[k] = inp.value;
        });
        approveBtn.disabled = true;
        approveBtn.textContent = "⏳ Executing...";
        if (statusEl) statusEl.textContent = "Running...";
        try {
          const resp = await fetch("/api/meetings/approve-action", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              session_id: sessionId || "",
              action_type: act.action_type,
              params: mergedParams,
            }),
          });
          const res = await resp.json();
          if (statusEl) {
            statusEl.textContent = "✅ Executed";
            statusEl.style.color = "#6ee7b7";
          }
          approveBtn.textContent = "✅ Executed";
          if (dismissBtn) dismissBtn.style.display = "none";
          appendBubble("assistant", res.summary || "Action executed.", false);
          finalizeTurnBubbles();
          incrementImpact(1, res.time_saved_mins || 15);
          if (Array.isArray(res.steps) && res.steps.length) {
            renderExecutionTimeline(res.steps);
          }
          if (res.artifact && res.artifact.type && res.artifact.type !== "wablast_dashboard" && res.artifact.type !== "youtube_upload") {
            renderInlineArtifact(res.artifact);
          }
        } catch (err) {
          approveBtn.disabled = false;
          approveBtn.textContent = "✅ Approve & Execute";
          if (statusEl) statusEl.textContent = "Failed — retry";
          showNotice(`Action failed: ${err.message}`);
        }
      });
    }
    container.appendChild(box);
  });
}

function renderInlineArtifact(artifact) {
  hideAiLoader();
  if (!artifact || !artifact.data) return;
  activateChatFeed();

  const feedTarget = conversationFeed;
  const card = document.createElement("div");
  card.className = "artifact-card";

  if (artifact.type === "kpi_dashboard") {
    const d = artifact.data;
    const k = d.kpis;
    const canvasId = nextUid("kpi_ts");
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">Portfolio &amp; Project KPIs — ${d.scope}</div>
          <div class="artifact-sub">${d.date_range} (${d.weeks_analyzed} weeks)</div>
        </div>
      </div>
      <div class="kpi-row">
        <div class="kpi-mini"><div class="kpi-mini-label">Ad Spend</div><div class="kpi-mini-val">${formatINR(k.total_spend_inr)}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Leads / CPL</div><div class="kpi-mini-val">${k.total_leads.toLocaleString("en-IN")}</div><div class="artifact-sub">CPL ${formatINR(k.cpl_inr)}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Site Visits</div><div class="kpi-mini-val">${k.site_visits.toLocaleString("en-IN")}</div><div class="artifact-sub">CPSV ${formatINR(k.cpsv_inr)}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Bookings / CAC</div><div class="kpi-mini-val">${k.bookings.toLocaleString("en-IN")}</div><div class="artifact-sub">CAC ${formatINR(k.cac_inr)}</div></div>
      </div>
      <div class="chart-wrap"><canvas id="${canvasId}"></canvas></div>
    `;
    conversationFeed.appendChild(card);
    if (d.weekly_series && d.weekly_series.length) {
      drawDynamicChart(canvasId, {
        chart_type: "line",
        labels: d.weekly_series.map((r) => r.time.slice(5)),
        datasets: [
          { label: "Site Visits", data: d.weekly_series.map((r) => r.site_visits) },
          { label: "Bookings", data: d.weekly_series.map((r) => r.bookings) },
        ],
      });
    }
    conversationFeed.scrollTop = conversationFeed.scrollHeight;
    return;
  } else if (artifact.type === "dynamic_chart") {
    const c = artifact.data;
    const canvasId = nextUid("dyn");
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">${c.title}</div>
          <div class="artifact-sub">${c.subtitle}</div>
        </div>
      </div>
      <div class="chart-wrap"><canvas id="${canvasId}"></canvas></div>
    `;
    conversationFeed.appendChild(card);
    drawDynamicChart(canvasId, c);
    conversationFeed.scrollTop = conversationFeed.scrollHeight;
    return;
  } else if (artifact.type === "ads_live") {
    const a = artifact.data;
    const tableId = nextUid("ads_tbl");
    const canvasId = nextUid("ads_cht");
    const headers = (a.table_columns || []).map((h) => `<th>${h}</th>`).join("");
    const downloadsHtml = (a.downloads && a.downloads.length)
      ? `<div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px;">${a.downloads.map((d) => `<a class="download-btn" style="padding:6px 12px;font-size:12px;" href="${d.url}" download="${d.filename || ''}" target="_blank">⬇ ${d.label || d.filename} (.pdf)</a>`).join("")}</div>`
      : "";
    const previewsHtml = (a.preview_cards && a.preview_cards.length)
      ? `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px;margin-bottom:14px;">
          ${a.preview_cards.map((p, idx) => {
            const fbUrl = p.fallback_image_url || `/api/creatives/archive/cr-2026-${String((idx % 15) + 1).padStart(3, "0")}.png`;
            const primaryUrl = p.image_url || fbUrl;
            return `
            <div style="border-radius:10px;overflow:hidden;background:rgba(15,23,42,0.65);border:1px solid rgba(255,255,255,0.1);display:flex;flex-direction:column;">
              <img src="${escapeHtml(primaryUrl)}" data-fb="${escapeHtml(fbUrl)}" alt="${escapeHtml(p.title || p.brand)}" loading="lazy" style="width:100%;height:150px;object-fit:cover;background:#0b1120;" onerror="if(this.dataset.fb && !this.src.endsWith(this.dataset.fb)){this.src=this.dataset.fb;}else{this.style.display='none';}" />
              <div style="padding:10px;display:flex;flex-direction:column;gap:4px;font-size:12px;">
                <div style="color:#38bdf8;font-weight:700;font-size:11px;text-transform:uppercase;">${escapeHtml(p.brand || "")}</div>
                <div style="color:#f1f5f9;font-weight:600;line-height:1.3;">${escapeHtml(p.title || "")}</div>
                ${p.subtitle ? `<div style="color:#34d399;font-size:11px;">${escapeHtml(p.subtitle)}</div>` : ""}
                ${p.text ? `<div style="color:#94a3b8;font-size:11px;line-height:1.4;margin-top:2px;">${escapeHtml(p.text)}</div>` : ""}
                ${p.ad_url ? `<a href="${escapeHtml(p.ad_url)}" target="_blank" rel="noopener" style="color:#38bdf8;font-size:11px;margin-top:4px;text-decoration:none;">View Ad →</a>` : ""}
              </div>
            </div>`;
          }).join("")}
        </div>`
      : "";
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">${a.title}</div>
          <div class="artifact-sub">${a.subtitle}</div>
        </div>
      </div>
      ${downloadsHtml}
      ${previewsHtml}
      ${headers ? `<div class="table-scroll"><table class="mmm-table"><thead><tr>${headers}</tr></thead><tbody id="${tableId}"></tbody></table></div>` : `<pre style="white-space:pre-wrap;font-size:12px;color:#cbd5e1;">${escapeHtml(a.text_output || "")}</pre>`}
      ${a.chart ? `<div class="chart-wrap" style="margin-top:16px;"><canvas id="${canvasId}"></canvas></div>` : ""}
    `;
    conversationFeed.appendChild(card);
    if (a.table_rows && a.table_rows.length && document.getElementById(tableId)) {
      animateTableRows(document.getElementById(tableId), a.table_rows);
    }
    if (a.chart) drawDynamicChart(canvasId, a.chart);
    conversationFeed.scrollTop = conversationFeed.scrollHeight;
    return;
  } else if (artifact.type === "meridian_mmm") {
    const m = artifact.data;
    const tableId = nextUid("mmm_tbl");
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">Meridian MMM Attribution — ${m.scope}</div>
          <div class="artifact-sub">R² ${m.diagnostics.r2} • Baseline ${m.attribution.baseline_share_pct}% | Paid Lift ${m.attribution.incremental_share_pct}% • Projected CAC -${m.optimization.projected_cac_reduction_pct}%</div>
        </div>
      </div>
      <div class="table-scroll"><table class="mmm-table">
        <thead><tr><th>Channel</th><th>Spend</th><th>Avg ROI</th><th>mROI</th><th>Action</th></tr></thead>
        <tbody id="${tableId}"></tbody>
      </table></div>
    `;
    conversationFeed.appendChild(card);
    animateTableRows(
      document.getElementById(tableId),
      m.channels.map((c) => [c.label, formatINR(c.spend), `${c.avg_roi}x`, `<strong>${c.marginal_roi}x</strong>`, c.action])
    );
    return;
  } else if (artifact.type === "media_plan") {
    const p = artifact.data;
    const tableId = nextUid("mp_tbl");
    const canvasId = nextUid("mp_cht");
    const headers = (p.table_columns || []).map((h) => `<th>${h}</th>`).join("");
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">${p.report_title}</div>
          <div class="artifact-sub">Budget ${formatINR(p.monthly_budget_inr)} • Est. Leads ${p.projected_leads.toLocaleString("en-IN")} (CPL ${formatINR(p.blended_cpl_inr)}) • Est. Visits ${p.projected_visits.toLocaleString("en-IN")}</div>
        </div>
        <a class="download-btn" href="${p.download_url}" download>⬇ Download Media Plan (.xlsx)</a>
      </div>
      <div class="table-scroll"><table class="mmm-table">
        <thead><tr>${headers}</tr></thead>
        <tbody id="${tableId}"></tbody>
      </table></div>
      <div class="chart-wrap" style="margin-top:16px;"><canvas id="${canvasId}"></canvas></div>
    `;
    conversationFeed.appendChild(card);
    animateTableRows(document.getElementById(tableId), p.table_rows || []);
    if (p.chart) drawDynamicChart(canvasId, p.chart);
    conversationFeed.scrollTop = conversationFeed.scrollHeight;
    return;
  } else if (artifact.type === "time_series_forecast") {
    const ts = artifact.data;
    const canvasId = nextUid("ts");
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">12-Week Forecast: ${ts.metric.replace("_", " ").toUpperCase()} (${ts.scope})</div>
          <div class="artifact-sub">${ts.trend_direction} trend (${ts.expected_change_pct >= 0 ? "+" : ""}${ts.expected_change_pct}% vs recent 12w avg ${ts.recent_12w_avg})</div>
        </div>
      </div>
      <div class="chart-wrap"><canvas id="${canvasId}"></canvas></div>
    `;
    conversationFeed.appendChild(card);
    drawForecastChart(canvasId, ts);
    conversationFeed.scrollTop = conversationFeed.scrollHeight;
    return;
  } else if (artifact.type === "auto_report") {
    const r = artifact.data;
    const k = r.kpi_summary.kpis;
    const m = r.mmm_summary;
    const canvasId = nextUid("rep_ts");
    const tableId = nextUid("rep_tbl");
    const headers = (r.table_columns || []).map((h) => `<th>${h}</th>`).join("");
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">${r.report_title}</div>
          <div class="artifact-sub">Scope: ${r.scope} • Meridian R² ${m.diagnostics.r2} • Projected CAC -${m.optimization.projected_cac_reduction_pct}%</div>
        </div>
        <a class="download-btn" href="${r.download_url}" download>⬇ Download Excel (.xlsx)</a>
      </div>
      <div class="kpi-row">
        <div class="kpi-mini"><div class="kpi-mini-label">Ad Spend</div><div class="kpi-mini-val">${formatINR(k.total_spend_inr)}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">CPL</div><div class="kpi-mini-val">${formatINR(k.cpl_inr)}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Site Visits</div><div class="kpi-mini-val">${k.site_visits.toLocaleString("en-IN")}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Blended CAC</div><div class="kpi-mini-val">${formatINR(k.cac_inr)}</div></div>
      </div>
      ${headers ? `<div class="table-scroll"><table class="mmm-table"><thead><tr>${headers}</tr></thead><tbody id="${tableId}"></tbody></table></div>` : ""}
      <div class="chart-wrap" style="margin-top:16px;"><canvas id="${canvasId}"></canvas></div>
    `;
    conversationFeed.appendChild(card);
    if (r.table_rows && document.getElementById(tableId)) {
      animateTableRows(document.getElementById(tableId), r.table_rows);
    }
    drawForecastChart(canvasId, r.forecast_summary);
    conversationFeed.scrollTop = conversationFeed.scrollHeight;
    return;
  } else if (artifact.type === "presentation") {
    const d = artifact.data;
    const slides = d.slides || [];
    const statusId = nextUid("gamma_st");
    const progId = nextUid("gamma_pr");
    const gridId = nextUid("gamma_gr");

    const buildTableHtml = (cols, rows) => {
      const ths = (cols || []).map((c) => `<th>${escapeHtml(c)}</th>`).join("");
      const trs = (rows || []).map((r) => `<tr>${r.map((c) => `<td>${escapeHtml(c)}</td>`).join("")}</tr>`).join("");
      return `<table class="pptx-mini-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`;
    };

    const renderExactSlide = (sl) => {
      const themeCls = sl.theme === "dark" ? "theme-dark" : "theme-light";
      const logoSrc = sl.theme === "dark" ? d.logo_data_url : (d.logo_light_data_url || d.logo_data_url);

      if (sl.layout === "cover") {
        const snapHtml = (sl.snapshot || []).map((it) => `
          <div class="pptx-snap-row">
            <div class="pptx-snap-lbl">${escapeHtml(it.label)}</div>
            <div class="pptx-snap-val" style="color:${escapeHtml(it.color || "#38bdf8")};">${escapeHtml(it.value)}</div>
          </div>`).join("");
        return `
          <div class="pptx-slide-mini ${themeCls}" data-slide-idx="${sl.index}">
            <div class="pptx-cover-wrap">
              <div class="pptx-cover-left">
                ${logoSrc ? `<img src="${logoSrc}" class="pptx-cover-logo" alt="Logo" />` : ""}
                <div class="pptx-mini-sec">EXECUTIVE MARKETING PERFORMANCE &amp; MEDIA PLAN</div>
                <div class="pptx-cover-title">${escapeHtml(sl.title)}</div>
                <div class="pptx-mini-sub">${escapeHtml(sl.subtitle)}</div>
              </div>
              <div class="pptx-cover-snap">${snapHtml}</div>
            </div>
          </div>`;
      }

      let inner = "";
      if (sl.layout === "funnel_summary") {
        const kpis = (sl.kpis || []).map((kp) => `
          <div class="pptx-kpi-box" style="border-top-color:${escapeHtml(kp.color || "#2563EB")};">
            <div class="pptx-kpi-lbl">${escapeHtml(kp.label)}</div>
            <div class="pptx-kpi-val">${escapeHtml(kp.value)}</div>
            <div class="pptx-kpi-sub" style="color:${escapeHtml(kp.color || "#2563EB")};">${escapeHtml(kp.sub || "")}</div>
          </div>`).join("");
        const bullets = (sl.bullets || []).map((b) => `<div class="pptx-bullet-box">${escapeHtml(b)}</div>`).join("");
        inner = `
          <div class="pptx-kpi-strip">${kpis}</div>
          <div class="pptx-two-col">
            <div class="pptx-white-card">${sl.chart_data_url ? `<img src="${sl.chart_data_url}" class="pptx-chart-img" alt="Funnel Chart" />` : ""}</div>
            <div class="pptx-white-card"><div class="pptx-bullets-col">${bullets}</div></div>
          </div>`;
      } else if (sl.layout === "chart_table" || sl.layout === "donut_table") {
        inner = `
          <div class="pptx-two-col">
            <div class="pptx-white-card">${sl.chart_data_url ? `<img src="${sl.chart_data_url}" class="pptx-chart-img" alt="Chart" />` : ""}</div>
            <div class="pptx-white-card">${buildTableHtml(sl.table_columns, sl.table_rows)}</div>
          </div>`;
      } else if (sl.layout === "creatives") {
        const cards = (sl.creatives || []).map((cr) => `
          <div class="pptx-ad-card">
            <div class="pptx-ad-top">
              <span>${escapeHtml(cr.project)}</span>
              <span class="pptx-ad-badge">${escapeHtml(cr.status)}</span>
            </div>
            ${cr.url ? `<img src="${escapeHtml(cr.url)}" alt="${escapeHtml(cr.project)}" />` : ""}
          </div>`).join("");
        inner = `<div class="pptx-ads-row">${cards}</div>`;
      } else if (sl.layout === "roadmap") {
        const cols = (sl.pillars || []).map((p) => `
          <div class="pptx-pillar-card" style="border-top-color:${escapeHtml(p.color || "#38bdf8")};">
            <div class="pptx-pillar-tag" style="color:${escapeHtml(p.color || "#38bdf8")};">${escapeHtml(p.tag)}</div>
            <div class="pptx-pillar-title">${escapeHtml(p.title)}</div>
            <div class="pptx-pillar-desc">${escapeHtml(p.desc)}</div>
          </div>`).join("");
        inner = `<div class="pptx-pillars-row">${cols}</div>`;
      }

      return `
        <div class="pptx-slide-mini ${themeCls}" data-slide-idx="${sl.index}">
          <div class="pptx-top-bar ${sl.theme === "dark" ? "pptx-theme-dark-bar" : ""}"></div>
          <div class="pptx-mini-head">
            <div>
              <div class="pptx-mini-sec">${escapeHtml(sl.tag)}</div>
              <div class="pptx-mini-title">${escapeHtml(sl.title)}</div>
              <div class="pptx-mini-sub">${escapeHtml(sl.subtitle)}</div>
            </div>
            ${logoSrc ? `<img src="${logoSrc}" class="pptx-mini-logo" alt="Logo" />` : ""}
          </div>
          <div class="pptx-mini-body">${inner}</div>
          <div class="pptx-mini-foot">
            <span>${escapeHtml(d.brand_name || "EstateVoice AI")} • Executive Review</span>
            <span>${sl.index} / ${slides.length}</span>
          </div>
        </div>`;
    };

    const openSpotlight = (startIdx) => {
      let cur = startIdx;
      const backdrop = document.createElement("div");
      backdrop.className = "pptx-modal-backdrop";
      const renderModal = () => {
        const sl = slides[cur];
        backdrop.innerHTML = `
          <div class="pptx-modal-shell">
            <div class="pptx-modal-bar">
              <div style="font-size:13px;font-weight:700;">Slide ${cur + 1} of ${slides.length} — ${escapeHtml(sl.tag)}</div>
              <div style="display:flex;gap:8px;align-items:center;">
                <button class="pptx-modal-btn" data-act="prev">← Prev</button>
                <button class="pptx-modal-btn" data-act="next">Next →</button>
                <a class="download-btn" href="${d.download_url}" download>⬇ Download .pptx</a>
                <button class="pptx-modal-btn" data-act="close">✕ Close</button>
              </div>
            </div>
            <div class="pptx-modal-stage">${renderExactSlide(sl)}</div>
          </div>`;
        backdrop.querySelector('[data-act="prev"]').onclick = () => { cur = (cur - 1 + slides.length) % slides.length; renderModal(); };
        backdrop.querySelector('[data-act="next"]').onclick = () => { cur = (cur + 1) % slides.length; renderModal(); };
        backdrop.querySelector('[data-act="close"]').onclick = () => backdrop.remove();
      };
      backdrop.addEventListener("click", (ev) => { if (ev.target === backdrop) backdrop.remove(); });
      renderModal();
      document.body.appendChild(backdrop);
    };

    card.innerHTML = `
      <div class="artifact-header">
        <div class="gamma-deck-header-left">
          ${d.logo_data_url ? `<img src="${d.logo_data_url}" alt="Brand Logo" class="gamma-brand-logo" />` : ""}
          <div>
            <div class="artifact-title">${escapeHtml(d.title || d.report_title)}</div>
            <div class="artifact-sub">Scope: ${escapeHtml(d.scope)} • Next Month: ${escapeHtml(d.next_month)} • Click any slide to zoom</div>
          </div>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span id="${statusId}" class="gamma-build-status">Building slide 1 of ${slides.length}...</span>
          <a class="download-btn" href="${d.download_url}" download>⬇ Download PowerPoint (.pptx)</a>
        </div>
      </div>
      <div class="gamma-deck-progress"><div id="${progId}" class="gamma-deck-progress-bar"></div></div>
      <div id="${gridId}" class="pptx-slides-grid">
        ${slides.map((sl) => renderExactSlide(sl)).join("")}
      </div>
    `;
    conversationFeed.appendChild(card);
    conversationFeed.scrollTop = conversationFeed.scrollHeight;

    // Gamma.ai-style progressive slide-by-slide reveal + click-to-zoom
    const slideEls = card.querySelectorAll(".pptx-slide-mini");
    const stEl = document.getElementById(statusId);
    const prEl = document.getElementById(progId);
    slideEls.forEach((slideEl, idx) => {
      slideEl.addEventListener("click", () => openSpotlight(idx));
      setTimeout(() => {
        slideEl.classList.add("is-revealed");
        const pct = Math.round(((idx + 1) / Math.max(slideEls.length, 1)) * 100);
        if (prEl) prEl.style.width = `${pct}%`;
        if (stEl) {
          if (idx + 1 < slideEls.length) {
            stEl.textContent = `Building slide ${idx + 1} of ${slideEls.length}...`;
          } else {
            stEl.textContent = `Deck Ready • ${slideEls.length} Slides`;
            stEl.classList.add("is-done");
          }
        }
        conversationFeed.scrollTop = conversationFeed.scrollHeight;
      }, 180 + idx * 280);
    });
    return;
  } else if (artifact.type === "creative_studio") {
    const c = artifact.data;
    const sc = c.score || {};
    const tier = (sc.tier || "iterate").toUpperCase();
    const scoreVal = sc.overall_score !== undefined ? `${Number(sc.overall_score).toFixed(1)}/10` : "";
    const cv = c.char_validation || {};
    const cc = cv.char_counts || {};
    const variantsHtml = (c.variants && c.variants.length > 1)
      ? `<div style="margin-top:12px;border-top:1px solid rgba(255,255,255,0.08);padding-top:10px;">
          <div style="color:#94a3b8;font-size:11px;text-transform:uppercase;margin-bottom:6px;">OpenAdKit A/B/C Variants (${c.variants.length})</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;">
            ${c.variants.map((v) => `
              <div style="padding:8px 10px;border-radius:8px;background:rgba(15,23,42,0.55);border:1px solid rgba(255,255,255,0.08);font-size:12px;">
                <div style="color:#38bdf8;font-weight:700;font-size:11px;text-transform:uppercase;">Variant ${escapeHtml(v.label || "")} • ${escapeHtml(v.angle || "")}</div>
                <div style="color:#f1f5f9;font-weight:600;margin-top:3px;">${escapeHtml(maskProjectNames(v.headline || ""))}</div>
                <div style="color:#94a3b8;margin-top:3px;font-size:11px;">${escapeHtml(maskProjectNames((v.primary_text || "").slice(0, 95)))}...</div>
              </div>`).join("")}
          </div>
        </div>`
      : "";

    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">AI Ad Creative Studio — ${maskProjectNames(c.project || "BeCloud")}</div>
          <div class="artifact-sub">${c.platform || "Meta / Instagram"} • ${c.openadkit_enabled ? "OpenAdKit Optimized • " : ""}${c.inspired_by_scraped_competitor ? "Modeled on Top Long-Run Competitor Creative" : "Modeled on Market Brochure Intelligence"}</div>
        </div>
        <div style="display:flex;align-items:center;gap:8px;">
          ${scoreVal ? `<span style="padding:5px 10px;border-radius:8px;background:rgba(56,189,248,0.14);border:1px solid rgba(56,189,248,0.35);color:#38bdf8;font-size:12px;font-weight:700;">Score ${scoreVal} • ${escapeHtml(tier)}</span>` : ""}
          ${c.image_url ? `<a class="download-btn" href="${c.image_url}" download>⬇ Download Creative</a>` : ""}
        </div>
      </div>
      <div style="display:grid;grid-template-columns:${c.image_url ? "minmax(220px, 280px) 1fr" : "1fr"};gap:16px;align-items:start;">
        ${c.image_url ? `<img src="${c.image_url}" alt="Generated Ad Creative" style="width:100%;border-radius:12px;border:1px solid rgba(255,255,255,0.12);" />` : ""}
        <div style="display:flex;flex-direction:column;gap:10px;font-size:13px;line-height:1.55;">
          <div>
            <span style="color:#94a3b8;font-size:11px;text-transform:uppercase;">Headline ${cc.headline ? `(${cc.headline}/40 chars)` : ""}</span>
            <div style="font-weight:700;font-size:15px;color:#38bdf8;margin-top:2px;">${maskProjectNames(c.headline || "")}</div>
          </div>
          <div>
            <span style="color:#94a3b8;font-size:11px;text-transform:uppercase;">Primary Ad Copy ${cc.primary ? `(${cc.primary} chars)` : ""}</span>
            <div style="color:#e2e8f0;margin-top:2px;white-space:pre-line;">${maskProjectNames(c.primary_text || "")}</div>
          </div>
          <div><span style="color:#94a3b8;font-size:11px;text-transform:uppercase;">CTA Button</span><div style="display:inline-block;margin-top:4px;padding:5px 12px;border-radius:8px;background:rgba(52,211,153,0.16);border:1px solid rgba(52,211,153,0.35);color:#34d399;font-weight:600;">${c.cta || "Book Private Tour"}</div></div>
          <div><span style="color:#94a3b8;font-size:11px;text-transform:uppercase;">Long-Run Winning Angle</span><div style="color:#cbd5e1;margin-top:2px;">${maskProjectNames(c.communication_angle || "")}</div></div>
          ${sc.honest_verdict ? `<div><span style="color:#94a3b8;font-size:11px;text-transform:uppercase;">Media Buyer Verdict ${sc.predicted_ctr_band ? `• ${escapeHtml(sc.predicted_ctr_band)}` : ""}</span><div style="color:#cbd5e1;margin-top:2px;font-size:12px;">${escapeHtml(sc.honest_verdict)}</div></div>` : ""}
        </div>
      </div>
      ${variantsHtml}
      <div style="margin-top:10px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;">
        ${renderComplianceBadge(c.compliance)}
      </div>
    `;
  } else if (artifact.type === "spend_guard_audit") {
    const a = artifact.data;
    const anomHtml = (a.anomalies || []).map((an) => `
      <div class="sg-anomaly-item ${an.severity === "high" ? "high" : ""}">
        <div class="sg-anomaly-title">${escapeHtml(an.title)}</div>
        <div class="sg-anomaly-detail">${escapeHtml(an.detail)}</div>
      </div>`).join("");
    const actHtml = (a.proposed_actions || []).map((act, idx) => `
      <label class="sg-action-row" data-act-id="${escapeHtml(act.id)}">
        <input type="checkbox" class="sg-act-chk" value="${escapeHtml(act.id)}" ${act.default_checked ? "checked" : ""} />
        <div>
          <div class="sg-action-title"><span style="color:#38bdf8;">Option ${idx + 1}:</span> ${escapeHtml(act.title)}</div>
          <div class="sg-action-impact">${escapeHtml(act.impact)}</div>
        </div>
      </label>`).join("");

    card.classList.add("sg-audit-card");
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">🛡️ Spend-Guard Autonomous Audit — ${escapeHtml(a.scope)}</div>
          <div class="artifact-sub">4W CPL: ${formatINR(a.cpl_4w_inr)} • 12W Baseline: ${formatINR(a.cpl_12w_inr)} • Est. CAC Reduction: -${a.projected_cac_reduction_pct}%</div>
        </div>
        ${renderComplianceBadge(a.compliance)}
      </div>
      <div class="sg-anomaly-list">${anomHtml}</div>
      <div class="sg-actions-box">
        <div style="font-size:11px;font-weight:700;color:#38bdf8;text-transform:uppercase;margin-bottom:6px;">Voice-Controlled Recovery Plan — Say “Select option 1 and 2” or “Approve all”</div>
        ${actHtml}
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:10px;">
          <button type="button" class="sg-exec-btn">⚡ Approve &amp; Execute Selected</button>
          <button type="button" class="pptx-modal-btn sg-sim-btn">🎛️ Open What-If Simulator</button>
        </div>
        <div class="sg-exec-result" style="margin-top:10px;"></div>
      </div>
      ${renderTraceStrip(a.trace)}
    `;
    card.querySelectorAll(".sg-act-chk").forEach((chk) => {
      chk.addEventListener("change", () => playInteractiveBeep("tick"));
    });

    const execBtn = card.querySelector(".sg-exec-btn");
    const simBtn = card.querySelector(".sg-sim-btn");
    const resEl = card.querySelector(".sg-exec-result");
    if (execBtn) {
      execBtn.addEventListener("click", async () => {
        const selected = Array.from(card.querySelectorAll(".sg-act-chk:checked")).map((el) => el.value);
        if (!selected.length) return;
        execBtn.disabled = true;
        execBtn.textContent = "Executing approved actions...";
        try {
          const resp = await fetch("/api/spend-guard/execute", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ actions: selected, project: a.project }),
          });
          const out = await resp.json();
          resEl.innerHTML = (out.results || []).map((r) => `
            <div class="sg-anomaly-item" style="border-left-color:#10b981;margin-bottom:6px;">
              <div class="sg-action-title">✅ ${escapeHtml(r.summary)}</div>
              ${r.download_url ? `<a class="download-btn" style="margin-top:6px;display:inline-flex;" href="${r.download_url}" download>⬇ Download Optimized Plan</a>` : ""}
              ${r.image_url ? `<div style="margin-top:6px;"><img src="${r.image_url}" style="width:120px;border-radius:8px;border:1px solid rgba(255,255,255,0.15);" /></div>` : ""}
            </div>`).join("") + renderTraceStrip(out.trace);
          execBtn.textContent = "✓ Executed";
        } catch (err) {
          resEl.innerHTML = `<div style="color:#fb7185;font-size:12px;">Execution error: ${escapeHtml(err.message)}</div>`;
          execBtn.disabled = false;
          execBtn.textContent = "⚡ Approve & Execute Selected";
        }
      });
    }
    if (simBtn) {
      simBtn.addEventListener("click", () => {
        renderInlineArtifact({ type: "budget_simulator", data: { scope: a.scope, channels: a.simulator_channels || [] } });
      });
    }
  } else if (artifact.type === "budget_simulator") {
    const m = artifact.data;
    const va = m.voice_adjustments || {};
    const channels = (m.channels || []).map((c) => {
      const nm = c.label || c.channel;
      let base = Math.max(Number(c.spend || 0) / 24, 15000);
      let adj = base;
      if (nm.toLowerCase().includes("google") && va.google_pct) adj = base * (1 + va.google_pct / 100);
      if (nm.toLowerCase().includes("meta") && va.meta_pct) adj = base * (1 + va.meta_pct / 100);
      return {
        name: nm,
        baseSpend: base,
        initSpend: Math.max(0, Math.round(adj)),
        mroi: Math.max(Number(c.marginal_roi || 1.2), 0.4),
      };
    });
    const simId = nextUid("sim");
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">🎛️ What-If Meridian Budget Simulator — ${escapeHtml(m.scope || "Portfolio")}</div>
          <div class="artifact-sub">Drag sliders or say “Shift 20% from Meta to Google Search” to simulate live CAC</div>
        </div>
        <button type="button" class="download-btn" id="${simId}_ppt">📊 Export Plan to PPTX</button>
      </div>
      <div class="kpi-row">
        <div class="kpi-mini"><div class="kpi-mini-label">Monthly Budget</div><div class="kpi-mini-val" id="${simId}_bud">—</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Est. Leads</div><div class="kpi-mini-val" id="${simId}_lds">—</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Est. Site Visits</div><div class="kpi-mini-val" id="${simId}_vis">—</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Projected CAC</div><div class="kpi-mini-val" id="${simId}_cac">—</div></div>
      </div>
      <div class="sim-sliders-wrap">
        ${channels.map((ch, idx) => `
          <div class="sim-slider-row">
            <div class="sim-ch-name">${escapeHtml(ch.name)} <span style="color:#64748b;font-size:10px;">(${ch.mroi.toFixed(1)}x)</span></div>
            <input type="range" class="sim-range" data-idx="${idx}" min="0" max="${Math.round(ch.baseSpend * 2.5)}" step="10000" value="${ch.initSpend}" />
            <div class="sim-ch-val" data-val-idx="${idx}">${formatINR(ch.initSpend)}</div>
          </div>`).join("")}
      </div>
      ${renderTraceStrip({ tools_chained: 1, sources: "Meridian Saturation Curve", latency_ms: 12, time_saved: "Instant What-If" })}
    `;
    if (va.google_pct || va.meta_pct) playInteractiveBeep("tick");

    let latestBudget = 0;
    const recalc = () => {
      let totSpend = 0;
      let weightedLeads = 0;
      card.querySelectorAll(".sim-range").forEach((inp) => {
        const idx = Number(inp.dataset.idx);
        const val = Number(inp.value);
        const ch = channels[idx];
        totSpend += val;
        const valEl = card.querySelector(`[data-val-idx="${idx}"]`);
        if (valEl) valEl.textContent = formatINR(val);
        // Diminishing returns curve: (val / base)^0.65 * baseLeads
        const ratio = val > 0 ? Math.pow(val / Math.max(ch.baseSpend, 1), 0.65) : 0;
        const baseLeads = (ch.baseSpend / 520) * (0.7 + ch.mroi * 0.12);
        weightedLeads += baseLeads * ratio;
      });
      latestBudget = totSpend;
      const leads = Math.max(1, Math.round(weightedLeads));
      const visits = Math.max(1, Math.round(leads * 0.28));
      const bookings = Math.max(1, Math.round(visits * 0.11));
      const cac = totSpend / bookings;
      document.getElementById(`${simId}_bud`).textContent = formatINR(totSpend);
      document.getElementById(`${simId}_lds`).textContent = leads.toLocaleString("en-IN");
      document.getElementById(`${simId}_vis`).textContent = visits.toLocaleString("en-IN");
      document.getElementById(`${simId}_cac`).textContent = formatINR(cac);
    };
    card.querySelectorAll(".sim-range").forEach((inp) => inp.addEventListener("input", recalc));
    recalc();

    const pptBtn = document.getElementById(`${simId}_ppt`);
    if (pptBtn) {
      pptBtn.addEventListener("click", async () => {
        pptBtn.disabled = true;
        pptBtn.textContent = "Building PPTX...";
        showAiLoader("Designing Gamma-style presentation deck...", "presentation");
        try {
          const resp = await fetch("/api/presentation", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ project: m.scope, next_month_budget: latestBudget }),
          });
          const deck = await resp.json();
          hideAiLoader();
          renderInlineArtifact({ type: "presentation", data: deck });
        } finally {
          pptBtn.disabled = false;
          pptBtn.textContent = "📊 Export Plan to PPTX";
        }
      });
    }
  } else if (artifact.type === "spend_guard_voice_select") {
    const sel = artifact.data;
    const chosen = new Set(sel.selected_actions || []);
    playInteractiveBeep("tick");

    const existingCards = conversationFeed.querySelectorAll(".sg-audit-card");
    const targetCard = existingCards.length ? existingCards[existingCards.length - 1] : null;
    if (targetCard) {
      targetCard.querySelectorAll(".sg-action-row").forEach((row) => {
        const id = row.dataset.actId;
        const chk = row.querySelector(".sg-act-chk");
        const isTicked = chosen.has(id);
        if (chk) chk.checked = isTicked;
        row.classList.toggle("is-voice-ticked", isTicked);
      });
      const resEl = targetCard.querySelector(".sg-exec-result");
      const execBtn = targetCard.querySelector(".sg-exec-btn");
      if (sel.execute_now && sel.execution && resEl) {
        playInteractiveBeep("execute");
        const out = sel.execution;
        resEl.innerHTML = (out.results || []).map((r) => `
          <div class="sg-anomaly-item" style="border-left-color:#10b981;margin-bottom:6px;">
            <div class="sg-action-title">✅ ${escapeHtml(r.summary)}</div>
            ${r.download_url ? `<a class="download-btn" style="margin-top:6px;display:inline-flex;" href="${r.download_url}" download>⬇ Download Optimized Plan</a>` : ""}
            ${r.image_url ? `<div style="margin-top:6px;"><img src="${r.image_url}" style="width:120px;border-radius:8px;border:1px solid rgba(255,255,255,0.15);" /></div>` : ""}
          </div>`).join("") + renderTraceStrip(out.trace);
        if (execBtn) { execBtn.disabled = true; execBtn.textContent = "✓ Executed by Voice"; }
      }
      conversationFeed.scrollTop = conversationFeed.scrollHeight;
      return;
    }

    const out = sel.execution || {};
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">✅ Voice Selection Executed (${(sel.selected_actions || []).length} Options)</div>
          <div class="artifact-sub">Selected: ${(sel.selected_actions || []).map((x) => escapeHtml(x)).join(", ")}</div>
        </div>
      </div>
      ${(out.results || []).map((r) => `
        <div class="sg-anomaly-item" style="border-left-color:#10b981;margin-bottom:6px;">
          <div class="sg-action-title">✅ ${escapeHtml(r.summary)}</div>
          ${r.download_url ? `<a class="download-btn" style="margin-top:6px;display:inline-flex;" href="${r.download_url}" download>⬇ Download Optimized Plan</a>` : ""}
        </div>`).join("")}
      ${renderTraceStrip(out.trace)}
    `;
  } else if (artifact.type === "vision_audit") {
    const v = artifact.data;
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">👁️ Multimodal Asset Audit — ${escapeHtml(v.filename)}</div>
          <div class="artifact-sub">Hook Score: ${v.hook_score}/10 • Audience: ${escapeHtml(v.target_audience)}</div>
        </div>
        ${renderComplianceBadge(v.compliance)}
      </div>
      <div class="vision-audit-grid">
        ${v.preview_data_url ? `<img src="${v.preview_data_url}" class="vision-preview-img" alt="Uploaded Asset" />` : `<div class="sg-anomaly-item">📄 ${escapeHtml(v.filename)}</div>`}
        <div style="display:flex;flex-direction:column;gap:8px;font-size:12.5px;">
          <div><strong style="color:#38bdf8;">Extracted Hook:</strong> ${escapeHtml(v.extracted_headline)}</div>
          <div><strong style="color:#34d399;">Strengths:</strong> ${(v.strengths || []).map((s) => escapeHtml(s)).join(" • ")}</div>
          <div><strong style="color:#fbbf24;">Conversion Gaps:</strong> ${(v.gaps || []).map((g) => escapeHtml(g)).join(" • ")}</div>
          <div><strong style="color:#a78bfa;">Counter-Strategy:</strong> ${escapeHtml(v.counter_strategy)}</div>
          <div><button type="button" class="sg-exec-btn vision-beat-btn">✨ Generate Counter-Creative Now</button></div>
        </div>
      </div>
      ${renderTraceStrip(v.trace)}
    `;
    const beatBtn = card.querySelector(".vision-beat-btn");
    if (beatBtn) {
      beatBtn.addEventListener("click", () => sendTextCommand("generate best creative for BeCloud"));
    }
  } else if (artifact.type === "meeting_recording") {
    const m = artifact.data || {};
    const modeLabel = m.meeting_mode === "offline" ? "🏢 Offline Meeting" : "🎥 Google Meet";
    const participantsStr = (m.participants || []).join(", ");
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">🔴 Recording Meeting Notes — ${escapeHtml(m.title || "Active Meeting")}</div>
          <div class="artifact-sub">${modeLabel} • Session ${escapeHtml(m.session_id || "")}${m.meet_link ? ` • <a href="${escapeHtml(m.meet_link)}" target="_blank" style="color:#38bdf8;">${escapeHtml(m.meet_link)}</a>` : (m.location ? ` • ${escapeHtml(m.location)}` : "")}</div>
        </div>
        <span style="padding:4px 10px;border-radius:999px;background:rgba(239,68,68,0.18);border:1px solid rgba(239,68,68,0.45);color:#fca5a5;font-size:11px;font-weight:700;">● LIVE RECORDING</span>
      </div>
      <div style="display:flex;flex-direction:column;gap:10px;font-size:12.5px;">
        <div>
          <label style="color:#94a3b8;font-size:11px;display:block;margin-bottom:4px;">Participant Emails (Google Meet / Offline Attendees — comma-separated)</label>
          <input type="text" class="mtg-participants-input text-chat-input" style="width:100%;padding:8px 10px;" value="${escapeHtml(participantsStr)}" placeholder="e.g. cmo@company.com, lead@agency.com" />
        </div>
        <div>
          <label style="color:#94a3b8;font-size:11px;display:block;margin-bottom:4px;">Live Meeting Transcript / Spoken Points (auto-filters irrelevant chatter &amp; highlights actions)</label>
          <textarea class="mtg-transcript-box text-chat-input" rows="4" style="width:100%;padding:8px 10px;resize:vertical;height:auto;" placeholder="Speak into mic or type a discussion point below..."></textarea>
        </div>
        <div style="display:flex;gap:6px;align-items:center;">
          <input type="text" class="mtg-point-input text-chat-input" style="flex:1;padding:6px 10px;" placeholder="Add a spoken/discussion point (e.g. Send WhatsApp blast to VDNB customers in SkyIsTheLimit)..." />
          <button type="button" class="clear-btn mtg-add-point-btn">➕ Add Point</button>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <button type="button" class="sg-exec-btn mtg-speech-btn" style="background:rgba(56,189,248,0.18);border:1px solid rgba(56,189,248,0.4);color:#38bdf8;">🎤 Start Browser Mic Capture</button>
          <button type="button" class="sg-exec-btn mtg-finish-btn">✅ Meeting Done — Generate &amp; Send Notes</button>
        </div>
        <div class="mtg-speech-status" style="color:#94a3b8;font-size:11px;"></div>
        <div class="mtg-live-actions"></div>
      </div>
    `;
    const speechBtn = card.querySelector(".mtg-speech-btn");
    const finishBtn = card.querySelector(".mtg-finish-btn");
    const txBox = card.querySelector(".mtg-transcript-box");
    const pointInput = card.querySelector(".mtg-point-input");
    const addPointBtn = card.querySelector(".mtg-add-point-btn");
    const partInput = card.querySelector(".mtg-participants-input");
    const speechStatus = card.querySelector(".mtg-speech-status");
    const liveActionsBox = card.querySelector(".mtg-live-actions");
    let recognition = null;
    let isCapturing = false;

    async function processMeetingPoint(rawTxt) {
      const txt = (rawTxt || "").trim();
      if (!txt) return;
      try {
        const resp = await fetch("/api/meetings/append", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: m.session_id, text: txt, speaker: "Meeting Mic" }),
        });
        const data = await resp.json();
        if (data.filtered_out) {
          speechStatus.textContent = `🧹 Filtered irrelevant chatter (${data.reason || "off-topic"}) — not added to notes.`;
          incrementImpact(0, 2);
          return;
        }
        const cleaned = data.cleaned || txt;
        txBox.value = (txBox.value ? txBox.value + "\n" : "") + cleaned;
        if (Array.isArray(data.detected_actions) && data.detected_actions.length) {
          speechStatus.textContent = `✨ Detected ${data.detected_actions.length} actionable task(s) — review & approve below.`;
          renderMeetingActionCards(liveActionsBox, data.detected_actions, m.session_id);
        } else {
          speechStatus.textContent = "✓ Relevant point added to notes.";
        }
      } catch (_) {
        txBox.value = (txBox.value ? txBox.value + "\n" : "") + txt;
      }
    }

    if (addPointBtn && pointInput) {
      addPointBtn.addEventListener("click", async () => {
        const val = pointInput.value;
        pointInput.value = "";
        await processMeetingPoint(val);
      });
      pointInput.addEventListener("keydown", async (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          const val = pointInput.value;
          pointInput.value = "";
          await processMeetingPoint(val);
        }
      });
    }

    if (speechBtn) {
      speechBtn.addEventListener("click", () => {
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SR) {
          speechStatus.textContent = "Browser SpeechRecognition unavailable — use Live Call mic or type points above.";
          return;
        }
        if (isCapturing && recognition) {
          recognition.stop();
          isCapturing = false;
          speechBtn.textContent = "🎤 Start Browser Mic Capture";
          speechStatus.textContent = "Mic capture paused.";
          return;
        }
        recognition = new SR();
        recognition.continuous = true;
        recognition.interimResults = false;
        recognition.lang = "en-IN";
        recognition.onresult = async (ev) => {
          for (let i = ev.resultIndex; i < ev.results.length; i++) {
            if (ev.results[i].isFinal) {
              const txt = ev.results[i][0].transcript.trim();
              if (txt) {
                await processMeetingPoint(txt);
              }
            }
          }
        };
        recognition.onerror = (e) => { speechStatus.textContent = `Mic note: ${e.error}`; };
        recognition.start();
        isCapturing = true;
        speechBtn.textContent = "⏹ Pause Mic Capture";
        speechStatus.textContent = "Listening to meeting room / speaker audio...";
      });
    }

    if (finishBtn) {
      finishBtn.addEventListener("click", async () => {
        if (isCapturing && recognition) { try { recognition.stop(); } catch (_) { } }
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "meeting_stopped" }));
        }
        finishBtn.disabled = true;
        finishBtn.textContent = "Synthesizing & Sending...";
        try {
          const resp = await fetch("/api/meetings/finish", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              session_id: m.session_id,
              extra_transcript: txBox.value,
              participants: partInput.value,
              send_to_participants: true,
            }),
          });
          const done = await resp.json();
          appendBubble("assistant", `Meeting notes saved and dispatched to ${(done.participants || []).length} participant(s).`, false);
          finalizeTurnBubbles();
          renderInlineArtifact({ type: "meeting_notes", data: done });
        } catch (err) {
          finishBtn.disabled = false;
          finishBtn.textContent = "✅ Meeting Done — Generate & Send Notes";
          showNotice(`Meeting finish error: ${err.message}`);
        }
      });
    }
  } else if (artifact.type === "meeting_notes") {
    const mn = artifact.data || {};
    const notes = mn.notes || {};
    const kps = notes.key_points || [];
    const actions = notes.action_items || [];
    const decisions = notes.decisions || [];
    const disp = mn.email_dispatch || {};
    const modeLabel = mn.meeting_mode === "offline" ? "🏢 Offline Meeting" : "🎥 Google Meet";
    const mailtoHref = (mn.participants || []).some((p) => p.includes("@"))
      ? `mailto:${encodeURIComponent((mn.participants || []).filter((p) => p.includes("@")).join(","))}?subject=${encodeURIComponent("Meeting Notes: " + (mn.title || ""))}&body=${encodeURIComponent(notes.executive_summary || "")}`
      : "";
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">📝 Creative Meeting Notes — ${escapeHtml(mn.title || "Meeting")}</div>
          <div class="artifact-sub">${modeLabel} • ${escapeHtml(mn.session_id || "")} • Saved at ${escapeHtml(mn.saved_file_path || "data/meeting_notes/")}</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          ${mn.download_url ? `<a class="download-btn" href="${mn.download_url}" download>⬇ Download .md</a>` : ""}
          ${mailtoHref ? `<a class="download-btn" href="${mailtoHref}">✉ Open in Mail</a>` : ""}
        </div>
      </div>
      <div style="padding:10px 12px;border-radius:10px;background:rgba(56,189,248,0.08);border:1px solid rgba(56,189,248,0.22);margin-bottom:10px;font-size:12.5px;color:#e2e8f0;">
        <strong style="color:#38bdf8;">Executive Summary:</strong> ${escapeHtml(notes.executive_summary || "")}
      </div>
      <div style="margin-bottom:10px;">
        <div style="color:#94a3b8;font-size:11px;text-transform:uppercase;margin-bottom:6px;">Point-by-Point Notes (${kps.length})</div>
        <div style="display:flex;flex-direction:column;gap:6px;">
          ${kps.map((kp, i) => `
            <div style="padding:8px 10px;border-radius:8px;background:rgba(15,23,42,0.55);border-left:3px solid #38bdf8;font-size:12.5px;">
              <span style="color:#38bdf8;font-weight:700;font-size:11px;">#${i + 1} [${escapeHtml(kp.category || "Point")}]</span>
              <div style="color:#f1f5f9;margin-top:2px;">${escapeHtml(kp.point || "")}</div>
            </div>`).join("")}
        </div>
      </div>
      ${decisions.length ? `
        <div style="margin-bottom:10px;font-size:12.5px;">
          <div style="color:#94a3b8;font-size:11px;text-transform:uppercase;margin-bottom:4px;">Decisions</div>
          <ul style="margin:0;padding-left:18px;color:#cbd5e1;">${decisions.map((d) => `<li>${escapeHtml(d)}</li>`).join("")}</ul>
        </div>` : ""}
      ${actions.length ? `
        <div style="margin-bottom:10px;font-size:12.5px;">
          <div style="color:#94a3b8;font-size:11px;text-transform:uppercase;margin-bottom:4px;">Action Items</div>
          ${actions.map((a) => `<div style="padding:6px 10px;border-radius:8px;background:rgba(16,185,129,0.08);border:1px solid rgba(16,185,129,0.25);margin-bottom:4px;color:#d1fae5;">☑ <strong>${escapeHtml(a.task || "")}</strong> — ${escapeHtml(a.owner || "Team")} (${escapeHtml(a.due || "TBD")})</div>`).join("")}
        </div>` : ""}
      <div class="mn-smart-actions"></div>
      <div style="padding:8px 10px;border-radius:8px;background:rgba(16,185,129,0.12);border:1px solid rgba(16,185,129,0.3);font-size:12px;color:#6ee7b7;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <span>📨 ${escapeHtml(disp.detail || "Saved locally.")}</span>
        <div style="display:flex;gap:6px;align-items:center;">
          <input type="text" class="mn-resend-emails text-chat-input" style="padding:4px 8px;font-size:11px;width:200px;" placeholder="Add emails to send..." />
          <button type="button" class="sg-exec-btn mn-resend-btn" style="padding:4px 10px;font-size:11px;">Send Notes</button>
        </div>
      </div>
    `;
    const smartActionsBox = card.querySelector(".mn-smart-actions");
    const detectedActions = mn.detected_actions || notes.detected_actions || [];
    if (smartActionsBox && detectedActions.length) {
      renderMeetingActionCards(smartActionsBox, detectedActions, mn.session_id);
    }
    const resendBtn = card.querySelector(".mn-resend-btn");
    const resendInput = card.querySelector(".mn-resend-emails");
    if (resendBtn) {
      resendBtn.addEventListener("click", async () => {
        const resp = await fetch("/api/meetings/send", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: mn.session_id, participants: resendInput.value }),
        });
        const sent = await resp.json();
        renderInlineArtifact({ type: "meeting_notes_sent", data: sent });
      });
    }
  } else if (artifact.type === "meeting_notes_sent") {
    const s = artifact.data || {};
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">📨 Meeting Notes Dispatched — ${escapeHtml(s.title || s.session_id || "")}</div>
          <div class="artifact-sub">${escapeHtml((s.email_dispatch || {}).detail || "Sent to participants.")}</div>
        </div>
        ${s.download_url ? `<a class="download-btn" href="${s.download_url}" download>⬇ Download .md</a>` : ""}
      </div>
    `;
  } else if (artifact.type === "meeting_scheduled") {
    const sc = artifact.data || {};
    const modeLabel = sc.meeting_mode === "offline" ? "🏢 Offline Meeting" : "🎥 Google Meet";
    const disp = sc.email_dispatch || {};
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">📅 Meeting Scheduled — ${escapeHtml(sc.title || "")}</div>
          <div class="artifact-sub">${modeLabel} • ${escapeHtml(sc.scheduled_at || "")} (${sc.duration_minutes || 30} mins)</div>
        </div>
        ${sc.ics_url ? `<a class="download-btn" href="${sc.ics_url}" download>⬇ Download .ics Invite</a>` : ""}
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;font-size:12.5px;margin-bottom:8px;">
        <div style="padding:8px 10px;border-radius:8px;background:rgba(15,23,42,0.55);border:1px solid rgba(255,255,255,0.08);">
          <div style="color:#94a3b8;font-size:11px;">Location / Link</div>
          <div style="color:#38bdf8;font-weight:600;margin-top:2px;word-break:break-all;">${sc.meeting_mode === "google_meet" ? `<a href="${escapeHtml(sc.location_or_link)}" target="_blank" style="color:#38bdf8;">${escapeHtml(sc.location_or_link)}</a>` : escapeHtml(sc.location_or_link)}</div>
        </div>
        <div style="padding:8px 10px;border-radius:8px;background:rgba(15,23,42,0.55);border:1px solid rgba(255,255,255,0.08);">
          <div style="color:#94a3b8;font-size:11px;">Invited Email IDs (${(sc.participants || []).length})</div>
          <div style="color:#e2e8f0;margin-top:2px;">${escapeHtml((sc.participants || []).join(", ") || "None specified")}</div>
        </div>
      </div>
      <div style="padding:8px 10px;border-radius:8px;background:rgba(16,185,129,0.12);border:1px solid rgba(16,185,129,0.3);font-size:12px;color:#6ee7b7;">
        ✅ ${escapeHtml(disp.detail || "Calendar invite generated.")}
      </div>
    `;
  } else if (artifact.type === "creatives_archive") {
    const ar = artifact.data || {};
    const items = ar.creatives || [];
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">🎨 Synthesized Creatives Archive (${ar.returned_count || 0} shown of ${ar.matched_count || 0} matched • ${ar.total_archive_count || 55} themes in last 12 months)</div>
          <div class="artifact-sub">Query: “${escapeHtml(ar.query || "All")}”</div>
        </div>
      </div>
      <div style="display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap;">
        <input type="text" class="ca-search-input text-chat-input" style="flex:1;min-width:200px;padding:7px 10px;" placeholder="Search offer or theme (e.g. 10:90, 20:80, zero stamp duty, diwali, nri)..." value="${escapeHtml(ar.query || "")}" />
        <button type="button" class="sg-exec-btn ca-search-btn" style="padding:7px 14px;">Search Archive</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px;">
        ${items.map((c) => `
          <div style="border-radius:12px;background:rgba(15,23,42,0.68);border:1px solid rgba(255,255,255,0.1);overflow:hidden;display:flex;flex-direction:column;">
            <img src="${escapeHtml(c.image_url)}" alt="${escapeHtml(c.theme)}" style="width:100%;aspect-ratio:1/1;object-fit:cover;border-bottom:1px solid rgba(255,255,255,0.08);" />
            <div style="padding:10px;display:flex;flex-direction:column;gap:5px;font-size:12px;flex:1;">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:4px;">
                <span style="padding:2px 8px;border-radius:999px;background:rgba(56,189,248,0.16);color:#38bdf8;font-size:10.5px;font-weight:700;">${escapeHtml(c.offer_tag)}</span>
                <span style="color:#94a3b8;font-size:10.5px;">${c.months_ago}m ago</span>
              </div>
              <div style="font-weight:700;color:#f1f5f9;">${escapeHtml(c.theme)}</div>
              <div style="color:#cbd5e1;font-size:11px;">${escapeHtml(maskProjectNames(c.project))} • ${escapeHtml(c.channel)} • ${escapeHtml(c.launch_date)}</div>
              <div style="color:#34d399;font-size:11px;font-weight:600;">CTR ${c.ctr_pct}% • CPL ₹${Math.round(c.cpl_inr)} • ROAS ${c.roas}x</div>
              <a class="download-btn" style="margin-top:auto;justify-content:center;font-size:11px;padding:5px 8px;" href="${escapeHtml(c.image_url)}" download>⬇ Download PNG</a>
            </div>
          </div>`).join("")}
      </div>
    `;
    const caBtn = card.querySelector(".ca-search-btn");
    const caIn = card.querySelector(".ca-search-input");
    if (caBtn && caIn) {
      const doSearch = async () => {
        const resp = await fetch(`/api/creatives/archive/search?q=${encodeURIComponent(caIn.value)}&limit=12`);
        const res = await resp.json();
        renderInlineArtifact({ type: "creatives_archive", data: res });
      };
      caBtn.addEventListener("click", doSearch);
      caIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); doSearch(); } });
    }
  } else if (artifact.type === "reconciliation_report") {
    const r = artifact.data || {};
    const s = r.summary || {};
    const fmtInr = (v) => `₹${Math.round(Number(v || 0)).toLocaleString("en-IN")}`;
    const badge = (st) => {
      const color = st === "TALLIED" ? "#34d399" : (st === "MINOR_VARIANCE" ? "#fbbf24" : "#f87171");
      const bg = st === "TALLIED" ? "rgba(16,185,129,0.14)" : (st === "MINOR_VARIANCE" ? "rgba(245,158,11,0.14)" : "rgba(239,68,68,0.14)");
      return `<span style="padding:2px 8px;border-radius:999px;background:${bg};color:${color};font-size:10.5px;font-weight:700;">${escapeHtml(st)}</span>`;
    };
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">🧾 Ad Spend &amp; PDF Invoice Reconciliation (${r.months_count || 3}M: ${escapeHtml((r.months || []).join(", "))})</div>
          <div class="artifact-sub">${s.invoices_parsed || 0} Parsed PDF Invoices (Google Ads, Meta Ads, Aurum Analytica, 3DM) • ${s.tallied_count || 0} Tallied • ${s.mismatch_count || 0} Variance/Mismatch</div>
        </div>
        ${r.download_url ? `<a class="download-btn" href="${r.download_url}" download>⬇ Download Excel (.xlsx)</a>` : ""}
      </div>
      <div class="kpi-row">
        <div class="kpi-mini"><div class="kpi-mini-label">Media Plan</div><div class="kpi-mini-val">${fmtInr(s.media_plan_spend)}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Monthly Report</div><div class="kpi-mini-val">${fmtInr(s.monthly_report_spend)}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Platform PDFs</div><div class="kpi-mini-val">${fmtInr(s.platform_spend)}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Invoice Pre-GST</div><div class="kpi-mini-val" style="color:${Math.abs(s.net_variance || 0) > 1000 ? "#fbbf24" : "#34d399"};">${fmtInr(s.invoice_pre_gst)}</div></div>
      </div>
      <div class="recon-section">
        <div class="recon-section-title">Agency-Wise Tally (Aurum Analytica vs 3DM)</div>
        <div class="recon-scroll">
          <table class="data-table">
            <thead><tr><th>Agency</th><th class="num">Media Plan</th><th class="num">Monthly Report</th><th class="num">Platform PDF</th><th class="num">Invoice Pre-GST</th><th class="num">Variance</th><th>Status</th></tr></thead>
            <tbody>
              ${(r.by_agency || []).map((a) => `
                <tr>
                  <td><strong>${escapeHtml(a.agency)}</strong></td>
                  <td class="num">${fmtInr(a.media_plan)}</td>
                  <td class="num">${fmtInr(a.monthly_report)}</td>
                  <td class="num">${fmtInr(a.platform_spend)}</td>
                  <td class="num">${fmtInr(a.invoice_pre_gst)}</td>
                  <td class="num">${fmtInr(a.variance)}</td>
                  <td>${badge(a.status)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
      <div class="recon-section">
        <div class="recon-section-title">Project-Wise Tally</div>
        <div class="recon-scroll">
          <table class="data-table">
            <thead><tr><th>Project</th><th class="num">Media Plan</th><th class="num">Monthly Report</th><th class="num">Platform PDF</th><th class="num">Invoice Pre-GST</th><th class="num">Variance</th><th>Status</th></tr></thead>
            <tbody>
              ${(r.by_project || []).map((p) => `
                <tr>
                  <td><strong>${escapeHtml(maskProjectNames(p.project))}</strong></td>
                  <td class="num">${fmtInr(p.media_plan)}</td>
                  <td class="num">${fmtInr(p.monthly_report)}</td>
                  <td class="num">${fmtInr(p.platform_spend)}</td>
                  <td class="num">${fmtInr(p.invoice_pre_gst)}</td>
                  <td class="num">${fmtInr(p.variance)}</td>
                  <td>${badge(p.status)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
      <div class="recon-section">
        <div class="recon-section-title">Line-by-Line Audit (${(r.rows || []).length} rows)</div>
        <div class="recon-scroll" style="max-height:280px;overflow-y:auto;">
          <table class="data-table">
            <thead><tr><th>Month</th><th>Project</th><th>Agency</th><th>Platform</th><th class="num">Media Plan</th><th class="num">Report</th><th class="num">Invoice Pre-GST</th><th class="num">Variance</th><th>Status</th><th>Audit Note</th></tr></thead>
            <tbody>
              ${(r.rows || []).map((row) => `
                <tr>
                  <td>${escapeHtml(row.month)}</td>
                  <td>${escapeHtml(maskProjectNames(row.project))}</td>
                  <td>${escapeHtml(row.agency)}</td>
                  <td>${escapeHtml(row.platform)}</td>
                  <td class="num">${fmtInr(row.media_plan)}</td>
                  <td class="num">${fmtInr(row.monthly_report)}</td>
                  <td class="num">${fmtInr(row.invoice_pre_gst)}</td>
                  <td class="num">${fmtInr(row.variance)}</td>
                  <td>${badge(row.status)}</td>
                  <td style="font-size:11px;color:#cbd5e1;white-space:normal;min-width:160px;">${escapeHtml(row.audit_note || "")}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
      <div class="recon-section" style="margin-bottom:0;">
        <div class="recon-section-title">Parsed PDF Invoices (${(r.invoices || []).length})</div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;">
          ${(r.invoices || []).slice(0, 12).map((inv) => `
            <a class="download-btn" style="font-size:11px;padding:5px 10px;" href="${escapeHtml(inv.download_url)}" target="_blank">📄 ${escapeHtml(inv.invoice_number)} (${fmtInr(inv.grand_total)})</a>`).join("")}
        </div>
      </div>
    `;
  } else if (artifact.type === "media_inventory") {
    const d = artifact.data;
    const mapId = nextUid("gmap_mock");
    const chartId = nextUid("db_cht");
    const items = d.items || [];
    const services = d.available_services || [];
    const summary = d.summary || {};
    const isLogoCard = ["newspaper", "radio", "cinema", "television", "digital", "magazine"].includes(d.service_slug);

    const pillsHtml = services.map((s) => `
      <button type="button" class="db-service-pill ${s.slug === d.service_slug ? "active" : ""}" data-slug="${escapeHtml(s.slug)}">
        ${escapeHtml(s.label.split("(")[0].trim())}
      </button>
    `).join("");

    const mapSectionHtml = d.show_google_map_mockup ? `
      <div class="gmap-mockup-shell">
        <div class="gmap-topbar">
          <div class="gmap-search-pill">
            <span class="gmap-g-badge">G</span>
            <span>Google Maps Mockup • ${escapeHtml(d.location)} Hoardings &amp; OOH (${items.filter((x) => x.lat && x.lng).length} pinned)</span>
          </div>
          <div class="gmap-layer-toggle">
            <button type="button" class="gmap-layer-btn active" data-layer="m">Map</button>
            <button type="button" class="gmap-layer-btn" data-layer="y">Satellite</button>
          </div>
        </div>
        <div id="${mapId}" class="gmap-canvas"></div>
      </div>
    ` : "";

    const cardsHtml = items.length ? `
      <div class="db-inv-grid">
        ${items.map((it) => {
          const df = it.demographics_full || {};
          const hasFullDemo = Boolean(df.gender || (df.age && df.age.length) || (df.income && df.income.length) || (df.cities && df.cities.length));
          const demoPills = [];
          if (!hasFullDemo) {
            if (it.demographics && it.demographics.gender) demoPills.push(it.demographics.gender);
            if (it.demographics && it.demographics.high_income_pct) demoPills.push(it.demographics.high_income_pct);
            if (it.demographics && it.demographics.top_cities) demoPills.push(`Top: ${it.demographics.top_cities}`);
          }
          const demoSectionHtml = hasFullDemo ? `
            <div class="db-demo-box">
              <div class="db-section-mini-title">👥 User Reach &amp; Demographics</div>
              ${df.gender ? `
                <div class="db-demo-bar-row">
                  <div class="db-demo-bar-head"><span>Gender Split</span><span>${df.gender.male_pct}% Male / ${df.gender.female_pct}% Female</span></div>
                  <div class="db-demo-track"><div class="db-demo-fill-m" style="width:${df.gender.male_pct}%"></div></div>
                </div>` : ""}
              ${(df.age && df.age.length) ? `
                <div class="db-demo-tags">
                  ${df.age.map((a) => `<span class="db-demo-pill">Age ${escapeHtml(a.bucket)}: ${a.percentage}%</span>`).join("")}
                </div>` : ""}
              ${(df.income && df.income.length) ? `
                <div class="db-demo-tags">
                  ${df.income.map((inc) => `<span class="db-demo-pill is-inc">${escapeHtml(inc.tier)} Inc: ${inc.percentage}%</span>`).join("")}
                </div>` : ""}
              ${(df.cities && df.cities.length) ? `
                <div class="db-city-bars">
                  ${df.cities.slice(0, 4).map((c) => `
                    <div class="db-demo-bar-row">
                      <div class="db-demo-bar-head"><span>${escapeHtml(c.city)}</span><span>${c.percentage}% (${Number(c.value || 0).toLocaleString("en-IN")})</span></div>
                      <div class="db-demo-track"><div class="db-demo-fill-c" style="width:${Math.min(100, c.percentage)}%"></div></div>
                    </div>`).join("")}
                </div>` : ""}
            </div>
          ` : (demoPills.length ? `<div class="db-demo-row">${demoPills.map((p) => `<span class="db-demo-pill">${escapeHtml(p)}</span>`).join("")}</div>` : "");

          return `
            <div class="db-inv-card">
              <div class="db-inv-img-wrap ${isLogoCard ? "is-logo" : ""}">
                ${it.image_url
                  ? `<img src="${escapeHtml(it.image_url)}" alt="${escapeHtml(it.name)}" loading="lazy" onerror="this.style.display='none'" />`
                  : `<div class="db-inv-noimg">No Preview</div>`}
                <span class="db-price-badge">${it.min_billing_inr ? formatINR(it.min_billing_inr) : "On Request"}</span>
                ${it.media_type ? `<span class="db-type-badge">${escapeHtml(it.media_type)}</span>` : ""}
              </div>
              <div class="db-inv-body">
                <div class="db-inv-title">${escapeHtml(it.name)}</div>
                <div class="db-inv-loc">📍 ${escapeHtml(it.locality || d.location)}</div>
                ${it.landmark ? `<div class="db-inv-landmark">${escapeHtml(it.landmark)}</div>` : ""}
                <div class="db-section-mini-title">⚡ Key Insights</div>
                <div class="db-specs-grid">
                  ${(it.specs || []).map((sp) => `
                    <div class="db-spec-item">
                      <span class="db-spec-lbl">${escapeHtml(sp.label)}</span>
                      <span class="db-spec-val">${escapeHtml(sp.value)}</span>
                    </div>`).join("")}
                </div>
                ${demoSectionHtml}
              </div>
            </div>
          `;
        }).join("")}
      </div>
    ` : `<div class="artifact-sub" style="padding:16px 0;">No matching inventory found in ${escapeHtml(d.location)} for this category. Try another media service tab above.</div>`;

    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">Media &amp; OOH Inventory — ${escapeHtml(d.service_label)} (${escapeHtml(d.location)})</div>
          <div class="artifact-sub">Source: ${escapeHtml(d.source)} • ${d.total_matches || 0} matching options • Excludes DB &amp; Server-Side Tracking</div>
        </div>
      </div>
      <div class="db-service-pills">${pillsHtml}</div>
      <div class="kpi-row">
        <div class="kpi-mini"><div class="kpi-mini-label">Matched Options</div><div class="kpi-mini-val">${(d.total_matches || 0).toLocaleString("en-IN")}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Starting Rate</div><div class="kpi-mini-val">${formatINR(summary.starting_rate_inr || 0)}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Average Rate</div><div class="kpi-mini-val">${formatINR(summary.average_rate_inr || 0)}</div></div>
        <div class="kpi-mini"><div class="kpi-mini-label">Top Tier Rate</div><div class="kpi-mini-val">${formatINR(summary.highest_rate_inr || 0)}</div></div>
      </div>
      ${mapSectionHtml}
      ${cardsHtml}
      ${items.length ? `<div class="chart-wrap" style="margin-top:16px;"><canvas id="${chartId}"></canvas></div>` : ""}
    `;

    conversationFeed.appendChild(card);

    // Wire service category switcher pills
    card.querySelectorAll(".db-service-pill").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const slug = btn.getAttribute("data-slug");
        if (!slug || slug === d.service_slug) return;
        showAiLoader(`Loading ${btn.textContent.trim()} inventory...`);
        try {
          const resp = await fetch(`/api/media/services?service_type=${encodeURIComponent(slug)}&location=${encodeURIComponent(d.location || "Hyderabad")}`);
          const nextData = await resp.json();
          hideAiLoader();
          if (nextData && !nextData.error) {
            renderInlineArtifact({ type: "media_inventory", data: nextData });
          } else {
            showNotice((nextData && nextData.error) || "Could not load media category.");
          }
        } catch (err) {
          hideAiLoader(true);
          showNotice(`Category switch error: ${err.message}`);
        }
      });
    });

    // Initialize interactive Google Map mockup (Leaflet + Google Map tiles + hoarding photo pins)
    if (d.show_google_map_mockup) {
      const mapEl = document.getElementById(mapId);
      const pinnedItems = items.filter((x) => x.lat && x.lng);
      if (mapEl && window.L && pinnedItems.length) {
        const center = d.map_center || { lat: pinnedItems[0].lat, lng: pinnedItems[0].lng, zoom: 12 };
        const map = window.L.map(mapId, { zoomControl: true, scrollWheelZoom: false }).setView([center.lat, center.lng], center.zoom || 12);

        const googleRoad = window.L.tileLayer("https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}", {
          maxZoom: 19,
          attribution: "Google Maps Mockup • EstateVoice AI",
        });
        const googleSat = window.L.tileLayer("https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}", {
          maxZoom: 19,
          attribution: "Google Satellite Mockup • EstateVoice AI",
        });
        const osmFallback = window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
          maxZoom: 19,
        });

        let activeLayer = googleRoad.addTo(map);
        googleRoad.on("tileerror", () => {
          if (map.hasLayer(googleRoad) && !map.hasLayer(osmFallback)) {
            osmFallback.addTo(map);
          }
        });

        card.querySelectorAll(".gmap-layer-btn").forEach((lbtn) => {
          lbtn.addEventListener("click", () => {
            card.querySelectorAll(".gmap-layer-btn").forEach((b) => b.classList.remove("active"));
            lbtn.classList.add("active");
            const mode = lbtn.getAttribute("data-layer");
            if (activeLayer && map.hasLayer(activeLayer)) map.removeLayer(activeLayer);
            activeLayer = (mode === "y" ? googleSat : googleRoad).addTo(map);
          });
        });

        const markersByIdx = {};
        const bounds = [];
        items.forEach((it, idx) => {
          if (!it.lat || !it.lng) return;
          bounds.push([it.lat, it.lng]);
          const shortPrice = it.min_billing_inr >= 1000
            ? `₹${(it.min_billing_inr / 1000).toFixed(1)}K`
            : `₹${it.min_billing_inr || 0}`;
          const iconHtml = `
            <div class="gmap-photo-pin">
              <div class="gmap-photo-thumb">
                ${it.image_url ? `<img src="${escapeHtml(it.image_url)}" alt="" />` : `<span>🪧</span>`}
              </div>
              <div class="gmap-pin-price">${shortPrice}</div>
              <div class="gmap-pin-tip"></div>
            </div>
          `;
          const icon = window.L.divIcon({
            className: "gmap-div-icon",
            html: iconHtml,
            iconSize: [68, 72],
            iconAnchor: [34, 70],
            popupAnchor: [0, -64],
          });

          const popupHtml = `
            <div class="gmap-infowindow">
              ${it.image_url ? `<img class="gmap-iw-img" src="${escapeHtml(it.image_url)}" alt="${escapeHtml(it.name)}" />` : ""}
              <div class="gmap-iw-body">
                <div class="gmap-iw-title">${escapeHtml(it.name)}</div>
                <div class="gmap-iw-loc">📍 ${escapeHtml(it.locality || "")}</div>
                ${it.landmark ? `<div class="gmap-iw-lm">${escapeHtml(it.landmark)}</div>` : ""}
                <div class="gmap-iw-meta">
                  <span><strong>Rate:</strong> ${formatINR(it.min_billing_inr || 0)}</span>
                  ${it.lit_type ? `<span><strong>Lit:</strong> ${escapeHtml(it.lit_type)}</span>` : ""}
                  ${it.reach ? `<span><strong>Reach:</strong> ${escapeHtml(it.reach)}</span>` : ""}
                </div>
              </div>
            </div>
          `;
          const marker = window.L.marker([it.lat, it.lng], { icon }).addTo(map).bindPopup(popupHtml, { maxWidth: 270 });
          markersByIdx[idx] = marker;
        });

        if (bounds.length > 1) {
          map.fitBounds(bounds, { padding: [36, 36], maxZoom: 13 });
        }
        setTimeout(() => {
          map.invalidateSize();
          const firstKey = Object.keys(markersByIdx)[0];
          if (firstKey !== undefined) markersByIdx[firstKey].openPopup();
        }, 250);

        card.querySelectorAll(".db-pin-btn").forEach((pbtn) => {
          pbtn.addEventListener("click", () => {
            const idx = pbtn.getAttribute("data-idx");
            const marker = markersByIdx[idx];
            if (marker) {
              mapEl.scrollIntoView({ behavior: "smooth", block: "center" });
              map.setView(marker.getLatLng(), 14, { animate: true });
              marker.openPopup();
            }
          });
        });
      }
    }

    // Wire one-click Enquire / Book Appointment buttons on cards
    card.querySelectorAll(".db-enquire-btn").forEach((ebtn) => {
      ebtn.addEventListener("click", () => {
        const idx = Number(ebtn.getAttribute("data-idx"));
        const it = items[idx];
        if (!it) return;
        renderInlineArtifact({
          type: "media_enquiry",
          data: {
            submitted: false,
            needs_details: true,
            service_name: it.name,
            service_category: d.service_label,
            service_slug: it.url_slug || d.service_slug,
            category_slug: d.service_slug,
            message: `Booking / appointment enquiry for ${it.name} (${it.locality || d.location}) — Min Billing ${formatINR(it.min_billing_inr || 0)}.`,
          },
        });
      });
    });

    // Rate comparison bar chart
    if (items.length) {
      const topChartItems = items.slice(0, 8);
      drawDynamicChart(chartId, {
        chart_type: "bar",
        labels: topChartItems.map((it) => (it.name || "").split(",")[0].slice(0, 22)),
        datasets: [
          {
            label: "Min Billing (₹)",
            data: topChartItems.map((it) => it.min_billing_inr || 0),
          },
        ],
      });
    }

    conversationFeed.scrollTop = conversationFeed.scrollHeight;
    return;
  } else if (artifact.type === "media_enquiry") {
    const e = artifact.data;
    const formId = nextUid("db_enq_form");
    if (e.submitted) {
      const shortlisted = (e.shortlisted_items && e.shortlisted_items.length)
        ? e.shortlisted_items
        : [e.service_name || ""];
      card.innerHTML = `
        <div class="db-check-banner">
          <div class="db-check-circle">✓</div>
          <div>
            <div class="db-check-title">Your request has been sent</div>
            <div class="db-check-sub">Booking &amp; appointment enquiry submitted • ${escapeHtml(e.submitted_at || "")}</div>
          </div>
        </div>
        <div class="db-enq-receipt">
          <div class="db-enq-row"><span>Service Category</span><strong>${escapeHtml(e.service_category || "")}</strong></div>
          <div class="db-enq-row"><span>Shortlisted / Enquired</span><strong>${escapeHtml(shortlisted.join(", "))}</strong></div>
          <div class="db-enq-row"><span>Contact</span><strong>${escapeHtml(e.name || "")} • ${escapeHtml(e.phone || "")}</strong></div>
          <div class="db-enq-row"><span>Details</span><strong>${escapeHtml(e.message || "")}</strong></div>
        </div>
      `;
      feedTarget.appendChild(card);
      feedTarget.scrollTop = feedTarget.scrollHeight;
      return;
    }

    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">📩 Media Booking &amp; Appointment Enquiry</div>
          <div class="artifact-sub">${escapeHtml(e.service_category || "Marketing Service")} • Sends directly to media planning team</div>
        </div>
      </div>
      ${e.error ? `<div style="color:#fb7185;font-size:12px;margin-bottom:8px;">${escapeHtml(e.error)}</div>` : ""}
      <form id="${formId}" class="db-enq-form">
        <div class="db-enq-grid">
          <label class="db-enq-field">
            <span>Selected Service / Listing</span>
            <input type="text" name="service_name" class="db-enq-input" value="${escapeHtml(e.service_name || "")}" required />
          </label>
          <label class="db-enq-field">
            <span>Your Name *</span>
            <input type="text" name="name" class="db-enq-input" placeholder="e.g. Ravi Kumar" value="${escapeHtml(e.name || "")}" required />
          </label>
          <label class="db-enq-field">
            <span>Business Email *</span>
            <input type="email" name="email" class="db-enq-input" placeholder="e.g. ravi@estate.in" value="${escapeHtml(e.email || "")}" required />
          </label>
          <label class="db-enq-field">
            <span>Phone / WhatsApp Number *</span>
            <input type="tel" name="phone" class="db-enq-input" placeholder="e.g. 9876543210" value="${escapeHtml(e.phone || "")}" required />
          </label>
        </div>
        <label class="db-enq-field" style="margin-top:8px;">
          <span>Campaign Details / Preferred Appointment Time</span>
          <textarea name="message" rows="2" class="db-enq-input">${escapeHtml(e.message || "")}</textarea>
        </label>
        <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px;">
          <button type="submit" class="db-enq-submit">Submit Enquiry →</button>
        </div>
      </form>
    `;
    conversationFeed.appendChild(card);
    const formEl = document.getElementById(formId);
    if (formEl) {
      formEl.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const submitBtn = formEl.querySelector(".db-enq-submit");
        if (submitBtn) {
          submitBtn.disabled = true;
          submitBtn.textContent = "Sending Enquiry...";
        }
        const fd = new FormData(formEl);
        try {
          const resp = await fetch("/api/media/enquiry", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              name: fd.get("name"),
              email: fd.get("email"),
              phone: fd.get("phone"),
              service_name: fd.get("service_name"),
              service_type: e.category_slug || e.service_category,
              service_slug: e.service_slug,
              message: fd.get("message"),
            }),
          });
          const resData = await resp.json();
          if (resData && resData.submitted) {
            card.remove();
            renderInlineArtifact({ type: "media_enquiry", data: resData });
          } else {
            showNotice((resData && resData.error) || "Please check all required fields.");
            if (submitBtn) {
              submitBtn.disabled = false;
              submitBtn.textContent = "Submit Enquiry →";
            }
          }
        } catch (err) {
          showNotice(`Enquiry error: ${err.message}`);
          if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.textContent = "Submit Enquiry →";
          }
        }
      });
    }
    feedTarget.scrollTop = feedTarget.scrollHeight;
    return;
  } else if (artifact.type === "offline_channels_overview") {
    const ov = artifact.data;
    const channels = ov.channels || [];
    const chIcons = {
      newspaper: "📰",
      outdoor: "🏙️",
      radio: "📻",
      cinema: "🎬",
      nontraditional: "🚀",
      magazine: "📖",
      television: "📺",
    };
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">Offline Marketing Channels — ${escapeHtml(ov.location || "Hyderabad")}</div>
          <div class="artifact-sub">All ${channels.length} Offline Channels • Shortlist in Memory: ${ov.shortlist_count || 0} item(s)</div>
        </div>
      </div>
      <div class="db-inv-grid">
        ${channels.map((ch) => `
          <div class="db-inv-card" style="cursor:pointer;" data-open-slug="${escapeHtml(ch.slug)}">
            <div class="db-inv-body">
              <div class="db-inv-title">${chIcons[ch.slug] || "📢"} ${escapeHtml(ch.label.split("(")[0].trim())}</div>
              <div class="db-inv-loc">${ch.total_matches} options • Starting ${formatINR(ch.starting_rate_inr || 0)}</div>
              <div class="db-specs-grid" style="margin-top:6px;">
                ${(ch.top_items || []).map((it) => `
                  <div class="db-spec-item" style="grid-column:span 2;">
                    <span class="db-spec-lbl">${escapeHtml(it.locality || ov.location)} • ${formatINR(it.min_billing_inr || 0)}</span>
                    <span class="db-spec-val">${escapeHtml(it.name)}</span>
                  </div>`).join("")}
              </div>
            </div>
          </div>
        `).join("")}
      </div>
    `;
    feedTarget.appendChild(card);
    card.querySelectorAll("[data-open-slug]").forEach((el) => {
      el.addEventListener("click", async () => {
        const slug = el.getAttribute("data-open-slug");
        showAiLoader(`Loading ${slug} inventory...`);
        try {
          const resp = await fetch(`/api/media/services?service_type=${encodeURIComponent(slug)}&location=${encodeURIComponent(ov.location || "Hyderabad")}`);
          const nextData = await resp.json();
          hideAiLoader();
          if (nextData && !nextData.error) renderInlineArtifact({ type: "media_inventory", data: nextData });
        } catch (err) {
          hideAiLoader(true);
        }
      });
    });
    feedTarget.scrollTop = feedTarget.scrollHeight;
    return;
  } else if (artifact.type === "offline_shortlist") {
    const sl = artifact.data;
    const items = sl.shortlist || [];
    const enq = sl.enquiry_result;
    const enqBanner = (enq && enq.submitted) ? `
      <div class="db-check-banner">
        <div class="db-check-circle">✓</div>
        <div>
          <div class="db-check-title">Your request has been sent</div>
          <div class="db-check-sub">Shortlisted media enquiry submitted successfully</div>
        </div>
      </div>
    ` : "";
    card.innerHTML = `
      <div class="artifact-header">
        <div>
          <div class="artifact-title">📌 Saved Offline Marketing Shortlist (${sl.total_items || 0} items)</div>
          <div class="artifact-sub">Saved in Memory for Offline Media Plan • Est. Total ${formatINR(sl.total_min_budget_inr || 0)} • Channels: ${escapeHtml((sl.channels_covered || []).join(", ") || "None")}</div>
        </div>
      </div>
      ${enqBanner}
      ${items.length ? `
        <div class="db-inv-grid">
          ${items.map((it) => `
            <div class="db-inv-card">
              <div class="db-inv-img-wrap">
                ${it.image_url ? `<img src="${escapeHtml(it.image_url)}" alt="${escapeHtml(it.name)}" loading="lazy" onerror="this.style.display='none'" />` : `<div class="db-inv-noimg">No Preview</div>`}
                <span class="db-price-badge">${formatINR(it.min_billing_inr || 0)}</span>
                <span class="db-type-badge">${escapeHtml(it.service_slug || "offline")}</span>
              </div>
              <div class="db-inv-body">
                <div class="db-inv-title">${escapeHtml(it.name)}</div>
                <div class="db-inv-loc">📍 ${escapeHtml(it.locality || sl.location || "Hyderabad")}</div>
                <div class="db-specs-grid">
                  ${(it.specs || []).slice(0, 4).map((sp) => `
                    <div class="db-spec-item">
                      <span class="db-spec-lbl">${escapeHtml(sp.label)}</span>
                      <span class="db-spec-val">${escapeHtml(sp.value)}</span>
                    </div>`).join("")}
                </div>
              </div>
            </div>`).join("")}
        </div>
      ` : `<div class="artifact-sub" style="padding:12px 0;">Shortlist memory is empty. Ask Aria to shortlist a hoarding or newspaper!</div>`}
    `;
    feedTarget.appendChild(card);
    feedTarget.scrollTop = feedTarget.scrollHeight;
    return;
  } else {
    return;
  }

  feedTarget.appendChild(card);
  feedTarget.scrollTop = feedTarget.scrollHeight;
}

function drawDynamicChart(canvasId, c) {
  const palette = ["#38bdf8", "#34d399", "#818cf8", "#f59e0b", "#fb7185"];
  const isCircular = c.chart_type === "doughnut" || c.chart_type === "pie";
  const datasets = (c.datasets || []).map((ds, idx) => ({
    label: ds.label,
    data: ds.data,
    backgroundColor: isCircular
      ? palette
      : c.chart_type === "bar"
        ? palette[idx % palette.length]
        : "rgba(56, 189, 248, 0.14)",
    borderColor: isCircular ? "#07090f" : palette[idx % palette.length],
    borderWidth: 2,
    borderRadius: c.chart_type === "bar" ? 6 : 0,
    tension: 0.3,
  }));

  new Chart(document.getElementById(canvasId), {
    type: c.chart_type || "bar",
    data: { labels: c.labels || [], datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: {
        duration: 1200,
        easing: "easeOutQuart",
        delay: (ctx) => (ctx.type === "data" && ctx.mode === "default" ? ctx.dataIndex * 65 : 0),
      },
      plugins: { legend: { labels: { color: "#cbd5e1", boxWidth: 12 } } },
      scales: isCircular
        ? {}
        : {
          x: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(255,255,255,0.05)" } },
          y: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(255,255,255,0.05)" } },
        },
    },
  });
}

function formatShortDateLabel(isoDate) {
  if (!isoDate || typeof isoDate !== "string") return "";
  const parts = isoDate.split("-");
  if (parts.length !== 3) return isoDate;
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const yr = parts[0].slice(-2);
  const mo = months[parseInt(parts[1], 10) - 1] || parts[1];
  const day = parts[2];
  return `${day} ${mo} '${yr}`;
}

function drawForecastChart(canvasId, tsData) {
  const labels = [
    ...tsData.history_tail.map((r) => formatShortDateLabel(r.time)),
    ...tsData.forecast.map((r) => formatShortDateLabel(r.time)),
  ];
  const actual = [
    ...tsData.history_tail.map((r) => r.actual),
    ...tsData.forecast.map(() => null),
  ];
  const forecast = [
    ...tsData.history_tail.map((_, i) =>
      i === tsData.history_tail.length - 1 ? tsData.history_tail[i].actual : null
    ),
    ...tsData.forecast.map((r) => r.predicted),
  ];

  new Chart(document.getElementById(canvasId), {
    type: "line",
    data: {
      labels,
      datasets: [
        { label: "Actual", data: actual, borderColor: "#38bdf8", tension: 0.3, borderWidth: 2, pointRadius: 2 },
        { label: "Forecast", data: forecast, borderColor: "#34d399", borderDash: [6, 4], tension: 0.3, borderWidth: 2.2, pointRadius: 2 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: {
        duration: 1400,
        easing: "easeOutQuart",
        delay: (ctx) => (ctx.type === "data" && ctx.mode === "default" ? ctx.dataIndex * 45 : 0),
      },
      plugins: { legend: { labels: { color: "#94a3b8", boxWidth: 12 } } },
      scales: {
        x: { ticks: { color: "#94a3b8", maxTicksLimit: 10 }, grid: { color: "rgba(255,255,255,0.05)" } },
        y: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(255,255,255,0.05)" } },
      },
    },
  });
}

// Smooth buffered 24kHz -> 16kHz Int16 PCM resampler for Simli (prevents audio breaking)
let simliPcmQueue = [];
let playbackUntilMs = 0;
const SIMLI_CHUNK_SAMPLES = 1600; // 100ms at 16kHz = 3200 bytes

function push24kToSimli(arrayBuffer, flush = false) {
  if (!simliClient || !simliReady) return;
  if (arrayBuffer && arrayBuffer.byteLength >= 2) {
    const src = new Int16Array(arrayBuffer);
    const outLen = Math.floor((src.length * 2) / 3);
    for (let i = 0; i < outLen; i++) {
      const pos = i * 1.5;
      const i0 = Math.floor(pos);
      const i1 = Math.min(i0 + 1, src.length - 1);
      const frac = pos - i0;
      simliPcmQueue.push(Math.round(src[i0] * (1 - frac) + src[i1] * frac));
    }
  }
  while (simliPcmQueue.length >= SIMLI_CHUNK_SAMPLES) {
    const chunk = new Int16Array(simliPcmQueue.splice(0, SIMLI_CHUNK_SAMPLES));
    simliClient.sendAudioData(new Uint8Array(chunk.buffer));
  }
  if (flush && simliPcmQueue.length > 0) {
    const rem = new Int16Array(simliPcmQueue.splice(0, simliPcmQueue.length));
    simliClient.sendAudioData(new Uint8Array(rem.buffer));
  }
}

function renderVoiceWave(now) {
  const VOICE_LIBRARY_CATALOG = [
    {
      category: "🛡️ Autonomous Watchdog & Simulation",
      items: [
        { name: "Spend-Guard Autonomous Audit", desc: "Detects CPL spikes & channel saturation and prepares a 3-step fix.", say: "Run an autonomous Spend-Guard audit" },
        { name: "Voice Option Tick & Execute", desc: "Ticks and executes recovery options 1, 2, or 3 hands-free.", say: "Select option 1 and 2 and execute" },
        { name: "Meridian What-If Simulator", desc: "Interactive channel sliders to preview Leads, Visits & CAC.", say: "Open budget simulator and shift 20% to Google" },
      ],
    },
    {
      category: "🎙️ Meetings, Notes & Scheduler",
      items: [
        { name: "Record Google Meet Notes", desc: "Records live voice points, structures notes & emails participants.", say: "Aria please record meeting notes" },
        { name: "Record Offline Meeting Notes", desc: "Captures in-person room meeting points, saves .md & emails team.", say: "Aria please record offline meeting notes" },
        { name: "Finish & Send Meeting Notes", desc: "Summarizes point-by-point notes, decisions & actions and emails all.", say: "Meeting done, send notes to participants" },
        { name: "Schedule Google Meet / Offline", desc: "Schedules meeting, creates Meet link & .ics invite and emails attendees.", say: "Schedule Google Meet on 2026-12-06 11:00 with team@estatevoice.ai" },
      ],
    },
    {
      category: "🎨 Creatives, Offers Archive & Vision",
      items: [
        { name: "1-Year Creatives Archive (55+ Themes)", desc: "Fetches past creatives by offer (10:90, 20:80, Zero Stamp Duty, Diwali).", say: "We ran 10:90 offer a few months back, fetch all those creatives" },
        { name: "RERA Ad Creative Studio", desc: "Generates 1080x1080 PNG + OpenAdKit A/B/C variants & RERA badge.", say: "Generate best RERA ad creative for BeCloud" },
        { name: "Competitor Ad Spy", desc: "Finds top long-running competitor ads & winning hooks.", say: "Show top long-running competitor creatives" },
        { name: "Brochure RERA RAG", desc: "Answers price, sqft, possession, RERA & amenity questions from PDFs.", say: "Check brochure RERA details and amenities for SkyIsTheLimit" },
        { name: "Multimodal Asset Vision Audit", desc: "Upload/drop any ad image or PDF (📎) for hook score & counter-ad.", say: "Click 📎 or drop an ad image / PDF to audit" },
      ],
    },
    {
      category: "📊 Analytics, MMM & Forecasting",
      items: [
        { name: "Live Marketing KPIs", desc: "Spend, Leads, Site Visits, Bookings, CPL, CPSV & CAC across projects.", say: "Show marketing KPIs for BeCloud last 12 weeks" },
        { name: "Google Meridian MMM", desc: "Baseline vs Incremental Lift, ROI, mROI & budget reallocation.", say: "Run Meridian MMM analysis for the full portfolio" },
        { name: "52-Week Time-Series Forecast", desc: "Seasonal forecast with 95% confidence bands for visits, leads or CAC.", say: "Forecast site visits for the next 12 weeks" },
        { name: "Custom SQL & Dynamic Charts", desc: "Runs custom SQLite comparisons and renders Bar, Line, or Pie charts.", say: "Compare monthly spend vs leads as a bar chart" },
      ],
    },
    {
      category: "📽️ Executive Decks, Excel & Media Plans",
      items: [
        { name: "Auto-PPT Executive Deck (.pptx)", desc: "7-slide 16:9 PowerPoint with logo, 3-month KPIs, creatives & media plan.", say: "Create a PPT on digital marketing performance report" },
        { name: "Executive Excel Auto-Report (.xlsx)", desc: "Multi-tab downloadable Excel combining KPIs, MMM & forecasts.", say: "Generate an Excel auto report for BeCloud" },
        { name: "Monthly Media Plan (--mmm+timeseries)", desc: "5-network monthly allocation table & downloadable Excel plan.", say: "Generate media plan for January 2027" },
      ],
    },
    {
      category: "📢 Live Ads, CRM, WhatsApp & YouTube",
      items: [
        { name: "Live Meta Ads & Google Ads", desc: "Queries live Meta Ads & Google Ads campaign performance via MCP.", say: "Check live Meta Ads and Google Ads performance" },
        { name: "CRM Leads & WABlast Outreach", desc: "Create/clean CRM leads, approve templates & send WhatsApp blasts.", say: "Send WhatsApp blast to Hot leads in SkyIsTheLimit" },
        { name: "YouTube SEO & Video Upload", desc: "Analyzes local video folder, writes SEO titles/tags & uploads to YouTube.", say: "Preview YouTube upload metadata for my local videos" },
      ],
    },
  ];

  function renderCommandLibrary(filterText = "") {
    if (!libContent) return;
    const q = (filterText || "").trim().toLowerCase();
    const blocks = VOICE_LIBRARY_CATALOG.map((cat) => {
      const matched = cat.items.filter(
        (it) =>
          !q ||
          cat.category.toLowerCase().includes(q) ||
          it.name.toLowerCase().includes(q) ||
          it.desc.toLowerCase().includes(q) ||
          it.say.toLowerCase().includes(q)
      );
      if (!matched.length) return "";
      return `
      <div>
        <div class="lib-cat-title">${escapeHtml(cat.category)}</div>
        <div class="lib-grid">
          ${matched
          .map(
            (it) => `
            <button type="button" class="lib-item" data-cmd="${escapeHtml(it.say)}">
              <div class="lib-item-name">${escapeHtml(it.name)}</div>
              <div class="lib-item-desc">${escapeHtml(it.desc)}</div>
              <div class="lib-item-say">“${escapeHtml(it.say)}”</div>
            </button>`
          )
          .join("")}
        </div>
      </div>`;
    }).filter(Boolean);

    libContent.innerHTML = blocks.length
      ? blocks.join("")
      : `<div style="color:#94a3b8;font-size:13px;padding:12px 0;">No commands match “${escapeHtml(filterText)}”.</div>`;

    libContent.querySelectorAll(".lib-item[data-cmd]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cmd = btn.getAttribute("data-cmd") || "";
        closeCommandLibrary();
        if (cmd.startsWith("Click 📎")) {
          if (assetFileInput) assetFileInput.click();
        } else if (cmd) {
          sendTextCommand(cmd);
        }
      });
    });
  }

  function openCommandLibrary() {
    if (!commandLibraryModal) return;
    renderCommandLibrary(libSearchInput ? libSearchInput.value : "");
    commandLibraryModal.classList.remove("hidden");
    if (libSearchInput) setTimeout(() => libSearchInput.focus(), 40);
  }

  function closeCommandLibrary() {
    if (commandLibraryModal) commandLibraryModal.classList.add("hidden");
  }

  window.sendTextCommand = sendTextCommand;
  requestAnimationFrame(renderVoiceWave);
  const w = waveCanvas.width;
  const h = waveCanvas.height;
  waveCtx.clearRect(0, 0, w, h);

  if (currentState !== "speaking" && currentState !== "listening") return;
  const bars = 28;
  const barW = 4;
  const gap = 6;
  const totalW = bars * (barW + gap);
  const startX = (w - totalW) / 2;
  const t = now * 0.004;

  for (let i = 0; i < bars; i++) {
    const amp = currentState === "speaking"
      ? 0.25 + 0.65 * Math.abs(Math.sin(t * 2.4 + i * 0.55))
      : 0.14 + 0.12 * Math.abs(Math.sin(t + i * 0.45));
    const bh = 4 + amp * (h - 12);
    waveCtx.fillStyle = currentState === "speaking" ? "rgba(56, 189, 248, 0.85)" : "rgba(52, 211, 153, 0.72)";
    waveCtx.beginPath();
    waveCtx.roundRect(startX + i * (barW + gap), (h - bh) / 2, barW, bh, 2);
    waveCtx.fill();
  }
}

function stopPlayback() {
  playbackUntilMs = 0;
  simliPcmQueue = [];
  if (simliClient && simliReady) {
    try { simliClient.ClearBuffer(); } catch (_) { }
  }
  if (playerNode) playerNode.port.postMessage({ command: "clear" });
}

let fallbackPlayerInitPromise = null;

async function ensureFallbackAudioPlayer() {
  if (playerNode) return;
  if (fallbackPlayerInitPromise) return fallbackPlayerInitPromise;
  fallbackPlayerInitPromise = (async () => {
    try {
      playerCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 24000 });
      if (playerCtx.state === "suspended") await playerCtx.resume();
      await playerCtx.audioWorklet.addModule("/static/pcm-player-processor.js");
      playerNode = new AudioWorkletNode(playerCtx, "pcm-player-processor");
      playerNode.connect(playerCtx.destination);
    } finally {
      fallbackPlayerInitPromise = null;
    }
  })();
  return fallbackPlayerInitPromise;
}

async function initSimliAvatar() {
  try {
    const res = await fetch("/api/simli-token", { method: "POST" });
    if (!res.ok) throw new Error("Simli token request failed");
    const tokenPayload = await res.json();
    if (tokenPayload.available === false || !tokenPayload.session_token) {
      simliReady = false;
      const subEl = document.getElementById("avatarSub");
      if (subEl) subEl.textContent = "Gemini Live Native Voice";
      return;
    }
    const { session_token, ice_servers } = tokenPayload;

    simliClient = new SimliClient(
      session_token,
      simliVideo,
      simliAudio,
      ice_servers || null,
      LogLevel.INFO
    );

    simliClient.on("start", () => {
      simliReady = true;
      simliVideo.muted = true;
      simliAudio.muted = false;
      if (playerNode) playerNode.port.postMessage({ command: "clear" });
      avatarPhoto.classList.add("hidden");
      simliVideo.classList.remove("hidden");
    });

    simliClient.on("stop", () => {
      simliReady = false;
      simliAudio.muted = true;
      simliAudio.srcObject = null;
      simliVideo.classList.add("hidden");
      avatarPhoto.classList.remove("hidden");
      if (isVoiceActive) {
        ensureFallbackAudioPlayer().catch((err) => console.error("Fallback player error:", err));
      }
    });

    simliClient.on("error", (detail) => {
      console.error("Simli error event:", detail);
      simliReady = false;
      simliAudio.muted = true;
      simliAudio.srcObject = null;
      simliVideo.classList.add("hidden");
      avatarPhoto.classList.remove("hidden");
      if (isVoiceActive) {
        ensureFallbackAudioPlayer().catch((err) => console.error("Fallback player error:", err));
      }
    });

    await simliClient.start();
    simliReady = true;
    avatarPhoto.classList.add("hidden");
    simliVideo.classList.remove("hidden");
  } catch (err) {
    const reason = (err && err.message) || (typeof err === "string" ? err : JSON.stringify(err)) || "WebRTC connection error";
    console.error("Simli start error:", err);
    if (!simliReady) {
      showNotice(`Simli video fallback to audio: ${reason}`);
    }
  }
}

async function startLiveVoice() {
  if (isVoiceActive) return;
  micBtn.disabled = true;
  setStatus("reasoning", "Connecting Avatar & Voice...");
  simliAudio.muted = false;
  simliAudio.volume = 1.0;
  simliVideo.muted = true;

  // Start Simli WebRTC Neural Lip-Sync Video + Fallback 24kHz Player
  await initSimliAvatar();

  if (!simliReady) {
    await ensureFallbackAudioPlayer();
  }

  captureCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (captureCtx.state === "suspended") await captureCtx.resume();
  await captureCtx.audioWorklet.addModule("/static/pcm-capture-processor.js");
  const useNoise = noiseFilterToggle.checked;

  micStream = await navigator.mediaDevices.getUserMedia({
    audio: {
      channelCount: 1,
      noiseSuppression: useNoise,
      echoCancellation: true,
      autoGainControl: true,
    },
  });

  const source = captureCtx.createMediaStreamSource(micStream);
  let lastNode = source;
  if (useNoise) {
    const hpf = captureCtx.createBiquadFilter();
    hpf.type = "highpass";
    hpf.frequency.value = 120;
    lastNode.connect(hpf);
    lastNode = hpf;
  }

  captureNode = new AudioWorkletNode(captureCtx, "pcm-capture-processor");
  lastNode.connect(captureNode);

  let reconnectDelayMs = 800;
  let reconnectTimer = null;

  const connectVoiceSocket = () => {
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (ws) {
      ws.onclose = null;
      try { ws.close(); } catch (_) { }
      ws = null;
    }
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws/voice`);
    ws.binaryType = "arraybuffer";

    ws.onclose = () => {
      if (isVoiceActive) {
        setStatus("reasoning", "Reconnecting Voice...");
        const delay = reconnectDelayMs;
        reconnectTimer = setTimeout(() => {
          reconnectTimer = null;
          if (isVoiceActive) connectVoiceSocket();
        }, delay);
      }
    };

    ws.onmessage = (evt) => {
      if (evt.data instanceof ArrayBuffer) {
        const chunkMs = (evt.data.byteLength / 48000) * 1000;
        playbackUntilMs = Math.max(Date.now(), playbackUntilMs) + chunkMs;
        if (simliClient && simliReady) {
          push24kToSimli(evt.data, false);
        } else if (playerNode) {
          playerNode.port.postMessage(evt.data, [evt.data]);
        }
        return;
      }

      let msg;
      try {
        msg = JSON.parse(evt.data);
      } catch (err) {
        console.error("Malformed WS message:", err);
        return;
      }
      if (msg.type === "status") {
        if (msg.state === "listening") {
          reconnectDelayMs = 800;
          if (
            noticeBanner &&
            !noticeBanner.classList.contains("hidden") &&
            /capacity|switching to|retrying/i.test(noticeBanner.textContent || "")
          ) {
            noticeBanner.classList.add("hidden");
          }
        }
        const labels = {
          listening: "Listening",
          reasoning: "Thinking...",
          tool_calling: "Running Analysis...",
          speaking: "Speaking",
        };
        setStatus(msg.state, labels[msg.state] || msg.state);
        if (msg.state === "tool_calling") {
          if (msg.tool === "generate_best_creative") {
            setStatus("tool_calling", "Creating Creative...");
            showAiLoader("Generating ad creative...", "creative");
          } else if (msg.tool === "generate_presentation") {
            setStatus("tool_calling", "Designing Deck...");
            showAiLoader("Designing Gamma-style presentation deck...", "presentation");
          } else if (msg.tool === "generate_auto_report" || msg.tool === "generate_media_plan") {
            setStatus("tool_calling", "Building Report...");
            showAiLoader("Compiling Meridian MMM & Excel workbook...", "report");
          } else if (msg.tool === "wablast_marketing" || msg.tool === "crm_manage_leads") {
            setStatus("tool_calling", "Running WABlast...");
            showAiLoader("Cleaning CRM leads & dispatching via WABlast...", "whatsapp");
          } else if (msg.tool === "youtube_upload_videos") {
            setStatus("tool_calling", "Uploading to YouTube...");
            showAiLoader("Analyzing videos, generating SEO metadata & uploading...", "youtube");
          } else if (msg.tool === "query_brochures_rag") {
            showAiLoader("Searching 100+ competitor brochures...");
          } else if (msg.tool === "query_competitor_creatives") {
            showAiLoader("Analyzing competitor long-run creatives...");
          } else {
            showAiLoader("Aria is querying live data & preparing your visual...");
          }
        }
      } else if (msg.type === "transcript") {
        appendBubble(msg.role, msg.text, true);
      } else if (msg.type === "turn_complete") {
        hideAiLoader(true);
        push24kToSimli(null, true);
        finalizeTurnBubbles();
      } else if (msg.type === "interrupted") {
        hideAiLoader(true);
        finalizeTurnBubbles();
        stopPlayback();
      } else if (msg.type === "tool_event") {
        if (msg.artifact) {
          renderInlineArtifact(msg.artifact);
        } else {
          hideAiLoader(true);
        }
      } else if (msg.type === "meeting_transcript_update") {
        const txBoxes = document.querySelectorAll(".mtg-transcript-box");
        const statusEls = document.querySelectorAll(".mtg-speech-status");
        const actionBoxes = document.querySelectorAll(".mtg-live-actions");
        const txBox = txBoxes[txBoxes.length - 1];
        const statusEl = statusEls[statusEls.length - 1];
        const actionBox = actionBoxes[actionBoxes.length - 1];
        if (msg.filtered_out) {
          if (statusEl) statusEl.textContent = `🧹 Filtered irrelevant chatter (${msg.reason || "off-topic"}) — not added to notes.`;
          incrementImpact(0, 2);
        } else if (msg.cleaned) {
          if (txBox) txBox.value = (txBox.value ? txBox.value + "\n" : "") + msg.cleaned;
          if (Array.isArray(msg.detected_actions) && msg.detected_actions.length && actionBox) {
            if (statusEl) statusEl.textContent = `✨ Detected ${msg.detected_actions.length} actionable task(s) — review & approve below.`;
            renderMeetingActionCards(actionBox, msg.detected_actions, msg.session_id);
          } else if (statusEl) {
            statusEl.textContent = "✓ Voice point recorded silently.";
          }
        }
      } else if (msg.type === "notice") {
        showNotice(msg.message);
      } else if (msg.type === "error") {
        if (msg.code === "resource_exhausted") {
          reconnectDelayMs = Math.min(Math.max(reconnectDelayMs * 2, 3000), 15000);
        }
        showNotice(msg.message);
      }
    };
  };

  captureNode.port.onmessage = (event) => {
    if (event.data.type === "audio") {
      // Prevent speaker echo (including buffered audio still playing after turn_complete)
      const isAiPlaying = currentState === "speaking" || Date.now() < (playbackUntilMs + 450);
      if (isAiPlaying) {
        if (event.data.rms > 0.08) {
          stopPlayback();
          if (ws && ws.readyState === WebSocket.OPEN) ws.send(event.data.pcm);
        }
        return;
      }
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(event.data.pcm);
      }
    }
  };

  connectVoiceSocket();

  isVoiceActive = true;
  micBtn.disabled = false;
  micBtn.classList.add("active");
  micBtnLabel.textContent = "On Call";
  interruptBtn.classList.remove("hidden");
  endBtn.classList.remove("hidden");
}

function stopLiveVoice() {
  isVoiceActive = false;
  stopPlayback();
  if (simliClient) { try { simliClient.stop(); } catch (_) { } simliClient = null; }
  simliReady = false;
  simliVideo.srcObject = null;
  simliAudio.srcObject = null;
  simliVideo.classList.add("hidden");
  avatarPhoto.classList.remove("hidden");
  if (captureNode) { captureNode.disconnect(); captureNode = null; }
  if (playerNode) { playerNode.disconnect(); playerNode = null; }
  if (micStream) { micStream.getTracks().forEach((t) => t.stop()); micStream = null; }
  if (captureCtx) { captureCtx.close(); captureCtx = null; }
  if (playerCtx) { playerCtx.close(); playerCtx = null; }
  if (ws) { ws.close(); ws = null; }

  micBtn.classList.remove("active");
  micBtnLabel.textContent = "Start Live Call";
  interruptBtn.classList.add("hidden");
  endBtn.classList.add("hidden");
  setStatus("idle", "Ready");
}

micBtn.addEventListener("click", () => {
  if (isVoiceActive) stopLiveVoice();
  else startLiveVoice().catch((e) => { micBtn.disabled = false; showNotice(`Call error: ${e.message}`); });
});

window.addEventListener("beforeunload", () => {
  if (isVoiceActive || simliClient) stopLiveVoice();
});

interruptBtn.addEventListener("click", () => stopPlayback());
endBtn.addEventListener("click", () => stopLiveVoice());
resetBtn.addEventListener("click", () => {
  conversationFeed.innerHTML = "";
  conversationFeed.classList.add("hidden");
  emptyHero.classList.remove("hidden");
  resetBtn.classList.add("hidden");
  window.__activeMeeting = null;
  const actWin = document.getElementById("activitySideWindow");
  const actBody = document.getElementById("activityWinBody");
  if (actWin) actWin.classList.add("hidden");
  if (actBody) actBody.innerHTML = "";
  finalizeTurnBubbles();
});

async function sendTextCommand(rawText) {
  const text = (rawText || "").trim();
  if (!text) return;

  activateChatFeed();
  appendBubble("user", text, false);
  finalizeTurnBubbles();

  const low = text.toLowerCase();
  if (/(ppt|pptx|presentation|powerpoint|slide|deck)/.test(low)) {
    showAiLoader("Designing Gamma-style presentation deck...", "presentation");
  } else if (/(report|excel|xlsx|media plan)/.test(low)) {
    showAiLoader("Compiling Meridian MMM & Excel workbook...", "report");
  } else {
    showAiLoader("Aria is analyzing data & preparing your visual...");
  }

  if (textChatInput) textChatInput.disabled = true;
  if (textChatSendBtn) textChatSendBtn.disabled = true;

  try {
    const resp = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await resp.json();
    hideAiLoader();
    if (data.reply) {
      appendBubble("assistant", data.reply, false);
      finalizeTurnBubbles();
      incrementImpact(1, 5);
    }
    if (data.artifact) {
      renderInlineArtifact(data.artifact);
    }
  } catch (err) {
    hideAiLoader(true);
    showNotice(`Text command error: ${err.message}`);
  } finally {
    if (textChatInput) {
      textChatInput.disabled = false;
      textChatInput.value = "";
      textChatInput.focus();
    }
    if (textChatSendBtn) textChatSendBtn.disabled = false;
  }
}

if (textChatForm) {
  textChatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendTextCommand(textChatInput ? textChatInput.value : "");
  });
}

async function uploadAndAuditAsset(file) {
  if (!file) return;
  activateChatFeed();
  appendBubble("user", `Uploaded asset for Vision Audit: ${file.name}`, false);
  finalizeTurnBubbles();
  showAiLoader(`Auditing ${file.name} with Gemini Vision & RERA Policy...`);

  const fd = new FormData();
  fd.append("file", file);
  fd.append("prompt", textChatInput ? textChatInput.value : "");
  try {
    const resp = await fetch("/api/vision-audit", { method: "POST", body: fd });
    const data = await resp.json();
    hideAiLoader();
    if (data.reply) {
      appendBubble("assistant", data.reply, false);
      finalizeTurnBubbles();
      incrementImpact(1, 5);
    }
    if (data.artifact) renderInlineArtifact(data.artifact);
  } catch (err) {
    hideAiLoader(true);
    showNotice(`Upload error: ${err.message}`);
  }
}

if (assetUploadBtn && assetFileInput) {
  assetUploadBtn.addEventListener("click", () => assetFileInput.click());
  assetFileInput.addEventListener("change", () => {
    if (assetFileInput.files && assetFileInput.files[0]) {
      uploadAndAuditAsset(assetFileInput.files[0]);
      assetFileInput.value = "";
    }
  });
}

if (chatPanelEl) {
  chatPanelEl.addEventListener("dragover", (e) => e.preventDefault());
  chatPanelEl.addEventListener("drop", (e) => {
    e.preventDefault();
    if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
      uploadAndAuditAsset(e.dataTransfer.files[0]);
    }
  });
}

const VOICE_LIBRARY_CATALOG = [
  {
    category: "🛡️ Autonomous Watchdog & Simulation",
    items: [
      { name: "Spend-Guard Autonomous Audit", desc: "Detects CPL spikes & channel saturation and prepares a 3-step fix.", say: "Run an autonomous Spend-Guard audit" },
      { name: "Voice Option Tick & Execute", desc: "Ticks and executes recovery options 1, 2, or 3 hands-free.", say: "Select option 1 and 2 and execute" },
      { name: "Meridian What-If Simulator", desc: "Interactive channel sliders to preview Leads, Visits & CAC.", say: "Open budget simulator and shift 20% to Google" },
    ],
  },
  {
    category: "🎙️ Meetings, Notes & Scheduler",
    items: [
      { name: "Record Google Meet Notes", desc: "Records live voice points, structures notes & emails participants.", say: "Aria please record meeting notes" },
      { name: "Record Offline Meeting Notes", desc: "Captures in-person room meeting points, saves .md & emails team.", say: "Aria please record offline meeting notes" },
      { name: "Finish & Send Meeting Notes", desc: "Summarizes point-by-point notes, decisions & actions and emails all.", say: "Meeting done, send notes to participants" },
      { name: "Schedule Google Meet / Offline", desc: "Schedules meeting, creates Meet link & .ics invite and emails attendees.", say: "Schedule Google Meet on 2026-12-06 11:00 with team@estatevoice.ai" },
    ],
  },
  {
    category: "🎨 Creatives, Offers Archive & Vision",
    items: [
      { name: "1-Year Creatives Archive (55+ Themes)", desc: "Fetches past creatives by offer (10:90, 20:80, Zero Stamp Duty, Diwali).", say: "We ran 10:90 offer a few months back, fetch all those creatives" },
      { name: "RERA Ad Creative Studio", desc: "Generates 1080x1080 PNG + OpenAdKit A/B/C variants & RERA badge.", say: "Generate best RERA ad creative for BeCloud" },
      { name: "Competitor Ad Spy", desc: "Finds top long-running competitor ads & winning hooks.", say: "Show top long-running competitor creatives" },
      { name: "Brochure RERA RAG", desc: "Answers price, sqft, possession, RERA & amenity questions from PDFs.", say: "Check brochure RERA details and amenities for SkyIsTheLimit" },
      { name: "Multimodal Asset Vision Audit", desc: "Upload/drop any ad image or PDF (📎) for hook score & counter-ad.", say: "Click 📎 or drop an ad image / PDF to audit" },
    ],
  },
  {
    category: "📊 Analytics, MMM & Forecasting",
    items: [
      { name: "Live Marketing KPIs", desc: "Spend, Leads, Site Visits, Bookings, CPL, CPSV & CAC across projects.", say: "Show marketing KPIs for BeCloud last 12 weeks" },
      { name: "Google Meridian MMM", desc: "Baseline vs Incremental Lift, ROI, mROI & budget reallocation.", say: "Run Meridian MMM analysis for the full portfolio" },
      { name: "52-Week Time-Series Forecast", desc: "Seasonal forecast with 95% confidence bands for visits, leads or CAC.", say: "Forecast site visits for the next 12 weeks" },
      { name: "Custom SQL & Dynamic Charts", desc: "Runs custom SQLite comparisons and renders Bar, Line, or Pie charts.", say: "Compare monthly spend vs leads as a bar chart" },
    ],
  },
  {
    category: "📽️ Executive Decks, Excel & Media Plans",
    items: [
      { name: "Auto-PPT Executive Deck (.pptx)", desc: "7-slide 16:9 PowerPoint with logo, 3-month KPIs, creatives & media plan.", say: "Create a PPT on digital marketing performance report" },
      { name: "Executive Excel Auto-Report (.xlsx)", desc: "Multi-tab downloadable Excel combining KPIs, MMM & forecasts.", say: "Generate an Excel auto report for BeCloud" },
      { name: "Monthly Media Plan (--mmm+timeseries)", desc: "5-network monthly allocation table & downloadable Excel plan.", say: "Generate media plan for January 2027" },
    ],
  },
  {
    category: "📢 Live Ads, CRM, WhatsApp & YouTube",
    items: [
      { name: "Live Meta Ads & Google Ads", desc: "Queries live Meta Ads & Google Ads campaign performance via MCP.", say: "Check live Meta Ads and Google Ads performance" },
      { name: "CRM Leads & WABlast Outreach", desc: "Create/clean CRM leads, approve templates & send WhatsApp blasts.", say: "Send WhatsApp blast to Hot leads in SkyIsTheLimit" },
      { name: "YouTube SEO & Video Upload", desc: "Analyzes local video folder, writes SEO titles/tags & uploads to YouTube.", say: "Preview YouTube upload metadata for my local videos" },
    ],
  },
];

function renderCommandLibrary(filterText = "") {
  if (!libContent) return;
  const q = (filterText || "").trim().toLowerCase();
  const blocks = VOICE_LIBRARY_CATALOG.map((cat) => {
    const matched = cat.items.filter(
      (it) =>
        !q ||
        cat.category.toLowerCase().includes(q) ||
        it.name.toLowerCase().includes(q) ||
        it.desc.toLowerCase().includes(q) ||
        it.say.toLowerCase().includes(q)
    );
    if (!matched.length) return "";
    return `
      <div>
        <div class="lib-cat-title">${escapeHtml(cat.category)}</div>
        <div class="lib-grid">
          ${matched
        .map(
          (it) => `
            <button type="button" class="lib-item" data-cmd="${escapeHtml(it.say)}">
              <div class="lib-item-name">${escapeHtml(it.name)}</div>
              <div class="lib-item-desc">${escapeHtml(it.desc)}</div>
              <div class="lib-item-say">“${escapeHtml(it.say)}”</div>
            </button>`
        )
        .join("")}
        </div>
      </div>`;
  }).filter(Boolean);

  libContent.innerHTML = blocks.length
    ? blocks.join("")
    : `<div style="color:#94a3b8;font-size:13px;padding:12px 0;">No commands match “${escapeHtml(filterText)}”.</div>`;

  libContent.querySelectorAll(".lib-item[data-cmd]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cmd = btn.getAttribute("data-cmd") || "";
      closeCommandLibrary();
      if (cmd.startsWith("Click 📎")) {
        if (assetFileInput) assetFileInput.click();
      } else if (cmd) {
        sendTextCommand(cmd);
      }
    });
  });
}

function openCommandLibrary() {
  if (!commandLibraryModal) return;
  renderCommandLibrary(libSearchInput ? libSearchInput.value : "");
  commandLibraryModal.classList.remove("hidden");
  if (libSearchInput) setTimeout(() => libSearchInput.focus(), 40);
}

function closeCommandLibrary() {
  if (commandLibraryModal) commandLibraryModal.classList.add("hidden");
}

window.sendTextCommand = sendTextCommand;
requestAnimationFrame(renderVoiceWave);

