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
const stylePromptInput = $("stylePromptInput");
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
// ស្លាក [pause: Xs] (ត្រូវនឹង backend/text_processor.py)
const PAUSE_TAG = /\[[^\S\n]*pause[^\S\n]*:[^\S\n]*(\d+(?:\.\d+)?|\.\d+)[^\S\n]*s[^\S\n]*\]/gi;

function updateEditorStats() {
  const n = textInput.value.length;
  charCount.textContent = `${n.toLocaleString()} / ${MAX_CHARS.toLocaleString()} តួអក្សរ`;
  const speed = Number(rateRange.value) || 1;
  let pauseSec = 0;
  const spoken = textInput.value.replace(PAUSE_TAG, (_, s) => { pauseSec += Number(s); return ""; });
  durationEst.textContent = `≈ ${fmtTime(spoken.length / (CHARS_PER_SEC * speed) + pauseSec)}`;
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
textInput.addEventListener("input", () => {
  updateEditorStats();
  if (!$("mathOut").classList.contains("hidden")) renderMathPreview();
});

// ===== របារបញ្ចូលរហ័ស =====
// ជំនួសអក្សរដែលបានជ្រើស ហើយដាក់ cursor ត្រង់ caret (គិតពីដើម snippet)
function insertIntoText(snippet, caret = snippet.length) {
  const { selectionStart: start, selectionEnd: end, value } = textInput;
  if (value.length - (end - start) + snippet.length > MAX_CHARS) {
    statusMsg.textContent = `អត្ថបទមិនអាចលើស ${MAX_CHARS.toLocaleString()} តួអក្សរទេ។`;
    return;
  }
  textInput.focus();
  textInput.setRangeText(snippet, start, end, "end");
  textInput.setSelectionRange(start + caret, start + caret);
  textInput.dispatchEvent(new Event("input"));
}

document.querySelectorAll(".tool-btn[data-insert]").forEach((btn) =>
  btn.addEventListener("click", () => {
    const before = textInput.value.slice(0, textInput.selectionStart);
    const space = before && !/\s$/.test(before) ? " " : "";
    // ដាក់ស្លាកបន្ទាប់ពីអក្សរដែលបានជ្រើស មិនមែនជំនួសវាទេ
    textInput.setSelectionRange(textInput.selectionEnd, textInput.selectionEnd);
    insertIntoText(`${space}${btn.dataset.insert} `);
  })
);
$("insertMathBtn").addEventListener("click", () => {
  const selected = textInput.value.slice(textInput.selectionStart, textInput.selectionEnd);
  insertIntoText(`$${selected}$`, selected ? selected.length + 2 : 1);
});
$("toolbarClearBtn").addEventListener("click", () => $("clearTextBtn").click());

// ===== មើលជាមុន៖ រូបមន្តគូរដោយ KaTeX =====
// ច្បាប់ដូច _MATH_SPAN ក្នុង backend ($5 និង $10 មិនក្លាយជារូបមន្ត)
const MATH_SPAN = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\((.+?)\\\)|(?<!\\)\$(?=\S)([^$\n]+?)(?<=[^\s\\])\$(?!\d)/g;

function renderMathPreview() {
  const out = $("mathOut");
  const text = textInput.value;
  if (!window.katex) {
    out.textContent = "មិនអាចផ្ទុក KaTeX បានទេ — សូមពិនិត្យអ៊ីនធឺណិត រួច Refresh។";
    return;
  }
  if (!text.trim()) {
    out.textContent = "សូមបញ្ចូលអត្ថបទ។ ដាក់រូបមន្តក្នុង $...$ ដើម្បីមើលវា។";
    return;
  }
  const nodes = [];
  const addText = (s) => {
    // បង្ហាញស្លាកផ្អាកជាស្លាកតូច (split ជាមួយ capture group → ធាតុសេសជាចំនួនវិនាទី)
    s.split(PAUSE_TAG).forEach((part, i) => {
      if (i % 2) {
        const chip = document.createElement("span");
        chip.className = "pause-chip";
        chip.textContent = `⏸ ${part}s`;
        nodes.push(chip);
      } else if (part) {
        nodes.push(document.createTextNode(part));
      }
    });
  };
  let last = 0;
  for (const match of text.matchAll(MATH_SPAN)) {
    addText(text.slice(last, match.index));
    const span = document.createElement("span");
    const display = match[1] !== undefined || match[2] !== undefined;
    katex.render(match.slice(1).find((g) => g !== undefined), span, { displayMode: display, throwOnError: false });
    nodes.push(span);
    last = match.index + match[0].length;
  }
  addText(text.slice(last));
  out.replaceChildren(...nodes);
}

const previewTabs = document.querySelectorAll(".tab-btn");
previewTabs.forEach((tab) =>
  tab.addEventListener("click", () => {
    const math = tab.dataset.tab === "math";
    previewTabs.forEach((t) => t.setAttribute("aria-selected", String(t === tab)));
    $("normalizeOut").classList.toggle("hidden", math);
    $("mathOut").classList.toggle("hidden", !math);
    if (math) renderMathPreview();
  })
);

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
  if (!$("mathOut").classList.contains("hidden")) renderMathPreview();
  try {
    const res = await fetch(`${API_BASE}/api/normalize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, engine: engineSelect.value, custom_rules: activeRules() }),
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
  stylePromptInput.value = "";
  syncSliderLabels();
  saveCurrentSettings();
});

// Stability (cfg_value) មានតែក្នុង VoxCPM2
function updateEngineDependentUI() {
  const isVox = engineSelect.value === "voxcpm";
  cfgRange.disabled = !isVox;
  $("stabilityGroup").classList.toggle("opacity-50", !isVox);
  cfgHint.classList.toggle("hidden", isVox);
  $("styleHint").classList.toggle("hidden", engineSelect.value === "gemini");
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
    if (saved.style) stylePromptInput.value = saved.style;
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
        style: stylePromptInput.value,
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

// រលកសំឡេងអន្តរកម្ម (wavesurfer.js) — ប្រើ <audio> របស់កាត ដូច្នេះប៊ូតុងលេង និង A⇄B នៅដដែល
function createWaveform(container, audio) {
  if (!window.WaveSurfer) return null;
  const css = getComputedStyle(document.documentElement);
  const color = (name) => css.getPropertyValue(name).trim();
  return WaveSurfer.create({
    container,
    media: audio,
    height: 44,
    barWidth: 3,
    barGap: 2,
    barRadius: 2,
    waveColor: color("--border-hover"),
    progressColor: color("--accent"),
    cursorColor: color("--text"),
    cursorWidth: 2,
    normalize: true,
    dragToSeek: true,
  });
}

function updateTakeUI(slot) {
  const { audio, root } = slot;
  const playing = !audio.paused && !audio.ended;
  root.querySelector(".ic-play").classList.toggle("hidden", playing);
  root.querySelector(".ic-pause").classList.toggle("hidden", !playing);
  root.classList.toggle("playing", playing);
  root.querySelector(".take-time").textContent =
    `${fmtTime(audio.currentTime)} / ${fmtTime(audio.duration)}`;
  generateBtn.classList.toggle(
    "playing",
    Object.values(slots).some((s) => !s.audio.paused && !s.audio.ended)
  );
}

function buildTakeCard(id) {
  const root = $("takeTpl").content.firstElementChild.cloneNode(true);
  root.classList.add("empty");
  root.querySelector(".take-tag").textContent = id;
  const slot = {
    id, root, blob: null, buffer: null, ws: null,
    audio: root.querySelector(".take-audio"),
    wave: root.querySelector(".wave"),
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
  root.querySelectorAll(".dl-btn").forEach((btn) =>
    btn.addEventListener("click", () => downloadTake(slot, btn.dataset.fmt))
  );

  slots[id] = slot;
  $("takes").appendChild(root);
  slot.ws = createWaveform(slot.wave, slot.audio);
  if (!slot.ws) {
    // CDN ផ្ទុកមិនបាន → ប្រើ player ធម្មតារបស់ browser (នៅតែអាចរំលងបាន)
    slot.wave.classList.add("hidden");
    slot.audio.controls = true;
    slot.audio.classList.remove("hidden");
  }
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
  slot.root.classList.remove("empty");
  slot.root.querySelector(".take-meta").textContent = metaText;
  slot.root.querySelector(".take-meta").title = metaText;
  slot.playBtn.disabled = false;
  slot.root.querySelectorAll(".dl-btn").forEach((b) => (b.disabled = false));

  // ឌិកូដសម្រាប់ waveform និងទាញយក WAV (បើមិនបានក៏នៅតែលេង MP3 បាន)
  slot.buffer = null;
  slot.ws?.empty();
  slot.audio.src = slot.url;
  try {
    const buf = await getAudioCtx().decodeAudioData(await blob.arrayBuffer());
    slot.buffer = buf;
    await slot.ws?.load(slot.url, [buf.getChannelData(0)], buf.duration);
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

// ===== បំប្លែងអត្ថបទទៅជាសំឡេង =====
function describeTake() {
  const voiceNames = { male: "គ្រូគណិត", female: "គ្រូបង្រៀន", narrator: "អ្នកនិទាន" };
  const parts = [
    voiceNames[voiceSelect.value] || voiceSelect.value,
    engineSelect.options[engineSelect.selectedIndex].text.split(" ")[0],
    `${Number(rateRange.value).toFixed(2)}×`,
  ];
  if (engineSelect.value === "gemini" && stylePromptInput.value.trim()) parts.push(stylePromptInput.value.trim());
  if (engineSelect.value === "voxcpm") parts.push(`cfg ${Number(cfgRange.value).toFixed(1)}`);
  return parts.join(" · ");
}

// ការកំណត់សំឡេងបច្ចុប្បន្ន (ប្រើរួមដោយ Text to Speech និង Batch Mode)
function currentVoiceSettings() {
  const isVox = engineSelect.value === "voxcpm";
  const narrator = voiceSelect.value === "narrator";
  return {
    voice: narrator ? "male" : voiceSelect.value,
    voice_style: narrator ? "narrator" : null,
    rate: speedToRate(rateRange.value),
    pitch: formatSigned(pitchRange.value, "Hz"),
    cfg_value: Number(cfgRange.value),
    studio: studioToggle.checked,
    engine: engineSelect.value,
    style_prompt: engineSelect.value === "gemini" ? stylePromptInput.value.trim() || null : null,
    uid: currentUid,
    custom_rules: activeRules(),
    clone_voice_id: isVox ? $("cloneVoiceSelect")?.value || null : null,
    // ផ្ញើ Colab URL តែពេលវាដំណើរការ — បើមិនដូច្នោះ Backend ប្រើ Backup
    colab_url: isVox && colabUrl && colabOnline ? colabUrl : null,
  };
}

async function readErrorMessage(response) {
  const err = await response.json().catch(() => ({}));
  if (typeof err.detail === "string") return err.detail;
  if (err.detail && typeof err.detail === "object") {
    return err.detail.reason || err.detail.message || "អ្នកបានប្រើប្រាស់អស់កូតាកំណត់ហើយ។";
  }
  return "មានបញ្ហាក្នុងការភ្ជាប់ទៅ Server។";
}

generateBtn.addEventListener("click", async () => {
  const text = textInput.value.trim();
  if (!text) {
    statusMsg.textContent = "សូមបញ្ចូលអត្ថបទខ្មែរជាមុនសិន។";
    return;
  }

  const slot = slots[targetSlot];
  const meta = describeTake();
  const settings = currentVoiceSettings();

  generateBtn.disabled = true;
  generateBtn.classList.add("loading");
  slot.root.classList.add("generating");
  statusMsg.textContent = "កំពុងបំប្លែងសំឡេង... សូមរង់ចាំបន្តិច។";

  try {
    const response = await fetchWithWakeupNotice(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, ...settings }),
    });

    if (!response.ok) throw new Error(await readErrorMessage(response));

    const blob = await response.blob();
    saveToHistory(blob, text, settings.engine);
    await loadTake(slot, blob, meta);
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
    slot.root.classList.remove("generating");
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
  [voiceSelect, rateRange, pitchRange, cfgRange, studioToggle, engineSelect, stylePromptInput].forEach((el) => {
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
const VIEW_TITLES = {
  tts: "Text to Speech",
  clone: "Voice Cloning",
  math: "Math Preview",
  batch: "Batch / Lesson Mode",
  history: "Audio History",
};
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
    if (view === "history") renderHistory();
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

// ===== Batch / Lesson Mode =====
const batchInput = $("batchInput");
const prepareBtn = $("prepareBtn");
const prepareStatus = $("prepareStatus");
const generateAllBtn = $("generateAllBtn");
const stopBatchBtn = $("stopBatchBtn");
const zipBtn = $("zipBtn");
const mergeBtn = $("mergeBtn");
const srtBtn = $("srtBtn");
const fastSplitBtn = $("fastSplitBtn");
const batchStatus = $("batchStatus");
const STATUS_LABELS = { pending: "Pending", generating: "Generating...", ready: "Ready", error: "Error" };
const MAX_CONSECUTIVE_ERRORS = 2;
const BATCH_CONCURRENCY = 3; // ចំនួនកំណាត់ដែលបង្កើតក្នុងពេលតែមួយ

let chunks = []; // { el, textEl, audio, waveEl, ws, regenBtn, errorEl, status, blob, url }
let batchBusy = false; // កំពុងបង្កើតសំឡេង (Generate All ឬ Re-generate)
let stopRequested = false;
let preparing = false;
let exporting = false;

batchInput.addEventListener("input", () => {
  $("batchCharCount").textContent = `${batchInput.value.length.toLocaleString()} / 20,000 តួអក្សរ`;
});

function updateBatchControls() {
  const done = chunks.filter((c) => c.status === "ready").length;
  $("batchProgress").max = chunks.length || 1;
  $("batchProgress").value = done;
  $("batchProgressText").textContent = `${done} / ${chunks.length} completed`;
  generateAllBtn.disabled = batchBusy || preparing || !chunks.length;
  generateAllBtn.classList.toggle("loading", batchBusy);
  prepareBtn.disabled = fastSplitBtn.disabled = batchBusy || preparing;
  zipBtn.disabled = !done;
  mergeBtn.disabled = srtBtn.disabled = batchBusy || exporting || !done;
  chunks.forEach((c) => (c.regenBtn.disabled = batchBusy || preparing));
}

function setChunkStatus(chunk, status, error = "") {
  chunk.status = status;
  chunk.el.dataset.status = status;
  chunk.el.querySelector(".chunk-badge").textContent = STATUS_LABELS[status];
  chunk.errorEl.textContent = error;
  chunk.errorEl.classList.toggle("hidden", !error);
  updateBatchControls();
}

function buildChunkCard(text, index) {
  const el = $("chunkTpl").content.firstElementChild.cloneNode(true);
  const chunk = {
    el,
    textEl: el.querySelector(".chunk-text"),
    audio: el.querySelector(".chunk-audio"),
    waveEl: el.querySelector(".chunk-wave"),
    ws: null,
    regenBtn: el.querySelector(".chunk-regen"),
    errorEl: el.querySelector(".chunk-error"),
    status: "pending",
    blob: null,
    url: null,
  };
  el.querySelector(".chunk-num").textContent = `#${index + 1}`;
  chunk.textEl.value = text;
  // កែអត្ថបទ → សំឡេងចាស់លែងត្រូវគ្នា ត្រូវបង្កើតឡើងវិញ (នៅតែអាចស្តាប់បាន)
  chunk.textEl.addEventListener("input", () => {
    if (chunk.status !== "pending") setChunkStatus(chunk, "pending");
  });
  chunk.regenBtn.addEventListener("click", async () => {
    if (batchBusy) return;
    batchBusy = true;
    const result = await generateChunk(chunk, currentVoiceSettings());
    batchBusy = false;
    updateBatchControls();
    batchStatus.textContent = result.ok ? "" : `កំហុស៖ ${result.error}`;
    loadQuota(currentUid);
  });
  // លេងម្តងមួយ
  chunk.audio.addEventListener("play", () => {
    chunks.forEach((c) => { if (c !== chunk) c.audio.pause(); });
  });
  $("chunkList").appendChild(el);
  chunks.push(chunk);
  setChunkStatus(chunk, "pending");
}

function clearChunks() {
  chunks.forEach((c) => {
    c.audio.pause();
    c.ws?.destroy();
    if (c.url) URL.revokeObjectURL(c.url);
  });
  chunks = [];
  $("chunkList").replaceChildren();
}

// fast = បំបែកតាមច្បាប់ភ្លាមៗ (មិនប្រើ Gemini ដូច្នេះមិនត្រូវការស្ទីល)
async function prepareScript(fast) {
  const text = batchInput.value.trim();
  const persona = $("personaSelect").value;
  const instruction = $("customInstructionInput").value.trim();
  if (!text) {
    prepareStatus.textContent = "សូមបញ្ចូលស្គ្រីបជាមុនសិន។";
    return;
  }
  if (!fast && persona === "custom" && !instruction) {
    prepareStatus.textContent = "សូមសរសេរការណែនាំសម្រាប់ស្ទីលផ្ទាល់ខ្លួន។";
    return;
  }
  if (chunks.some((c) => c.blob) && !confirm("រៀបចំថ្មីនឹងលុបសំឡេងដែលបានបង្កើតរួច។ បន្ត?")) return;

  preparing = true;
  updateBatchControls();
  prepareStatus.textContent = fast
    ? "កំពុងកាត់ស្គ្រីប…"
    : "កំពុងរៀបចំស្គ្រីប… (Server អាចត្រូវការ ៣០–៥០ វិនាទីដើម្បីដាស់)";
  try {
    const res = await fetch(`${API_BASE}/api/script/prepare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        persona,
        custom_instruction: fast ? "" : instruction,
        mode: fast ? "fast" : "ai",
      }),
    });
    if (!res.ok) throw new Error(await readErrorMessage(res));
    const data = await res.json();
    clearChunks();
    data.chunks.forEach(buildChunkCard);
    $("chunkSection").classList.remove("hidden");
    const labels = { gemini: "Gemini AI", fast: "Fast Split", fallback: "Fallback" };
    $("batchModeLabel").textContent = labels[data.mode] || data.mode;
    prepareStatus.textContent =
      data.mode === "gemini"
        ? `✅ AI បានរៀបចំ ${data.chunks.length} កំណាត់ — សូមពិនិត្យមុនបង្កើតសំឡេង។`
        : data.mode === "fast"
          ? `✅ បានកាត់ជា ${data.chunks.length} កំណាត់ (អត្ថបទដដែល)។`
          : `⚠️ មិនបានប្រើ AI — បានបំបែកជា ${data.chunks.length} កំណាត់តាមច្បាប់ (អត្ថបទដដែល)។`;
    batchStatus.textContent = "";
    $("chunkSection").scrollIntoView({ block: "start", behavior: "smooth" });
  } catch (err) {
    prepareStatus.textContent = `កំហុស៖ ${err.message}`;
  } finally {
    preparing = false;
    updateBatchControls();
  }
}
prepareBtn.addEventListener("click", () => prepareScript(false));
fastSplitBtn.addEventListener("click", () => prepareScript(true));

// រលកសំឡេងរបស់កំណាត់ (បើបរាជ័យ player ធម្មតានៅតែប្រើបាន)
async function showChunkWaveform(chunk) {
  const { blob, url } = chunk;
  if (!window.WaveSurfer) return;
  try {
    chunk.waveEl.classList.remove("hidden");
    chunk.ws ??= createWaveform(chunk.waveEl, chunk.audio);
    const buf = await getAudioCtx().decodeAudioData(await blob.arrayBuffer());
    if (chunk.url !== url || !chunks.includes(chunk)) return; // មានសំឡេងថ្មី ឬកាតត្រូវបានលុប
    await chunk.ws.load(url, [buf.getChannelData(0)], buf.duration);
  } catch (err) {
    console.warn("Waveform decode failed:", err);
    chunk.waveEl.classList.add("hidden");
  }
}

// បង្កើតសំឡេងកំណាត់មួយ → { ok, error, quota }
async function generateChunk(chunk, settings) {
  const text = chunk.textEl.value.trim();
  if (!text) {
    setChunkStatus(chunk, "error", "កំណាត់នេះទទេ។");
    return { ok: false, error: "កំណាត់នេះទទេ។" };
  }
  chunk.textEl.readOnly = true;
  setChunkStatus(chunk, "generating");
  try {
    const res = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, ...settings }),
    });
    if (!res.ok) {
      const error = await readErrorMessage(res);
      setChunkStatus(chunk, "error", error);
      return { ok: false, error, quota: res.status === 429 };
    }
    chunk.blob = await res.blob();
    chunk.spokenText = text; // អត្ថបទដែលត្រូវនឹងសំឡេងនេះ (សម្រាប់ .srt)
    saveToHistory(chunk.blob, text, settings.engine);
    if (chunk.url) URL.revokeObjectURL(chunk.url);
    chunk.url = URL.createObjectURL(chunk.blob);
    chunk.audio.src = chunk.url;
    chunk.audio.classList.remove("hidden");
    setChunkStatus(chunk, "ready");
    showChunkWaveform(chunk); // មិនរង់ចាំ ដើម្បីឱ្យកំណាត់បន្ទាប់ចាប់ផ្តើមភ្លាម
    return { ok: true };
  } catch (_) {
    const error = "មិនអាចភ្ជាប់ទៅ Server បានទេ។";
    setChunkStatus(chunk, "error", error);
    return { ok: false, error };
  } finally {
    chunk.textEl.readOnly = false;
  }
}

generateAllBtn.addEventListener("click", async () => {
  if (batchBusy || !chunks.length) return;
  let queue = chunks.filter((c) => c.status !== "ready");
  if (!queue.length) {
    if (!confirm("កំណាត់ទាំងអស់មានសំឡេងរួចហើយ។ បង្កើតឡើងវិញទាំងអស់?")) return;
    queue = [...chunks];
    queue.forEach((c) => setChunkStatus(c, "pending"));
  }

  batchBusy = true;
  stopRequested = false;
  stopBatchBtn.disabled = false;
  updateBatchControls();
  // ការកំណត់ដដែលសម្រាប់ជួរទាំងមូល ដើម្បីឱ្យសំឡេងស៊ីគ្នា
  const settings = currentVoiceSettings();
  let failures = 0;
  let consecutive = 0;
  let halted = "";
  let next = 0;
  // Gemini free tier កំណត់ ~៣ សំណើ/នាទី ដូច្នេះផ្ញើម្តងមួយ
  const concurrency = settings.engine === "gemini" ? 1 : BATCH_CONCURRENCY;
  batchStatus.textContent = "កំពុងបង្កើតសំឡេង… (លើកដំបូង Server អាចត្រូវការ ៣០–៥០ វិនាទី)";

  // Worker pool៖ worker នីមួយៗយកកំណាត់បន្ទាប់ពីជួរ ពេលវាទំនេរ
  async function worker() {
    while (next < queue.length && !stopRequested && !halted) {
      const chunk = queue[next++];
      if (chunk.status === "ready") continue;
      const result = await generateChunk(chunk, settings);
      if (result.ok) {
        consecutive = 0;
        continue;
      }
      failures++;
      consecutive++;
      if (result.quota || consecutive >= MAX_CONSECUTIVE_ERRORS) halted ||= result.error;
    }
  }
  await Promise.all(Array.from({ length: Math.min(concurrency, queue.length) }, worker));

  batchBusy = false;
  stopBatchBtn.disabled = true;
  updateBatchControls();
  if (halted) batchStatus.textContent = `ជួរបានឈប់៖ ${halted}`;
  else if (stopRequested) batchStatus.textContent = "បានផ្អាក — ចុច Generate All ដើម្បីបន្ត។";
  else if (failures) batchStatus.textContent = `បានបញ្ចប់ ប៉ុន្តែមាន ${failures} កំណាត់បរាជ័យ — ចុច Generate All ដើម្បីសាកម្តងទៀត។`;
  else batchStatus.textContent = "✅ បង្កើតសំឡេងទាំងអស់រួចរាល់!";
  loadQuota(currentUid);
});

stopBatchBtn.addEventListener("click", () => {
  stopRequested = true;
  stopBatchBtn.disabled = true;
  batchStatus.textContent = "នឹងឈប់បន្ទាប់ពីកំណាត់ដែលកំពុងបង្កើតរួចរាល់…";
});

zipBtn.addEventListener("click", async () => {
  if (!window.JSZip) {
    batchStatus.textContent = "មិនអាចផ្ទុក JSZip បានទេ — សូមពិនិត្យអ៊ីនធឺណិត រួច Refresh។";
    return;
  }
  const zip = new JSZip();
  const width = Math.max(2, String(chunks.length).length);
  let count = 0;
  // លេខឯកសារត្រូវនឹងលេខកាត (កំណាត់មិនទាន់រួច ត្រូវរំលង)
  chunks.forEach((c, i) => {
    if (c.status !== "ready") return;
    zip.file(`chunk_${String(i + 1).padStart(width, "0")}.mp3`, c.blob);
    count++;
  });
  if (!count) return;
  triggerDownload(await zip.generateAsync({ type: "blob" }), "khmer_tts_batch.zip");
  batchStatus.textContent = `បានទាញយក ${count} / ${chunks.length} កំណាត់។`;
});

// MP3 បញ្ចូលគ្នា ឬចំណងជើងរង .srt — Backend គណនាពេលវេលាពីសំឡេងដដែល ដូច្នេះត្រូវគ្នាជានិច្ច
async function exportMerged(output) {
  const ready = chunks.filter((c) => c.status === "ready");
  if (!ready.length || exporting) return;
  const form = new FormData();
  ready.forEach((c, i) => form.append("files", c.blob, `chunk_${i + 1}.mp3`));
  form.append("texts", JSON.stringify(ready.map((c) => c.spokenText)));
  form.append("output", output);

  exporting = true;
  updateBatchControls();
  batchStatus.textContent = output === "mp3" ? "កំពុងបញ្ចូលសំឡេង…" : "កំពុងបង្កើតចំណងជើងរង…";
  try {
    const res = await fetch(`${API_BASE}/api/audio/merge`, { method: "POST", body: form });
    if (!res.ok) throw new Error(await readErrorMessage(res));
    triggerDownload(await res.blob(), `khmer_tts_lesson.${output}`);
    const missing = chunks.length - ready.length;
    batchStatus.textContent = `បានទាញយក .${output} (${ready.length} / ${chunks.length} កំណាត់)` +
      (missing ? ` — ⚠️ ខ្វះ ${missing} កំណាត់ដែលមិនទាន់មានសំឡេង។` : "។");
  } catch (err) {
    batchStatus.textContent = `កំហុស៖ ${err.message}`;
  } finally {
    exporting = false;
    updateBatchControls();
  }
}
mergeBtn.addEventListener("click", () => exportMerged("mp3"));
srtBtn.addEventListener("click", () => exportMerged("srt"));

// ការពារការបិទទំព័រដោយចៃដន្យ ពេលមានសំឡេង Batch
window.addEventListener("beforeunload", (e) => {
  if (batchBusy || chunks.some((c) => c.blob)) e.preventDefault();
});

updateBatchControls();

// ===== វចនានុក្រមបញ្ចេញសំឡេង (localStorage) =====
const DICT_KEY = "khmer_tts_studio_pronunciation_v1";
const MAX_RULES = 100;
let rules = loadRules(); // [{ find, replace, enabled }]
let editingRule = null;

function loadRules() {
  try {
    const saved = JSON.parse(localStorage.getItem(DICT_KEY) || "[]");
    return saved
      .filter((r) => typeof r.find === "string" && typeof r.replace === "string" && r.find && r.replace)
      .slice(0, MAX_RULES);
  } catch (_) {
    return [];
  }
}

// ច្បាប់ដែលបើកប្រើ — ផ្ញើជាមួយសំណើ normalize និង TTS
function activeRules() {
  return rules.filter((r) => r.enabled !== false).map(({ find, replace }) => ({ find, replace }));
}

function saveRules() {
  try {
    localStorage.setItem(DICT_KEY, JSON.stringify(rules));
  } catch (_) {
    $("dictMsg").textContent = "មិនអាចរក្សាទុកក្នុង Browser បានទេ។";
  }
  renderRules();
}

function resetDictForm() {
  editingRule = null;
  $("dictForm").reset();
  $("dictSave").textContent = "បន្ថែម";
  $("dictCancel").classList.add("hidden");
}

function renderRules() {
  $("dictCount").textContent = activeRules().length;
  const items = rules.map((rule) => {
    const li = document.createElement("li");
    const toggle = document.createElement("input");
    toggle.type = "checkbox";
    toggle.checked = rule.enabled !== false;
    toggle.setAttribute("aria-label", `បើកប្រើ ${rule.find}`);
    toggle.addEventListener("change", () => {
      rule.enabled = toggle.checked;
      saveRules();
    });
    const label = document.createElement("span");
    label.className = "dict-rule";
    label.textContent = `${rule.find} → ${rule.replace}`;
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "link-btn";
    edit.textContent = "កែ";
    edit.addEventListener("click", () => {
      editingRule = rule;
      $("dictFind").value = rule.find;
      $("dictReplace").value = rule.replace;
      $("dictSave").textContent = "រក្សាទុក";
      $("dictCancel").classList.remove("hidden");
      $("dictFind").focus();
    });
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "link-btn danger";
    remove.textContent = "លុប";
    remove.addEventListener("click", () => {
      rules = rules.filter((r) => r !== rule);
      if (editingRule === rule) resetDictForm();
      saveRules();
    });
    li.append(toggle, label, edit, remove);
    return li;
  });
  $("dictList").replaceChildren(...items);
}

$("dictForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const find = $("dictFind").value.trim();
  const replace = $("dictReplace").value.trim();
  if (!find || !replace) return;
  const same = rules.find((r) => r !== editingRule && r.find.toLowerCase() === find.toLowerCase());
  if (same) {
    $("dictMsg").textContent = `មានច្បាប់សម្រាប់ «${same.find}» រួចហើយ។`;
    return;
  }
  if (editingRule) {
    Object.assign(editingRule, { find, replace });
  } else if (rules.length >= MAX_RULES) {
    $("dictMsg").textContent = `អាចមានច្បាប់បានច្រើនបំផុត ${MAX_RULES}។`;
    return;
  } else {
    rules.push({ find, replace, enabled: true });
  }
  $("dictMsg").textContent = "";
  resetDictForm();
  saveRules();
  $("dictFind").focus();
});
$("dictCancel").addEventListener("click", resetDictForm);

function closeDict() { $("dictDrawer").classList.add("hidden"); }
$("dictBtn").addEventListener("click", () => {
  $("dictMsg").textContent = "";
  resetDictForm();
  $("dictDrawer").classList.remove("hidden");
  $("dictFind").focus();
});
$("dictClose").addEventListener("click", closeDict);
$("dictDrawer").addEventListener("click", (e) => { if (e.target === $("dictDrawer")) closeDict(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDict(); });
renderRules();

// ===== Audio History (IndexedDB — ២៥ ចុងក្រោយ) =====
const HISTORY_DB = "khmer_tts_studio_history";
const HISTORY_STORE = "clips";
const HISTORY_LIMIT = 25;
const SNIPPET_CHARS = 120;
let historyUrls = [];
let historyDbPromise = null;

function openHistoryDb() {
  historyDbPromise ||= new Promise((resolve, reject) => {
    const req = indexedDB.open(HISTORY_DB, 1);
    req.onupgradeneeded = () =>
      req.result.createObjectStore(HISTORY_STORE, { keyPath: "id", autoIncrement: true });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => {
      historyDbPromise = null;
      reject(req.error);
    };
  });
  return historyDbPromise;
}

// ការបរាជ័យនៃប្រវត្តិ មិនត្រូវរំខានដល់ការបង្កើតសំឡេងទេ
async function saveToHistory(blob, text, engine) {
  try {
    const db = await openHistoryDb();
    await new Promise((resolve, reject) => {
      const tx = db.transaction(HISTORY_STORE, "readwrite");
      const store = tx.objectStore(HISTORY_STORE);
      store.add({
        createdAt: Date.now(),
        engine,
        snippet: text.length > SNIPPET_CHARS ? `${text.slice(0, SNIPPET_CHARS)}…` : text,
        blob,
      });
      // លុបធាតុចាស់បំផុតដែលលើសកំណត់ (key កើនតាមលំដាប់)
      const keys = store.getAllKeys();
      keys.onsuccess = () =>
        keys.result.slice(0, Math.max(0, keys.result.length - HISTORY_LIMIT)).forEach((k) => store.delete(k));
      tx.oncomplete = resolve;
      tx.onabort = tx.onerror = () => reject(tx.error);
    });
    if (document.body.dataset.view === "history") renderHistory();
  } catch (err) {
    console.warn("Could not save audio history:", err);
  }
}

async function readHistory() {
  const db = await openHistoryDb();
  return new Promise((resolve, reject) => {
    const req = db.transaction(HISTORY_STORE).objectStore(HISTORY_STORE).getAll();
    req.onsuccess = () => resolve(req.result.reverse()); // ថ្មីបំផុតមុន
    req.onerror = () => reject(req.error);
  });
}

function engineName(value) {
  const option = [...engineSelect.options].find((o) => o.value === value);
  return option ? option.text : value;
}

function buildHistoryItem(item) {
  const el = document.createElement("article");
  el.className = "card history-item";
  const meta = document.createElement("div");
  meta.className = "history-meta";
  const info = document.createElement("span");
  info.textContent = `${new Date(item.createdAt).toLocaleString()} · ${engineName(item.engine)}`;
  const downloads = document.createElement("div");
  downloads.className = "take-dl";
  const name = `khmer_tts_${item.createdAt}`;
  ["MP3", "WAV"].forEach((fmt) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "dl-btn";
    btn.textContent = fmt;
    btn.addEventListener("click", async () => {
      if (fmt === "MP3") return triggerDownload(item.blob, `${name}.mp3`);
      try {
        const buffer = await getAudioCtx().decodeAudioData(await item.blob.arrayBuffer());
        triggerDownload(encodeWav(buffer), `${name}.wav`);
      } catch (_) {
        $("historyStatus").textContent = "មិនអាចបម្លែងជា WAV បានទេ។";
      }
    });
    downloads.appendChild(btn);
  });
  meta.append(info, downloads);
  const text = document.createElement("p");
  text.className = "history-text";
  text.textContent = item.snippet;
  const audio = document.createElement("audio");
  audio.controls = true;
  audio.preload = "metadata";
  const url = URL.createObjectURL(item.blob);
  historyUrls.push(url);
  audio.src = url;
  // លេងម្តងមួយ
  audio.addEventListener("play", () => {
    $("historyList").querySelectorAll("audio").forEach((a) => { if (a !== audio) a.pause(); });
  });
  el.append(meta, text, audio);
  return el;
}

async function renderHistory() {
  const status = $("historyStatus");
  try {
    const items = await readHistory();
    historyUrls.forEach((u) => URL.revokeObjectURL(u));
    historyUrls = [];
    $("historyList").replaceChildren(...items.map(buildHistoryItem));
    status.textContent = items.length ? "" : "មិនទាន់មានសំឡេងក្នុងប្រវត្តិទេ។";
  } catch (err) {
    console.warn("Could not load audio history:", err);
    status.textContent = "Browser នេះមិនអនុញ្ញាតឱ្យរក្សាទុកប្រវត្តិទេ។";
  }
}
