// ថ្ងៃក្រោយដាក់ Online គ្រាន់តែប្តូរ Link ខាងក្រោមនេះមួយបន្ទាត់គត់
const API_URL = "https://khmer-tts-studio.onrender.com/api/tts";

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
    statusText.textContent = "Server កំពុងដាស់ពី Sleep Mode (អាចចំណាយពេលប្រហែល ៣០–៥០ វិនាទីលើកដំបូង)...";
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
    stopWakeupNotice(res.ok ? "បំប្លែងសំឡេងបានជោគជ័យ!" : "មានបញ្ហាពី Server សូមព្យាយាមម្តងទៀត។");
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
    textInput.value = "សួស្តីប្អូនៗ ថ្ងៃនេះយើងសិក្សាអំពីអនុគមន៍ និងក្រាហ្វគណិតវិទ្យា។";
    charCount.textContent = `${textInput.value.length} / 5000 តួអក្សរ`;
  });
}

if (sampleGreetBtn && textInput && charCount) {
  sampleGreetBtn.addEventListener("click", () => {
    textInput.value = "សូមស្វាគមន៍មកកាន់ Khmer TTS Studio សម្រាប់បំប្លែងអត្ថបទខ្មែរទៅជាសំឡេង។";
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
      }),
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      throw new Error(err.detail || "មានបញ្ហាក្នុងការភ្ជាប់ទៅ Server។");
    }

    const audioBlob = await response.blob();
    if (currentAudioUrl) URL.revokeObjectURL(currentAudioUrl);
    currentAudioUrl = URL.createObjectURL(audioBlob);

    audioPlayer.src = currentAudioUrl;
    downloadLink.href = currentAudioUrl;
    resultBox.classList.remove("hidden");
    statusMsg.textContent = "បំប្លែងសំឡេងបានជោគជ័យ!";
    audioPlayer.play();
  } catch (error) {
    statusMsg.textContent = `កំហុស៖ ${error.message}`;
  } finally {
    generateBtn.disabled = false;
    generateBtn.classList.remove("loading");
  }
});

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

document.addEventListener("DOMContentLoaded", () => {
  loadSavedSettings();
  syncVoiceCards();
  voiceSelect.addEventListener("change", syncVoiceCards);
  [voiceSelect, rateRange, pitchRange, studioToggle, engineSelect].forEach((el) => {
    el.addEventListener("change", saveCurrentSettings);
    el.addEventListener("input", saveCurrentSettings);
  });
});
