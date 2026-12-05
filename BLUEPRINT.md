# Khmer TTS Studio — Project Blueprint & Rules

## 1. Architecture Rules (ច្បាប់រចនាសម្ព័ន្ធ)
- **Decoupled Architecture:** បំបែក `frontend/` (Vanilla HTML, CSS, JS) និង `backend/` (Python FastAPI) ដាច់ពីគ្នា។ ហាមប្រើ React ឬ Framework ធ្ងន់ៗ។
- **Engine Adapter Pattern:** រាល់កូដទាក់ទងនឹង TTS Engine ត្រូវនៅក្នុង `backend/tts_engine.py` តែមួយគត់។ ថ្ងៃក្រោយប្តូរពី `edge-tts` ទៅ `Azure Speech API` ត្រូវកែតែឯកសារនេះមួយ។
- **In-Memory Audio:** បំប្លែង និងបញ្ជូនសំឡេងជា `bytes` ក្នុង RAM ផ្ទាល់ (មិនរក្សាទុកឯកសារ `.mp3` ចោលលើ Server ទេ លើកលែងតែពេលតេស្តលើ Local)។
- **Security First:** ហាមដាក់ API Key ក្នុង `frontend/`។ ត្រូវកំណត់ដែនអត្ថបទអតិបរមា (Max Characters) នៅ `backend/`។

## 2. Phase Gate Workflow (ច្បាប់ដំណាក់កាល — ចប់ 100% ទើបឆ្លង)
- [x] **Phase 1 (Current):** Core Engine (`text_processor.py`, `tts_engine.py`) តេស្តអត្ថបទខ្មែរខ្លី/វែង សំឡេងប្រុស/ស្រី និងល្បឿន ជោគជ័យ 100%។
- [x] **Phase 2:** Local Web App (`main.py` FastAPI + `frontend/` HTML/CSS/JS) ស្តាប់សាកល្បង និងទាញយក `.mp3` បានរលូន។
- [x] **Phase 3:** Online Beta (Frontend លើ GitHub Pages + Backend លើ Render/HF Spaces + Rate Limiting)។
- [ ] **Phase 4:** Commercial Upgrade (ប្តូរទៅ Azure Speech API + Firebase Auth/Firestore Credit System)។

## 3. Supported Voices (សំឡេងខ្មែរស្តង់ដារ)
- `male`   -> `km-KH-PisethNeural` (ប្រុស - ពិសិដ្ឋ)
- `female` -> `km-KH-SreymomNeural` (ស្រី - ស្រីមុំ)
- [x] បន្ថែមប៊ូតុងអត្ថបទគំរូ (គំរូមេរៀនគណិតវិទ្យា, គំរូស្វាគមន៍) និងប៊ូតុងសម្អាតក្នុង `frontend/`
- [x] បន្ថែមសារជូនដំណឹងពេល Server Render កំពុងដាស់ (~30–50 វិនាទី)
- [x] កែលម្អការបំប្លែងលេខខ្មែរ/អារ៉ាប់ ប្រភាគ និងនិមិត្តសញ្ញាគណិតវិទ្យាក្នុង `backend/text_processor.py` ព្រមទាំងភ្ជាប់ទៅ `backend/tts_engine.py`
- [x] បន្ថែមនិមិត្តសញ្ញាគណិតវិទ្យា និងមុខងារគណិតវិទ្យាពេញលេញ (√, π, ≤, ≥, Δ, ∫, ∑, lim, sin, cos, tan, log, ln ។ល។) ក្នុង `backend/text_processor.py`
