// ប្តូរ Link ស្វ័យប្រវត្តិ៖ ពេលតេស្តលើម៉ាស៊ីនហៅមក 127.0.0.1:8000 ពេលដាក់ Online ហៅទៅ Render
const IS_LOCAL =
  window.location.hostname === "localhost" ||
  window.location.hostname === "127.0.0.1";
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

const textInput = document.getElementById("textInput");
const charCount = document.getElementById("charCount");
const voiceSelect = document.getElementById("voiceSelect");
const rateRange = document.getElementById("rateRange");
const rateValue = document.getElementById("rateValue");
const pitchRange = document.getElementById("pitchRange");
const pitchValue = document.getElementById("pitchValue");
const engineSelect = document.getElementById("engineSelect");
const studioToggle = document.getElementById("studioToggle");
const generateBtn = document.getElementById("generateBtn");
const statusText = document.getElementById("statusText");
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

const sampleMathBtn = document.getElementById("sampleMathBtn");
const sampleGreetBtn = document.getElementById("sampleGreetBtn");
const clearTextBtn = document.getElementById("clearTextBtn");

if (sampleMathBtn && textInput && charCount) {
  sampleMathBtn.addEventListener("click", () => {
    textInput.value =
      "សួស្តីប្អូនៗ ថ្ងៃនេះយើងសិក្សាអំពីអនុគមន៍ និងក្រាហ្វគណិតវិទ្យា។";
    charCount.textContent = `${textInput.value.length} / 5000 តួអក្សរ`;
  });
}

if (sampleGreetBtn && textInput && charCount) {
  sampleGreetBtn.addEventListener("click", () => {
    textInput.value =
      "សូមស្វាគមន៍មកកាន់ Khmer TTS Studio សម្រាប់បំប្លែងអត្ថបទខ្មែរទៅជាសំឡេង។";
    charCount.textContent = `${textInput.value.length} / 5000 តួអក្សរ`;
  });
}

if (clearTextBtn && textInput && charCount) {
  clearTextBtn.addEventListener("click", () => {
    textInput.value = "";
    charCount.textContent = "0 / 5000 តួអក្សរ";
  });
}

const statusMsg = document.getElementById("statusMsg");
const resultBox = document.getElementById("resultBox");
const audioPlayer = document.getElementById("audioPlayer");
const downloadLink = document.getElementById("downloadLink");

let currentAudioUrl = null;

const formatSigned = (val, unit) => `${Number(val) >= 0 ? "+" : ""}${val}${unit}`;

textInput.addEventListener("input", () => {
  charCount.textContent = `${textInput.value.length} / 5000 តួអក្សរ`;
});

rateRange.addEventListener("input", () => {
  rateValue.textContent = formatSigned(rateRange.value, "%");
});

pitchRange.addEventListener("input", () => {
  pitchValue.textContent = formatSigned(pitchRange.value, "Hz");
});

generateBtn.addEventListener("click", async () => {
  const text = textInput.value.trim();
  if (!text) {
    statusMsg.textContent = "សូមបញ្ចូលអត្ថបទខ្មែរជាមុនសិន។";
    return;
  }

  generateBtn.disabled = true;
  generateBtn.classList.add("loading");
  statusMsg.textContent = "កំពុងបំប្លែងសំឡេង... សូមរង់ចាំបន្តិច។";

  try {
    const response = await fetchWithWakeupNotice(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        voice: voiceSelect.value,
        rate: formatSigned(rateRange.value, "%"),
        pitch: formatSigned(pitchRange.value, "Hz"),
        studio: studioToggle.checked,
        engine: engineSelect.value,
        uid: currentUid,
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

    const audioBlob = await response.blob();
    if (currentAudioUrl) URL.revokeObjectURL(currentAudioUrl);
    currentAudioUrl = URL.createObjectURL(audioBlob);

    audioPlayer.src = currentAudioUrl;
    downloadLink.href = currentAudioUrl;
    resultBox.classList.remove("hidden");
    statusMsg.textContent = "បំប្លែងសំឡេងបានជោគជ័យ!";
    audioPlayer.play();
    await loadQuota(currentUid);
  } catch (error) {
    statusMsg.textContent = `កំហុស៖ ${error.message}`;
  } finally {
    generateBtn.disabled = false;
    generateBtn.classList.remove("loading");
  }
});

const quotaPlanEl = document.getElementById("quotaPlan");
const quota5hTextEl = document.getElementById("quota5hText");
const quota5hBarEl = document.getElementById("quota5hBar");
const quotaWeekTextEl = document.getElementById("quotaWeekText");
const quotaWeekBarEl = document.getElementById("quotaWeekBar");
const refreshQuotaBtn = document.getElementById("refreshQuotaBtn");

function applyQuotaBar(barEl, textEl, used = 0, limit = 1) {
  if (!barEl || !textEl) return;
  const safeLimit = Math.max(Number(limit) || 1, 1);
  const safeUsed = Math.max(Number(used) || 0, 0);
  const pct = Math.min(100, Math.round((safeUsed / safeLimit) * 100));

  textEl.textContent = `${safeUsed.toLocaleString()} / ${safeLimit.toLocaleString()} តួអក្សរ`;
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
      const msg = "កូតាបណ្តោះអាសន្នមិនអាចទាញបាន (Firestore ពេញ)";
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

const STORAGE_KEY = "khmer_tts_studio_settings_v1";

function loadSavedSettings() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    const saved = JSON.parse(raw);

    if (saved.voice) {
      voiceSelect.value = saved.voice;
    }
    if (saved.rate !== undefined) {
      rateRange.value = saved.rate;
      rateValue.textContent = formatSigned(rateRange.value, "%");
    }
    if (saved.pitch !== undefined) {
      pitchRange.value = saved.pitch;
      pitchValue.textContent = formatSigned(pitchRange.value, "Hz");
    }
    if (saved.engine) {
      engineSelect.value = saved.engine;
    }
    if (saved.studio !== undefined) {
      studioToggle.checked = saved.studio;
    }
  } catch (err) {
    console.warn("Could not load saved TTS settings:", err);
  }
}

function saveCurrentSettings() {
  try {
    const payload = {
      voice: voiceSelect.value,
      rate: rateRange.value,
      pitch: pitchRange.value,
      studio: studioToggle.checked,
      engine: engineSelect.value,
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  } catch (err) {
    console.warn("Could not save TTS settings:", err);
  }
}

const resetSettingsBtn = document.getElementById("resetSettingsBtn");
if (resetSettingsBtn) {
  resetSettingsBtn.addEventListener("click", () => {
    rateRange.value = -5;
    pitchRange.value = -2;
    rateRange.dispatchEvent(new Event("input"));
    pitchRange.dispatchEvent(new Event("input"));
  });
}

// កាតសំឡេង ធ្វើសមកាលកម្មជាមួយ #voiceSelect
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
  initAuth();
  loadSavedSettings();
  syncVoiceCards();
  loadQuota(currentUid);
  if (refreshQuotaBtn) {
    refreshQuotaBtn.addEventListener("click", () => loadQuota(currentUid));
  }
  voiceSelect.addEventListener("change", syncVoiceCards);
  [voiceSelect, rateRange, pitchRange, studioToggle, engineSelect].forEach(
    (el) => {
      el.addEventListener("change", saveCurrentSettings);
      el.addEventListener("input", saveCurrentSettings);
    }
  );
});
