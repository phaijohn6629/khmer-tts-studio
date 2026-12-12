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
// Firebase ID token (កំណត់ក្នុង initAuth) — Server ផ្ទៀងផ្ទាត់ដើម្បីដឹង uid/role ពិតប្រាកដ
let getAuthToken = async () => null;
async function authHeaders(extra = {}) {
  let token = null;
  try { token = await getAuthToken(); } catch (_) {}
  return token ? { ...extra, Authorization: `Bearer ${token}` } : extra;
}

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

// ===== ភាសាចំណុចប្រទាក់ (ខ្មែរ | EN) — key: [ខ្មែរ, English] =====
// HTML ប្រើ data-i18n, data-i18n-title, data-i18n-placeholder, data-i18n-aria-label
const I18N = {
  menu: ["ម៉ឺនុយ", "Menu"],
  openMenu: ["បើកម៉ឺនុយ", "Open menu"],
  studio: ["ស្ទូឌីយោ", "Studio"],
  "view.tts": ["អត្ថបទទៅសំឡេង", "Text to Speech"],
  "view.clone": ["ក្លូនសំឡេង", "Voice Cloning"],
  "view.math": ["មើលរូបមន្តជាមុន", "Math Preview"],
  "view.batch": ["របៀបមេរៀនវែង", "Batch / Lesson Mode"],
  "view.history": ["ប្រវត្តិសំឡេង", "Audio History"],
  serverSettings: ["ការកំណត់ Server", "Server settings"],
  serverStatus: ["ស្ថានភាព Server", "Server status"],
  "server.checking": ["កំពុងពិនិត្យ…", "Checking…"],
  "server.colab": ["Colab GPU", "Colab GPU"],
  "server.backup": ["Backup API", "Backup API"],
  "server.offline": ["Server មិនដំណើរការ", "Server offline"],
  settings: ["ការកំណត់", "Settings"],
  sampleMath: ["គំរូគណិតវិទ្យា", "Math sample"],
  sampleGreet: ["គំរូស្វាគមន៍", "Greeting sample"],
  clear: ["សម្អាត", "Clear"],
  signIn: ["ចូលប្រើជាមួយ Google", "Sign in with Google"],
  signOut: ["ចាកចេញ", "Sign out"],
  templates: ["គំរូមេរៀន (Templates)", "Lesson templates"],
  templatePick: ["— ជ្រើសគំរូ —", "— Choose a template —"],
  "tpl.pythagoras": ["ទ្រឹស្តីបទពីតាគ័រ", "Pythagorean theorem"],
  "tpl.quadratic": ["សមីការដឺក្រេទីពីរ", "Quadratic equation"],
  "tpl.fraction": ["ការបូកប្រភាគ", "Adding fractions"],
  "tpl.story": ["និទានរឿង៖ គ្រាប់ស្រូវលើក្តារអុក", "Story: rice on a chessboard"],
  confirmTemplate: ["គំរូនេះនឹងជំនួសអត្ថបទក្នុងប្រអប់។ បន្ត?", "This template will replace the text in the editor. Continue?"],
  quickInsert: ["បញ្ចូលរហ័ស", "Quick insert"],
  pause05: ["+ ឈប់ 0.5s", "+ Pause 0.5s"],
  pause05Tip: ["បញ្ចូលការផ្អាក 0.5 វិនាទី", "Insert a 0.5 second pause"],
  pause10: ["+ ឈប់ 1.0s", "+ Pause 1.0s"],
  pause10Tip: ["បញ្ចូលការផ្អាក 1 វិនាទី", "Insert a 1 second pause"],
  formula: ["រូបមន្ត $...$", "Formula $...$"],
  formulaTip: ["ដាក់អក្សរដែលបានជ្រើសក្នុង $...$", "Wrap the selected text in $...$"],
  textLabel: ["អត្ថបទខ្មែរ", "Khmer text"],
  textPlaceholder: ["សូមវាយ ឬបិទភ្ជាប់អត្ថបទភាសាខ្មែរនៅទីនេះ… ឧ. x^2 + 3 = 7។", "Type or paste Khmer text here… e.g. x^2 + 3 = 7។"],
  charCount: ["{n} / {max} តួអក្សរ", "{n} / {max} characters"],
  estDuration: ["រយៈពេលប៉ាន់ស្មាន", "Estimated duration"],
  normalize: ["បំប្លែងលេខ និងរូបមន្ត", "Normalize Math & Numbers"],
  readAs: ["នឹងត្រូវអានជា", "Will be read as"],
  previewType: ["ប្រភេទការមើលជាមុន", "Preview type"],
  spokenTab: ["អត្ថបទអាន", "Spoken text"],
  mathTab: ["រូបមន្ត", "Math"],
  close: ["បិទ", "Close"],
  pauseLegend: ["៖ ឈប់ខ្លី • ។ ឈប់មធ្យម • ចុះបន្ទាត់ ឈប់វែង", "៖ short pause • ។ medium pause • new line long pause"],
  batchStep1: ["១. បញ្ចូលស្គ្រីប", "1. Enter your script"],
  longScript: ["ស្គ្រីបវែង", "Long script"],
  batchPlaceholder: ["បិទភ្ជាប់ស្គ្រីបមេរៀនវែងនៅទីនេះ… រូបមន្ត $...$ ត្រូវបានរក្សាដដែល។", "Paste a long lesson script here… $...$ formulas are kept as they are."],
  persona: ["ស្ទីលអ្នកនិយាយ", "Speaker style"],
  "persona.teacher": ["គ្រូបង្រៀន", "Teacher"],
  "persona.storyteller": ["អ្នកនិទានរឿង", "Storyteller"],
  "persona.news": ["អ្នកអានព័ត៌មាន", "News reader"],
  "persona.custom": ["កំណត់ផ្ទាល់ខ្លួន", "Custom"],
  extraInstruction: ["ការណែនាំបន្ថែម (ស្រេចចិត្ត)", "Extra instructions (optional)"],
  instructionPlaceholder: ["ឧ. និយាយដូចកំពុងពន្យល់សិស្សថ្នាក់ទី ៧", "e.g. Speak as if explaining to grade 7 students"],
  prepare: ["រៀបចំស្គ្រីប", "Prepare Script"],
  fastSplit: ["កាត់រហ័ស", "Fast Split"],
  fastSplitTip: ["បំបែកស្គ្រីបភ្លាមៗ ដោយមិនប្រើ AI និងមិនអស់កូតា", "Split instantly without AI and without using quota"],
  batchStep2: ["២. ពិនិត្យ និងកែកំណាត់", "2. Review and edit chunks"],
  batchProgress: ["រួចរាល់ {done} / {total}", "{done} / {total} completed"],
  "chunk.pending": ["រង់ចាំ", "Pending"],
  "chunk.generating": ["កំពុងបង្កើត…", "Generating..."],
  "chunk.ready": ["រួចរាល់", "Ready"],
  "chunk.error": ["បរាជ័យ", "Error"],
  regen: ["បង្កើតម្តងទៀត (Re-take)", "Re-take"],
  regenTip: ["បង្កើតតែកំណាត់នេះម្តងទៀត (រំលង Cache) — កំណាត់ផ្សេងមិនប៉ះពាល់", "Regenerate only this chunk (skips the cache) — other chunks stay untouched"],
  playAll: ["ស្តាប់តភ្ជាប់ទាំងអស់ (Play All)", "Play All"],
  stopPlayAll: ["ឈប់ស្តាប់ (Stop)", "Stop playback"],
  projects: ["គម្រោងរបស់ខ្ញុំ (Projects)", "My Projects"],
  projectsHint: ["រក្សាទុកស្គ្រីបមេរៀន អ្នកនិយាយ និងការកំណត់ទាំងអស់ក្នុង Browser នេះ ហើយបើកវិញដោយចុចតែម្តង។", "Save lesson scripts, speakers and settings in this browser and reopen them in one click."],
  projectNamePh: ["ឈ្មោះគម្រោង (ឧ. មេរៀនប្រភាគ)", "Project name (e.g. Fractions lesson)"],
  projectSaveNew: ["រក្សាទុកជាគម្រោងថ្មី", "Save as new project"],
  projectUpdate: ["រក្សាទុកជំនួស", "Update"],
  projectOpen: ["បើក", "Open"],
  projectRename: ["ប្តូរឈ្មោះ", "Rename"],
  projectDuplicate: ["ចម្លង", "Duplicate"],
  projectEmpty: ["មិនទាន់មានគម្រោងទេ។", "No projects yet."],
  projectSaved: ["✅ បានរក្សាទុក «{name}»", "✅ Saved “{name}”"],
  projectLoaded: ["✅ បានបើក «{name}»", "✅ Opened “{name}”"],
  projectConfirmLoad: ["ការបើកគម្រោងនឹងជំនួសស្គ្រីប និងសំឡេងដែលបានបង្កើតបច្ចុប្បន្ន។ បន្ត?", "Opening a project replaces the current script and generated audio. Continue?"],
  projectConfirmDelete: ["លុបគម្រោង «{name}»?", "Delete the project “{name}”?"],
  projectCopySuffix: [" (ច្បាប់ចម្លង)", " (copy)"],
  projectUnnamed: ["គម្រោងគ្មានឈ្មោះ", "Untitled project"],
  projectDbError: ["មិនអាចប្រើទីផ្ទុក Browser បានទេ។", "Browser storage is unavailable."],
  paletteTitle: ["ស្វែងរករហ័ស", "Quick search"],
  palettePh: ["ស្វែងរកសំឡេង គំរូ ឬគម្រោង…", "Search voices, templates or projects…"],
  paletteMove: ["ជ្រើស", "select"],
  paletteOpen: ["បើក", "open"],
  paletteEmpty: ["រកមិនឃើញអ្វីទេ។", "Nothing found."],
  paletteVoice: ["សំឡេង", "Voice"],
  paletteTemplate: ["គំរូ", "Template"],
  paletteProject: ["គម្រោង", "Project"],
  shortPlay: ["លេង/ផ្អាក", "play/pause"],
  shortGen: ["បង្កើត", "generate"],
  shortSplit: ["កាត់រហ័ស", "fast split"],
  localSync: ["Sync to Local Folder", "Sync to Local Folder"],
  localSyncHint: ["ពេលទាញយក .zip ក៏សរសេរចូលថតនេះដែរ (កញ្ចប់ + ថតបកចេញ ដែលមាន manifest.json) សម្រាប់ OpenFilm។ ថតត្រូវនៅក្នុង Home។", "When you download a .zip it is also written to this folder (the pack + an extracted folder with manifest.json) for OpenFilm. The folder must be inside your home."],
  localSyncOn: ["បើក Sync to Local Folder", "Enable Sync to Local Folder"],
  savedTo: ["បានរក្សាទុកក្នុង {path}", "Saved to {path}"],
  playAllDone: ["ស្តាប់ចប់ទាំងអស់។", "Finished playing all chunks."],
  chars: ["តួអក្សរ", "chars"],
  chunksUnit: ["កំណាត់", "chunks"],
  batchOnly: ["សូមបើករបៀបមេរៀនវែងជាមុនសិន។", "Open Batch / Lesson Mode first."],
  chunkText: ["អត្ថបទកំណាត់", "Chunk text"],
  autoNorm: ["បំប្លែងអក្សរសម្រាប់អាន (Auto-Normalize)", "Auto-Normalize for reading"],
  autoNormHint: ["លេខ ដុល្លារ % កាលបរិច្ឆេទ ឯកតា → ពាក្យខ្មែរ", "Numbers, $, %, dates, units → Khmer words"],
  autoNormPreview: ["អត្ថបទដែលបានបំប្លែង (មើលជាមុន)", "Normalized text (preview)"],
  autoNormApply: ["ប្រើអត្ថបទនេះជំនួស", "Replace my text with this"],
  autoNormUndo: ["ត្រឡប់ទៅដើមវិញ", "Undo"],
  speakers: ["អ្នកនិយាយ (Speakers)", "Speakers"],
  speakersTip: ["កំណត់សំឡេងសម្រាប់ [គ្រូ]: / [សិស្ស]: …", "Assign a voice to [Teacher]: / [Student]: …"],
  speakerHint: ["សរសេរ [គ្រូ]: … ឬ [Speaker A]: … នៅដើមបន្ទាត់ក្នុងស្គ្រីប។ កំណត់សំឡេង និងស្ទីលសម្រាប់តួអង្គនីមួយៗ ហើយ «កាត់រហ័ស» និង «បង្កើតសំឡេងទាំងអស់» នឹងប្រើវាស្វ័យប្រវត្តិ។", "Write [Teacher]: … or [Speaker A]: … at the start of a line. Give each character a voice and style; Fast Split and Generate All use them automatically."],
  speakerEmpty: ["មិនទាន់រកឃើញស្លាកអ្នកនិយាយក្នុងស្គ្រីបទេ។ ឧ. [គ្រូ]: សួស្តីសិស្សៗ។", "No speaker tags found in the script yet. e.g. [Teacher]: Hello class."],
  speakerStyleNote: ["ស្ទីលប្រើបានតែជាមួយម៉ាស៊ីន Gemini។ ទទេ = ប្រើស្ទីលទូទៅ។", "Style works with the Gemini engine only. Empty = use the global style."],
  speakerDefault: ["សំឡេងលំនាំដើម (តាមការកំណត់ទូទៅ)", "Default voice (global setting)"],
  speakerStylePlaceholder: ["ស្ទីល (ឧ. និយាយរួសរាយ)", "Style (e.g. speak cheerfully)"],
  masterTitle: ["Studio Mastering & BGM", "Studio Mastering & BGM"],
  trimSilence: ["កាត់ភាពស្ងាត់លើស (Auto-Trim)", "Auto-Trim silence"],
  trimSilenceSub: ["ដើម/ចុងរាល់កំណាត់", "start/end of each chunk"],
  loudNorm: ["កម្រិតឮស្មើគ្នា (Auto Loudness)", "Auto Loudness"],
  bgm: ["តន្ត្រីផ្ទៃខាងក្រោយ (BGM) — MP3 / WAV", "Background music (BGM) — MP3 / WAV"],
  bgmVolume: ["កម្រិតសំឡេង BGM", "BGM volume"],
  masterHint: ["កាត់ភាពស្ងាត់ និង -14 LUFS ប្រើលើកំណាត់ដែលបង្កើតថ្មី។ BGM លាយក្នុង MP3 រួម និង full_voiceover.mp3 ក្នុង .zip ហើយរសាត់បាត់ ២ វិនាទីចុង។", "Auto-Trim and -14 LUFS apply to newly generated chunks. BGM is mixed into the merged MP3 and the .zip's full_voiceover.mp3, fading out over the last 2 seconds."],
  historyHint: ["សំឡេង ២៥ ចុងក្រោយ រក្សាទុកក្នុង Browser នេះប៉ុណ្ណោះ។", "The last 25 clips are stored in this browser only."],
  cloneTitle: ["បង្កើតសំឡេងគំរូថ្មី", "New reference voice"],
  cloneHint: ["ថតសំឡេង ឬផ្ទុកឯកសារ ៥–១៥ វិនាទី ក្នុងកន្លែងស្ងាត់ មានអ្នកនិយាយតែម្នាក់។", "Record or upload 5–15 seconds of one speaker in a quiet place."],
  recordStart: ["ចាប់ផ្តើមថត", "Start recording"],
  recordStop: ["បញ្ឈប់ការថត", "Stop recording"],
  recordScript: ["ឧទាហរណ៍អត្ថបទសម្រាប់អាន៖ «សួស្តីប្អូនៗ ថ្ងៃនេះយើងសិក្សាមេរៀនថ្មីជាមួយគ្នា។ សូមស្តាប់ឱ្យបានច្បាស់ ហើយកត់ត្រាចំណុចសំខាន់ៗ។»", "Sample text to read aloud: «សួស្តីប្អូនៗ ថ្ងៃនេះយើងសិក្សាមេរៀនថ្មីជាមួយគ្នា។ សូមស្តាប់ឱ្យបានច្បាស់ ហើយកត់ត្រាចំណុចសំខាន់ៗ។»"],
  dropText: ["ទម្លាក់ឯកសារ WAV ឬ MP3 នៅទីនេះ", "Drop a WAV or MP3 file here"],
  dropAria: ["ទម្លាក់ ឬជ្រើសឯកសារសំឡេងគំរូ", "Drop or choose a reference audio file"],
  dropHint: ["ឬចុចដើម្បីជ្រើស • យកតែ ១៥ វិនាទីដំបូង", "or click to choose • only the first 15 seconds are used"],
  voiceName: ["ឈ្មោះសំឡេង", "Voice name"],
  voiceNamePlaceholder: ["ឈ្មោះសំឡេង (ឧ. សំឡេងគ្រូ)", "Voice name (e.g. Teacher voice)"],
  transcript: ["អត្ថបទក្នុងសំឡេងគំរូ", "Reference transcript"],
  transcriptPlaceholder: ["អត្ថបទដែលនិយាយក្នុងសំឡេងគំរូ (ណែនាំឱ្យបំពេញ)", "The words spoken in the clip (recommended)"],
  saveProfile: ["រក្សាទុកសំឡេងគំរូ", "Save voice profile"],
  myVoices: ["សំឡេងរបស់ខ្ញុំ", "My voices"],
  profilesHint: ["រក្សាទុកក្នុង Browser នេះប៉ុណ្ណោះ។ ប្រើបានជាមួយម៉ាស៊ីន VoxCPM2។", "Stored in this browser only. Works with the VoxCPM2 engine."],
  noProfiles: ["មិនទាន់មានសំឡេងដែលបានរក្សាទុកទេ។", "No saved voices yet."],
  use: ["ប្រើ", "Use"],
  edit: ["កែ", "Edit"],
  delete: ["លុប", "Delete"],
  confirmDeleteVoice: ["លុបសំឡេង «{name}»?", "Delete the voice “{name}”?"],
  defaultVoice: ["ប្រើសំឡេង AI ដើម (Default)", "Default AI voice"],
  localVoices: ["សំឡេងរបស់ខ្ញុំ (Browser)", "My voices (this browser)"],
  serverVoices: ["សំឡេងលើ Server", "Voices on the server"],
  chooseTake: ["ជ្រើស Take", "Choose take"],
  swap: ["ប្តូរ A ⇄ B", "Swap A ⇄ B"],
  swapTip: ["ប្តូរលេង A ↔ B ត្រង់ទីតាំងដដែល", "Switch playback A ↔ B at the same position"],
  generate: ["បង្កើតសំឡេង", "Generate Speech"],
  noAudio: ["មិនទាន់មានសំឡេង", "No audio yet"],
  playPause: ["លេង / ផ្អាក", "Play / pause"],
  seekTip: ["ចុចលើរលកសំឡេងដើម្បីរំលងទៅចំណុចនោះ", "Click the waveform to jump to that point"],
  progress: ["វឌ្ឍនភាព", "Progress"],
  stop: ["ឈប់ / ផ្អាក", "Stop / Pause"],
  zip: ["ទាញយកទាំងអស់ (.zip)", "Download All (.zip)"],
  merge: ["ទាញយក MP3 រួម", "Download Merged MP3"],
  srt: ["ទាញយកចំណងជើងរង (.srt)", "Download Subtitles (.srt)"],
  generateAll: ["បង្កើតសំឡេងទាំងអស់", "Generate All"],
  dictionary: ["វចនានុក្រមបញ្ចេញសំឡេង", "Pronunciation Dictionary"],
  engineVoice: ["ម៉ាស៊ីន និងសំឡេង", "Engine & Voice"],
  engine: ["ម៉ាស៊ីនសំឡេង", "Voice engine"],
  "opt.standard": ["ស្តង់ដារ (Edge)", "Standard (Edge)"],
  "opt.google": ["Google Cloud (ធម្មជាតិជាង)", "Google Cloud (more natural)"],
  "opt.gemini": ["Gemini (ធម្មជាតិបំផុត)", "Gemini (most natural)"],
  "opt.female": ["គ្រូបង្រៀន (ស្រី)", "Teacher (female)"],
  "opt.male": ["គ្រូគណិត (ប្រុស)", "Math teacher (male)"],
  "opt.narrator": ["អ្នកនិទាន (Narrator)", "Narrator"],
  voice: ["សំឡេង", "Voice"],
  refVoice: ["សំឡេងគំរូ", "Cloned voice"],
  deleteVoiceTip: ["លុបសំឡេងគំរូនេះ", "Delete this voice"],
  onlyVox: ["ប្រើបានតែជាមួយម៉ាស៊ីន VoxCPM2", "Only works with the VoxCPM2 engine"],
  onlyGemini: ["ប្រើបានតែជាមួយម៉ាស៊ីន Gemini", "Only works with the Gemini engine"],
  styleTuning: ["ស្ទីល និងការកែសម្រួល", "Voice Style & Tuning"],
  reset: ["កំណត់ឡើងវិញ", "Reset"],
  stylePrompt: ["ការណែនាំស្ទីលសំឡេង", "Voice style instructions"],
  stylePlaceholder: ["ឧ. និយាយយឺតៗ ដោយភាពរួសរាយ…", "e.g. Speak slowly and warmly…"],
  stability: ["ស្ថេរភាព", "Stability"],
  natural: ["ធម្មជាតិ", "Natural"],
  stable: ["ស្ថេរ", "Stable"],
  speed: ["ល្បឿន", "Speed"],
  warmth: ["សំឡេងកក់ក្តៅ", "Studio Warmth"],
  advanced: ["កម្រិតខ្ពស់", "Advanced"],
  pitch: ["កម្រិតសំឡេង", "Pitch"],
  quota: ["កូតា", "Quota"],
  refresh: ["ផ្ទុកឡើងវិញ", "Refresh"],
  hours5: ["ការប្រើ ៥ ម៉ោង", "5-Hour Usage"],
  days7: ["ការប្រើប្រចាំសប្តាហ៍", "Weekly Usage"],
  adminCost: ["ចំណាយ (Admin)", "Spend (Admin)"],
  spentToday: ["ចំណាយថ្ងៃនេះ (ប៉ាន់ស្មាន)", "Spent today (estimate)"],
  savedToday: ["សន្សំបានពី Cache", "Saved by cache"],
  dailyCap: ["ពិដានចំណាយប្រចាំថ្ងៃ (USD, 0 = គ្មាន)", "Daily hard spending cap (USD, 0 = none)"],
  apiTitle: ["AI Agent & Developer API", "AI Agent & Developer API"],
  apiHint: ["បង្កើត Key ផ្ទាល់ខ្លួនសម្រាប់ Claude Code, ChatGPT Codex/Actions, Cursor ឬ OpenFilm។ ការប្រើប្រាស់ត្រូវកាត់ពីកូតារបស់អ្នក។", "Create your own key for Claude Code, ChatGPT Codex/Actions, Cursor or OpenFilm. Usage counts against your quota."],
  apiNeedLogin: ["សូមចូលប្រើជាមួយ Google ដើម្បីបង្កើត API Key។", "Sign in with Google to create an API key."],
  apiKeyName: ["ឈ្មោះ Key (ឧ. Claude Code)", "Key name (e.g. Claude Code)"],
  apiCreate: ["បង្កើត Key", "Create key"],
  apiShownOnce: ["ចម្លង Key ឥឡូវនេះ — វានឹងមិនបង្ហាញម្តងទៀតទេ។", "Copy the key now — it will not be shown again."],
  copy: ["ចម្លង", "Copy"],
  copyAgents: ["ចម្លងការណែនាំ AI Agent (AGENTS.md)", "Copy AI Agent Instructions (AGENTS.md)"],
  dictHint: ["ជំនួសពាក្យមុនពេលអាន។ ច្បាប់មិនប៉ះរូបមន្តក្នុង $...$ ទេ។", "Replaces words before reading. Rules never touch $...$ formulas."],
  dictFind: ["ពាក្យក្នុងអត្ថបទ", "Word in text"],
  dictFindPlaceholder: ["ឧ. log", "e.g. log"],
  dictReplace: ["អានជា", "Read as"],
  dictReplacePlaceholder: ["ឧ. ឡូការីត", "e.g. ឡូការីត"],
  add: ["បន្ថែម", "Add"],
  save: ["រក្សាទុក", "Save"],
  cancel: ["បោះបង់", "Cancel"],
  enableRule: ["បើកប្រើ {name}", "Enable {name}"],
  colabHint: ["បិទភ្ជាប់ Colab tunnel URL (https://….trycloudflare.com)។ បើ Colab មិនដំណើរការ ប្រព័ន្ធនឹងប្រើ Backup API ដោយស្វ័យប្រវត្តិ។", "Paste your Colab tunnel URL (https://….trycloudflare.com). If Colab is down, the backup API is used automatically."],
  deleteUrl: ["លុប URL", "Remove URL"],
  test: ["សាកល្បង", "Test"],
};
const LANG_KEY = "khmer_tts_studio_lang";
let lang = "km";
try { if (localStorage.getItem(LANG_KEY) === "en") lang = "en"; } catch (_) {}

function tr(key, vars = {}) {
  const entry = I18N[key];
  const text = entry ? entry[lang === "en" ? 1 : 0] : key;
  return text.replace(/\{(\w+)\}/g, (m, name) => vars[name] ?? m);
}

function applyI18n(root = document) {
  root.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = tr(el.dataset.i18n)));
  ["title", "placeholder", "aria-label"].forEach((attr) =>
    root.querySelectorAll(`[data-i18n-${attr}]`).forEach((el) =>
      el.setAttribute(attr, tr(el.getAttribute(`data-i18n-${attr}`)))
    )
  );
}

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
  charCount.textContent = tr("charCount", { n: n.toLocaleString(), max: MAX_CHARS.toLocaleString() });
  const speed = Number(rateRange.value) || 1;
  let pauseSec = 0;
  const spoken = textInput.value.replace(PAUSE_TAG, (_, s) => { pauseSec += Number(s); return ""; });
  durationEst.textContent = `≈ ${fmtTime(spoken.length / (CHARS_PER_SEC * speed) + pauseSec)}`;
}

function setText(value) {
  textInput.value = value;
  updateEditorStats();
  saveDraft();
}

// ===== រក្សាទុកសេចក្តីព្រាងស្វ័យប្រវត្តិ (អត្ថបទ + ការណែនាំស្ទីល) =====
const DRAFT_KEY = "khmer_tts_studio_draft_v1";

function saveDraft() {
  try {
    localStorage.setItem(DRAFT_KEY, JSON.stringify({ text: textInput.value, style: stylePromptInput.value }));
  } catch (err) {
    console.warn("Could not save draft:", err);
  }
}

function restoreDraft() {
  try {
    const draft = JSON.parse(localStorage.getItem(DRAFT_KEY) || "null");
    if (typeof draft?.text === "string") textInput.value = draft.text.slice(0, MAX_CHARS);
    if (typeof draft?.style === "string") stylePromptInput.value = draft.style;
  } catch (err) {
    console.warn("Could not restore draft:", err);
  }
}
stylePromptInput.addEventListener("input", saveDraft);

// ===== គំរូមេរៀន =====
const TEMPLATES = {
  pythagoras: `សួស្តីប្អូនៗ ថ្ងៃនេះយើងសិក្សាអំពីទ្រឹស្តីបទពីតាគ័រ។ [pause: 1.0s]
ក្នុងត្រីកោណកែង ការេនៃអ៊ីប៉ូតេនុស ស្មើនឹងផលបូកការេនៃជ្រុងជាប់មុំកែង។ [pause: 0.5s]
យើងសរសេរថា $a^2 + b^2 = c^2$។ [pause: 1.0s]
ឧទាហរណ៍ បើ $a = 3$ និង $b = 4$ នោះ $c = \\sqrt{3^2 + 4^2} = 5$។ [pause: 1.0s]
តើប្អូនៗយល់ទេ?`,
  quadratic: `ថ្ងៃនេះយើងដោះស្រាយសមីការដឺក្រេទីពីរ។ [pause: 1.0s]
គេឱ្យសមីការ $x^2 - 5x + 6 = 0$។ [pause: 0.5s]
ជំហានទីមួយ គណនាឌីសគ្រីមីណង់ $\\Delta = b^2 - 4ac = 25 - 24 = 1$។ [pause: 1.0s]
ជំហានទីពីរ ប្រើរូបមន្ត $x = \\frac{-b \\pm \\sqrt{\\Delta}}{2a}$។ [pause: 1.0s]
ដូច្នេះ សមីការមានឫសពីរ គឺ $x = 2$ និង $x = 3$។`,
  fraction: `ប្អូនៗជាទីស្រឡាញ់ ថ្ងៃនេះយើងរៀនបូកប្រភាគដែលមានភាគបែងខុសគ្នា។ [pause: 1.0s]
ឧទាហរណ៍ $\\frac{1}{2} + \\frac{1}{3}$។ [pause: 0.5s]
ដំបូង យើងតម្រូវភាគបែងឱ្យដូចគ្នា គឺ ៦។ [pause: 0.5s]
យើងបាន $\\frac{3}{6} + \\frac{2}{6} = \\frac{5}{6}$។ [pause: 1.0s]
ឥឡូវ សូមប្អូនៗសាកគណនា $\\frac{1}{4} + \\frac{1}{2}$ ដោយខ្លួនឯង។ [pause: 2.0s]
ចម្លើយគឺ $\\frac{3}{4}$។`,
  story: `កាលពីយូរលង់ណាស់មកហើយ មានស្តេចមួយអង្គចូលចិត្តលេងអុកខ្លាំងណាស់។ [pause: 1.0s]
ថ្ងៃមួយ ស្តេចចង់ផ្តល់រង្វាន់ដល់អ្នកបង្កើតល្បែងអុក។ [pause: 0.5s]
គាត់ទូលថា៖ សូមប្រទានគ្រាប់ស្រូវ ១ គ្រាប់លើក្រឡាទីមួយ ហើយទ្វេដងនៅក្រឡាបន្តបន្ទាប់។ [pause: 1.0s]
ស្តេចសើច ព្រោះស្មានថាវាតិចតួចណាស់។ [pause: 1.0s]
ប៉ុន្តែនៅក្រឡាទី ៦៤ ចំនួនគ្រាប់ស្រូវគឺ $2^{63}$ គ្រាប់ ដែលច្រើនជាងស្រូវទាំងអស់ក្នុងព្រះរាជាណាចក្រ។ [pause: 1.5s]
នេះហើយជាអំណាចនៃស្វ័យគុណ។`,
};

$("templateSelect").addEventListener("change", (e) => {
  const template = TEMPLATES[e.target.value];
  e.target.value = "";
  if (!template) return;
  // សួរមុនជំនួសអត្ថបទដែលអ្នកប្រើសរសេរខ្លួនឯង
  const current = textInput.value.trim();
  if (current && !Object.values(TEMPLATES).includes(current) && !confirm(tr("confirmTemplate"))) return;
  setText(template);
  if (!$("mathOut").classList.contains("hidden")) renderMathPreview();
});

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
  saveDraft();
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

// ===== Auto-Normalize៖ លេខ ដុល្លារ % កាលបរិច្ឆេទ ឯកតា → ពាក្យខ្មែរ (មើលជាមុន រួចជំនួសក្នុងចុចតែម្តង) =====
function setupAutoNormalize(host) {
  host.append($("autoNormTpl").content.cloneNode(true));
  applyI18n(host);
  const source = $(host.dataset.source);
  const max = Number(host.dataset.max);
  const panel = host.querySelector(".autonorm-panel");
  const out = host.querySelector(".autonorm-out");
  const msg = host.querySelector(".autonorm-msg");
  const apply = host.querySelector(".autonorm-apply");
  const undo = host.querySelector(".autonorm-undo");
  const btn = host.querySelector(".autonorm-btn");
  let normalized = "";
  let original = null;

  const setSource = (value) => {
    source.value = value;
    source.dispatchEvent(new Event("input", { bubbles: true })); // ធ្វើបច្ចុប្បន្នភាពចំនួនតួអក្សរ និងព្រាង
  };

  btn.addEventListener("click", async () => {
    const text = source.value;
    panel.classList.remove("hidden");
    undo.classList.add("hidden");
    apply.disabled = true;
    msg.textContent = "";
    if (!text.trim()) {
      out.textContent = "";
      msg.textContent = "សូមបញ្ចូលអត្ថបទជាមុនសិន។";
      return;
    }
    btn.disabled = true;
    out.textContent = "កំពុងដំណើរការ…";
    try {
      const res = await fetch(`${API_BASE}/api/normalize/auto`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) throw new Error(await readErrorMessage(res));
      const data = await res.json();
      normalized = data.normalized;
      out.textContent = normalized;
      if (!data.changed) msg.textContent = "គ្មានលេខ ឬឯកតាត្រូវបំប្លែងទេ — អត្ថបទរួចរាល់ហើយ។";
      else if (normalized.length > max) msg.textContent = `⚠️ អត្ថបទបំប្លែងវែងពេក (${normalized.length.toLocaleString()} / ${max.toLocaleString()} តួអក្សរ) — សូមកាត់ស្គ្រីបខ្លីជាងនេះ។`;
      else apply.disabled = false;
    } catch (err) {
      out.textContent = "";
      msg.textContent = `កំហុស៖ ${err.message}`;
    } finally {
      btn.disabled = false;
    }
  });
  apply.addEventListener("click", () => {
    original = source.value;
    setSource(normalized);
    apply.disabled = true;
    undo.classList.remove("hidden");
    msg.textContent = "✅ បានជំនួសអត្ថបទរួចរាល់។";
  });
  undo.addEventListener("click", () => {
    if (original !== null) setSource(original);
    original = null;
    undo.classList.add("hidden");
    msg.textContent = "បានត្រឡប់ទៅអត្ថបទដើម។";
  });
  host.querySelector(".autonorm-close").addEventListener("click", () => panel.classList.add("hidden"));
}
document.querySelectorAll(".autonorm").forEach(setupAutoNormalize);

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
  saveDraft();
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
  updateCloneHint();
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

let serverState = "checking";

function renderServerBadge(state) {
  serverState = state;
  const dot = $("serverDot");
  const label = $("serverLabel");
  const map = {
    checking: "bg-stone-300",
    colab: "bg-emerald-500",
    backup: "bg-amber-500",
    offline: "bg-red-500",
  };
  const color = map[state];
  dot.className = `h-2 w-2 rounded-full ${color}`;
  label.textContent = tr(`server.${state}`);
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
  $("apiNewKey").classList.add("hidden");
  refreshApiKeys();
  refreshLocalSync();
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

// ចលនា៖ ពន្លឺជុំវិញរលកសំឡេងប្រែតាមកម្រិតសំឡេង (អានពី buffer ដែលបានឌិកូដរួច មិនប៉ះការលេងសំឡេង)
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

function animateLevel(slot) {
  if (slot.levelFrame || reducedMotion.matches) return;
  const tick = () => {
    const { audio, buffer, root } = slot;
    if (audio.paused || audio.ended || !buffer) {
      slot.levelFrame = 0;
      root.style.removeProperty("--level");
      return;
    }
    const data = buffer.getChannelData(0);
    const start = Math.floor(audio.currentTime * buffer.sampleRate);
    const end = Math.min(start + 1024, data.length);
    let sum = 0;
    for (let i = start; i < end; i += 4) sum += data[i] * data[i];
    const rms = end > start ? Math.sqrt(sum / Math.ceil((end - start) / 4)) : 0;
    root.style.setProperty("--level", Math.min(1, rms * 4).toFixed(2));
    slot.levelFrame = requestAnimationFrame(tick);
  };
  slot.levelFrame = requestAnimationFrame(tick);
}

function updateTakeUI(slot) {
  const { audio, root } = slot;
  const playing = !audio.paused && !audio.ended;
  root.querySelector(".ic-play").classList.toggle("hidden", playing);
  root.querySelector(".ic-pause").classList.toggle("hidden", !playing);
  root.classList.toggle("playing", playing);
  if (playing) animateLevel(slot);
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
  applyI18n(root);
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
  slot.root.querySelector(".take-meta").removeAttribute("data-i18n");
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
  $("generateLabel").textContent = `${tr("generate")} · ${id}`;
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
  const cloned = engineSelect.value === "voxcpm" && cloneVoiceSelect.value;
  const parts = [
    cloned ? cloneVoiceSelect.selectedOptions[0].text : voiceSelect.selectedOptions[0].text,
    engineSelect.options[engineSelect.selectedIndex].text.split(" ")[0],
    `${Number(rateRange.value).toFixed(2)}×`,
  ];
  if (engineSelect.value === "gemini" && stylePromptInput.value.trim()) parts.push(stylePromptInput.value.trim());
  if (engineSelect.value === "voxcpm") parts.push(`cfg ${Number(cfgRange.value).toFixed(1)}`);
  return parts.join(" · ");
}

// ការកំណត់សំឡេងបច្ចុប្បន្ន (ប្រើរួមដោយ Text to Speech និង Batch Mode)
// (async ព្រោះសំឡេងគំរូក្នុង Browser ត្រូវបម្លែងជា base64 មុនផ្ញើ)
async function currentVoiceSettings() {
  const isVox = engineSelect.value === "voxcpm";
  const narrator = voiceSelect.value === "narrator";
  const cloneId = isVox ? cloneVoiceSelect.value : "";
  const isLocal = cloneId.startsWith(LOCAL_PREFIX);
  const settings = {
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
    clone_voice_id: isLocal ? null : cloneId || null,
    // ផ្ញើ Colab URL តែពេលវាដំណើរការ — បើមិនដូច្នោះ Backend ប្រើ Backup
    colab_url: isVox && colabUrl && colabOnline ? colabUrl : null,
  };
  if (isLocal) {
    const profile = profiles.find((p) => `${LOCAL_PREFIX}${p.id}` === cloneId);
    if (!profile) throw new Error("រកមិនឃើញសំឡេងគំរូដែលបានជ្រើសទេ។");
    settings.prompt_wav_b64 = await blobToBase64(profile.blob);
    settings.prompt_text = profile.promptText || null;
  }
  return settings;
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

  generateBtn.disabled = true;
  generateBtn.classList.add("loading");
  slot.root.classList.add("generating");
  statusMsg.textContent = "កំពុងបំប្លែងសំឡេង... សូមរង់ចាំបន្តិច។";

  try {
    const settings = await currentVoiceSettings();
    const response = await fetchWithWakeupNotice(API_URL, {
      method: "POST",
      headers: await authHeaders({ "Content-Type": "application/json" }),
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

// ===== Toast + ការជូនដំណឹងកូតា (50% / 75% / 95–100%, ម្តងក្នុងមួយការឆ្លងកាត់) =====
function showToast(message, kind = "info", ms = 9000) {
  const host = $("toastHost");
  if (!host) return;
  const el = document.createElement("div");
  el.className = `toast ${kind === "info" ? "" : kind}`.trim();
  const text = document.createElement("span");
  text.textContent = message; // textContent ជានិច្ច — គ្មាន HTML injection
  const close = document.createElement("button");
  close.type = "button";
  close.className = "link-btn";
  close.textContent = "✕";
  close.setAttribute("aria-label", tr("close"));
  const dismiss = () => el.remove();
  close.addEventListener("click", dismiss);
  el.append(text, close);
  host.appendChild(el);
  if (ms) setTimeout(dismiss, ms);
}

const ALERT_STEPS = [95, 75, 50];
const usageBanner = $("usageBanner");
$("usageBannerClose").addEventListener("click", () => usageBanner.classList.add("hidden"));

function alertKey(windowId) { return `khmer_tts_alert_${currentUid}_${windowId}`; }

function checkUsageAlert(windowId, windowLabel, pct) {
  if (pct == null) return;
  const level = ALERT_STEPS.find((step) => pct >= step) || 0;
  let last = 0;
  try { last = Number(localStorage.getItem(alertKey(windowId))) || 0; } catch (_) {}
  // រក្សាកម្រិតបច្ចុប្បន្នជានិច្ច (ធ្លាក់ចុះវិញ → ឆ្លងម្តងទៀតនឹងជូនដំណឹងម្តងទៀត)
  try { localStorage.setItem(alertKey(windowId), String(level)); } catch (_) {}
  if (level <= last) return;
  const kind = level >= 95 ? "danger" : level >= 75 ? "warn" : "info";
  const message = level >= 95
    ? (pct >= 100
      ? `${windowLabel}៖ អស់កូតាហើយ (100%)។ ប្រើម៉ាស៊ីនស្តង់ដារ ឬរង់ចាំកូតាថ្មី។`
      : `${windowLabel}៖ ជិតអស់កូតាហើយ (${pct}%)។`)
    : `${windowLabel}៖ បានប្រើ ${level}% នៃកូតាហើយ។`;
  showToast(message, kind);
  $("usageBannerText").textContent = message;
  usageBanner.className = `usage-banner ${kind === "info" ? "" : kind}`.trim();
}

let currentRole = "customer";

function showUsageFigures(barEl, textEl, pctEl, used, limit, pct) {
  if (!barEl || !textEl) return;
  if (limit == null) { // គ្មានកំណត់ (Admin ឬម៉ាស៊ីនឥតគិតថ្លៃ)
    textEl.textContent = `${Number(used || 0).toLocaleString()} / ∞`;
    barEl.style.width = "0%";
    barEl.classList.remove("warn", "danger");
    if (pctEl) pctEl.textContent = "";
    return;
  }
  applyQuotaBar(barEl, textEl, used, limit);
  if (pctEl) pctEl.textContent = `${pct ?? 0}%`;
}

async function loadQuota(uid = currentUid) {
  try {
    const headers = await authHeaders();
    const res = await fetch(`${API_BASE}/api/v1/usage`, { headers });
    if (!res.ok) return;
    const data = await res.json();

    if (quotaPlanEl && data.plan) {
      quotaPlanEl.textContent = String(data.plan).toUpperCase();
    }
    showUsageFigures(quota5hBarEl, quota5hTextEl, $("quota5hPct"), data.used_5h, data.limit_5h, data.pct_5h);
    showUsageFigures(quotaWeekBarEl, quotaWeekTextEl, $("quotaWeekPct"), data.used_week, data.limit_week, data.pct_week);
    checkUsageAlert("5h", tr("hours5"), data.pct_5h);
    checkUsageAlert("week", tr("days7"), data.pct_week);

    // Role ពី Server (មិនមែនពី Frontend) — មានតែ Admin ទេដែលទាញទិន្នន័យ USD
    currentRole = data.role === "admin" ? "admin" : "customer";
    $("adminBox").classList.toggle("hidden", currentRole !== "admin");
    if (currentRole === "admin") loadAdminCost();
  } catch (err) {
    console.warn("Could not load quota:", err);
  }
}

// ===== Admin ប៉ុណ្ណោះ៖ ចំណាយ USD, សន្សំ Cache, ពិដានប្រចាំថ្ងៃ, Master keys =====
const usd = (n) => `$${Number(n || 0).toFixed(2)}`;

function renderAdminCost(d) {
  $("adminSpent").textContent = usd(d.spent_usd);
  $("adminSaved").textContent = usd(d.saved_usd);
  const pct = d.daily_cap_usd ? Math.min(100, Math.round((d.spent_usd / d.daily_cap_usd) * 100)) : 0;
  const bar = $("adminCapBar");
  bar.style.width = `${pct}%`;
  bar.classList.toggle("warn", pct >= 70 && pct < 90);
  bar.classList.toggle("danger", pct >= 90);
  $("adminCapInput").value = d.daily_cap_usd || "";
  $("adminCapMsg").textContent = d.cap_reached ? "⏸ ដល់ពិដានហើយ — ម៉ាស៊ីនបង់ប្រាក់ត្រូវបានផ្អាកដល់ថ្ងៃស្អែក (Cache នៅតែប្រើបាន)។" : "";
  const label = { gemini: "Gemini", google: "Google TTS", modal: "Modal/VoxCPM" };
  $("adminMasterKeys").textContent = "Master keys: " + Object.entries(d.master_keys || {})
    .map(([k, v]) => `${label[k] || k} ${v.configured ? v.masked : "—"}`).join(" · ") + " (កែក្នុង backend/.env)";
}

async function loadAdminCost() {
  try {
    const res = await fetch(`${API_BASE}/api/admin/cost`, { headers: await authHeaders() });
    if (res.ok) renderAdminCost(await res.json());
  } catch (err) {
    console.warn("Could not load admin cost:", err);
  }
}

$("refreshAdminBtn").addEventListener("click", loadAdminCost);
$("adminCapSave").addEventListener("click", async () => {
  const value = Number($("adminCapInput").value) || 0;
  const res = await fetch(`${API_BASE}/api/admin/cost/cap`, {
    method: "PUT",
    headers: await authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ daily_cap_usd: value }),
  });
  if (res.ok) renderAdminCost(await res.json());
  else $("adminCapMsg").textContent = await readErrorMessage(res);
});

// ===== AI Agent & Developer API (Admin + Customer) =====
const apiKeyList = $("apiKeyList");
const apiKeyMsg = $("apiKeyMsg");

function copyText(text, okMessage) {
  const done = () => showToast(okMessage, "info", 3000);
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(text).then(done, () => showToast("ចម្លងមិនបាន សូមជ្រើសរើសអត្ថបទដោយដៃ។", "warn"));
  } else {
    showToast("Browser មិនគាំទ្រការចម្លង។", "warn");
  }
}

async function refreshApiKeys() {
  apiKeyMsg.textContent = "";
  let res;
  try {
    res = await fetch(`${API_BASE}/api/v1/keys`, { headers: await authHeaders() });
  } catch (_) {
    apiKeyMsg.textContent = "មិនអាចភ្ជាប់ទៅ Server បានទេ។";
    return;
  }
  const needLogin = res.status === 401;
  $("apiSignInNote").classList.toggle("hidden", !needLogin);
  $("apiKeyCreate").disabled = $("apiKeyName").disabled = needLogin;
  apiKeyList.replaceChildren();
  if (!res.ok) return;
  const { keys } = await res.json();
  keys.forEach((k) => {
    const li = document.createElement("li");
    const info = document.createElement("span");
    const name = document.createElement("span");
    name.className = "key-name";
    name.textContent = k.name;
    const hint = document.createElement("span");
    hint.className = "key-hint";
    hint.textContent = ` ${k.hint}`;
    info.append(name, hint);
    const del = document.createElement("button");
    del.type = "button";
    del.className = "link-btn danger";
    del.textContent = "លុប";
    del.addEventListener("click", async () => {
      if (!confirm(`លុប Key «${k.name}»? កម្មវិធីដែលប្រើវានឹងឈប់ដំណើរការភ្លាមៗ។`)) return;
      const r = await fetch(`${API_BASE}/api/v1/keys/${encodeURIComponent(k.id)}`, {
        method: "DELETE", headers: await authHeaders(),
      });
      if (!r.ok) apiKeyMsg.textContent = await readErrorMessage(r);
      refreshApiKeys();
    });
    li.append(info, del);
    apiKeyList.appendChild(li);
  });
}

$("apiKeyCreate").addEventListener("click", async () => {
  const res = await fetch(`${API_BASE}/api/v1/keys`, {
    method: "POST",
    headers: await authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ name: $("apiKeyName").value.trim() }),
  });
  if (!res.ok) {
    apiKeyMsg.textContent = await readErrorMessage(res);
    return;
  }
  const created = await res.json();
  $("apiNewKeyValue").value = created.token;
  $("apiNewKey").classList.remove("hidden");
  $("apiKeyName").value = "";
  refreshApiKeys();
});

$("apiNewKeyCopy").addEventListener("click", () => copyText($("apiNewKeyValue").value, "ចម្លង API Key រួចហើយ។"));

// ការណែនាំសម្រាប់ AI Agent — Key ជាអក្សរគំរូ មិនដែលបញ្ចូល Key ពិតទេ
function agentsMarkdown() {
  return `# AGENTS.md — Khmer TTS Studio voiceover API

Use this service to turn a Khmer (math) script into voiceover audio and a video-editor-ready pack.

- Base URL: ${API_BASE}
- OpenAPI 3.1 spec: ${API_BASE}/openapi.json  (import this into ChatGPT Actions / Codex / Cursor)
- Auth: \`Authorization: Bearer $KTTS_API_KEY\` (a \`ktts_live_...\` key; create one in the app: Settings → AI Agent & Developer API)
- NEVER commit the key or print it in logs. Read it from the environment variable KTTS_API_KEY.

## Render a pack (one call)

\`\`\`bash
curl -sS -X POST ${API_BASE}/api/v1/render-pack \\
  -H "Authorization: Bearer $KTTS_API_KEY" -H "Content-Type: application/json" \\
  -d '{"script": "សួស្តីប្អូនៗ។ ថ្ងៃនេះយើងរៀន $x^2+3=7$។", "engine": "standard", "voice": "female"}' \\
  -o khmer_render_pack.zip && unzip -o khmer_render_pack.zip -d pack
\`\`\`

Body: either \`script\` (auto-split, ≤ 20,000 chars, optional \`max_chars\`) or \`chunks\` (array of strings, one MP3 each).
Optional: \`voice\` (male|female), \`rate\` (e.g. "-5%"), \`engine\` (standard|google|gemini|voxcpm), \`studio\` (bool).
Keep math inside \`$...$\`; the server reads it aloud in Khmer.

### Multi-speaker dialogue

Tag lines with \`[គ្រូ]: ...\` / \`[សិស្ស]: ...\` and add \`speaker_voices\` to give each speaker a voice (speakers you omit use the top-level \`voice\`):

\`\`\`json
{"script": "[គ្រូ]: សួស្តីសិស្សៗ។\\n[សិស្ស]: សួស្តីគ្រូ។",
 "speaker_voices": {"គ្រូ": {"voice": "male"}, "សិស្ស": {"voice": "female", "style_prompt": "ញញឹម (Gemini only)"}}}
\`\`\`

Per speaker: \`voice\` (male|female|narrator), \`style_prompt\` (Gemini), \`rate\`, \`pitch\`, \`cfg_value\` (VoxCPM2), \`clone_voice_id\`. Max 12 speakers. Each manifest chunk then has a \`speaker\` field. With \`chunks\`, each tag starts a new chunk and untagged lines continue the previous speaker.

The ZIP contains:
- \`chunks/01.mp3, 02.mp3, ...\` — one clip per chunk
- \`full_voiceover.mp3\` — all chunks joined with 450 ms gaps
- \`subtitles.srt\` — timed to full_voiceover.mp3
- \`manifest.json\` — per chunk: \`file\`, \`text\`, \`file_duration_ms\` (exact clip length), \`start_ms\`/\`end_ms\` (position in full_voiceover.mp3)

## Build an OpenFilm timeline (film.html)

1. Extract the pack, then run: \`python3 scripts/build_openfilm_timeline.py pack <openfilm_project_dir>\`
2. It copies \`chunks/NN.mp3\` to \`<project>/assets/khmer-tts/\` with a \`NN.vtt\` caption beside each, creates a starter \`film.html\` if missing, and adds one \`<section>\` track of \`<audio id="khmer-tts-NN" src="assets/khmer-tts/NN.mp3#t=0,dur" at="start">\` clips back-to-back (exact \`file_duration_ms\`, zero gap/overlap). Other tracks are never touched.
3. Step 4 verifies automatically: every audio file exists, clip count = manifest, contiguous, total = sum of \`file_duration_ms\` ±1 ms. Exit 0 ok, 1 verification failed, 2 bad input.
4. Put visuals on tracks above the narration (earlier \`<section>\`s) using each clip's \`at\` and \`#t=0,length\`; re-render only the chunks whose text changed (identical requests are served from cache instantly), then re-run the script.

## Other endpoints

- \`POST /api/script/split\` — split a long script ({"text": "...", "mode": "fast"}), free in fast mode.
- \`POST /api/tts\` — one text → MP3. \`POST /api/tts/batch\` — many chunks → JSON with base64 MP3s.
- \`GET /api/v1/usage\` — your rolling 5-hour and weekly character usage (check before big jobs).

## Limits and errors

- Usage is deducted from your own 5-hour and weekly quota. 429 = quota used up → wait or use engine "standard".
- 401 = bad/revoked key. 403 = key lacks the scope. 503 = engine temporarily unavailable (retry after the Retry-After seconds).
- Transient GPU/timeouts are already retried twice server-side.
`;
}
$("copyAgentsBtn").addEventListener("click", () => copyText(agentsMarkdown(), "ចម្លង AGENTS.md រួចហើយ — បិទភ្ជាប់ទៅ Claude Code / Codex / Cursor។"));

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
    getAuthToken = async () => (auth.currentUser ? auth.currentUser.getIdToken() : null);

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
  applyI18n();
  buildTakeCard("A");
  buildTakeCard("B");
  setTargetSlot("A");
  loadColabUrl();
  initAuth();
  loadSavedSettings();
  restoreDraft();
  setLanguage(lang);
  syncSliderLabels();
  syncVoiceCards();
  updateEngineDependentUI();
  loadVoiceProfiles();
  loadSavedClonedVoices();
  updateEditorStats();
  loadQuota(currentUid);
  checkServerStatus();
  refreshLocalSync();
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


// ===== Voice Cloning (VoxCPM2)៖ ថតសំឡេង / ផ្ទុកឯកសារ → Voice Profiles ក្នុង IndexedDB =====
const cloneVoiceSelect = $("cloneVoiceSelect");
const deleteCloneBtn = $("deleteCloneBtn");
const cloneFileInput = $("cloneFileInput");
const cloneDrop = $("cloneDrop");
const cloneFields = $("cloneFields");
const clonePreviewAudio = $("clonePreviewAudio");
const cloneNameInput = $("cloneNameInput");
const clonePromptTextInput = $("clonePromptTextInput");
const saveProfileBtn = $("saveProfileBtn");
const cloneStatusText = $("cloneStatusText");
const recordBtn = $("recordBtn");

const LOCAL_PREFIX = "local:"; // តម្លៃក្នុង dropdown៖ "local:<id>" = Browser, "vc_…" = Server
const CLONE_KEY = "khmer_tts_studio_clone_voice";
const VOICES_DB = "khmer_tts_studio_voices";
const VOICES_STORE = "profiles";
const MIN_REF_SEC = 5;
const MAX_REF_SEC = 15;
const REF_SAMPLE_RATE = 24000; // 15s mono ≈ 720KB
const MAX_REF_FILE_BYTES = 15 * 1024 * 1024;

let profiles = []; // { id, name, promptText, duration, createdAt, blob }
let serverVoices = [];
let profileUrls = [];
let pendingClone = null; // { blob, duration }
let cloneLoadId = 0;
let previewWs = null;
let selectedCloneVoice = "";
try { selectedCloneVoice = localStorage.getItem(CLONE_KEY) || ""; } catch (_) {}

let voicesDbPromise = null;
function openVoicesDb() {
  voicesDbPromise ||= new Promise((resolve, reject) => {
    const req = indexedDB.open(VOICES_DB, 1);
    req.onupgradeneeded = () =>
      req.result.createObjectStore(VOICES_STORE, { keyPath: "id", autoIncrement: true });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => {
      voicesDbPromise = null;
      reject(req.error);
    };
  });
  return voicesDbPromise;
}

// ដំណើរការសំណើមួយលើ store → ត្រឡប់លទ្ធផលក្រោយ transaction ចប់
async function voicesTx(mode, action) {
  const db = await openVoicesDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(VOICES_STORE, mode);
    const req = action(tx.objectStore(VOICES_STORE));
    tx.oncomplete = () => resolve(req.result);
    tx.onabort = tx.onerror = () => reject(tx.error);
  });
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

function selectCloneVoice(value) {
  selectedCloneVoice = value;
  try { localStorage.setItem(CLONE_KEY, value); } catch (_) {}
  renderVoiceOptions();
}

function updateCloneHint() {
  $("cloneEngineHint").classList.toggle("hidden", engineSelect.value === "voxcpm" || !cloneVoiceSelect.value);
}

function useVoxEngine() {
  if (engineSelect.value === "voxcpm") return;
  engineSelect.value = "voxcpm";
  engineSelect.dispatchEvent(new Event("change"));
}

function renderVoiceOptions() {
  cloneVoiceSelect.replaceChildren(new Option(tr("defaultVoice"), ""));
  const addGroup = (label, items) => {
    if (!items.length) return;
    const group = document.createElement("optgroup");
    group.label = label;
    items.forEach(([value, name]) => group.appendChild(new Option(`🎙️ ${name}`, value)));
    cloneVoiceSelect.appendChild(group);
  };
  addGroup(tr("localVoices"), profiles.map((p) => [`${LOCAL_PREFIX}${p.id}`, p.name]));
  addGroup(tr("serverVoices"), serverVoices.map((v) => [v.voice_id, v.name]));
  cloneVoiceSelect.value = selectedCloneVoice;
  if (cloneVoiceSelect.selectedIndex < 0) cloneVoiceSelect.value = "";
  deleteCloneBtn.classList.toggle("hidden", !cloneVoiceSelect.value);
  updateCloneHint();
}

// សំឡេងដែលបានផ្ទុកឡើង Server ពីមុន នៅតែប្រើបាន
async function loadSavedClonedVoices() {
  try {
    const res = await fetch(`${API_BASE}/api/voices?uid=${encodeURIComponent(currentUid)}`);
    if (!res.ok) return;
    serverVoices = (await res.json()).voices || [];
    renderVoiceOptions();
  } catch (_) {}
}

async function loadVoiceProfiles() {
  try {
    profiles = (await voicesTx("readonly", (store) => store.getAll())).reverse();
  } catch (err) {
    console.warn("Could not load voice profiles:", err);
    cloneStatusText.textContent = "Browser នេះមិនអនុញ្ញាតឱ្យរក្សាទុកសំឡេងទេ។";
  }
  renderVoiceOptions();
  renderProfileList();
}

function renderProfileList() {
  profileUrls.forEach((u) => URL.revokeObjectURL(u));
  profileUrls = [];
  const items = profiles.map((profile) => {
    const li = document.createElement("li");
    li.className = "profile-item";
    const name = document.createElement("span");
    name.className = "dict-rule";
    name.textContent = `${profile.name} · ${profile.duration.toFixed(1)}s`;
    const use = document.createElement("button");
    use.type = "button";
    use.className = "btn";
    use.textContent = tr("use");
    use.addEventListener("click", () => {
      useVoxEngine();
      selectCloneVoice(`${LOCAL_PREFIX}${profile.id}`);
      setView("tts");
    });
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "link-btn danger";
    remove.textContent = tr("delete");
    remove.addEventListener("click", () => deleteProfile(profile));
    const audio = document.createElement("audio");
    audio.controls = true;
    audio.preload = "metadata";
    const url = URL.createObjectURL(profile.blob);
    profileUrls.push(url);
    audio.src = url;
    li.append(name, use, remove, audio);
    return li;
  });
  if (!items.length) {
    const empty = document.createElement("li");
    empty.className = "hint";
    empty.textContent = tr("noProfiles");
    items.push(empty);
  }
  $("profileList").replaceChildren(...items);
}

async function deleteProfile(profile) {
  if (!confirm(tr("confirmDeleteVoice", { name: profile.name }))) return;
  try {
    await voicesTx("readwrite", (store) => store.delete(profile.id));
    if (selectedCloneVoice === `${LOCAL_PREFIX}${profile.id}`) selectCloneVoice("");
    await loadVoiceProfiles();
    cloneStatusText.textContent = "បានលុបសំឡេងគំរូរួចរាល់។";
  } catch (err) {
    cloneStatusText.textContent = `❌ លុបមិនបាន៖ ${err.message}`;
  }
}

cloneVoiceSelect.addEventListener("change", () => {
  if (cloneVoiceSelect.value) useVoxEngine();
  selectCloneVoice(cloneVoiceSelect.value);
});
engineSelect.addEventListener("change", () => {
  if (engineSelect.value === "voxcpm") loadSavedClonedVoices();
});

deleteCloneBtn.addEventListener("click", async () => {
  const value = cloneVoiceSelect.value;
  if (!value) return;
  if (value.startsWith(LOCAL_PREFIX)) {
    const profile = profiles.find((p) => `${LOCAL_PREFIX}${p.id}` === value);
    if (profile) await deleteProfile(profile);
    return;
  }
  if (!confirm(tr("confirmDeleteVoice", { name: cloneVoiceSelect.selectedOptions[0].text }))) return;
  try {
    const res = await fetch(`${API_BASE}/api/voices/${value}`, { method: "DELETE" });
    if (!res.ok) throw new Error(await readErrorMessage(res));
    serverVoices = serverVoices.filter((v) => v.voice_id !== value);
    selectCloneVoice("");
  } catch (err) {
    cloneStatusText.textContent = `❌ ${err.message}`;
  }
});

// ===== សំឡេងគំរូថ្មី (ពីការថត ឬឯកសារ) → WAV mono កាត់ត្រឹម ១៥ វិនាទី =====
function resetCloneForm() {
  cloneLoadId++;
  pendingClone = null;
  clonePreviewAudio.pause();
  cloneFileInput.value = "";
  cloneNameInput.value = "";
  clonePromptTextInput.value = "";
  $("cloneDropText").textContent = tr("dropText");
  cloneFields.classList.add("hidden");
}

async function setCloneSource(blob, label, defaultName) {
  const loadId = ++cloneLoadId;
  pendingClone = null;
  cloneFields.classList.add("hidden");
  cloneStatusText.textContent = "កំពុងអានសំឡេង…";
  try {
    const source = await getAudioCtx().decodeAudioData(await blob.arrayBuffer());
    const duration = Math.min(source.duration, MAX_REF_SEC);
    if (duration < 1) throw new Error("too short");
    const offline = new OfflineAudioContext(1, Math.floor(duration * REF_SAMPLE_RATE), REF_SAMPLE_RATE);
    const node = offline.createBufferSource();
    node.buffer = source;
    node.connect(offline.destination);
    node.start();
    const rendered = await offline.startRendering();
    if (loadId !== cloneLoadId) return; // មានឯកសារថ្មីជំនួសហើយ

    pendingClone = { blob: encodeWav(rendered), duration };
    cloneFields.classList.remove("hidden");
    $("cloneDropText").textContent = label || tr("dropText");
    if (clonePreviewAudio.src) URL.revokeObjectURL(clonePreviewAudio.src);
    const url = URL.createObjectURL(pendingClone.blob);
    clonePreviewAudio.src = url;
    previewWs ??= createWaveform($("cloneWave"), clonePreviewAudio);
    previewWs?.load(url, [rendered.getChannelData(0)], duration)
      .catch((err) => console.warn("Waveform load failed:", err));
    if (!cloneNameInput.value.trim()) cloneNameInput.value = defaultName.slice(0, 60);
    cloneStatusText.textContent =
      duration < MIN_REF_SEC ? `⚠️ ខ្លីពេក (${duration.toFixed(1)} វិនាទី) — ណែនាំ ៥–១៥ វិនាទី`
      : source.duration > MAX_REF_SEC ? `⚠️ បានកាត់យកតែ ${MAX_REF_SEC} វិនាទីដំបូង`
      : `✅ រយៈពេល ${duration.toFixed(1)} វិនាទី`;
  } catch (err) {
    if (loadId !== cloneLoadId) return;
    console.warn("Could not read reference audio:", err);
    cloneStatusText.textContent = "❌ មិនអាចអានសំឡេងនេះបានទេ (សូមប្រើ WAV ឬ MP3 យ៉ាងតិច ១ វិនាទី)។";
  }
}

function setCloneFile(file) {
  if (!file) return;
  if (!file.type.startsWith("audio/") && !/\.(m4a|mp3|wav|ogg|webm)$/i.test(file.name)) {
    cloneStatusText.textContent = "សូមជ្រើសឯកសារសំឡេង (.wav, .mp3)។";
    return;
  }
  if (file.size > MAX_REF_FILE_BYTES) {
    cloneStatusText.textContent = "ឯកសារសំឡេងធំពេក (អតិបរមា 15MB)។";
    return;
  }
  cloneNameInput.value = "";
  setCloneSource(file, file.name, file.name.replace(/\.[^/.]+$/, ""));
}

cloneDrop.addEventListener("click", () => cloneFileInput.click());
cloneDrop.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); cloneFileInput.click(); }
});
cloneFileInput.addEventListener("change", () => {
  setCloneFile(cloneFileInput.files?.[0]);
  cloneFileInput.value = ""; // អនុញ្ញាតឱ្យជ្រើសឯកសារដដែលម្តងទៀត
});
["dragenter", "dragover"].forEach((ev) =>
  cloneDrop.addEventListener(ev, (e) => {
    e.preventDefault();
    cloneDrop.classList.add("border-accent");
  })
);
["dragleave", "drop"].forEach((ev) =>
  cloneDrop.addEventListener(ev, (e) => {
    e.preventDefault();
    cloneDrop.classList.remove("border-accent");
  })
);
cloneDrop.addEventListener("drop", (e) => setCloneFile(e.dataTransfer?.files?.[0]));

saveProfileBtn.addEventListener("click", async () => {
  if (!pendingClone) return;
  const name = cloneNameInput.value.trim() || "សំឡេងគំរូរបស់ខ្ញុំ";
  saveProfileBtn.disabled = true;
  try {
    const id = await voicesTx("readwrite", (store) =>
      store.add({
        name,
        promptText: clonePromptTextInput.value.trim(),
        duration: pendingClone.duration,
        createdAt: Date.now(),
        blob: pendingClone.blob,
      })
    );
    resetCloneForm();
    selectedCloneVoice = `${LOCAL_PREFIX}${id}`;
    try { localStorage.setItem(CLONE_KEY, selectedCloneVoice); } catch (_) {}
    await loadVoiceProfiles();
    cloneStatusText.textContent = `✅ រក្សាទុក «${name}» រួចរាល់ ហើយបានជ្រើសវាក្នុង «សំឡេងគំរូ»។`;
  } catch (err) {
    console.warn("Could not save voice profile:", err);
    cloneStatusText.textContent = "❌ មិនអាចរក្សាទុកក្នុង Browser បានទេ។";
  } finally {
    saveProfileBtn.disabled = false;
  }
});

// ===== ថតសំឡេងពីមីក្រូហ្វូន (MediaRecorder, ៥–១៥ វិនាទី) =====
let recording = null; // { recorder, stream, startedAt, timer, frame, source }

function renderRecordButton() {
  $("recordLabel").textContent = tr(recording ? "recordStop" : "recordStart");
  recordBtn.setAttribute("aria-pressed", String(Boolean(recording)));
}

function showRecordTime(seconds) {
  const el = $("recordTimer");
  el.textContent = `${seconds.toFixed(1)}s / ${MAX_REF_SEC}s`;
  el.classList.toggle("ok", seconds >= MIN_REF_SEC);
}

// រលកសំឡេងផ្ទាល់ពេលកំពុងថត
function drawMeter(rec, analyser) {
  const canvas = $("recordMeter");
  const g = canvas.getContext("2d");
  const data = new Uint8Array(analyser.fftSize);
  const color = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim();
  const draw = () => {
    analyser.getByteTimeDomainData(data);
    g.clearRect(0, 0, canvas.width, canvas.height);
    g.strokeStyle = color;
    g.lineWidth = 2;
    g.beginPath();
    data.forEach((v, i) => {
      const x = (i / (data.length - 1)) * canvas.width;
      const y = (v / 255) * canvas.height;
      if (i) g.lineTo(x, y);
      else g.moveTo(x, y);
    });
    g.stroke();
    rec.frame = requestAnimationFrame(draw);
  };
  draw();
}

async function startRecording() {
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    cloneStatusText.textContent = "Browser នេះមិនអាចថតសំឡេងបានទេ — សូមផ្ទុកឯកសារជំនួស។";
    return;
  }
  recordBtn.disabled = true;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const recorder = new MediaRecorder(stream);
    const parts = [];
    const rec = { recorder, stream, startedAt: 0, timer: null, frame: 0, source: null };
    recorder.ondataavailable = (e) => { if (e.data.size) parts.push(e.data); };
    recorder.onstop = () => finishRecording(rec, new Blob(parts, { type: recorder.mimeType }));

    const ctx = getAudioCtx();
    await ctx.resume();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    rec.source = ctx.createMediaStreamSource(stream);
    rec.source.connect(analyser);

    resetCloneForm();
    recorder.start();
    rec.startedAt = performance.now();
    recording = rec;
    showRecordTime(0);
    rec.timer = setInterval(() => {
      const elapsed = (performance.now() - rec.startedAt) / 1000;
      showRecordTime(Math.min(elapsed, MAX_REF_SEC));
      if (elapsed >= MAX_REF_SEC) stopRecording();
    }, 100);
    drawMeter(rec, analyser);
    cloneStatusText.textContent = "🔴 កំពុងថត… សូមនិយាយយ៉ាងតិច ៥ វិនាទី។";
  } catch (err) {
    console.warn("Recording failed:", err);
    stream?.getTracks().forEach((t) => t.stop());
    cloneStatusText.textContent =
      err.name === "NotAllowedError"
        ? "❌ សូមអនុញ្ញាតឱ្យ Browser ប្រើមីក្រូហ្វូន។"
        : "❌ មិនអាចប្រើមីក្រូហ្វូនបានទេ។";
  } finally {
    recordBtn.disabled = false;
    renderRecordButton();
  }
}

function stopRecording() {
  const rec = recording;
  if (!rec) return;
  recording = null;
  rec.duration = (performance.now() - rec.startedAt) / 1000;
  clearInterval(rec.timer);
  cancelAnimationFrame(rec.frame);
  rec.recorder.stop();
  renderRecordButton();
}

function finishRecording(rec, blob) {
  rec.source.disconnect();
  rec.stream.getTracks().forEach((t) => t.stop());
  if (rec.duration < MIN_REF_SEC) {
    cloneStatusText.textContent = `⚠️ ខ្លីពេក (${rec.duration.toFixed(1)} វិនាទី) — សូមថតយ៉ាងតិច ${MIN_REF_SEC} វិនាទី។`;
    return;
  }
  setCloneSource(blob, "", `សំឡេងថត ${new Date().toLocaleDateString()}`);
}

recordBtn.addEventListener("click", () => (recording ? stopRecording() : startRecording()));

// ===== Sidebar៖ ប្តូរទិដ្ឋភាព និងបើក/បិទលើទូរស័ព្ទ =====
const navButtons = document.querySelectorAll("button.nav-item[data-view]");

function setSidebarOpen(open) {
  document.body.classList.toggle("sidebar-open", open);
  $("menuBtn").setAttribute("aria-expanded", String(open));
}

function setView(view) {
  document.body.dataset.view = view;
  $("viewTitle").textContent = tr(`view.${view}`);
  if (view !== "clone") stopRecording();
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
    if (view === "clone") useVoxEngine();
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
const MAX_CONSECUTIVE_ERRORS = 2;
const BATCH_CONCURRENCY = 3; // ចំនួនកំណាត់ដែលបង្កើតក្នុងពេលតែមួយ

const playAll = { active: false, current: null }; // ស្តាប់តភ្ជាប់ — ម្តងមួយកំណាត់តាមលំដាប់
let chunks = []; // { el, textEl, audio, waveEl, ws, regenBtn, errorEl, status, blob, url }
let batchBusy = false; // កំពុងបង្កើតសំឡេង (Generate All ឬ Re-generate)
let stopRequested = false;
let preparing = false;
let exporting = false;

function updateBatchCharCount() {
  $("batchCharCount").textContent = tr("charCount", { n: batchInput.value.length.toLocaleString(), max: "20,000" });
}
batchInput.addEventListener("input", updateBatchCharCount);

function updateBatchControls() {
  const done = chunks.filter((c) => c.status === "ready").length;
  $("batchProgress").max = chunks.length || 1;
  $("batchProgress").value = done;
  $("batchProgressText").textContent = tr("batchProgress", { done, total: chunks.length });
  generateAllBtn.disabled = batchBusy || preparing || !chunks.length;
  generateAllBtn.classList.toggle("loading", batchBusy);
  prepareBtn.disabled = fastSplitBtn.disabled = batchBusy || preparing;
  zipBtn.disabled = !done;
  mergeBtn.disabled = srtBtn.disabled = batchBusy || exporting || !done;
  chunks.forEach((c) => (c.regenBtn.disabled = batchBusy || preparing));
  $("playAllBtn").disabled = !done && !playAll.active;
}

function setChunkStatus(chunk, status, error = "") {
  chunk.status = status;
  chunk.el.dataset.status = status;
  chunk.el.querySelector(".chunk-badge").textContent = tr(`chunk.${status}`);
  chunk.errorEl.textContent = error;
  chunk.errorEl.classList.toggle("hidden", !error);
  updateBatchControls();
}

function buildChunkCard(text, index, speaker = null) {
  const el = $("chunkTpl").content.firstElementChild.cloneNode(true);
  const chunk = {
    el,
    speaker,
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
  const speakerEl = el.querySelector(".chunk-speaker");
  speakerEl.textContent = speaker || "";
  speakerEl.classList.toggle("hidden", !speaker);
  applyI18n(el);
  chunk.textEl.value = text;
  // កែអត្ថបទ → សំឡេងចាស់លែងត្រូវគ្នា ត្រូវបង្កើតឡើងវិញ (នៅតែអាចស្តាប់បាន)
  chunk.textEl.addEventListener("input", () => {
    if (chunk.status !== "pending") setChunkStatus(chunk, "pending");
  });
  chunk.regenBtn.addEventListener("click", async () => {
    if (batchBusy) return;
    batchBusy = true;
    updateBatchControls();
    let result;
    try {
      result = await generateChunk(chunk, await currentVoiceSettings(), { fresh: true }); // Re-take: រំលង Cache, ប៉ះតែកំណាត់នេះ
    } catch (err) {
      result = { ok: false, error: err.message };
    }
    batchBusy = false;
    updateBatchControls();
    batchStatus.textContent = result.ok ? "" : `កំហុស៖ ${result.error}`;
    loadQuota(currentUid);
  });
  // លេងម្តងមួយ
  chunk.audio.addEventListener("play", () => {
    chunks.forEach((c) => { if (c !== chunk) c.audio.pause(); });
    if (playAll.active && playAll.current !== chunk) stopPlayAll(); // អ្នកប្រើចុចលេងកំណាត់ផ្សេងដោយខ្លួនឯង
  });
  chunk.audio.addEventListener("ended", () => { if (playAll.active && playAll.current === chunk) playNextInSequence(); });
  $("chunkList").appendChild(el);
  chunks.push(chunk);
  setChunkStatus(chunk, "pending");
}

function clearChunks() {
  stopPlayAll();
  chunks.forEach((c) => {
    c.audio.pause();
    c.ws?.destroy();
    if (c.url) URL.revokeObjectURL(c.url);
  });
  chunks = [];
  $("chunkList").replaceChildren();
}

// ===== Multi-Speaker Dialogue — [គ្រូ]: … / [Speaker A]: … =====
const SPEAKERS_KEY = "khmer_tts_studio_speakers_v1";
const SPEAKER_TAG = /^[ \t]*\[([^\[\]\n]{1,30})\][ \t]*[:：៖]/gm;
let speakerMap = loadSpeakerMap(); // { ឈ្មោះ: { voice: "default"|"female"|"male"|"narrator", style } }

function loadSpeakerMap() {
  try {
    const saved = JSON.parse(localStorage.getItem(SPEAKERS_KEY) || "{}");
    // prototype ទទេ — ឈ្មោះដូច __proto__ មិនអាចប៉ះ Object.prototype បាន
    return Object.assign(Object.create(null), saved && typeof saved === "object" && !Array.isArray(saved) ? saved : {});
  } catch (_) {
    return Object.create(null);
  }
}

function saveSpeakerMap() {
  try { localStorage.setItem(SPEAKERS_KEY, JSON.stringify(speakerMap)); } catch (_) {}
}

// ឈ្មោះអ្នកនិយាយតាមលំដាប់ដែលបង្ហាញ (ដូច Backend៖ មិនរាប់ [pause: …] និងស្លាកក្នុងរូបមន្ត)
function detectSpeakers(text) {
  const math = [...text.matchAll(new RegExp(MATH_SPAN.source, "g"))].map((m) => [m.index, m.index + m[0].length]);
  const names = [];
  for (const m of text.matchAll(SPEAKER_TAG)) {
    const name = m[1].split(/\s+/).filter(Boolean).join(" ");
    const start = m.index + m[0].indexOf("[");
    if (!name || /^pause\b/i.test(name) || math.some(([a, b]) => start > a && start < b)) continue;
    if (!names.includes(name)) names.push(name);
  }
  return names;
}

function updateSpeakerCount() {
  $("speakerCount").textContent = detectSpeakers(batchInput.value).length;
}
batchInput.addEventListener("input", updateSpeakerCount);

// ការកំណត់សំឡេងរបស់តួអង្គ ជំនួសការកំណត់ទូទៅ
function applySpeaker(settings, name) {
  const cfg = name && speakerMap[name];
  if (!cfg) return settings;
  const out = { ...settings };
  if (cfg.voice && cfg.voice !== "default") {
    const narrator = cfg.voice === "narrator";
    out.voice = narrator ? "male" : cfg.voice;
    out.voice_style = narrator ? "narrator" : null;
  }
  if (cfg.style && settings.engine === "gemini") out.style_prompt = cfg.style;
  return out;
}

function renderSpeakerList() {
  const names = detectSpeakers(batchInput.value);
  $("speakerEmpty").classList.toggle("hidden", names.length > 0);
  const rows = names.map((name) => {
    const cfg = (speakerMap[name] ??= { voice: "default", style: "" });
    const row = document.createElement("div");
    row.className = "card speaker-item stack";
    const title = document.createElement("strong");
    title.textContent = name;
    const voice = document.createElement("select");
    voice.className = "field";
    voice.setAttribute("aria-label", `${tr("voice")} — ${name}`);
    const options = [["default", tr("speakerDefault")], ...[...voiceSelect.options].map((o) => [o.value, o.textContent])];
    options.forEach(([value, label]) => voice.add(new Option(label, value)));
    voice.value = options.some(([v]) => v === cfg.voice) ? cfg.voice : "default";
    voice.addEventListener("change", () => { cfg.voice = voice.value; saveSpeakerMap(); });
    const style = document.createElement("input");
    style.type = "text";
    style.className = "field";
    style.maxLength = 200;
    style.placeholder = tr("speakerStylePlaceholder");
    style.setAttribute("aria-label", `${tr("stylePrompt")} — ${name}`);
    style.value = cfg.style || "";
    style.addEventListener("input", () => { cfg.style = style.value.trim(); saveSpeakerMap(); });
    row.append(title, voice, style);
    return row;
  });
  $("speakerList").replaceChildren(...rows);
}

function closeSpeakers() { $("speakerDrawer").classList.add("hidden"); }
$("speakersBtn").addEventListener("click", () => {
  renderSpeakerList();
  $("speakerDrawer").classList.remove("hidden");
  $("speakerClose").focus();
});
$("speakerClose").addEventListener("click", closeSpeakers);
$("speakerDrawer").addEventListener("click", (e) => { if (e.target === $("speakerDrawer")) closeSpeakers(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSpeakers(); });
updateSpeakerCount();

// ===== Studio Mastering + BGM Mixer =====
const MASTER_KEY = "khmer_tts_studio_mastering_v1";
const MAX_BGM_BYTES = 15 * 1024 * 1024;
const trimToggle = $("trimToggle");
const loudToggle = $("loudToggle");
const bgmFileInput = $("bgmFile");
const bgmVolume = $("bgmVolume");
let bgmFile = null; // File — មិនរក្សាទុកក្នុង Browser (ជ្រើសម្តងទៀតពេលបើកថ្មី)

function saveMastering() {
  try {
    localStorage.setItem(MASTER_KEY, JSON.stringify({ trim: trimToggle.checked, loud: loudToggle.checked, volume: Number(bgmVolume.value) }));
  } catch (_) {}
}
try {
  const saved = JSON.parse(localStorage.getItem(MASTER_KEY) || "{}");
  trimToggle.checked = saved.trim === true;
  loudToggle.checked = saved.loud === true;
  if (Number.isFinite(saved.volume)) bgmVolume.value = Math.min(100, Math.max(0, saved.volume));
} catch (_) {}
function syncBgmVolume() { $("bgmVolumeValue").textContent = `${bgmVolume.value}%`; }
[trimToggle, loudToggle, bgmVolume].forEach((el) => el.addEventListener("input", () => { syncBgmVolume(); saveMastering(); }));
syncBgmVolume();

function setBgm(file) {
  bgmFile = file;
  $("bgmClear").classList.toggle("hidden", !file);
  $("bgmVolumeGroup").classList.toggle("hidden", !file);
  $("bgmStatus").textContent = file ? `🎵 ${file.name} (${(file.size / 1048576).toFixed(1)} MB)` : "";
  if (!file) bgmFileInput.value = "";
}
setBgm(null);
bgmFileInput.addEventListener("change", () => {
  const file = bgmFileInput.files[0];
  if (!file) return setBgm(null);
  if (!/\.(mp3|wav)$/i.test(file.name)) {
    setBgm(null);
    $("bgmStatus").textContent = "សូមជ្រើសឯកសារ MP3 ឬ WAV ប៉ុណ្ណោះ។";
  } else if (file.size > MAX_BGM_BYTES) {
    setBgm(null);
    $("bgmStatus").textContent = "ឯកសារធំពេក (អតិបរមា 15MB)។";
  } else {
    setBgm(file);
  }
});
$("bgmClear").addEventListener("click", () => setBgm(null));

function masteringFlags() {
  return { trim_silence: trimToggle.checked, normalize_loudness: loudToggle.checked };
}
function addMasteringToForm(form) {
  if (loudToggle.checked) form.append("normalize_loudness", "true");
  if (bgmFile) {
    form.append("bgm", bgmFile, bgmFile.name);
    form.append("bgm_volume", String(bgmVolume.value));
  }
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
    data.chunks.forEach((chunkText, i) => buildChunkCard(chunkText, i, data.speakers?.[i] ?? null));
    $("chunkSection").classList.remove("hidden");
    const labels = { gemini: "Gemini AI", fast: "Fast Split", fallback: "Fallback", dialogue: "Dialogue" };
    $("batchModeLabel").textContent = labels[data.mode] || data.mode;
    const unassigned = (data.speaker_names || []).filter((n) => !speakerMap[n] || speakerMap[n].voice === "default");
    prepareStatus.textContent =
      data.mode === "dialogue"
        ? `✅ បានកាត់ជា ${data.chunks.length} កំណាត់ ពី ${data.speaker_names.length} អ្នកនិយាយ` +
          (unassigned.length ? ` — ⚠️ មិនទាន់កំណត់សំឡេងសម្រាប់៖ ${unassigned.join(", ")} (ចុច «អ្នកនិយាយ»)។` : "។")
        : data.mode === "gemini"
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
async function generateChunk(chunk, baseSettings, { fresh = false } = {}) {
  const settings = applySpeaker(baseSettings, chunk.speaker); // សំឡេងរបស់តួអង្គ (បើបានកំណត់)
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
      headers: await authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ text, ...settings, ...masteringFlags(), ...(fresh ? { fresh: true } : {}) }),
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
  let settings;
  try {
    settings = await currentVoiceSettings();
  } catch (err) {
    batchBusy = false;
    stopBatchBtn.disabled = true;
    updateBatchControls();
    batchStatus.textContent = `កំហុស៖ ${err.message}`;
    return;
  }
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

// ទាញយកទាំងអស់ (.zip)៖ Server បង្កើត chunks/NN.mp3 + full_voiceover.mp3 + subtitles.srt + manifest.json
// (មិនបង្កើតសំឡេងម្តងទៀត គ្មានកាត់កូតា) — បើ Server មិនអាចធ្វើបាន ប្រើ JSZip ក្នុង Browser ជំនួស
async function clientSideZip() {
  if (!window.JSZip) throw new Error("មិនអាចផ្ទុក JSZip បានទេ — សូមពិនិត្យអ៊ីនធឺណិត រួច Refresh។");
  const zip = new JSZip();
  const width = Math.max(2, String(chunks.length).length);
  let count = 0;
  // លេខឯកសារត្រូវនឹងលេខកាត (កំណាត់មិនទាន់រួច ត្រូវរំលង)
  chunks.forEach((c, i) => {
    if (c.status !== "ready") return;
    zip.file(`chunk_${String(i + 1).padStart(width, "0")}.mp3`, c.blob);
    count++;
  });
  triggerDownload(await zip.generateAsync({ type: "blob" }), "khmer_tts_batch.zip");
  return count;
}

zipBtn.addEventListener("click", async () => {
  const ready = chunks.filter((c) => c.status === "ready");
  if (!ready.length || exporting) return;
  const form = new FormData();
  ready.forEach((c, i) => form.append("files", c.blob, `chunk_${i + 1}.mp3`));
  form.append("texts", JSON.stringify(ready.map((c) => c.spokenText)));
  addMasteringToForm(form);
  if (localSync.enabled) await refreshLocalSync(); // Server ជាអ្នកសម្រេច (ADMIN_MODE លើម៉ាស៊ីនផ្ទាល់)
  const syncLocal = localSync.available && localSync.enabled;
  if (syncLocal) {
    form.append("sync_to_local", "true");
    form.append("local_dir", localSync.dir);
  }

  exporting = true;
  updateBatchControls();
  batchStatus.textContent = bgmFile ? "កំពុងរៀបចំ .zip និងលាយ BGM…" : "កំពុងរៀបចំ .zip…";
  try {
    const res = await fetch(`${API_BASE}/api/tts/batch/zip`, {
      method: "POST", headers: await authHeaders(), body: form,
    });
    if (!res.ok) throw new Error(await readErrorMessage(res));
    triggerDownload(await res.blob(), "khmer_tts_pack.zip");
    const missing = chunks.length - ready.length;
    const saved = res.headers.get("X-Saved-To");
    batchStatus.textContent = `បានទាញយក .zip (${ready.length} / ${chunks.length} កំណាត់)` +
      (missing ? ` — ⚠️ ខ្វះ ${missing} កំណាត់ដែលមិនទាន់មានសំឡេង។` : "។") +
      (saved ? ` 📁 ${tr("savedTo", { path: decodeURIComponent(saved) })}` : "");
  } catch (err) {
    try {
      const count = await clientSideZip();
      batchStatus.textContent = `Server រៀបចំ .zip មិនបាន (${err.message}) — បានទាញយកតែ MP3 ${count} / ${chunks.length} កំណាត់។`;
    } catch (fallbackErr) {
      batchStatus.textContent = `កំហុស៖ ${fallbackErr.message}`;
    }
  } finally {
    exporting = false;
    updateBatchControls();
  }
});

// MP3 បញ្ចូលគ្នា ឬចំណងជើងរង .srt — Backend គណនាពេលវេលាពីសំឡេងដដែល ដូច្នេះត្រូវគ្នាជានិច្ច
async function exportMerged(output) {
  const ready = chunks.filter((c) => c.status === "ready");
  if (!ready.length || exporting) return;
  const form = new FormData();
  ready.forEach((c, i) => form.append("files", c.blob, `chunk_${i + 1}.mp3`));
  form.append("texts", JSON.stringify(ready.map((c) => c.spokenText)));
  form.append("output", output);
  if (output === "mp3") addMasteringToForm(form);

  exporting = true;
  updateBatchControls();
  batchStatus.textContent =
    output === "mp3" ? (bgmFile ? "កំពុងបញ្ចូលសំឡេង និងលាយ BGM…" : "កំពុងបញ្ចូលសំឡេង…") : "កំពុងបង្កើតចំណងជើងរង…";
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
  $("dictSave").textContent = tr("add");
  $("dictCancel").classList.add("hidden");
}

function renderRules() {
  $("dictCount").textContent = activeRules().length;
  const items = rules.map((rule) => {
    const li = document.createElement("li");
    const toggle = document.createElement("input");
    toggle.type = "checkbox";
    toggle.checked = rule.enabled !== false;
    toggle.setAttribute("aria-label", tr("enableRule", { name: rule.find }));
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
    edit.textContent = tr("edit");
    edit.addEventListener("click", () => {
      editingRule = rule;
      $("dictFind").value = rule.find;
      $("dictReplace").value = rule.replace;
      $("dictSave").textContent = tr("save");
      $("dictCancel").classList.remove("hidden");
      $("dictFind").focus();
    });
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "link-btn danger";
    remove.textContent = tr("delete");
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

// ===== ប្តូរភាសា =====
function setLanguage(next) {
  lang = next === "en" ? "en" : "km";
  try { localStorage.setItem(LANG_KEY, lang); } catch (_) {}
  document.documentElement.lang = lang;
  applyI18n();
  document.querySelectorAll(".lang-btn").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.lang === lang))
  );
  // អត្ថបទដែល JavaScript បង្កើត ត្រូវគូរឡើងវិញ
  $("viewTitle").textContent = tr(`view.${document.body.dataset.view}`);
  renderServerBadge(serverState);
  setTargetSlot(targetSlot);
  updateEditorStats();
  updateBatchCharCount();
  updateBatchControls();
  chunks.forEach((c) => (c.el.querySelector(".chunk-badge").textContent = tr(`chunk.${c.status}`)));
  renderRules();
  if (!$("speakerDrawer").classList.contains("hidden")) renderSpeakerList();
  $("dictSave").textContent = tr(editingRule ? "save" : "add");
  renderVoiceOptions();
  renderProfileList();
  renderRecordButton();
  setPlayAllUI();
  if (!$("projectsModal").classList.contains("hidden")) renderProjects();
  if (!$("paletteModal").classList.contains("hidden")) renderPalette();
  if (!pendingClone) $("cloneDropText").textContent = tr("dropText");
}
document.querySelectorAll(".lang-btn").forEach((b) =>
  b.addEventListener("click", () => setLanguage(b.dataset.lang))
);

// ===== Step 1.7: Play All · Shortcuts · Command Palette · Projects Vault · Local Folder Sync =====

// ---------- ស្តាប់តភ្ជាប់ទាំងអស់ (Play All) ----------
function setPlayAllUI() {
  const btn = $("playAllBtn");
  btn.textContent = tr(playAll.active ? "stopPlayAll" : "playAll");
  btn.setAttribute("aria-pressed", String(playAll.active));
  btn.classList.toggle("btn-accent", playAll.active);
}

function highlightChunk(chunk) {
  chunks.forEach((c) => c.el.classList.toggle("chunk-playing", c === chunk));
}

function playChunkInSequence(chunk) {
  playAll.current = chunk;
  highlightChunk(chunk);
  chunk.el.scrollIntoView({ behavior: "smooth", block: "center" });
  chunk.audio.currentTime = 0;
  chunk.audio.play().catch(() => stopPlayAll());
}

function playNextInSequence() {
  const from = chunks.indexOf(playAll.current);
  const next = from < 0 ? null : chunks.slice(from + 1).find((c) => c.status === "ready" && c.url);
  if (next) playChunkInSequence(next);
  else {
    stopPlayAll();
    batchStatus.textContent = "✅ " + tr("playAllDone");
  }
}

function stopPlayAll() {
  if (!playAll.active) return;
  playAll.active = false;
  if (playAll.current && !playAll.current.audio.paused) playAll.current.audio.pause();
  playAll.current = null;
  highlightChunk(null);
  setPlayAllUI();
  updateBatchControls();
}

function startPlayAll() {
  const first = chunks.find((c) => c.status === "ready" && c.url);
  if (!first) return;
  chunks.forEach((c) => c.audio.pause());
  playAll.active = true;
  setPlayAllUI();
  playChunkInSequence(first);
}

$("playAllBtn").addEventListener("click", () => (playAll.active ? stopPlayAll() : startPlayAll()));
setPlayAllUI();

// ---------- ក្តារចុចកាត់ (Space · Ctrl/⌘+Enter · Ctrl/⌘+Shift+S · Ctrl/⌘+K) ----------
let lastAudio = null; // សំឡេងចុងក្រោយដែលបានលេង (សម្រាប់ Space បន្ត)
document.addEventListener("play", (e) => { if (e.target instanceof HTMLMediaElement) lastAudio = e.target; }, true);

const overlayOpen = () => !!document.querySelector(".modal:not(.hidden), .drawer:not(.hidden)");
const isInteractiveTarget = (t) =>
  !!t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT|BUTTON|A|SUMMARY|AUDIO)$/.test(t.tagName) || !!t.closest?.('[role="button"],[role="radio"],[role="switch"],[role="combobox"]'));

function toggleActiveAudio() {
  const playing = [...document.querySelectorAll("audio")].find((a) => !a.paused && !a.ended);
  if (playing) return void playing.pause();
  if (lastAudio?.isConnected && lastAudio.src) return void lastAudio.play().catch(() => {});
  if (document.body.dataset.view === "batch") return startPlayAll();
  const take = slots[targetSlot];
  if (take?.blob) take.audio.play().catch(() => {});
}

function runGenerate() {
  const btn = document.body.dataset.view === "batch" ? generateAllBtn : generateBtn;
  if (!btn.disabled) btn.click();
}

function runFastSplit() {
  if (document.body.dataset.view !== "batch") setView("batch");
  if (!fastSplitBtn.disabled) fastSplitBtn.click();
}

document.addEventListener("keydown", (e) => {
  if (e.isComposing) return; // IME ខ្មែរ
  const mod = e.metaKey || e.ctrlKey;
  const key = e.key.toLowerCase();
  if (mod && key === "k" && !e.shiftKey && !e.altKey) {
    e.preventDefault();
    return $("paletteModal").classList.contains("hidden") ? openPalette() : closePalette();
  }
  if (!$("paletteModal").classList.contains("hidden")) return; // Palette គ្រប់គ្រងក្តារចុចខ្លួនឯង
  if (mod && e.key === "Enter") {
    e.preventDefault();
    if (!overlayOpen()) runGenerate();
  } else if (mod && e.shiftKey && key === "s") {
    e.preventDefault(); // កុំឱ្យ Browser រក្សាទុកទំព័រ
    if (!overlayOpen()) runFastSplit();
  } else if ((e.key === " " || e.code === "Space") && !mod && !e.altKey && !e.shiftKey) {
    if (isInteractiveTarget(e.target) || overlayOpen()) return;
    e.preventDefault();
    toggleActiveAudio();
  }
});

// ---------- គម្រោងរបស់ខ្ញុំ (Projects Vault — IndexedDB) ----------
const PROJECTS_DB = "khmer_tts_studio_projects";
const PROJECTS_STORE = "projects";
let projectsDbPromise = null;
let currentProjectId = null;
let projectCache = [];

function openProjectsDb() {
  projectsDbPromise ||= new Promise((resolve, reject) => {
    if (!window.indexedDB) return reject(new Error(tr("projectDbError")));
    const req = indexedDB.open(PROJECTS_DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(PROJECTS_STORE, { keyPath: "id", autoIncrement: true });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => { projectsDbPromise = null; reject(req.error); };
  });
  return projectsDbPromise;
}

async function projectsTx(mode, action) {
  const db = await openProjectsDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(PROJECTS_STORE, mode);
    let result;
    Promise.resolve(action(tx.objectStore(PROJECTS_STORE))).then((r) => (result = r), reject);
    tx.oncomplete = () => resolve(result);
    tx.onabort = tx.onerror = () => reject(tx.error);
  });
}
const idbRequest = (req) => new Promise((resolve, reject) => { req.onsuccess = () => resolve(req.result); req.onerror = () => reject(req.error); });

const listProjects = async () => (await projectsTx("readonly", (st) => idbRequest(st.getAll()))).sort((a, b) => b.updatedAt - a.updatedAt);
const getProject = (id) => projectsTx("readonly", (st) => idbRequest(st.get(id)));
const putProject = (record) => projectsTx("readwrite", (st) => idbRequest(st.put(record)));
const deleteProject = (id) => projectsTx("readwrite", (st) => idbRequest(st.delete(id)));

// រូបថតស្គ្រីប + អ្នកនិយាយ + ការកំណត់ (មិនរួមបញ្ចូលសំឡេង — បង្កើតឡើងវិញបាន)
function snapshotProject() {
  return JSON.parse(JSON.stringify({
    ttsText: textInput.value,
    batchText: batchInput.value,
    chunks: chunks.map((c) => ({ text: c.textEl.value, speaker: c.speaker })),
    speakerMap,
    settings: {
      voice: voiceSelect.value, speed: rateRange.value, pitch: pitchRange.value, cfg: cfgRange.value,
      studio: studioToggle.checked, engine: engineSelect.value, style: stylePromptInput.value,
    },
    mastering: { trim: trimToggle.checked, loud: loudToggle.checked, volume: Number(bgmVolume.value) },
  }));
}

function setControl(el, value, eventName) {
  if (value === undefined || value === null) return;
  if (el.tagName === "SELECT" && ![...el.options].some((o) => o.value === String(value))) return;
  el.value = value;
  el.dispatchEvent(new Event(eventName, { bubbles: true }));
}

function applyProject(project) {
  const d = project.data || {};
  const s = d.settings || {};
  setControl(engineSelect, s.engine, "change");
  setControl(voiceSelect, s.voice, "change");
  setControl(rateRange, s.speed, "input");
  setControl(pitchRange, s.pitch, "input");
  setControl(cfgRange, s.cfg, "input");
  if (typeof s.studio === "boolean") { studioToggle.checked = s.studio; studioToggle.dispatchEvent(new Event("change", { bubbles: true })); }
  setControl(stylePromptInput, s.style ?? "", "input");
  const m = d.mastering || {};
  if (typeof m.trim === "boolean") trimToggle.checked = m.trim;
  if (typeof m.loud === "boolean") loudToggle.checked = m.loud;
  if (Number.isFinite(m.volume)) bgmVolume.value = Math.min(100, Math.max(0, m.volume));
  bgmVolume.dispatchEvent(new Event("input", { bubbles: true }));

  setText(String(d.ttsText ?? "").slice(0, MAX_CHARS));
  batchInput.value = String(d.batchText ?? "").slice(0, 20000);
  updateBatchCharCount();
  speakerMap = Object.assign(Object.create(null), d.speakerMap && typeof d.speakerMap === "object" ? d.speakerMap : {});
  saveSpeakerMap();
  updateSpeakerCount();

  clearChunks();
  const saved = Array.isArray(d.chunks) ? d.chunks : [];
  saved.forEach((c, i) => buildChunkCard(String(c.text ?? ""), i, c.speaker ?? null));
  $("chunkSection").classList.toggle("hidden", !saved.length);
  if (saved.length) $("batchModeLabel").textContent = tr("projects");
  batchStatus.textContent = "";
  prepareStatus.textContent = "";
  syncSliderLabels();
  setView(d.batchText?.trim() || saved.length ? "batch" : "tts");
  currentProjectId = project.id;
}

async function openProject(id) {
  const project = await getProject(id);
  if (!project) return;
  if (chunks.some((c) => c.blob) && !confirm(tr("projectConfirmLoad"))) return;
  applyProject(project);
  closeProjects();
  showToast(tr("projectLoaded", { name: project.name }), "info", 3500);
}

const fmtDate = (t) => new Date(t).toLocaleString(lang === "en" ? "en-GB" : "km-KH", { dateStyle: "medium", timeStyle: "short" });

function projectRow(p) {
  const li = document.createElement("li");
  li.className = "project-item";
  if (p.id === currentProjectId) li.dataset.current = "true";
  const info = document.createElement("div");
  info.className = "project-info";
  const name = document.createElement("strong");
  name.className = "project-name";
  name.textContent = p.name;
  const meta = document.createElement("span");
  meta.className = "hint";
  const d = p.data || {};
  meta.textContent = `${fmtDate(p.updatedAt)} · ${(d.batchText || d.ttsText || "").length.toLocaleString()} ${tr("chars")}` +
    (d.chunks?.length ? ` · ${d.chunks.length} ${tr("chunksUnit")}` : "");
  info.append(name, meta);

  const actions = document.createElement("div");
  actions.className = "project-actions";
  const mk = (label, cls, fn) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = cls;
    b.textContent = label;
    b.addEventListener("click", () => fn(b).catch((err) => setProjectMsg(err.message)));
    return b;
  };
  actions.append(
    mk(tr("projectOpen"), "btn btn-accent", () => openProject(p.id)),
    ...(p.id === currentProjectId ? [mk(tr("projectUpdate"), "btn", async () => {
      await putProject({ ...p, data: snapshotProject(), updatedAt: Date.now() });
      setProjectMsg(tr("projectSaved", { name: p.name }));
      await renderProjects();
    })] : []),
    mk(tr("projectRename"), "link-btn", async () => {
      const input = document.createElement("input");
      input.className = "field";
      input.maxLength = 80;
      input.value = p.name;
      input.setAttribute("aria-label", tr("projectRename"));
      name.replaceWith(input);
      input.focus();
      input.select();
      let done = false;
      const finish = async (commit) => {
        if (done) return;
        done = true;
        const next = input.value.trim();
        if (commit && next && next !== p.name) await putProject({ ...p, name: next, updatedAt: Date.now() });
        await renderProjects();
      };
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); finish(true); }
        else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(false); }
      });
      input.addEventListener("blur", () => finish(true));
    }),
    mk(tr("projectDuplicate"), "link-btn", async () => {
      const { id, ...rest } = p;
      await putProject({ ...rest, name: p.name + tr("projectCopySuffix"), createdAt: Date.now(), updatedAt: Date.now() });
      await renderProjects();
    }),
    mk(tr("delete"), "link-btn danger", async () => {
      if (!confirm(tr("projectConfirmDelete", { name: p.name }))) return;
      await deleteProject(p.id);
      if (currentProjectId === p.id) currentProjectId = null;
      await renderProjects();
    })
  );
  li.append(info, actions);
  return li;
}

function setProjectMsg(text) { $("projectMsg").textContent = text || ""; }

async function renderProjects() {
  try {
    projectCache = await listProjects();
  } catch (err) {
    projectCache = [];
    setProjectMsg(err.message || tr("projectDbError"));
  }
  const list = $("projectList");
  if (!projectCache.length) {
    const empty = document.createElement("li");
    empty.className = "hint";
    empty.textContent = tr("projectEmpty");
    return list.replaceChildren(empty);
  }
  list.replaceChildren(...projectCache.map(projectRow));
}

function openProjects() {
  setSidebarOpen(false);
  setProjectMsg("");
  $("projectName").value = "";
  $("projectsModal").classList.remove("hidden");
  renderProjects();
  $("projectName").focus();
}
function closeProjects() { $("projectsModal").classList.add("hidden"); }

$("projectsBtn").addEventListener("click", openProjects);
$("projectsClose").addEventListener("click", closeProjects);
$("projectsModal").addEventListener("click", (e) => { if (e.target === $("projectsModal")) closeProjects(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("projectsModal").classList.contains("hidden")) closeProjects(); });
$("projectForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const name = $("projectName").value.trim() || `${tr("projectUnnamed")} ${new Date().toLocaleDateString()}`;
    const now = Date.now();
    currentProjectId = await putProject({ name, createdAt: now, updatedAt: now, data: snapshotProject() });
    $("projectName").value = "";
    setProjectMsg(tr("projectSaved", { name }));
    await renderProjects();
  } catch (err) {
    setProjectMsg(err.message || tr("projectDbError"));
  }
});

// ---------- ស្វែងរករហ័ស (Ctrl/⌘ + K) ----------
const palette = { items: [], shown: [], index: 0 };

async function buildPaletteItems() {
  const items = [];
  [...voiceSelect.options].forEach((o) =>
    items.push({ kind: "paletteVoice", label: o.textContent.trim(), run: () => { setControl(voiceSelect, o.value, "change"); } }));
  [...cloneVoiceSelect.options].filter((o) => o.value).forEach((o) =>
    items.push({ kind: "paletteVoice", label: o.textContent.trim(), run: () => { selectCloneVoice(o.value); useVoxEngine(); } }));
  [...$("templateSelect").options].filter((o) => o.value).forEach((o) =>
    items.push({ kind: "paletteTemplate", label: tr(`tpl.${o.value}`), run: () => {
      setView("tts");
      $("templateSelect").value = o.value;
      $("templateSelect").dispatchEvent(new Event("change"));
    } }));
  try {
    (await listProjects()).forEach((p) =>
      items.push({ kind: "paletteProject", label: p.name, run: () => openProject(p.id) }));
  } catch (_) { /* គ្មាន IndexedDB — រំលងគម្រោង */ }
  return items;
}

function renderPalette() {
  const q = $("paletteInput").value.trim().toLowerCase();
  palette.shown = palette.items.filter((it) => !q || `${it.label} ${tr(it.kind)}`.toLowerCase().includes(q));
  palette.index = Math.min(palette.index, Math.max(0, palette.shown.length - 1));
  const rows = palette.shown.map((it, i) => {
    const li = document.createElement("li");
    li.id = `paletteItem${i}`;
    li.setAttribute("role", "option");
    li.setAttribute("aria-selected", String(i === palette.index));
    li.className = "palette-item";
    const label = document.createElement("span");
    label.textContent = it.label;
    const kind = document.createElement("span");
    kind.className = "soon-pill";
    kind.textContent = tr(it.kind);
    li.append(label, kind);
    li.addEventListener("mousemove", () => { if (palette.index !== i) { palette.index = i; markPaletteActive(); } });
    li.addEventListener("click", () => runPaletteItem(i));
    return li;
  });
  if (!rows.length) {
    const empty = document.createElement("li");
    empty.className = "hint palette-empty";
    empty.textContent = tr("paletteEmpty");
    rows.push(empty);
  }
  $("paletteList").replaceChildren(...rows);
  markPaletteActive();
}

function markPaletteActive() {
  [...$("paletteList").children].forEach((li, i) => li.setAttribute("aria-selected", String(i === palette.index)));
  const active = $("paletteList").children[palette.index];
  if (active?.id) {
    $("paletteInput").setAttribute("aria-activedescendant", active.id);
    active.scrollIntoView({ block: "nearest" });
  } else $("paletteInput").removeAttribute("aria-activedescendant");
}

async function openPalette() {
  if (overlayOpen()) document.querySelectorAll(".modal, .drawer").forEach((m) => m.classList.add("hidden"));
  setSidebarOpen(false);
  palette.index = 0;
  palette.items = [];
  $("paletteInput").value = "";
  $("paletteModal").classList.remove("hidden"); // បង្ហាញភ្លាម — Esc មិនឈ្នះការផ្ទុកធាតុទេ
  renderPalette();
  $("paletteInput").focus();
  const items = await buildPaletteItems();
  if ($("paletteModal").classList.contains("hidden")) return;
  palette.items = items;
  renderPalette();
}
function closePalette() { $("paletteModal").classList.add("hidden"); }

function runPaletteItem(i) {
  const item = palette.shown[i];
  if (!item) return;
  closePalette();
  item.run();
}

$("paletteInput").addEventListener("input", () => { palette.index = 0; renderPalette(); });
$("paletteInput").addEventListener("keydown", (e) => {
  if (e.isComposing) return;
  const n = palette.shown.length;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    if (n) palette.index = (palette.index + (e.key === "ArrowDown" ? 1 : n - 1)) % n;
    markPaletteActive();
  } else if (e.key === "Enter") {
    e.preventDefault();
    runPaletteItem(palette.index);
  } else if (e.key === "Escape") {
    e.preventDefault();
    closePalette();
  }
});
$("paletteModal").addEventListener("click", (e) => { if (e.target === $("paletteModal")) closePalette(); });

// ---------- Sync to Local Folder (Settings — ADMIN_MODE លើម៉ាស៊ីនផ្ទាល់ប៉ុណ្ណោះ) ----------
const LOCAL_SYNC_KEY = "khmer_tts_studio_local_sync_v1";
const DEFAULT_LOCAL_DIR = "~/Movies/KhmerTTS_Exports/";
const localSync = { available: false, enabled: false, dir: DEFAULT_LOCAL_DIR };
try {
  const saved = JSON.parse(localStorage.getItem(LOCAL_SYNC_KEY) || "{}");
  localSync.enabled = saved.enabled === true;
  if (typeof saved.dir === "string" && saved.dir.trim()) localSync.dir = saved.dir.trim();
} catch (_) {}

function saveLocalSync() {
  try { localStorage.setItem(LOCAL_SYNC_KEY, JSON.stringify({ enabled: localSync.enabled, dir: localSync.dir })); } catch (_) {}
}

async function refreshLocalSync() {
  localSync.available = false;
  if (IS_LOCAL) {
    try {
      const res = await fetch(`${API_BASE}/api/local-export`, { headers: await authHeaders() });
      if (res.ok) localSync.available = (await res.json()).available === true;
    } catch (_) { /* Server មិនទាន់ដំណើរការ */ }
  }
  $("localSyncSection").classList.toggle("hidden", !localSync.available);
  $("localSyncToggle").checked = localSync.enabled;
  $("localSyncDir").value = localSync.dir;
  $("localSyncDir").disabled = !localSync.enabled;
}

$("localSyncToggle").addEventListener("change", (e) => {
  localSync.enabled = e.target.checked;
  $("localSyncDir").disabled = !localSync.enabled;
  saveLocalSync();
});
$("localSyncDir").addEventListener("change", (e) => {
  localSync.dir = e.target.value.trim() || DEFAULT_LOCAL_DIR;
  e.target.value = localSync.dir;
  saveLocalSync();
});
