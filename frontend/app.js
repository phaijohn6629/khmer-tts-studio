// ប្តូរ Link ស្វ័យប្រវត្តិ៖ ពេលតេស្តលើម៉ាស៊ីនហៅមក 127.0.0.1:8000 ពេលដាក់ Online ហៅទៅ Render
const IS_LOCAL =
  window.location.hostname === "localhost" ||
  window.location.hostname === "127.0.0.1" || window.location.protocol === "file:";
const API_BASE = IS_LOCAL
  ? "http://127.0.0.1:8000"
  : "https://khmer-tts-studio.onrender.com";
const API_URL = `${API_BASE}/api/tts`;

// សម្គាល់អ្នកប្រើប្រាស់៖ "guest" ពេលមិនទាន់ចូល, ប្តូរជា user.uid ពេលចូលជាមួយ Google
let currentUid = "guest";

// ===== Firebase config (បិទភ្ជាប់តម្លៃពី Firebase Console) =====
// Console → Project settings → General → Your apps → Web app → SDK setup and configuration
// (ទាំងនេះមិនមែនជាសម្ងាត់ទេ ប៉ុន្តែត្រូវកំណត់ Authorized domains ក្នុង Authentication → Settings)
const FIREBASE_CONFIG = {
  apiKey: "AIzaSyAtfudfLGNHCFYUwGxLM8_lfSZ-jYWQ6J8",
  authDomain: "math-teacher-system-bt.firebaseapp.com",
  projectId: "math-teacher-system-bt",
  appId: "1:134725787928:web:50343e4b7c7247833c3e6d",
};
const FIREBASE_VERSION = "11.0.2";
const FIREBASE_CONFIGURED = !Object.values(FIREBASE_CONFIG).some((v) => v.includes("PASTE_"));

const $ = (id) => document.getElementById(id);
const textInput = $("textInput");
const charCount = $("charCount");
const durationEst = $("durationEst");
const voiceSelect = $("voiceSelect");
const rateRange = $("rateRange");
const rateValue = $("rateValue");
const pitchRange = $("pitchRange");
const pitchValue = $("pitchValue");
const cfgRange = $("cfgRange");
const cfgValue = $("cfgValue");
const cfgHint = $("cfgHint");
const engineSelect = $("engineSelect");
const studioToggle = $("studioToggle");
const generateBtn = $("generateBtn");
const statusText = $("statusText");
const statusMsg = $("statusMsg");

const MAX_CHARS = 5000;
const DEFAULT_SPEED = 1.0;
const DEFAULT_PITCH = -2;
const DEFAULT_CFG = 2.0;
const CHARS_PER_SEC = 13; // ប៉ាន់ស្មានល្បឿននិយាយខ្មែរ ត្រង់ speed 1.0×

const formatSigned = (val, unit) => `${Number(val) >= 0 ? "+" : ""}${val}${unit}`;
const fmtTime = (s) => {
  if (!isFinite(s) || s < 0) s = 0;
  return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
};
// Speed 1.0× → "+0%" (ទម្រង់ edge-tts ដែល Backend ទទួល)
const speedToRate = (speed) => formatSigned(Math.round((Number(speed) - 1) * 100), "%");

// ===== ជូនដំណឹងពេល Server ដាស់ពី Sleep =====
let activeWakeupTimer = null;

function startWakeupNotice() {
  if (!statusText) return;
  statusText.textContent = "កំពុងបំប្លែងទៅជាសំឡេង...";
  if (activeWakeupTimer) clearTimeout(activeWakeupTimer);
  activeWakeupTimer = setTimeout(() => {
    statusText.textContent =
      "Server កំពុងដាស់ពី Sleep Mode (អាចចំណាយពេលប្រហែល ៣០–៥០ វិនាទីលើកដំបូង)...";
  }, 4000);
}

function stopWakeupNotice(message = "") {
  if (activeWakeupTimer) {
    clearTimeout(activeWakeupTimer);
    activeWakeupTimer = null;
  }
  if (statusText && message !== null) {
    statusText.textContent = message;
  }
}

async function fetchWithWakeupNotice(url, options) {
  startWakeupNotice();
  try {
    const res = await fetch(url, options);
    stopWakeupNotice(
      res.ok
        ? "បំប្លែងសំឡេងបានជោគជ័យ!"
        : "មានបញ្ហាពី Server សូមព្យាយាមម្តងទៀត។"
    );
    return res;
  } catch (err) {
    stopWakeupNotice("មិនអាចភ្ជាប់ទៅ Server បានទេ សូមព្យាយាមម្តងទៀត។");
    throw err;
  }
}

// ===== កម្មវិធីនិពន្ធ៖ ចំនួនតួអក្សរ និងរយៈពេលប៉ាន់ស្មាន =====
function updateEditorStats() {
  const n = textInput.value.length;
  charCount.textContent = `${n.toLocaleString()} / ${MAX_CHARS.toLocaleString()} តួអក្សរ`;
  const speed = Number(rateRange.value) || 1;
  durationEst.textContent = `≈ ${fmtTime(n / (CHARS_PER_SEC * speed))}`;
}

function setText(value) {
  textInput.value = value;
  updateEditorStats();
}

$("sampleMathBtn").addEventListener("click", () =>
  setText("សួស្តីប្អូនៗ ថ្ងៃនេះយើងសិក្សាអំពីអនុគមន៍ និងក្រាហ្វគណិតវិទ្យា។ ឧទាហរណ៍ x^2 + 3 = 7។")
);
$("sampleGreetBtn").addEventListener("click", () =>
  setText("សូមស្វាគមន៍មកកាន់ Khmer TTS Studio សម្រាប់បំប្លែងអត្ថបទខ្មែរទៅជាសំឡេង។")
);
$("clearTextBtn").addEventListener("click", () => {
  setText("");
  $("normalizePanel").classList.add("hidden");
});
textInput.addEventListener("input", updateEditorStats);

// ===== មើល "Normalize Math & Numbers" ជាមុន =====
const normalizeBtn = $("normalizeBtn");
normalizeBtn.addEventListener("click", async () => {
  const text = textInput.value.trim();
  const panel = $("normalizePanel");
  const out = $("normalizeOut");
  if (!text) {
    statusMsg.textContent = "សូមបញ្ចូលអត្ថបទខ្មែរជាមុនសិន។";
    return;
  }
  normalizeBtn.disabled = true;
  out.textContent = "កំពុងដំណើរការ…";
  panel.classList.remove("hidden");
  try {
    const res = await fetch(`${API_BASE}/api/normalize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, engine: engineSelect.value }),
    });
    if (!res.ok) throw new Error("Server មិនឆ្លើយតប");
    out.textContent = (await res.json()).normalized;
  } catch (err) {
    out.textContent = `មិនអាចមើលជាមុនបានទេ៖ ${err.message}`;
  } finally {
    normalizeBtn.disabled = false;
  }
});
$("normalizeClose").addEventListener("click", () => $("normalizePanel").classList.add("hidden"));

// ===== ស្លាយឌើរ =====
function syncSliderLabels() {
  rateValue.textContent = `${Number(rateRange.value).toFixed(2)}×`;
  pitchValue.textContent = formatSigned(pitchRange.value, "Hz");
  cfgValue.textContent = Number(cfgRange.value).toFixed(1);
  updateEditorStats();
}
[rateRange, pitchRange, cfgRange].forEach((el) => el.addEventListener("input", syncSliderLabels));

$("resetSettingsBtn").addEventListener("click", () => {
  rateRange.value = DEFAULT_SPEED;
  pitchRange.value = DEFAULT_PITCH;
  cfgRange.value = DEFAULT_CFG;
  syncSliderLabels();
  saveCurrentSettings();
});

// Stability (cfg_value) មានតែក្នុង VoxCPM2
function updateEngineDependentUI() {
  const isVox = engineSelect.value === "voxcpm";
  cfgRange.disabled = !isVox;
  $("stabilityGroup").classList.toggle("opacity-50", !isVox);
  cfgHint.classList.toggle("hidden", isVox);
}

// ===== កាតសំឡេង ធ្វើសមកាលកម្មជាមួយ #voiceSelect =====
const voiceCards = document.querySelectorAll(".voice-card");

function syncVoiceCards() {
  voiceCards.forEach((card) => {
    const on = card.dataset.voice === voiceSelect.value;
    card.classList.toggle("active", on);
    card.setAttribute("aria-checked", on ? "true" : "false");
  });
}

voiceCards.forEach((card) => {
  card.addEventListener("click", () => {
    voiceSelect.value = card.dataset.voice;
    voiceSelect.dispatchEvent(new Event("change"));
  });
});

// ===== ការរក្សាទុកការកំណត់ =====
const STORAGE_KEY = "khmer_tts_studio_settings_v2";
const LEGACY_STORAGE_KEY = "khmer_tts_studio_settings_v1";

function loadSavedSettings() {
  try {
    let raw = localStorage.getItem(STORAGE_KEY);
    let legacy = false;
    if (!raw) {
      raw = localStorage.getItem(LEGACY_STORAGE_KEY);
      legacy = true;
    }
    if (!raw) return;
    const saved = JSON.parse(raw);

    if (saved.voice) voiceSelect.value = saved.voice;
    if (legacy && saved.rate !== undefined) {
      // v1 ផ្ទុក rate ជា % (-50…50) → បម្លែងជា speed
      rateRange.value = Math.min(1.4, Math.max(0.7, 1 + Number(saved.rate) / 100));
    } else if (saved.speed !== undefined) {
      rateRange.value = saved.speed;
    }
    if (saved.pitch !== undefined) pitchRange.value = saved.pitch;
    if (saved.cfg !== undefined) cfgRange.value = saved.cfg;
    if (saved.engine) engineSelect.value = saved.engine;
    if (saved.studio !== undefined) studioToggle.checked = saved.studio;
  } catch (err) {
    console.warn("Could not load saved TTS settings:", err);
  }
}

function saveCurrentSettings() {
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        voice: voiceSelect.value,
        speed: rateRange.value,
        pitch: pitchRange.value,
        cfg: cfgRange.value,
        studio: studioToggle.checked,
        engine: engineSelect.value,
      })
    );
  } catch (err) {
    console.warn("Could not save TTS settings:", err);
  }
}

// ===== Server status + Settings modal (Colab tunnel URL) =====
const COLAB_KEY = "khmer_tts_studio_colab_url";
const colabUrlInput = $("colabUrlInput");
const colabUrlMsg = $("colabUrlMsg");
const settingsModal = $("settingsModal");
let colabUrl = "";
let colabOnline = false;

function loadColabUrl() {
  try { colabUrl = localStorage.getItem(COLAB_KEY) || ""; } catch (_) { colabUrl = ""; }
}

function saveColabUrl(value) {
  colabUrl = value;
  try {
    if (value) localStorage.setItem(COLAB_KEY, value);
    else localStorage.removeItem(COLAB_KEY);
  } catch (_) {}
}

function normalizeColabInput(raw) {
  const v = (raw || "").trim().replace(/\/+$/, "");
  if (!v) return "";
  return /^https:\/\/[^\s/]+$/i.test(v) ? v : null; // null = មិនត្រឹមត្រូវ
}

function renderServerBadge(state) {
  const dot = $("serverDot");
  const label = $("serverLabel");
  const map = {
    checking: ["bg-stone-300", "កំពុងពិនិត្យ…"],
    colab: ["bg-emerald-500", "Colab GPU"],
    backup: ["bg-amber-500", "Backup API"],
    offline: ["bg-red-500", "Server មិនដំណើរការ"],
  };
  const [color, text] = map[state];
  dot.className = `h-2 w-2 rounded-full ${color}`;
  label.textContent = text;
}

async function checkServerStatus(urlOverride = colabUrl) {
  renderServerBadge("checking");
  try {
    const q = urlOverride ? `?colab_url=${encodeURIComponent(urlOverride)}` : "";
    const res = await fetch(`${API_BASE}/api/status${q}`);
    if (!res.ok) throw new Error(String(res.status));
    const data = await res.json();
    colabOnline = data.colab === true;
    renderServerBadge(colabOnline ? "colab" : "backup");
    return data;
  } catch (_) {
    colabOnline = false;
    renderServerBadge("offline");
    return null;
  }
}

function openSettings() {
  colabUrlInput.value = colabUrl;
  colabUrlMsg.textContent = "";
  settingsModal.classList.remove("hidden");
  colabUrlInput.focus();
}
function closeSettings() { settingsModal.classList.add("hidden"); }

$("serverBadge").addEventListener("click", openSettings);
$("settingsClose").addEventListener("click", closeSettings);
settingsModal.addEventListener("click", (e) => { if (e.target === settingsModal) closeSettings(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSettings(); });

$("colabTestBtn").addEventListener("click", async () => {
  const url = normalizeColabInput(colabUrlInput.value);
  if (url === null) { colabUrlMsg.textContent = "URL ត្រូវចាប់ផ្តើមដោយ https:// ហើយគ្មាន path។"; return; }
  colabUrlMsg.textContent = "កំពុងសាកល្បង…";
  const data = await checkServerStatus(url);
  if (!data) colabUrlMsg.textContent = "❌ មិនអាចទាក់ទង Backend បានទេ។";
  else if (data.colab) colabUrlMsg.textContent = "✅ Colab ដំណើរការ";
  else colabUrlMsg.textContent = "⚠️ Colab មិនឆ្លើយតប (URL ខុស ឬផុតកំណត់) — នឹងប្រើ Backup API។";
});

$("colabSaveBtn").addEventListener("click", async () => {
  const url = normalizeColabInput(colabUrlInput.value);
  if (url === null) { colabUrlMsg.textContent = "URL ត្រូវចាប់ផ្តើមដោយ https:// ហើយគ្មាន path។"; return; }
  saveColabUrl(url);
  closeSettings();
  await checkServerStatus();
});

$("colabClearBtn").addEventListener("click", async () => {
  saveColabUrl("");
  colabUrlInput.value = "";
  colabUrlMsg.textContent = "បានលុប URL";
  await checkServerStatus();
});

// ===== Audio Studio: Take A / B =====
const slots = {};
let targetSlot = "A";
let audioCtx = null;

function getAudioCtx() {
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  return audioCtx;
}

function computePeaks(buffer, bars) {
  const data = buffer.getChannelData(0);
  const step = Math.max(1, Math.floor(data.length / bars));
  const peaks = new Float32Array(bars);
  for (let i = 0; i < bars; i++) {
    let max = 0;
    const start = i * step;
    const end = Math.min(start + step, data.length);
    for (let j = start; j < end; j++) {
      const v = Math.abs(data[j]);
      if (v > max) max = v;
    }
    peaks[i] = max;
  }
  return peaks;
}

function drawWave(slot) {
  const { canvas, peaks, audio } = slot;
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  if (!w || !h) return;
  if (canvas.width !== w * dpr) { canvas.width = w * dpr; canvas.height = h * dpr; }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  const barW = 3, gap = 2;
  const n = Math.floor(w / (barW + gap));
  const progress = audio.duration ? audio.currentTime / audio.duration : 0;
  for (let i = 0; i < n; i++) {
    const p = peaks ? peaks[Math.floor((i / n) * peaks.length)] : 0.04;
    const bh = Math.max(2, p * (h - 4));
    ctx.fillStyle = peaks && i / n <= progress ? "#4f46e5" : "#d6d3d1";
    ctx.beginPath();
    ctx.roundRect(i * (barW + gap), (h - bh) / 2, barW, bh, 1.5);
    ctx.fill();
  }
}

function updateTakeUI(slot) {
  const { audio, root } = slot;
  const playing = !audio.paused && !audio.ended;
  root.querySelector(".ic-play").classList.toggle("hidden", playing);
  root.querySelector(".ic-pause").classList.toggle("hidden", !playing);
  root.classList.toggle("playing", playing);
  root.querySelector(".take-time").textContent =
    `${fmtTime(audio.currentTime)} / ${fmtTime(audio.duration)}`;
  drawWave(slot);
}

function buildTakeCard(id) {
  const root = $("takeTpl").content.firstElementChild.cloneNode(true);
  root.classList.add("empty");
  root.querySelector(".take-tag").textContent = id;
  const slot = {
    id, root, blob: null, peaks: null, buffer: null,
    audio: root.querySelector(".take-audio"),
    canvas: root.querySelector(".wave"),
    playBtn: root.querySelector(".play-btn"),
    url: null,
  };

  slot.playBtn.addEventListener("click", () => {
    if (slot.audio.paused) {
      // ផ្អាកតាកមួយទៀត ដើម្បីកុំឲ្យលាយគ្នា
      Object.values(slots).forEach((s) => { if (s !== slot) s.audio.pause(); });
      slot.audio.play();
    } else {
      slot.audio.pause();
    }
  });
  ["play", "pause", "ended", "timeupdate", "loadedmetadata", "seeked"].forEach((ev) =>
    slot.audio.addEventListener(ev, () => updateTakeUI(slot))
  );
  slot.canvas.addEventListener("click", (e) => {
    if (!slot.audio.duration) return;
    const rect = slot.canvas.getBoundingClientRect();
    slot.audio.currentTime = ((e.clientX - rect.left) / rect.width) * slot.audio.duration;
  });
  root.querySelectorAll(".dl-btn").forEach((btn) =>
    btn.addEventListener("click", () => downloadTake(slot, btn.dataset.fmt))
  );

  slots[id] = slot;
  $("takes").appendChild(root);
  drawWave(slot);
}

function encodeWav(buffer) {
  const rate = buffer.sampleRate;
  const len = buffer.length;
  const ch = buffer.numberOfChannels;
  const mono = new Float32Array(len);
  for (let c = 0; c < ch; c++) {
    const d = buffer.getChannelData(c);
    for (let i = 0; i < len; i++) mono[i] += d[i] / ch;
  }
  const out = new DataView(new ArrayBuffer(44 + len * 2));
  const str = (o, s) => [...s].forEach((c, i) => out.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF"); out.setUint32(4, 36 + len * 2, true); str(8, "WAVE"); str(12, "fmt ");
  out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true);
  out.setUint16(32, 2, true); out.setUint16(34, 16, true); str(36, "data"); out.setUint32(40, len * 2, true);
  for (let i = 0; i < len; i++) {
    const s = Math.max(-1, Math.min(1, mono[i]));
    out.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([out], { type: "audio/wav" });
}

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function downloadTake(slot, fmt) {
  if (!slot.blob) return;
  if (fmt === "wav") {
    if (!slot.buffer) return;
    triggerDownload(encodeWav(slot.buffer), `khmer_tts_take${slot.id}.wav`);
  } else {
    triggerDownload(slot.blob, `khmer_tts_take${slot.id}.mp3`);
  }
}

async function loadTake(slot, blob, metaText) {
  if (slot.url) URL.revokeObjectURL(slot.url);
  slot.audio.pause();
  slot.blob = blob;
  slot.url = URL.createObjectURL(blob);
  slot.audio.src = slot.url;
  slot.root.classList.remove("empty");
  slot.root.querySelector(".take-meta").textContent = metaText;
  slot.root.querySelector(".take-meta").title = metaText;
  slot.playBtn.disabled = false;
  slot.root.querySelectorAll(".dl-btn").forEach((b) => (b.disabled = false));

  // ឌិកូដសម្រាប់ waveform និងទាញយក WAV (បើមិនបានក៏នៅតែលេង MP3 បាន)
  slot.buffer = null;
  slot.peaks = null;
  try {
    const buf = await getAudioCtx().decodeAudioData(await blob.arrayBuffer());
    slot.buffer = buf;
    slot.peaks = computePeaks(buf, 200);
  } catch (err) {
    console.warn("Waveform decode failed:", err);
    slot.root.querySelector('.dl-btn[data-fmt="wav"]').disabled = true;
  }
  updateTakeUI(slot);
  $("abSwapBtn").disabled = !(slots.A.blob && slots.B.blob);
}

function setTargetSlot(id) {
  targetSlot = id;
  document.querySelectorAll(".slot-btn").forEach((b) =>
    b.setAttribute("aria-checked", b.dataset.slot === id ? "true" : "false")
  );
  $("generateLabel").textContent = `Generate Speech (បង្កើតសំឡេង) · ${id}`;
}
document.querySelectorAll(".slot-btn").forEach((b) =>
  b.addEventListener("click", () => setTargetSlot(b.dataset.slot))
);

$("abSwapBtn").addEventListener("click", () => {
  const from = !slots.A.audio.paused ? slots.A : !slots.B.audio.paused ? slots.B : null;
  const to = from === slots.A ? slots.B : slots.A;
  const t = from ? from.audio.currentTime : 0;
  if (from) from.audio.pause();
  to.audio.currentTime = Math.min(t, to.audio.duration || t);
  to.audio.play();
});

window.addEventListener("resize", () => Object.values(slots).forEach(drawWave));

// ===== បំប្លែងអត្ថបទទៅជាសំឡេង =====
function describeTake() {
  const voiceNames = { male: "គ្រូគណិត", female: "គ្រូបង្រៀន", narrator: "អ្នកនិទាន" };
  const parts = [
    voiceNames[voiceSelect.value] || voiceSelect.value,
    engineSelect.options[engineSelect.selectedIndex].text.split(" ")[0],
    `${Number(rateRange.value).toFixed(2)}×`,
  ];
  if (engineSelect.value === "voxcpm") parts.push(`cfg ${Number(cfgRange.value).toFixed(1)}`);
  return parts.join(" · ");
}

generateBtn.addEventListener("click", async () => {
  const text = textInput.value.trim();
  if (!text) {
    statusMsg.textContent = "សូមបញ្ចូលអត្ថបទខ្មែរជាមុនសិន។";
    return;
  }

  const slot = slots[targetSlot];
  const isVox = engineSelect.value === "voxcpm";
  const cloneId = isVox ? $("cloneVoiceSelect")?.value || null : null;
  const narrator = voiceSelect.value === "narrator";
  const meta = describeTake();

  generateBtn.disabled = true;
  generateBtn.classList.add("loading");
  statusMsg.textContent = "កំពុងបំប្លែងសំឡេង... សូមរង់ចាំបន្តិច។";

  try {
    const response = await fetchWithWakeupNotice(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        voice: narrator ? "male" : voiceSelect.value,
        voice_style: narrator ? "narrator" : null,
        rate: speedToRate(rateRange.value),
        pitch: formatSigned(pitchRange.value, "Hz"),
        cfg_value: Number(cfgRange.value),
        studio: studioToggle.checked,
        engine: engineSelect.value,
        uid: currentUid,
        clone_voice_id: cloneId,
        // ផ្ញើ Colab URL តែពេលវាដំណើរការ — បើមិនដូច្នោះ Backend ប្រើ Backup
        colab_url: isVox && colabUrl && colabOnline ? colabUrl : null,
      }),
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      let msg = "មានបញ្ហាក្នុងការភ្ជាប់ទៅ Server។";
      if (typeof err.detail === "string") {
        msg = err.detail;
      } else if (err.detail && typeof err.detail === "object") {
        msg =
          err.detail.reason ||
          err.detail.message ||
          "អ្នកបានប្រើប្រាស់អស់កូតាកំណត់ហើយ។";
      }
      throw new Error(msg);
    }

    await loadTake(slot, await response.blob(), meta);
    statusMsg.textContent = `បំប្លែងសំឡេងបានជោគជ័យ! (Take ${slot.id})`;
    Object.values(slots).forEach((s) => s.audio.pause());
    slot.audio.play().catch(() => {});
    // លើកក្រោយ → Take ផ្សេងទៀត ដើម្បីប្រៀបធៀបបានភ្លាម
    setTargetSlot(slot.id === "A" ? "B" : "A");
    await loadQuota(currentUid);
  } catch (error) {
    statusMsg.textContent = `កំហុស៖ ${error.message}`;
  } finally {
    generateBtn.disabled = false;
    generateBtn.classList.remove("loading");
  }
});

// ===== កូតា =====
const quotaPlanEl = $("quotaPlan");
const quota5hTextEl = $("quota5hText");
const quota5hBarEl = $("quota5hBar");
const quotaWeekTextEl = $("quotaWeekText");
const quotaWeekBarEl = $("quotaWeekBar");
const refreshQuotaBtn = $("refreshQuotaBtn");

function applyQuotaBar(barEl, textEl, used = 0, limit = 1) {
  if (!barEl || !textEl) return;
  const safeLimit = Math.max(Number(limit) || 1, 1);
  const safeUsed = Math.max(Number(used) || 0, 0);
  const pct = Math.min(100, Math.round((safeUsed / safeLimit) * 100));

  textEl.textContent = `${safeUsed.toLocaleString()} / ${safeLimit.toLocaleString()}`;
  barEl.style.width = `${pct}%`;
  barEl.classList.remove("warn", "danger");
  if (pct >= 90) {
    barEl.classList.add("danger");
  } else if (pct >= 70) {
    barEl.classList.add("warn");
  }
}

async function loadQuota(uid = currentUid) {
  try {
    const res = await fetch(`${API_BASE}/api/quota/${encodeURIComponent(uid)}`);
    if (!res.ok) return;
    const data = await res.json();

    if (quotaPlanEl && data.plan) {
      quotaPlanEl.textContent = String(data.plan).toUpperCase();
    }
    if (data.quota_unavailable) {
      // Firestore ពេញ/មិនអាចប្រើបាន៖ បង្ហាញសារ និងដាក់របារ 0%
      const msg = "មិនអាចទាញកូតា (Firestore ពេញ)";
      [[quota5hBarEl, quota5hTextEl], [quotaWeekBarEl, quotaWeekTextEl]].forEach(([bar, text]) => {
        if (text) text.textContent = msg;
        if (bar) {
          bar.style.width = "0%";
          bar.classList.remove("warn", "danger");
        }
      });
      return;
    }
    applyQuotaBar(quota5hBarEl, quota5hTextEl, data.used_5h, data.limit_5h);
    applyQuotaBar(quotaWeekBarEl, quotaWeekTextEl, data.used_week, data.limit_week);
  } catch (err) {
    console.warn("Could not load quota:", err);
  }
}

// ===== Google Sign-In (Firebase Auth, ផ្ទុកពេលត្រូវការ ដើម្បីកុំឲ្យប៉ះពាល់មុខងារដើម) =====
async function initAuth() {
  const signInBtn = document.getElementById("signInBtn");
  const signOutBtn = document.getElementById("signOutBtn");
  const userBadge = document.getElementById("userBadge");
  const userEmail = document.getElementById("userEmail");
  const userAvatar = document.getElementById("userAvatar");
  if (!signInBtn) return;

  if (!FIREBASE_CONFIGURED) {
    signInBtn.disabled = true;
    signInBtn.title = "មិនទាន់កំណត់ FIREBASE_CONFIG ក្នុង app.js";
    return;
  }

  try {
    const base = `https://www.gstatic.com/firebasejs/${FIREBASE_VERSION}`;
    const [{ initializeApp }, authMod] = await Promise.all([
      import(`${base}/firebase-app.js`),
      import(`${base}/firebase-auth.js`),
    ]);
    const { getAuth, GoogleAuthProvider, signInWithPopup, signOut, onAuthStateChanged } = authMod;
    const auth = getAuth(initializeApp(FIREBASE_CONFIG));

    signInBtn.addEventListener("click", async () => {
      try {
        await signInWithPopup(auth, new GoogleAuthProvider());
      } catch (err) {
        if (err.code !== "auth/popup-closed-by-user" && err.code !== "auth/cancelled-popup-request") {
          console.warn("Sign-in failed:", err);
          alert("ចូលប្រើមិនបានសម្រេច សូមព្យាយាមម្តងទៀត");
        }
      }
    });
    signOutBtn.addEventListener("click", () => signOut(auth).catch((e) => console.warn("Sign-out failed:", e)));

    onAuthStateChanged(auth, (user) => {
      if (user) {
        currentUid = user.uid;
        userEmail.textContent = user.email || user.displayName || "";
        userEmail.title = user.email || "";
        userAvatar.src = user.photoURL || "";
        userAvatar.classList.toggle("hidden", !user.photoURL);
        signInBtn.classList.add("hidden");
        userBadge.classList.remove("hidden");
      } else {
        currentUid = "guest";
        userBadge.classList.add("hidden");
        signInBtn.classList.remove("hidden");
      }
      loadQuota(currentUid);
    });
  } catch (err) {
    console.warn("Firebase Auth could not be loaded:", err);
    signInBtn.disabled = true;
  }
}


document.addEventListener("DOMContentLoaded", () => {
  buildTakeCard("A");
  buildTakeCard("B");
  setTargetSlot("A");
  loadColabUrl();
  initAuth();
  loadSavedSettings();
  syncSliderLabels();
  syncVoiceCards();
  updateEngineDependentUI();
  updateClonePanelVisibility();
  updateEditorStats();
  loadQuota(currentUid);
  checkServerStatus();
  if (refreshQuotaBtn) {
    refreshQuotaBtn.addEventListener("click", () => loadQuota(currentUid));
  }
  voiceSelect.addEventListener("change", syncVoiceCards);
  engineSelect.addEventListener("change", updateEngineDependentUI);
  [voiceSelect, rateRange, pitchRange, cfgRange, studioToggle, engineSelect].forEach((el) => {
    el.addEventListener("change", saveCurrentSettings);
    el.addEventListener("input", saveCurrentSettings);
  });
});


// ===== Voice Cloning UI Logic (VoxCPM2) =====
const voiceClonePanel = $("voiceClonePanel");
const cloneVoiceSelect = $("cloneVoiceSelect");
const deleteCloneBtn = $("deleteCloneBtn");
const cloneFileInput = $("cloneFileInput");
const cloneDrop = $("cloneDrop");
const cloneFields = $("cloneFields");
const clonePreviewAudio = $("clonePreviewAudio");
const cloneNameInput = $("cloneNameInput");
const clonePromptTextInput = $("clonePromptTextInput");
const uploadCloneBtn = $("uploadCloneBtn");
const cloneStatusText = $("cloneStatusText");
let pendingCloneFile = null;

async function loadSavedClonedVoices(selectVoiceId = null) {
  if (!cloneVoiceSelect) return;
  try {
    const res = await fetch(`${API_BASE}/api/voices?uid=${encodeURIComponent(currentUid)}`);
    if (!res.ok) return;
    const data = await res.json();
    const currentVal = selectVoiceId || cloneVoiceSelect.value;
    cloneVoiceSelect.innerHTML = '<option value="">ប្រើសំឡេង AI ដើម (Default)</option>';
    (data.voices || []).forEach((v) => {
      const opt = document.createElement("option");
      opt.value = v.voice_id;
      opt.textContent = `🎙️ ${v.name}`;
      cloneVoiceSelect.appendChild(opt);
    });
    if (currentVal) cloneVoiceSelect.value = currentVal;
    deleteCloneBtn.classList.toggle("hidden", !cloneVoiceSelect.value);
  } catch (_) {}
}

function updateClonePanelVisibility() {
  const isVox = engineSelect.value === "voxcpm";
  voiceClonePanel.classList.toggle("hidden", !isVox);
  if (isVox) loadSavedClonedVoices();
}

engineSelect.addEventListener("change", updateClonePanelVisibility);
updateClonePanelVisibility();

cloneVoiceSelect.addEventListener("change", () => {
  deleteCloneBtn.classList.toggle("hidden", !cloneVoiceSelect.value);
});

// ជ្រើស ឬទម្លាក់ឯកសារសំឡេងគំរូ
function setCloneFile(file) {
  if (!file) return;
  if (!file.type.startsWith("audio/") && !/\.(m4a|mp3|wav|ogg|webm)$/i.test(file.name)) {
    cloneStatusText.textContent = "សូមជ្រើសឯកសារសំឡេង (.wav, .mp3, .m4a)។";
    return;
  }
  pendingCloneFile = file;
  $("cloneDropText").textContent = file.name;
  cloneFields.classList.remove("hidden");
  if (clonePreviewAudio.src) URL.revokeObjectURL(clonePreviewAudio.src);
  clonePreviewAudio.src = URL.createObjectURL(file);
  clonePreviewAudio.onloadedmetadata = () => {
    const d = clonePreviewAudio.duration;
    cloneStatusText.textContent =
      d < 3 ? `⚠️ ខ្លីពេក (${d.toFixed(1)} វិនាទី) — ណែនាំ ៣–១០ វិនាទី`
      : d > 10 ? `⚠️ វែងជាង ១០ វិនាទី (${d.toFixed(1)}) — ប្រព័ន្ធនឹងកាត់យក ២០ វិនាទីដំបូង`
      : `✅ រយៈពេល ${d.toFixed(1)} វិនាទី`;
  };
  if (!cloneNameInput.value.trim()) cloneNameInput.value = file.name.replace(/\.[^/.]+$/, "");
}

cloneDrop.addEventListener("click", () => cloneFileInput.click());
cloneDrop.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); cloneFileInput.click(); }
});
cloneFileInput.addEventListener("change", () => setCloneFile(cloneFileInput.files?.[0]));
["dragenter", "dragover"].forEach((ev) =>
  cloneDrop.addEventListener(ev, (e) => {
    e.preventDefault();
    cloneDrop.classList.add("border-accent", "bg-accent-soft/40");
  })
);
["dragleave", "drop"].forEach((ev) =>
  cloneDrop.addEventListener(ev, (e) => {
    e.preventDefault();
    cloneDrop.classList.remove("border-accent", "bg-accent-soft/40");
  })
);
cloneDrop.addEventListener("drop", (e) => setCloneFile(e.dataTransfer?.files?.[0]));

uploadCloneBtn.addEventListener("click", async () => {
  const file = pendingCloneFile;
  if (!file) {
    cloneStatusText.textContent = "សូមជ្រើសរើសឯកសារសំឡេងគំរូ (.wav, .mp3, .m4a) ជាមុនសិន។";
    return;
  }
  uploadCloneBtn.disabled = true;
  cloneStatusText.textContent = "កំពុងផ្ទុកឡើង និងបម្លែងសំឡេងគំរូ 48kHz...";
  try {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("name", cloneNameInput.value.trim() || "សំឡេងគំរូរបស់ខ្ញុំ");
    formData.append("prompt_text", clonePromptTextInput.value.trim());
    formData.append("uid", currentUid);

    const res = await fetch(`${API_BASE}/api/voices/upload`, { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "ផ្ទុកសំឡេងបរាជ័យ");

    await loadSavedClonedVoices(data.voice_id);
    cloneStatusText.textContent = `✅ រក្សាទុក «${data.name}» រួចរាល់! សូមចុចបំប្លែងទៅជាសំឡេងដើម្បីសាកល្បង។`;
    pendingCloneFile = null;
    cloneFileInput.value = "";
    cloneNameInput.value = "";
    clonePromptTextInput.value = "";
    $("cloneDropText").textContent = "ទម្លាក់សំឡេងគំរូនៅទីនេះ";
    cloneFields.classList.add("hidden");
  } catch (err) {
    cloneStatusText.textContent = `❌ ${err.message}`;
  } finally {
    uploadCloneBtn.disabled = false;
  }
});

deleteCloneBtn.addEventListener("click", async () => {
  const vid = cloneVoiceSelect.value;
  if (!vid) return;
  await fetch(`${API_BASE}/api/voices/${vid}`, { method: "DELETE" });
  await loadSavedClonedVoices("");
  cloneStatusText.textContent = "បានលុបសំឡេងគំរូរួចរាល់។";
});

// ===== Sidebar៖ ប្តូរទិដ្ឋភាព និងបើក/បិទលើទូរស័ព្ទ =====
const VIEW_TITLES = { tts: "Text to Speech", clone: "Voice Cloning", math: "Math Preview" };
const navButtons = document.querySelectorAll("button.nav-item");

function setSidebarOpen(open) {
  document.body.classList.toggle("sidebar-open", open);
  $("menuBtn").setAttribute("aria-expanded", String(open));
}

function setView(view) {
  document.body.dataset.view = view;
  $("viewTitle").textContent = VIEW_TITLES[view];
  navButtons.forEach((b) => {
    if (b.dataset.view === view) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  setSidebarOpen(false);
}

navButtons.forEach((btn) =>
  btn.addEventListener("click", () => {
    const view = btn.dataset.view;
    setView(view);
    // Voice Cloning ដំណើរការតែជាមួយ VoxCPM2
    if (view === "clone" && engineSelect.value !== "voxcpm") {
      engineSelect.value = "voxcpm";
      engineSelect.dispatchEvent(new Event("change"));
    }
    if (view === "math") {
      if (textInput.value.trim()) {
        normalizeBtn.click();
      } else {
        $("normalizeOut").textContent = "សូមបញ្ចូលអត្ថបទ រួចចុច Normalize Math & Numbers។";
        $("normalizePanel").classList.remove("hidden");
      }
      $("normalizePanel").scrollIntoView({ block: "nearest" });
    }
  })
);

// ប្តូរចេញពី VoxCPM2 ពេលកំពុងនៅទំព័រក្លូនសំឡេង → ត្រឡប់ទៅ Text to Speech
engineSelect.addEventListener("change", () => {
  if (document.body.dataset.view === "clone" && engineSelect.value !== "voxcpm") setView("tts");
});
$("normalizeClose").addEventListener("click", () => {
  if (document.body.dataset.view === "math") setView("tts");
});

$("menuBtn").addEventListener("click", () => setSidebarOpen(true));
$("sidebarBackdrop").addEventListener("click", () => setSidebarOpen(false));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") setSidebarOpen(false); });
$("settingsBtn").addEventListener("click", () => { setSidebarOpen(false); openSettings(); });
