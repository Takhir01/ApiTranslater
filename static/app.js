/**
 * ElevenLabs Dubbing App — Client Logic
 */

// Global helper to open output folder in Windows Explorer
window.openOutputFolder = async function(sessionId) {
    try {
        const url = sessionId ? `/api/open-folder/${encodeURIComponent(sessionId)}` : `/api/open-folder`;
        await fetch(url, { method: "POST" });
    } catch (err) {
        console.error("Ошибка открытия папки outputs:", err);
    }
};

(function () {
    "use strict";

    // ─── State ──────────────────────────────────────────────────
    let languages = {};
    let selectedLangs = new Set();
    let uploadedFile = null;
    let apiKeyValid = false;
    let currentSessionId = null;
    let pollTimer = null;
    let activePreviewAudio = null;
    let activePreviewButton = null;

    // ─── DOM refs ───────────────────────────────────────────────
    const $ = (sel) => document.querySelector(sel);
    const $$ = (sel) => document.querySelectorAll(sel);

    const domApiKey = $("#api-key-input");
    const domBtnValidate = $("#btn-validate-key");
    const domToggleVis = $("#toggle-key-visibility");
    const domApiStatus = $("#api-status");
    const domApiInfo = $("#api-info");
    const domApiTier = $("#api-tier");
    const domApiChars = $("#api-chars");

    const domUploadZone = $("#upload-zone");
    const domFileInput = $("#file-input");
    const domFileInfo = $("#file-info");
    const domFileName = $("#file-name");
    const domFileSize = $("#file-size");
    const domBtnRemoveFile = $("#btn-remove-file");

    const domSourceLang = $("#source-lang");
    const domNumSpeakers = $("#num-speakers");

    const domLangsGrid = $("#langs-grid");
    const domSelectedCount = $("#selected-count");

    const domSummaryFile = $("#summary-file");
    const domSummaryLangs = $("#summary-langs");
    const domBtnLaunch = $("#btn-launch");

    const domStepFile = $("#step-file");
    const domStepLangs = $("#step-langs");
    const domStepLaunch = $("#step-launch");
    const domStepProgress = $("#step-progress");

    const domProgressBar = $("#progress-bar");
    const domProgressText = $("#progress-text");
    const domProgressGrid = $("#progress-grid");
    const domProgressSubtitle = $("#progress-subtitle");

    const domMaxWordsSlider = $("#max-words-per-sub");
    const domTTSMaxWordsSlider = $("#tts-max-words-per-sub");
    const domHybridMaxWordsSlider = $("#hybrid-max-words-per-sub");

    // ─── State & Init moved to end of IIFE after all const/let declarations ───

    function setupEventListeners() {
        // API Key
        domBtnValidate.addEventListener("click", validateApiKey);
        domApiKey.addEventListener("keydown", (e) => {
            if (e.key === "Enter") validateApiKey();
        });
        domToggleVis.addEventListener("click", () => {
            const isPassword = domApiKey.type === "password";
            domApiKey.type = isPassword ? "text" : "password";
            domToggleVis.textContent = isPassword ? "🙈" : "👁️";
        });

        // File upload
        domUploadZone.addEventListener("click", () => domFileInput.click());
        domFileInput.addEventListener("change", handleFileSelect);
        domUploadZone.addEventListener("dragover", (e) => {
            e.preventDefault();
            domUploadZone.classList.add("drag-over");
        });
        domUploadZone.addEventListener("dragleave", () => {
            domUploadZone.classList.remove("drag-over");
        });
        domUploadZone.addEventListener("drop", (e) => {
            e.preventDefault();
            domUploadZone.classList.remove("drag-over");
            if (e.dataTransfer.files.length > 0) {
                setFile(e.dataTransfer.files[0]);
            }
        });
        domBtnRemoveFile.addEventListener("click", removeFile);

        // Dubbing Presets
        $$(".dubbing-preset").forEach((btn) => {
            btn.addEventListener("click", () => {
                const countAttr = btn.dataset.count;
                applyPreset(countAttr === "all" ? 999 : parseInt(countAttr));
            });
        });

        // Launch
        domBtnLaunch.addEventListener("click", launchDubbing);

        // Dubbing v2 Cloning Strength slider
        const cloningSlider = $("#cloning-strength");
        const cloningVal = $("#cloning-strength-val");
        if (cloningSlider && cloningVal) {
            cloningSlider.addEventListener("input", () => {
                cloningVal.textContent = parseFloat(cloningSlider.value).toFixed(1);
            });
        }

        // Dubbing version toggle controls
        const dubbingVersionSel = $("#dubbing-version-select");
        const cloningStrengthRow = $("#dubbing-cloning-strength-row");
        if (dubbingVersionSel && cloningStrengthRow) {
            dubbingVersionSel.addEventListener("change", () => {
                const isV2 = dubbingVersionSel.value === "v2";
                cloningStrengthRow.style.display = isV2 ? "flex" : "none";
            });
        }

        // Smart Subtitles initialization (Dubbing, TTS, Hybrid)
        initSmartSubtitlePanel("dubbing");
        initSmartSubtitlePanel("tts");
        initSmartSubtitlePanel("hybrid");

        // Voice filter events
        const ttsGenFilter = $("#tts-gender-filter");
        if (ttsGenFilter) {
            ttsGenFilter.addEventListener("change", () => populateFilteredVoices("tts"));
        }
        const ttsAgeFilter = $("#tts-age-filter");
        if (ttsAgeFilter) {
            ttsAgeFilter.addEventListener("change", () => populateFilteredVoices("tts"));
        }
        const btnTtsPreview = $("#btn-tts-voice-preview");
        if (btnTtsPreview) {
            btnTtsPreview.addEventListener("click", () => toggleVoicePreview("tts"));
        }
        // Dubbing version selector change
        const dubbingVerSelect = $("#dubbing-version-select");
        if (dubbingVerSelect) {
            dubbingVerSelect.addEventListener("change", () => {
                const isV2 = dubbingVerSelect.value === "v2";
                const badge = $("#dubbing-badge-tag");
                const icon = $("#dubbing-banner-icon");
                const title = $("#dubbing-banner-title");
                const desc = $("#dubbing-banner-desc");
                const btnLaunch = $("#btn-launch");

                if (isV2) {
                    if (badge) { badge.textContent = "Dubbing v2 Alpha"; badge.style.background = "rgba(59,130,246,0.2)"; badge.style.color = "#93c5fd"; }
                    if (icon) { icon.textContent = "V2"; icon.style.background = "linear-gradient(135deg, #1e3a8a, #3b82f6)"; }
                    if (title) title.textContent = "Powered by the new Dubbing v2 alpha model";
                    if (desc) desc.textContent = "Новейшая модель дубляжа: сохраняет живые эмоции, интонацию и актерскую подачу с автоклонированием голоса и синхронизацией.";
                    if (btnLaunch) btnLaunch.innerHTML = '<span class="btn-launch-icon">🚀</span> Начать дубляж (v2 Pro)';
                } else {
                    if (badge) { badge.textContent = "Dubbing v1 Legacy"; badge.style.background = "rgba(245,158,11,0.2)"; badge.style.color = "#fcd34d"; }
                    if (icon) { icon.textContent = "V1"; icon.style.background = "linear-gradient(135deg, #78350f, #d97706)"; }
                    if (title) title.textContent = "Dubbing v1 Legacy Standard";
                    if (desc) desc.textContent = "Классическая модель дубляжа: стандартный перевод и базовая генерация речи.";
                    if (btnLaunch) btnLaunch.innerHTML = '<span class="btn-launch-icon">🚀</span> Начать дубляж (v1 Standard)';
                }
                updateSteps();
            });
        }

        const btnTtsAddSpeaker = $("#btn-tts-add-speaker");
        if (btnTtsAddSpeaker) {
            btnTtsAddSpeaker.addEventListener("click", () => {
                renderSpeakerRow("tts", ttsNextSpeakerId++);
            });
        }

        // Export folder state load and event bindings
        const exportFolderInput = $("#export-folder-input");
        const savedExportFolder = localStorage.getItem("export_folder_path");
        if (savedExportFolder && exportFolderInput) {
            exportFolderInput.value = savedExportFolder;
        }

        if (exportFolderInput) {
            exportFolderInput.addEventListener("input", () => {
                localStorage.setItem("export_folder_path", exportFolderInput.value.trim());
            });
        }

        // Universal export-on-click delegator for .btn-download buttons
        document.addEventListener("click", async (e) => {
            const btn = e.target.closest(".btn-download");
            if (!btn || btn.classList.contains("btn-folder")) return;

            const exportDir = exportFolderInput ? exportFolderInput.value.trim() : "";
            if (!exportDir) {
                // If path is empty, default to browser download
                return;
            }

            // Path specified, perform local server copy and rename under language code
            e.preventDefault();

            const href = btn.getAttribute("href");
            if (!href) return;

            let sessionType = "dubbing";
            if (href.includes("/tts/")) {
                sessionType = "tts";
            } else if (href.includes("/hybrid/")) {
                sessionType = "hybrid";
            }

            // Extract session ID and language code from URL parts
            const parts = href.split("/").filter(p => p.length > 0);
            let sessionId = "";
            let lang = "";

            if (parts.length >= 4) {
                sessionId = parts[parts.length - 2];
                lang = parts[parts.length - 1];
            } else {
                console.error("Invalid export URL structure:", href);
                return;
            }

            // Visual loading state
            const originalHtml = btn.innerHTML;
            btn.style.pointerEvents = "none";
            btn.innerHTML = '<span class="spinner" style="width:12px;height:12px;border-width:1.5px;margin-right:4px;"></span> Экспорт...';

            try {
                const resp = await fetch("/api/export", {
                    method: "POST",
                    headers: {"Content-Type": "application/json"},
                    body: JSON.stringify({
                        session_type: sessionType,
                        session_id: sessionId,
                        lang: lang,
                        export_dir: exportDir
                    })
                });

                const data = await resp.json();
                if (data.error) {
                    alert("Ошибка экспорта: " + data.error);
                    btn.style.pointerEvents = "auto";
                    btn.innerHTML = originalHtml;
                    return;
                }

                // Success visual state change
                btn.innerHTML = '✓ Экспортировано';
                btn.style.background = "rgba(16, 185, 129, 0.2)";
                btn.style.color = "#10b981";
                btn.style.borderColor = "#10b981";

                setTimeout(() => {
                    btn.style.pointerEvents = "auto";
                    btn.style.background = "";
                    btn.style.color = "";
                    btn.style.borderColor = "";
                    btn.innerHTML = originalHtml;
                }, 3000);

                showExportToast(data.message);

            } catch (err) {
                alert("Ошибка соединения: " + err.message);
                btn.style.pointerEvents = "auto";
                btn.innerHTML = originalHtml;
            }
        });
    }

    function showExportToast(message) {
        let toast = document.getElementById("export-toast");
        if (!toast) {
            toast = document.createElement("div");
            toast.id = "export-toast";
            toast.style = "position: fixed; bottom: 24px; right: 24px; background: rgba(16, 185, 129, 0.95); backdrop-filter: blur(10px); color: #fff; padding: 12px 20px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.1); box-shadow: 0 10px 25px rgba(0,0,0,0.3); font-size: 0.88rem; font-weight: 500; z-index: 9999; display: flex; align-items: center; gap: 8px; transition: transform 0.3s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.3s; transform: translateY(100px); opacity: 0;";
            document.body.appendChild(toast);
        }
        toast.innerHTML = `<span style="font-size: 1.1rem;">📂</span> <span>${message}</span>`;
        toast.style.transform = "translateY(0)";
        toast.style.opacity = "1";

        setTimeout(() => {
            toast.style.transform = "translateY(100px)";
            toast.style.opacity = "0";
        }, 4000);
    }

    // ─── v4.1 Pro: Smart Subtitles Engine (Client Live Preview & State) ───
    const SMART_SUB_SAMPLES = {
        ru: "Быстрые и яркие игры в LogicLike не расслабляют мозг, а вызывают тревогу. Подожди...",
        tr: "İstanbul için hızlı ve parlak ışık, her zaman iyi bir fikir değildir. Bekle...",
        fr: "C 'est l 'alphabet dans LogicLike, et il ne fatigue pas l 'esprit.",
        en: "Fast games in LogicLike do not relax the brain, they trigger anxiety. Wait...",
    };

    const SMART_WEAK_WORDS = new Set([
        "a", "an", "the", "in", "on", "at", "to", "for", "of", "by", "with", "from",
        "into", "onto", "upon", "about", "as", "or", "and", "but", "nor", "yet", "so",
        "if", "that", "than", "is", "are", "was", "were", "be", "am", "has", "have", "had",
        "do", "does", "did", "can", "will", "may", "my", "your", "his", "her", "its", "our",
        "their", "this", "these", "those", "it", "he", "she", "we", "they", "you", "who", "not", "no",
        "в", "во", "на", "с", "со", "к", "ко", "у", "о", "об", "обо", "от", "ото", "до",
        "за", "из", "изо", "по", "под", "подо", "над", "при", "про", "без", "безо", "для",
        "через", "сквозь", "между", "среди", "перед", "после", "около", "вокруг", "вместо",
        "кроме", "и", "а", "но", "да", "или", "либо", "ни", "не", "бы", "б", "же", "ж",
        "ли", "ль", "то", "что", "как", "где", "кто", "чей", "мой", "твой", "наш", "ваш",
        "его", "её", "ее", "их", "это", "этот", "эта", "эти", "тот", "та", "те", "вот",
        "вон", "так", "уже", "еще", "ещё", "тут", "там", "сам", "она", "они", "оно", "мы",
        "вы", "ты", "я",
        "ve", "ile", "ama", "fakat", "veya", "yada", "için", "gibi", "kadar", "daha",
        "en", "çok", "az", "bir", "bu", "şu", "o", "biz", "siz", "onlar", "bunu", "şunu",
        "onu", "buna", "şuna", "ona", "de", "da", "te", "ta", "mi", "mı", "mu", "mü",
        "çünkü", "oysa", "madem", "hangi", "nasıl", "neden", "niçin",
        "le", "la", "les", "un", "une", "des", "du", "au", "aux", "de", "à", "en", "dans",
        "sur", "sous", "par", "pour", "avec", "sans", "chez", "vers", "entre", "et", "ou",
        "mais", "donc", "car", "ni", "ne", "pas", "je", "tu", "il", "elle", "on", "nous",
        "vous", "ils", "elles", "ce", "cet", "cette", "ces", "mon", "ma", "mes", "et", "qui", "que"
    ]);

    const smartSubPanelState = {
        dubbing: { previewLang: "ru", maxChars: 18, splitMode: "words" },
        tts: { previewLang: "ru", maxChars: 18, splitMode: "words" },
        hybrid: { previewLang: "ru", maxChars: 18, splitMode: "words" },
    };

    function getSmartSubIds(mode) {
        const isDub = mode === "dubbing";
        const pfx = isDub ? "dubbing" : mode;
        return {
            createCheck: isDub ? "#create-subtitles" : `#${mode}-create-subtitles`,
            wrapper: `#${pfx}-subtitle-controls-wrapper`,
            tabs: `#${pfx}-sub-mode-tabs`,
            wordsRow: `#${pfx}-sub-words-row`,
            charsRow: `#${pfx}-sub-chars-row`,
            wordsSlider: isDub ? "#max-words-per-sub" : `#${mode}-max-words-per-sub`,
            wordsLabel: isDub ? "#words-per-sub-label" : `#${mode}-words-per-sub-label`,
            charPills: `#${pfx}-sub-char-pills`,
            charsLabel: `#${pfx}-chars-per-sub-label`,
            textCase: `#${pfx}-sub-text-case`,
            smartLayout: `#${pfx}-sub-smart-layout`,
            stripPeriod: `#${pfx}-sub-strip-period`,
            stripComma: `#${pfx}-sub-strip-comma`,
            enforceBrand: `#${pfx}-sub-enforce-brand`,
            gapFill: `#${pfx}-sub-gap-fill`,
            previewLangs: `#${pfx}-sub-preview-langs`,
            previewText: isDub ? "#subtitle-preview-text" : `#${mode}-subtitle-preview-text`,
        };
    }

    function applySmartCaseJS(text, lang, caseMode) {
        if (!text || caseMode === "original") return text || "";
        const isTr = lang === "tr" || /[ıİğüşöçĞÜŞÖÇ]/.test(text);
        if (caseMode === "uppercase") {
            return isTr ? text.replace(/i/g, "İ").replace(/ı/g, "I").toLocaleUpperCase("tr-TR") : text.toUpperCase();
        }
        if (caseMode === "lowercase") {
            return isTr ? text.replace(/İ/g, "i").replace(/I/g, "ı").toLocaleLowerCase("tr-TR") : text.toLowerCase();
        }
        if (caseMode === "capitalize") {
            return text.split(/\s+/).map(w => {
                if (!w) return "";
                let first = w[0];
                if (isTr) {
                    if (first === "i") first = "İ";
                    else if (first === "ı") first = "I";
                    else first = first.toLocaleUpperCase("tr-TR");
                } else {
                    first = first.toUpperCase();
                }
                return first + w.slice(1);
            }).join(" ");
        }
        return text;
    }

    function cleanApostrophesJS(text) {
        return (text || "")
            .replace(/([\p{L}\p{M}])\s+(['’ʻ])(?=\s*[\p{L}\p{M}])/gu, "$1$2")
            .replace(/([\p{L}\p{M}]['’ʻ])\s+([\p{L}\p{M}])/gu, "$1$2");
    }

    function cleanTrailingPunctJS(text, stripPeriod, stripComma) {
        let t = (text || "").trim();
        for (let pass = 0; pass < 2; pass++) {
            const prev = t;
            if (stripPeriod && !t.endsWith("...") && !t.endsWith("…")) {
                t = t.replace(/[\.。]+$/u, "").trim();
            }
            if (stripComma) {
                t = t.replace(/[,;—–\-、]+$/u, "").trim();
            }
            if (t === prev) break;
        }
        return t;
    }

    function enforceBrandJS(text, caseMode) {
        const isUpper = caseMode === "uppercase";
        return (text || "")
            .replace(/(^|[^\p{L}\p{M}])(логик\s*лайк[а-яё]*|логиклайк[а-яё]*)(?=[^\p{L}\p{M}]|$)/gui,
                (_, pfx) => pfx + (isUpper ? "ЛОГИК ЛАЙК" : "Логик Лайк"))
            .replace(/(^|[^\p{L}\p{M}])(logic\s*like|logiclike)(?=[^\p{L}\p{M}]|$)/gui,
                (_, pfx) => pfx + (isUpper ? "LOGIC LIKE" : "Logic Like"));
    }

    function isWeakWordJS(word) {
        const cleaned = (word || "").replace(/^[^\p{L}'’ʻ]+|[^\p{L}'’ʻ]+$/gu, "");
        if (!cleaned) return false;
        if (/[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]/.test(cleaned)) return false;
        if (cleaned.length <= 2) return true;
        return SMART_WEAK_WORDS.has(cleaned.toLowerCase())
            || SMART_WEAK_WORDS.has(cleaned.replace(/İ/g, "i").replace(/I/g, "ı").toLowerCase());
    }

    function formatPreviewCueJS(text, lang, opts) {
        let r = applySmartCaseJS(text, lang, opts.text_case);
        r = cleanApostrophesJS(r);
        r = cleanTrailingPunctJS(r, opts.strip_period, opts.strip_comma);
        if (opts.enforce_brand) r = enforceBrandJS(r, opts.text_case);
        return r.trim();
    }

    function chunkPreviewSampleJS(sampleText, lang, opts) {
        const cleanedSample = cleanApostrophesJS(sampleText);
        const words = cleanedSample.split(/\s+/).filter(Boolean);
        const isChars = opts.split_mode === "chars";
        const maxWords = isChars ? 0 : (opts.max_words > 0 ? opts.max_words : 0);
        const maxChars = isChars ? (opts.max_chars > 0 ? opts.max_chars : 18) : 0;

        if (!isChars && maxWords === 0) {
            const parts = cleanedSample.split(/(?<=[.!?])\s+/).filter(Boolean);
            return parts.map(p => formatPreviewCueJS(p, lang, opts)).filter(Boolean);
        }

        const chunks = [];
        let chunk = [];
        let charLen = 0;
        const smart = opts.smart_layout;

        for (const w of words) {
            if (chunk.length > 0) {
                const prev = chunk[chunk.length - 1];
                const isSentEnd = /[.!?。！？]["'»”)\]]*$/.test(prev);
                const minWordsForClause = Math.max(2, Math.floor((maxWords || 6) / 2));
                const isClauseEnd = smart && /[,;:—–\-、]["'»”)\]]*$/.test(prev) && chunk.length >= minWordsForClause;
                if (isSentEnd || isClauseEnd) {
                    chunks.push(chunk.join(" "));
                    chunk = [];
                    charLen = 0;
                }
            }

            const projectedLen = charLen + (chunk.length > 0 ? 1 : 0) + w.length;
            const exceedsWords = maxWords > 0 && chunk.length >= maxWords;
            const exceedsChars = maxChars > 0 && projectedLen > maxChars && chunk.length > 0;

            if (exceedsWords || exceedsChars) {
                const carryOver = [];
                if (smart && maxWords !== 1) {
                    let popped = 0;
                    while (chunk.length >= 2 && popped < 2 && isWeakWordJS(chunk[chunk.length - 1])) {
                        carryOver.unshift(chunk.pop());
                        popped++;
                    }
                }
                chunks.push(chunk.join(" "));
                chunk = carryOver;
                charLen = chunk.join(" ").length;
            }

            charLen += (chunk.length > 0 ? 1 : 0) + w.length;
            chunk.push(w);
        }
        if (chunk.length > 0) chunks.push(chunk.join(" "));
        return chunks.map(c => formatPreviewCueJS(c, lang, opts)).filter(Boolean);
    }

    function getSmartSubOptions(mode) {
        const ids = getSmartSubIds(mode);
        const st = smartSubPanelState[mode] || { splitMode: "words", maxChars: 18 };
        const wordsEl = $(ids.wordsSlider);
        const caseEl = $(ids.textCase);
        const smartEl = $(ids.smartLayout);
        const periodEl = $(ids.stripPeriod);
        const commaEl = $(ids.stripComma);
        const brandEl = $(ids.enforceBrand);
        const gapEl = $(ids.gapFill);

        return {
            split_mode: st.splitMode || "words",
            max_words: wordsEl ? (parseInt(wordsEl.value) || 0) : 0,
            max_chars: st.maxChars || 18,
            smart_layout: smartEl ? smartEl.checked : true,
            text_case: caseEl ? caseEl.value : "original",
            strip_period: periodEl ? periodEl.checked : true,
            strip_comma: commaEl ? commaEl.checked : true,
            enforce_brand: brandEl ? brandEl.checked : true,
            gap_fill: gapEl ? gapEl.checked : true,
        };
    }

    function saveSmartSubSettings(mode) {
        try {
            const opts = getSmartSubOptions(mode);
            opts.previewLang = smartSubPanelState[mode]?.previewLang || "ru";
            localStorage.setItem(`smart_sub_settings_${mode}`, JSON.stringify(opts));
        } catch (e) {}
    }

    function renderSmartSubPreview(mode) {
        const ids = getSmartSubIds(mode);
        const opts = getSmartSubOptions(mode);
        const st = smartSubPanelState[mode];

        const wordsLbl = $(ids.wordsLabel);
        if (wordsLbl) {
            const val = opts.max_words;
            if (val === 0) wordsLbl.textContent = "Оригинал";
            else if (val === 1) wordsLbl.textContent = "1 слово";
            else if (val <= 4) wordsLbl.textContent = val + " слова";
            else wordsLbl.textContent = val + " слов";
        }
        const charsLbl = $(ids.charsLabel);
        if (charsLbl) charsLbl.textContent = `${opts.max_chars} симв.`;

        const previewEl = $(ids.previewText);
        if (!previewEl) return;
        const lang = st.previewLang || "ru";
        const sample = SMART_SUB_SAMPLES[lang] || SMART_SUB_SAMPLES.ru;
        const cues = chunkPreviewSampleJS(sample, lang, opts);
        previewEl.innerHTML = cues.map((cue, idx) =>
            `<div class="smart-sub-preview-cue"><span class="smart-sub-preview-idx">${idx + 1}.</span>${escapeHtml(cue)}</div>`
        ).join("");
    }

    function initSmartSubtitlePanel(mode) {
        const ids = getSmartSubIds(mode);
        const st = smartSubPanelState[mode];
        if (!st) return;

        // Load saved preferences from localStorage
        try {
            const saved = JSON.parse(localStorage.getItem(`smart_sub_settings_${mode}`) || "null");
            if (saved && typeof saved === "object") {
                if (saved.split_mode === "chars" || saved.split_mode === "words") st.splitMode = saved.split_mode;
                if (saved.max_chars > 0) st.maxChars = parseInt(saved.max_chars) || 18;
                if (saved.previewLang && SMART_SUB_SAMPLES[saved.previewLang]) st.previewLang = saved.previewLang;
                if ($(ids.wordsSlider) && typeof saved.max_words === "number") $(ids.wordsSlider).value = saved.max_words;
                if ($(ids.textCase) && saved.text_case) $(ids.textCase).value = saved.text_case;
                if ($(ids.smartLayout) && typeof saved.smart_layout === "boolean") $(ids.smartLayout).checked = saved.smart_layout;
                if ($(ids.stripPeriod) && typeof saved.strip_period === "boolean") $(ids.stripPeriod).checked = saved.strip_period;
                if ($(ids.stripComma) && typeof saved.strip_comma === "boolean") $(ids.stripComma).checked = saved.strip_comma;
                if ($(ids.enforceBrand) && typeof saved.enforce_brand === "boolean") $(ids.enforceBrand).checked = saved.enforce_brand;
                if ($(ids.gapFill) && typeof saved.gap_fill === "boolean") $(ids.gapFill).checked = saved.gap_fill;
            }
        } catch (e) {}

        const applySplitModeUI = () => {
            const isChars = st.splitMode === "chars";
            $(ids.wordsRow)?.classList.toggle("hidden", isChars);
            $(ids.charsRow)?.classList.toggle("hidden", !isChars);
            $(ids.tabs)?.querySelectorAll(".smart-sub-tab").forEach(btn => {
                btn.classList.toggle("active", btn.dataset.splitMode === st.splitMode);
            });
            $(ids.charPills)?.querySelectorAll(".smart-sub-char-pill").forEach(btn => {
                btn.classList.toggle("active", parseInt(btn.dataset.chars) === st.maxChars);
            });
            $(ids.previewLangs)?.querySelectorAll(".smart-sub-lang-btn").forEach(btn => {
                btn.classList.toggle("active", btn.dataset.lang === st.previewLang);
            });
        };

        const createCheck = $(ids.createCheck);
        const wrapper = $(ids.wrapper);
        if (createCheck && wrapper) {
            const syncVis = () => {
                wrapper.style.display = createCheck.checked ? "flex" : "none";
            };
            createCheck.addEventListener("change", syncVis);
            syncVis();
        }

        $(ids.tabs)?.querySelectorAll(".smart-sub-tab").forEach(btn => {
            btn.addEventListener("click", () => {
                st.splitMode = btn.dataset.splitMode;
                applySplitModeUI();
                saveSmartSubSettings(mode);
                renderSmartSubPreview(mode);
            });
        });

        $(ids.charPills)?.querySelectorAll(".smart-sub-char-pill").forEach(btn => {
            btn.addEventListener("click", () => {
                st.maxChars = parseInt(btn.dataset.chars) || 18;
                applySplitModeUI();
                saveSmartSubSettings(mode);
                renderSmartSubPreview(mode);
            });
        });

        $(ids.previewLangs)?.querySelectorAll(".smart-sub-lang-btn").forEach(btn => {
            btn.addEventListener("click", () => {
                st.previewLang = btn.dataset.lang || "ru";
                applySplitModeUI();
                saveSmartSubSettings(mode);
                renderSmartSubPreview(mode);
            });
        });

        [ids.wordsSlider, ids.textCase, ids.smartLayout, ids.stripPeriod, ids.stripComma, ids.enforceBrand, ids.gapFill]
            .forEach(sel => {
                const el = $(sel);
                if (!el) return;
                const ev = el.tagName === "INPUT" && el.type === "range" ? "input" : "change";
                el.addEventListener(ev, () => {
                    saveSmartSubSettings(mode);
                    renderSmartSubPreview(mode);
                });
            });

        applySplitModeUI();
        renderSmartSubPreview(mode);
    }

    // ─── Languages ──────────────────────────────────────────────
    async function fetchLanguages() {
        try {
            const resp = await fetch("/api/languages");
            languages = await resp.json();
            const totalCount = Object.keys(languages).length;
            if ($("#total-langs-count")) $("#total-langs-count").textContent = totalCount;
            if ($("#total-langs-display")) $("#total-langs-display").textContent = totalCount;
            if ($("#tts-total-langs-count")) $("#tts-total-langs-count").textContent = totalCount;
            if ($("#tts-total-langs-display")) $("#tts-total-langs-display").textContent = totalCount;
            if ($("#hybrid-total-langs-count")) $("#hybrid-total-langs-count").textContent = totalCount;
            if ($("#hybrid-total-langs-display")) $("#hybrid-total-langs-display").textContent = totalCount;
            renderLangsGrid();
            renderQuickBars(); // Add this
        } catch (err) {
            console.error("Failed to fetch languages:", err);
        }
    }

    function renderQuickBars() {
        const dubbingBar = $("#dubbing-quick-bar");
        const ttsBar = $("#tts-quick-bar");
        const hybridBar = $("#hybrid-quick-bar");
        
        if (dubbingBar) {
            dubbingBar.innerHTML = "";
            for (const [code, lang] of Object.entries(languages)) {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "btn-quick-pill";
                btn.innerHTML = `<span class="pill-code">${code.toUpperCase()}</span><span class="pill-name">${lang.name}</span>`;
                btn.title = `Мгновенный дубляж на ${lang.name}`;
                btn.addEventListener("click", () => launchSingleDubbing(code));
                dubbingBar.appendChild(btn);
            }
        }
        
        if (ttsBar) {
            ttsBar.innerHTML = "";
            for (const [code, lang] of Object.entries(languages)) {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "btn-quick-pill";
                btn.innerHTML = `<span class="pill-code">${code.toUpperCase()}</span><span class="pill-name">${lang.name}</span>`;
                btn.title = `Озвучить на ${lang.name}`;
                btn.addEventListener("click", () => launchSingleTTS(code));
                ttsBar.appendChild(btn);
            }
        }
        
        if (hybridBar) {
            hybridBar.innerHTML = "";
            for (const [code, lang] of Object.entries(languages)) {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "btn-quick-pill";
                btn.innerHTML = `<span class="pill-code">${code.toUpperCase()}</span><span class="pill-name">${lang.name}</span>`;
                btn.title = `Гибридный перевод на ${lang.name}`;
                btn.addEventListener("click", () => launchSingleHybrid(code));
                hybridBar.appendChild(btn);
            }
        }
    }

    function renderLangsGrid() {
        domLangsGrid.innerHTML = "";
        for (const [code, lang] of Object.entries(languages)) {
            const item = document.createElement("div");
            item.className = "lang-item";
            item.dataset.code = code;
            item.innerHTML = `
                <div class="lang-checkbox"></div>
                <span class="lang-flag">${lang.flag}</span>
                <div class="lang-info-mini">
                    <span class="lang-name">${lang.name}</span>
                    <span class="lang-code-tag">${code}</span>
                </div>
                <button class="btn-quick-translate" title="Перевести только на этот язык">🚀</button>
            `;
            
            // Toggle selection on click (except if button clicked)
            item.addEventListener("click", (e) => {
                if (e.target.closest(".btn-quick-translate")) {
                    e.stopPropagation();
                    launchSingleDubbing(code);
                    return;
                }
                toggleLang(code);
            });
            domLangsGrid.appendChild(item);
        }
    }

    async function launchSingleDubbing(code) {
        if (!apiKeyValid || !uploadedFile) {
            alert("Сначала введите API-ключ и загрузите файл!");
            return;
        }
        
        // Temporarily select only this language for the launch summary/logic
        const prevSelected = new Set(selectedLangs);
        selectedLangs.clear();
        selectedLangs.add(code);
        
        await launchDubbing();
        
        // Restore previous selection if needed (or keep it as is)
        // selectedLangs = prevSelected;
        // updateLangUI();
    }

    function toggleLang(code) {
        if (selectedLangs.has(code)) {
            selectedLangs.delete(code);
        } else {
            selectedLangs.add(code);
        }
        updateLangUI();
        updateSteps();
    }

    function applyPreset(count) {
        selectedLangs.clear();
        if (count > 0) {
            const allCodes = Object.keys(languages);
            const topCodes = allCodes.slice(0, Math.min(count, allCodes.length));
            topCodes.forEach((c) => selectedLangs.add(c));
        }
        updateLangUI();
        updateSteps();
    }

    function updateLangUI() {
        domLangsGrid.querySelectorAll(".lang-item").forEach((item) => {
            const code = item.dataset.code;
            const isSelected = selectedLangs.has(code);
            item.classList.toggle("selected", isSelected);
            item.querySelector(".lang-checkbox").textContent = isSelected ? "✓" : "";
        });
        domSelectedCount.textContent = selectedLangs.size;

        // Update preset button highlights
        $$(".dubbing-preset").forEach((btn) => {
            const countAttr = btn.dataset.count;
            const isAll = countAttr === "all" && selectedLangs.size === Object.keys(languages).length;
            const isExact = parseInt(countAttr) === selectedLangs.size;
            btn.classList.toggle("active", isAll || isExact);
        });

        // langs status
        const langsStatus = $("#langs-status");
        if (selectedLangs.size > 0) {
            langsStatus.textContent = `✓ ${selectedLangs.size} языков`;
            langsStatus.className = "step-status valid";
        } else {
            langsStatus.textContent = "";
            langsStatus.className = "step-status";
        }
    }

    // ─── API Key ────────────────────────────────────────────────
    async function validateApiKey() {
        const key = domApiKey.value.trim();
        if (!key) {
            showApiStatus("Введите ключ", false);
            return;
        }

        domBtnValidate.disabled = true;
        domBtnValidate.textContent = "Проверяю...";

        try {
            const resp = await fetch("/api/validate-key", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ api_key: key }),
            });

            const data = await resp.json();

            if (data.valid) {
                apiKeyValid = true;
                localStorage.setItem("elevenlabs_api_key", key);
                showApiStatus("✓ Ключ валидный", true);
                domApiInfo.classList.remove("collapsed");
                domApiTier.textContent = data.tier || "—";
                const used = data.character_count || 0;
                const limit = data.character_limit || 0;
                if (limit === 0 && (data.tier || "").toLowerCase().includes("restricted")) {
                    domApiChars.textContent = "Скрыто (нет права user_read)";
                } else {
                    domApiChars.textContent = `${used.toLocaleString()} / ${limit.toLocaleString()}`;
                }
                if (data.models && Array.isArray(data.models)) {
                    updateModelsUI(data.models);
                }
            } else {
                apiKeyValid = false;
                showApiStatus(data.error || "Неверный ключ", false);
                domApiInfo.classList.add("collapsed");
            }
        } catch (err) {
            apiKeyValid = false;
            showApiStatus("Ошибка соединения", false);
        }

        domBtnValidate.disabled = false;
        domBtnValidate.textContent = "Проверить";
        updateSteps();
    }

    function showApiStatus(msg, valid) {
        domApiStatus.textContent = (valid ? "✓ " : "✕ ") + msg;
        domApiStatus.className = "step-status " + (valid ? "valid" : "invalid");
    }

    function updateModelsUI(modelsList) {
        if (!modelsList || !Array.isArray(modelsList) || modelsList.length === 0) return;
        const selects = [$("#tts-model-select"), $("#hybrid-model-select")];
        selects.forEach((sel) => {
            if (!sel) return;
            const currentVal = sel.value || "eleven_v4";
            sel.innerHTML = "";
            modelsList.forEach((m) => {
                const opt = document.createElement("option");
                opt.value = m.model_id;
                opt.textContent = m.name;
                if (m.description) opt.title = m.description;
                if (m.model_id === currentVal) opt.selected = true;
                sel.appendChild(opt);
            });
            if (!sel.value && sel.options.length > 0) {
                sel.options[0].selected = true;
            }
        });
    }

    let uploadedFileDuration = null;
    let hybridFileDuration = null;

    function detectMediaDuration(file, callback) {
        try {
            const url = URL.createObjectURL(file);
            const media = file.name.match(/\.(mp4|webm)$/i) ? document.createElement("video") : document.createElement("audio");
            media.preload = "metadata";
            media.onloadedmetadata = () => {
                URL.revokeObjectURL(url);
                callback(media.duration || 0);
            };
            media.onerror = () => {
                URL.revokeObjectURL(url);
                callback(0);
            };
            media.src = url;
        } catch (e) {
            callback(0);
        }
    }

    function calculateEstimatedCredits(mode) {
        if (mode === "dubbing") {
            const numLangs = selectedLangs.size || 1;
            const durationSec = uploadedFileDuration || (uploadedFile ? Math.max(10, Math.round(uploadedFile.size / 32000)) : 0);
            const minutes = Math.max(0.1, durationSec / 60);
            const dubbingVer = $("#dubbing-version-select") ? $("#dubbing-version-select").value : "v2";
            
            // Тарифы ElevenLabs:
            // Dubbing v1: $0.50/мин (~1000 кредитов/символов в минуту)
            // Dubbing v2 Alpha: $2.20/мин (~4400 кредитов/символов в минуту)
            const creditsPerMinute = (dubbingVer === "v2") ? 4400 : 1000;
            const pricePerMinuteUSD = (dubbingVer === "v2") ? 2.20 : 0.50;

            const totalCredits = Math.round(minutes * creditsPerMinute * numLangs);
            const totalUSD = (minutes * pricePerMinuteUSD * numLangs).toFixed(2);

            return {
                credits: totalCredits,
                duration: durationSec,
                numLangs: numLangs,
                version: dubbingVer,
                text: `${totalCredits.toLocaleString()} кредитов (~$${totalUSD} • ~${Math.round(durationSec)}с × ${numLangs} яз. • ${dubbingVer.toUpperCase()})`
            };
        } else if (mode === "tts") {
            const textInput = $("#tts-text-input");
            const text = textInput ? textInput.value.trim() : "";
            const numLangs = ttsSelectedLangs.size || 1;
            const charCount = text.length || 0;
            const model = $("#tts-model-select") ? $("#tts-model-select").value : "eleven_v4";
            // Flash и Turbo модели списывают 0.5x кредитов, остальные (v4, v3, multilingual_v2) — 1.0x
            const multiplier = (model.includes("flash") || model.includes("turbo")) ? 0.5 : 1.0;
            const totalCredits = Math.round(charCount * multiplier * numLangs);
            return {
                credits: totalCredits,
                chars: charCount,
                numLangs: numLangs,
                text: `${totalCredits.toLocaleString()} кредитов (${charCount} симв. × ${numLangs} яз. × ${multiplier}x)`
            };
        } else if (mode === "hybrid") {
            const numLangs = hybridSelectedLangs.size || 1;
            const durationSec = hybridFileDuration || (hybridFile ? Math.max(10, Math.round(hybridFile.size / 32000)) : 0);
            // В среднем 15 символов в секунду речи для TTS
            const estChars = Math.round(durationSec * 14);
            const model = $("#hybrid-model-select") ? $("#hybrid-model-select").value : "eleven_v4";
            const multiplier = (model.includes("flash") || model.includes("turbo")) ? 0.5 : 1.0;
            const totalCredits = Math.round(estChars * multiplier * numLangs);
            return {
                credits: totalCredits,
                duration: durationSec,
                estChars: estChars,
                numLangs: numLangs,
                text: `${totalCredits.toLocaleString()} кредитов (~${Math.round(durationSec)} сек / ~${estChars} симв. × ${numLangs} яз. × ${multiplier}x)`
            };
        }
        return { credits: 0, text: "0 кредитов" };
    }

    // ─── File Upload ────────────────────────────────────────────
    function handleFileSelect(e) {
        if (e.target.files.length > 0) {
            setFile(e.target.files[0]);
        }
    }

    function setFile(file) {
        const validExts = [".mp3", ".mp4", ".wav", ".m4a", ".webm", ".ogg"];
        const ext = "." + file.name.split(".").pop().toLowerCase();
        if (!validExts.includes(ext)) {
            alert("Неподдерживаемый формат файла.\nПоддерживаются: " + validExts.join(", "));
            return;
        }

        uploadedFile = file;
        uploadedFileDuration = null;
        domFileName.textContent = file.name;
        domFileSize.textContent = formatSize(file.size);
        domUploadZone.classList.add("hidden");
        domFileInfo.classList.remove("collapsed");

        const fileStatus = $("#file-status");
        fileStatus.textContent = "✓ Файл загружен";
        fileStatus.className = "step-status valid";

        detectMediaDuration(file, (dur) => {
            uploadedFileDuration = dur;
            updateSteps();
        });

        updateSteps();
    }

    function removeFile() {
        uploadedFile = null;
        uploadedFileDuration = null;
        domFileInput.value = "";
        domUploadZone.classList.remove("hidden");
        domFileInfo.classList.add("collapsed");

        const fileStatus = $("#file-status");
        fileStatus.textContent = "";
        fileStatus.className = "step-status";

        updateSteps();
    }

    function formatSize(bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
        return (bytes / (1024 * 1024)).toFixed(1) + " MB";
    }

    // ─── Steps Management ───────────────────────────────────────
    function updateSteps() {
        // Step 2: File — unlocked after API key
        domStepFile.classList.toggle("disabled", !apiKeyValid);

        // Step 3: Langs — unlocked after file
        domStepLangs.classList.toggle("disabled", !apiKeyValid || !uploadedFile);

        // Step 4: Launch — unlocked after langs selected
        const canLaunch = apiKeyValid && uploadedFile && selectedLangs.size > 0;
        domStepLaunch.classList.toggle("disabled", !canLaunch);

        if (canLaunch) {
            domSummaryFile.textContent = uploadedFile.name;
            const langNames = Array.from(selectedLangs).map(
                (c) => (languages[c] ? languages[c].flag + " " + languages[c].name : c)
            );
            domSummaryLangs.textContent = langNames.join(", ");

            const est = calculateEstimatedCredits("dubbing");
            const sumEl = $("#dubbing-summary-credits");
            if (sumEl) sumEl.textContent = `~${est.credits.toLocaleString()} кредитов`;
            const badgeDetail = $("#dubbing-credits-detail");
            if (badgeDetail) badgeDetail.textContent = est.text;
        }
    }

    // ─── Launch Dubbing ─────────────────────────────────────────
    async function launchDubbing() {
        if (!apiKeyValid || !uploadedFile || selectedLangs.size === 0) return;

        domBtnLaunch.disabled = true;
        domBtnLaunch.innerHTML = '<span class="spinner" style="width:18px;height:18px;border-width:2px;"></span> Отправка...';

        const formData = new FormData();
        formData.append("api_key", domApiKey.value.trim());
        formData.append("file", uploadedFile);
        formData.append("languages", Array.from(selectedLangs).join(","));
        formData.append("source_lang", domSourceLang.value);
        formData.append("num_speakers", domNumSpeakers.value);
        formData.append("drop_bg_audio", $("#drop-bg-audio").checked ? "true" : "false");
        formData.append("highest_res", $("#highest-res").checked ? "true" : "false");
        formData.append("dubbing_mode", $("#dubbing-version-select") ? $("#dubbing-version-select").value : "v2");
        formData.append("cloning_strength", $("#cloning-strength") ? $("#cloning-strength").value : "7.0");
        formData.append("disable_voice_cloning", $("#disable-voice-cloning") && $("#disable-voice-cloning").checked ? "true" : "false");
        formData.append("use_profanity_filter", $("#use-profanity-filter") && $("#use-profanity-filter").checked ? "true" : "false");
        formData.append("max_words_per_sub", domMaxWordsSlider ? domMaxWordsSlider.value : "0");
        formData.append("sub_options", JSON.stringify(getSmartSubOptions("dubbing")));
        formData.append("create_subtitles", $("#create-subtitles").checked ? "true" : "false");
        formData.append("isolate_voice", $("#dubbing-isolate-voice") && $("#dubbing-isolate-voice").checked ? "true" : "false");
        formData.append("glossary", $("#dubbing-glossary") ? $("#dubbing-glossary").value.trim() : "");

        try {
            const resp = await fetch("/api/start", {
                method: "POST",
                body: formData,
            });

            const data = await resp.json();

            if (data.error) {
                alert("Ошибка: " + data.error);
                domBtnLaunch.disabled = false;
                domBtnLaunch.innerHTML = '<span class="btn-launch-icon">🚀</span> Начать дубляж';
                return;
            }

            currentSessionId = data.session_id;
            showProgressUI(data.languages);
            startPolling();
        } catch (err) {
            alert("Ошибка соединения: " + err.message);
            domBtnLaunch.disabled = false;
            domBtnLaunch.innerHTML = '<span class="btn-launch-icon">🚀</span> Начать дубляж';
        }
    }

    // ─── Progress UI ────────────────────────────────────────────
    function showProgressUI(langs) {
        // Hide steps 1-4, show progress
        $$(".step").forEach((s) => s.classList.add("disabled"));
        domStepProgress.classList.remove("hidden");
        domStepProgress.scrollIntoView({ behavior: "smooth" });

        domProgressGrid.innerHTML = "";
        for (const lang of langs) {
            const info = languages[lang] || { flag: "🌐", name: lang };
            const card = document.createElement("div");
            card.className = "progress-card";
            card.id = `progress-${lang}`;
            card.innerHTML = `
                <div class="progress-card-top">
                    <div class="progress-lang-row">
                        <span class="progress-code-badge">${lang.toUpperCase()}</span>
                        <span class="progress-lang-name">${info.name}</span>
                    </div>
                    <span class="progress-status-badge" id="status-text-${lang}">В очереди...</span>
                </div>
                <div class="progress-actions" id="actions-${lang}"></div>
            `;
            domProgressGrid.appendChild(card);
        }

        updateProgressBar(0, langs.length);
    }

    function startPolling() {
        if (pollTimer) clearInterval(pollTimer);
        pollTimer = setInterval(pollStatus, 3000);
        pollStatus();
    }

    async function pollStatus() {
        if (!currentSessionId) return;

        try {
            const resp = await fetch(`/api/status/${currentSessionId}`);
            const data = await resp.json();

            if (data.error) return;

            let completed = 0;
            let failed = 0;
            let total = Object.keys(data).length;

            for (const [lang, info] of Object.entries(data)) {
                const card = $(`#progress-${lang}`);
                const statusEl = $(`#status-text-${lang}`);
                const actionsEl = $(`#actions-${lang}`);
                if (!card || !statusEl) continue;

                // Remove old classes
                card.classList.remove("processing", "completed", "failed");

                switch (info.status) {
                    case "queued":
                        statusEl.textContent = "В очереди...";
                        break;

                    case "processing":
                        card.classList.add("processing");
                        statusEl.textContent = "Обработка...";
                        break;

                    case "completed":
                        card.classList.add("completed");
                        statusEl.textContent = "✓ Готово";
                        completed++;
                        // Show inline media player + download buttons
                        if (!actionsEl.hasChildNodes()) {
                            const mediaUrl = `/api/download/${currentSessionId}/${lang}`;
                            const inlineUrl = `${mediaUrl}?inline=1`;
                            const playerHtml = (info.ext === '.mp4')
                                ? `<video controls preload="none" class="card-video-player" src="${inlineUrl}"></video>`
                                : `<audio controls preload="none" class="card-audio-player" src="${inlineUrl}"></audio>`;

                            let mediaBtn = '';
                            if (info.ext === '.mp4') {
                                mediaBtn = `<a class="btn-download btn-download-primary" href="${mediaUrl}" download><span>🎥</span> Скачать MP4</a>`;
                            } else {
                                mediaBtn = `<a class="btn-download btn-download-primary" href="${mediaUrl}" download><span>🎵</span> Скачать MP3</a>`;
                            }
                            
                            let srtBtn = '';
                            if (info.has_srt) {
                                srtBtn = `<a class="btn-download" href="/api/transcript/${currentSessionId}/${lang}" download><span>📝</span> SRT</a>`;
                            }

                            let folderBtn = `<button class="btn-download btn-folder" onclick="openOutputFolder('${currentSessionId}')" type="button" title="Открыть папку с файлами в Проводнике Windows"><span>📂</span> Папка</button>`;
                            
                            actionsEl.innerHTML = `
                                ${playerHtml}
                                ${mediaBtn}
                                ${srtBtn}
                                ${folderBtn}
                            `;
                        }
                        break;

                    case "failed":
                        card.classList.add("failed");
                        statusEl.textContent = "✕ " + (info.error || "Ошибка");
                        failed++;
                        break;
                }
            }

            updateProgressBar(completed + failed, total);

            // Update subtitle
            if (completed + failed === total) {
                clearInterval(pollTimer);
                pollTimer = null;
                domProgressSubtitle.innerHTML = `Завершено: ${completed} готово, ${failed} ошибок &nbsp;&bull;&nbsp; <a href="javascript:void(0)" onclick="openOutputFolder('${currentSessionId}')" style="color: #60a5fa; text-decoration: underline; font-weight: 600;">📂 Открыть папку outputs</a>`;

                // Allow restarting
                domBtnLaunch.disabled = false;
                domBtnLaunch.innerHTML = '<span class="btn-launch-icon">🚀</span> Начать новый дубляж';
                $$(".step").forEach((s) => s.classList.remove("disabled"));
            } else {
                domProgressSubtitle.textContent = `Обработка: ${completed} из ${total} готово...`;
            }
        } catch (err) {
            console.error("Poll error:", err);
        }
    }

    function updateProgressBar(done, total) {
        const pct = total > 0 ? Math.round((done / total) * 100) : 0;
        domProgressBar.style.width = pct + "%";
        domProgressText.textContent = `${done} / ${total}`;
    }

    // ═══════════════════════════════════════════════════════════════
    // ─── TTS MODE ─────────────────────────────────────────────────
    // ═══════════════════════════════════════════════════════════════

    let currentMode = "dubbing";
    let ttsElKeyValid = false;
    let ttsOpenaiKeyValid = false;
    let ttsSelectedLangs = new Set();
    let ttsSessionId = null;
    let ttsPollTimer = null;
    let ttsVoices = [];
    let ttsPreviewTranslations = {};

    // ─── Mode Switching ─────────────────────────────────────────
    const modeBtns = $$(".mode-btn");
    modeBtns.forEach(btn => {
        btn.addEventListener("click", () => {
            const mode = btn.dataset.mode;
            if (mode === currentMode) return;
            currentMode = mode;

            stopActivePreview();

            modeBtns.forEach(b => b.classList.remove("active"));
            btn.classList.add("active");

            const dubbingSections = [
                $("#step-api"), $("#step-file"), $("#step-langs"),
                $("#step-launch"), $("#step-progress")
            ];
            const ttsSections = $$(".tts-section");
            const hybridSections = $$(".hybrid-section");
            const historySection = $("#history-section");

            // Hide all
            dubbingSections.forEach(s => { if(s) s.classList.add("hidden"); });
            ttsSections.forEach(s => s.classList.add("hidden"));
            hybridSections.forEach(s => s.classList.add("hidden"));
            if (historySection) historySection.classList.add("hidden");

            if (mode === "dubbing") {
                dubbingSections.forEach(s => { if(s) s.classList.remove("hidden"); });
            } else if (mode === "tts") {
                ttsSections.forEach(s => s.classList.remove("hidden"));
                const ttsProgress = $("#tts-step-progress");
                if (ttsProgress && !ttsSessionId) ttsProgress.classList.add("hidden");
                initTTSMode();
            } else if (mode === "hybrid") {
                hybridSections.forEach(s => s.classList.remove("hidden"));
                const hybridProgress = $("#hybrid-step-progress");
                if (hybridProgress && !hybridSessionId) hybridProgress.classList.add("hidden");
                initHybridMode();
            } else if (mode === "history") {
                if (historySection) historySection.classList.remove("hidden");
                fetchSessionHistory();
            }
        });
    });

    function initTTSMode() {
        // Load saved keys
        const savedElKey = localStorage.getItem("elevenlabs_api_key");
        const savedOpenaiKey = localStorage.getItem("openai_api_key");
        const ttsElInput = $("#tts-elevenlabs-key");
        const ttsOaiInput = $("#tts-openai-key");

        if (savedElKey && ttsElInput) ttsElInput.value = savedElKey;
        if (savedOpenaiKey && ttsOaiInput) ttsOaiInput.value = savedOpenaiKey;

        renderTTSLangsGrid();
        setupTTSEvents();

        // Auto-validate saved keys
        if (savedElKey) validateTTSElKey();
        if (savedOpenaiKey) validateTTSOpenaiKey();
    }

    let ttsEventsSetup = false;
    function setupTTSEvents() {
        if (ttsEventsSetup) return;
        ttsEventsSetup = true;

        $("#btn-validate-el-key").addEventListener("click", validateTTSElKey);
        $("#btn-validate-openai-key").addEventListener("click", validateTTSOpenaiKey);

        // Text input
        const textInput = $("#tts-text-input");
        if (textInput) {
            textInput.addEventListener("input", () => {
                const count = textInput.value.length;
                $("#tts-char-count").textContent = count + " символов";
                updateTTSSteps();
            });
        }

        // TTS Presets
        $$(".tts-preset").forEach(btn => {
            btn.addEventListener("click", () => {
                const countAttr = btn.dataset.count;
                applyTTSPreset(countAttr === "all" ? 999 : parseInt(countAttr));
            });
        });

        const ttsVoiceSel = $("#tts-voice-select");
        if (ttsVoiceSel) {
            ttsVoiceSel.addEventListener("change", () => {
                stopActivePreview();
                updateTTSSteps();
                updateSpeakersState("tts");
            });
        }
        const ttsModelSel = $("#tts-model-select");
        if (ttsModelSel) {
            ttsModelSel.addEventListener("change", () => updateTTSSteps());
        }

        // Custom prompt toggle & save preset
        const ttsTransMode = $("#tts-trans-mode");
        const ttsCustomWrap = $("#tts-custom-prompt-wrap");
        if (ttsTransMode && ttsCustomWrap) {
            ttsTransMode.addEventListener("change", () => {
                ttsCustomWrap.classList.toggle("hidden", ttsTransMode.value !== "custom");
            });
        }
        const btnSavePreset = $("#btn-tts-save-preset");
        if (btnSavePreset) {
            btnSavePreset.addEventListener("click", saveCustomPromptPreset);
        }

        // Audio Tags chips insert at cursor
        $$("#tts-audio-tags .audio-tag-chip").forEach(chip => {
            chip.addEventListener("click", () => {
                const ta = $("#tts-text-input");
                if (!ta) return;
                const tag = chip.dataset.tag + " ";
                const start = ta.selectionStart ?? ta.value.length;
                const end = ta.selectionEnd ?? ta.value.length;
                ta.value = ta.value.slice(0, start) + tag + ta.value.slice(end);
                ta.focus();
                ta.selectionStart = ta.selectionEnd = start + tag.length;
                ta.dispatchEvent(new Event("input"));
            });
        });

        // Speed slider
        const speedSlider = $("#tts-speed");
        if (speedSlider) {
            speedSlider.addEventListener("input", () => {
                const val = parseFloat(speedSlider.value);
                const label = $("#tts-speed-label");
                label.textContent = val.toFixed(2) + "×";
                if (val < 0.95) {
                    label.style.background = "rgba(96,165,250,0.15)";
                    label.style.color = "#60a5fa";
                } else if (val > 1.05) {
                    label.style.background = "rgba(251,191,36,0.15)";
                    label.style.color = "#fbbf24";
                } else {
                    label.style.background = "rgba(16,185,129,0.15)";
                    label.style.color = "#10b981";
                }
            });
        }

        // Target duration hint
        const durationInput = $("#tts-target-duration");
        if (durationInput) {
            durationInput.addEventListener("input", () => {
                const hint = $("#tts-duration-hint");
                hint.style.display = durationInput.value ? "block" : "none";
            });
        }

        // Subtitle controls toggle visibility
        const ttsCreateSubsCheck = $("#tts-create-subtitles");
        if (ttsCreateSubsCheck) {
            const toggleWrapper = () => {
                const wrapper = $("#tts-subtitle-controls-wrapper");
                if (wrapper) {
                    wrapper.style.display = ttsCreateSubsCheck.checked ? "flex" : "none";
                }
            };
            ttsCreateSubsCheck.addEventListener("change", toggleWrapper);
            toggleWrapper(); // run once initially
        }

        // Launch
        $("#btn-tts-launch").addEventListener("click", launchTTS);

        $("#btn-tts-preview-cancel").addEventListener("click", () => {
            $("#tts-step-translation-preview").classList.add("hidden");
        });

        $("#btn-tts-preview-submit").addEventListener("click", () => {
            const list = $("#tts-preview-list");
            const customTranslations = {};
            const splitMode = $("#tts-split-paragraphs").checked;
            
            for (const lang of ttsSelectedLangs) {
                const cardBtn = list.querySelector(`.btn-tts-preview-voice-single[data-lang="${lang}"]`);
                if (!cardBtn) continue;
                const card = cardBtn.closest(".translation-preview-card");
                
                if (splitMode) {
                    const compiledVal = [];
                    card.querySelectorAll(".tts-paragraph-row").forEach(row => {
                        const txt = row.querySelector(".tts-paragraph-input").value.trim();
                        const durVal = row.querySelector(".tts-paragraph-dur").value.trim();
                        const dur = durVal ? parseFloat(durVal) : null;
                        
                        const spSel = row.querySelector(".tts-paragraph-speaker-select");
                        let voiceId = null;
                        if (spSel) {
                            const spId = parseInt(spSel.value);
                            const speaker = ttsSpeakers.find(sp => sp.id === spId);
                            if (speaker) voiceId = speaker.voiceId;
                        }
                        
                        compiledVal.push({ text: txt, target_duration: dur, voice_id: voiceId });
                    });
                    customTranslations[lang] = compiledVal;
                } else {
                    const textVal = card.querySelector(".preview-textarea").value.trim();
                    customTranslations[lang] = textVal;
                }
            }
            launchTTSFinal(customTranslations, Array.from(ttsSelectedLangs));
        });

        // Voice Settings sliders
        const sliders = [
            { id: "tts-stability", label: "val-stability", suffix: "%" },
            { id: "tts-similarity", label: "val-similarity", suffix: "%" },
            { id: "tts-style", label: "val-style", suffix: "%" }
        ];

        sliders.forEach(s => {
            const el = document.getElementById(s.id);
            if (el) {
                el.addEventListener("input", () => {
                    document.getElementById(s.label).textContent = el.value + s.suffix;
                });
            }
        });
    }

    // ─── TTS Key Validation ─────────────────────────────────────
    async function validateTTSElKey() {
        const key = $("#tts-elevenlabs-key").value.trim();
        if (!key) return;
        const btn = $("#btn-validate-el-key");
        btn.disabled = true;
        btn.textContent = "...";

        try {
            const resp = await fetch("/api/validate-key", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({api_key: key}),
            });
            const data = await resp.json();
            ttsElKeyValid = !!data.valid;
            if (ttsElKeyValid) {
                localStorage.setItem("elevenlabs_api_key", key);
                if (data.models && Array.isArray(data.models)) {
                    updateModelsUI(data.models);
                }
                loadVoices(key);
            }
        } catch { ttsElKeyValid = false; }

        btn.disabled = false;
        btn.textContent = "Проверить";
        updateTTSKeysStatus();
        updateTTSSteps();
    }

    async function validateTTSOpenaiKey() {
        const key = $("#tts-openai-key").value.trim();
        if (!key) return;
        const btn = $("#btn-validate-openai-key");
        btn.disabled = true;
        btn.textContent = "...";

        try {
            const resp = await fetch("/api/validate-openai-key", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({api_key: key}),
            });
            const data = await resp.json();
            ttsOpenaiKeyValid = !!data.valid;
            if (ttsOpenaiKeyValid) {
                localStorage.setItem("openai_api_key", key);
            }
        } catch { ttsOpenaiKeyValid = false; }

        btn.disabled = false;
        btn.textContent = "Проверить";
        updateTTSKeysStatus();
        updateTTSSteps();
    }

    function updateTTSKeysStatus() {
        const statusEl = $("#tts-keys-status");
        const infoEl = $("#tts-keys-info");
        if (ttsElKeyValid && ttsOpenaiKeyValid) {
            statusEl.textContent = "✓ Оба ключа OK";
            statusEl.className = "step-status valid";
            infoEl.classList.remove("collapsed");
        } else if (ttsElKeyValid || ttsOpenaiKeyValid) {
            const which = ttsElKeyValid ? "ElevenLabs ✓" : "OpenAI ✓";
            statusEl.textContent = which;
            statusEl.className = "step-status";
            infoEl.classList.add("collapsed");
        } else {
            statusEl.textContent = "";
            statusEl.className = "step-status";
            infoEl.classList.add("collapsed");
        }
    }

    // ─── Load Voices ────────────────────────────────────────────
    async function loadVoices(apiKey) {
        const sel = $("#tts-voice-select");
        sel.innerHTML = '<option value="">— Загрузка... —</option>';
        try {
            const resp = await fetch("/api/voices", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({api_key: apiKey}),
            });
            const data = await resp.json();
            ttsVoices = data.voices || [];
            
            // Reset filters to default
            $("#tts-gender-filter").value = "all";
            $("#tts-age-filter").value = "all";
            
            populateFilteredVoices("tts");
            renderSpeaker1Row("tts");
            updateSpeakersState("tts");
        } catch {
            sel.innerHTML = '<option value="">— Ошибка загрузки —</option>';
        }
    }

    // ─── TTS Languages ──────────────────────────────────────────
    function renderTTSLangsGrid() {
        const grid = $("#tts-langs-grid");
        if (!grid) return;
        if (Object.keys(languages).length === 0) return; // Wait for languages
        if (grid.querySelectorAll(".lang-item").length > 0) return; // Already rendered
        
        grid.innerHTML = "";
        for (const [code, lang] of Object.entries(languages)) {
            const item = document.createElement("div");
            item.className = "lang-item";
            item.dataset.code = code;
            item.innerHTML = `
                <div class="lang-checkbox"></div>
                <span class="lang-flag">${lang.flag}</span>
                <div class="lang-info-mini">
                    <span class="lang-name">${lang.name}</span>
                    <span class="lang-code-tag">${code}</span>
                </div>
                <button class="btn-quick-translate" title="Озвучить только этот язык">✨</button>
            `;
            item.addEventListener("click", (e) => {
                if (e.target.closest(".btn-quick-translate")) {
                    e.stopPropagation();
                    launchSingleTTS(code);
                    return;
                }
                toggleTTSLang(code);
            });
            grid.appendChild(item);
        }
    }

    async function launchSingleTTS(code) {
        if (!ttsElKeyValid || !ttsOpenaiKeyValid) {
            alert("Сначала проверьте API-ключи!");
            return;
        }
        const text = $("#tts-text-input").value.trim();
        if (!text) {
            alert("Введите текст!");
            return;
        }
        
        ttsSelectedLangs.clear();
        ttsSelectedLangs.add(code);
        updateTTSLangUI();
        await launchTTS();
    }

    function toggleTTSLang(code) {
        if (ttsSelectedLangs.has(code)) ttsSelectedLangs.delete(code);
        else ttsSelectedLangs.add(code);
        updateTTSLangUI();
        updateTTSSteps();
    }

    function applyTTSPreset(count) {
        ttsSelectedLangs.clear();
        if (count > 0) {
            Object.keys(languages).slice(0, count).forEach(c => ttsSelectedLangs.add(c));
        }
        updateTTSLangUI();
        updateTTSSteps();
    }

    function updateTTSLangUI() {
        const grid = $("#tts-langs-grid");
        if (!grid) return;
        grid.querySelectorAll(".lang-item").forEach(item => {
            const code = item.dataset.code;
            const sel = ttsSelectedLangs.has(code);
            item.classList.toggle("selected", sel);
            item.querySelector(".lang-checkbox").textContent = sel ? "✓" : "";
        });
        $("#tts-selected-count").textContent = ttsSelectedLangs.size;

        $$(".tts-preset").forEach(btn => {
            const countAttr = btn.dataset.count;
            const isAll = countAttr === "all" && ttsSelectedLangs.size === Object.keys(languages).length;
            const isExact = parseInt(countAttr) === ttsSelectedLangs.size;
            btn.classList.toggle("active", isAll || isExact);
        });

        const langsStatus = $("#tts-langs-status");
        if (ttsSelectedLangs.size > 0) {
            langsStatus.textContent = `✓ ${ttsSelectedLangs.size} языков`;
            langsStatus.className = "step-status valid";
        } else {
            langsStatus.textContent = "";
            langsStatus.className = "step-status";
        }
    }

    // ─── TTS Steps Management ───────────────────────────────────
    function updateTTSSteps() {
        const bothKeys = ttsElKeyValid && ttsOpenaiKeyValid;
        const textInput = $("#tts-text-input");
        const hasText = textInput && textInput.value.trim().length > 0;
        const voiceSel = $("#tts-voice-select");
        const hasVoice = voiceSel && voiceSel.value;

        $("#tts-step-text").classList.toggle("disabled", !bothKeys);
        $("#tts-step-langs").classList.toggle("disabled", !bothKeys || !hasText);
        const canLaunch = bothKeys && hasText && hasVoice && ttsSelectedLangs.size > 0;
        $("#tts-step-launch").classList.toggle("disabled", !canLaunch);

        if (canLaunch) {
            const txt = textInput.value.trim();
            $("#tts-summary-text").textContent = txt.length > 80 ? txt.slice(0, 80) + "..." : txt;
            const selectedVoice = ttsVoices.find(v => v.voice_id === voiceSel.value);
            $("#tts-summary-voice").textContent = selectedVoice ? selectedVoice.name : voiceSel.value;
            const langNames = Array.from(ttsSelectedLangs).map(
                c => (languages[c] ? languages[c].flag + " " + languages[c].name : c)
            );
            $("#tts-summary-langs").textContent = langNames.join(", ");

            const est = calculateEstimatedCredits("tts");
            const sumEl = $("#tts-summary-credits");
            if (sumEl) sumEl.textContent = `~${est.credits.toLocaleString()} кредитов`;
            const badgeDetail = $("#tts-credits-detail");
            if (badgeDetail) badgeDetail.textContent = est.text;
        }

        // Text status
        const textStatus = $("#tts-text-status");
        if (hasText) {
            textStatus.textContent = "✓ Текст введён";
            textStatus.className = "step-status valid";
        } else {
            textStatus.textContent = "";
            textStatus.className = "step-status";
        }
    }

    // ─── Launch TTS ─────────────────────────────────────────────
    async function launchTTS() {
        if (!ttsElKeyValid || !ttsOpenaiKeyValid) {
            alert("Сначала проверьте API-ключи!");
            return;
        }
        const text = $("#tts-text-input").value.trim();
        if (!text) {
            alert("Введите текст!");
            return;
        }
        if (ttsSelectedLangs.size === 0) {
            alert("Выберите хотя бы один язык!");
            return;
        }

        const previewChecked = $("#tts-preview-translation") && $("#tts-preview-translation").checked;
        if (previewChecked) {
            const btn = $("#btn-tts-launch");
            btn.disabled = true;
            btn.innerHTML = '<span class="spinner" style="width:18px;height:18px;border-width:2px;"></span> 🤖 ChatGPT переводит...';
            try {
                const resp = await fetch("/api/tts/translate", {
                    method: "POST",
                    headers: {"Content-Type": "application/json"},
                    body: JSON.stringify({
                        openai_key: $("#tts-openai-key").value.trim(),
                        text: cleanTtsScript(text),
                        languages: Array.from(ttsSelectedLangs),
                        source_lang: $("#tts-source-lang").value,
                        translation_mode: $("#tts-trans-mode").value,
                        custom_prompt: $("#tts-custom-prompt") ? $("#tts-custom-prompt").value.trim() : "",
                        glossary: $("#tts-glossary") ? $("#tts-glossary").value.trim() : "",
                        openai_model: $("#tts-openai-model") ? $("#tts-openai-model").value : "gpt-6-luna",
                        split_by_paragraphs: $("#tts-split-paragraphs").checked,
                    }),
                });
                const data = await resp.json();
                if (data.error) {
                    alert("Ошибка перевода: " + data.error);
                    btn.disabled = false;
                    btn.innerHTML = '<span class="btn-launch-icon">✨</span> Перевести и озвучить';
                    return;
                }
                btn.disabled = false;
                btn.innerHTML = '<span class="btn-launch-icon">✨</span> Перевести и озвучить';
                showTTSPreview(data.translations);
            } catch (err) {
                alert("Ошибка перевода: " + err.message);
                btn.disabled = false;
                btn.innerHTML = '<span class="btn-launch-icon">✨</span> Перевести и озвучить';
            }
            return;
        }

        await launchTTSFinal(null, Array.from(ttsSelectedLangs));
    }

    let lastTtsPayload = null;

    async function launchTTSFinal(customTranslations, languagesList) {
        const btn = $("#btn-tts-launch");
        btn.disabled = true;
        btn.innerHTML = '<span class="spinner" style="width:18px;height:18px;border-width:2px;"></span> Отправка...';

        const payload = {
            elevenlabs_key: $("#tts-elevenlabs-key").value.trim(),
            openai_key: $("#tts-openai-key").value.trim(),
            text: $("#tts-text-input").value.trim(),
            languages: languagesList,
            source_lang: $("#tts-source-lang").value,
            translation_mode: $("#tts-trans-mode").value,
            custom_prompt: $("#tts-custom-prompt") ? $("#tts-custom-prompt").value.trim() : "",
            glossary: $("#tts-glossary") ? $("#tts-glossary").value.trim() : "",
            openai_model: $("#tts-openai-model") ? $("#tts-openai-model").value : "gpt-6-luna",
            voice_id: $("#tts-voice-select").value,
            model_id: $("#tts-model-select").value,
            stability: parseFloat($("#tts-stability").value) / 100,
            similarity: parseFloat($("#tts-similarity").value) / 100,
            style: parseFloat($("#tts-style").value) / 100,
            use_boost: $("#tts-use-boost").checked,
            use_dialogue_api: $("#tts-use-dialogue") ? $("#tts-use-dialogue").checked : false,
            speaker_voices: getSpeakerVoicesMap("tts"),
            speed: parseFloat($("#tts-speed").value) || 1.0,
            target_duration: $("#tts-target-duration").value ? parseFloat($("#tts-target-duration").value) : null,
            max_words_per_sub: domTTSMaxWordsSlider ? parseInt(domTTSMaxWordsSlider.value) : 0,
            sub_options: getSmartSubOptions("tts"),
            translations: customTranslations,
            split_by_paragraphs: $("#tts-split-paragraphs").checked,
            create_subtitles: $("#tts-create-subtitles").checked
        };
        lastTtsPayload = JSON.parse(JSON.stringify(payload));

        try {
            const resp = await fetch("/api/tts/start", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify(payload),
            });
            const data = await resp.json();
            if (data.error) {
                alert("Ошибка: " + data.error);
                btn.disabled = false;
                btn.innerHTML = '<span class="btn-launch-icon">✨</span> Перевести и озвучить';
                return;
            }
            $("#tts-step-translation-preview").classList.add("hidden");
            ttsSessionId = data.session_id;
            showTTSProgress(data.languages);
            startTTSPolling();
        } catch (err) {
            alert("Ошибка: " + err.message);
            btn.disabled = false;
            btn.innerHTML = '<span class="btn-launch-icon">✨</span> Перевести и озвучить';
        }
    }

    function showTTSPreview(translations) {
        const list = $("#tts-preview-list");
        list.innerHTML = "";
        ttsPreviewTranslations = translations;

        const splitMode = $("#tts-split-paragraphs").checked;
        const originalScript = $("#tts-text-input").value.trim();
        const paraSpeakerIds = parseTtsSpeakersFromScript(originalScript);

        for (const [lang, text] of Object.entries(translations)) {
            const info = languages[lang] || {flag: "🌐", name: lang};
            const card = document.createElement("div");
            card.className = "translation-preview-card";
            card.style = "background: rgba(255,255,255,0.02); border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 14px; display: flex; flex-direction: column; gap: 8px;";
            
            let innerContent = `
                <div style="display: flex; align-items: center; justify-content: space-between;">
                    <div style="display: flex; align-items: center; gap: 8px;">
                        <span style="font-size: 1.3rem;">${info.flag}</span>
                        <span style="font-weight: 600; font-size: 0.88rem;">${info.name}</span>
                    </div>
                    <button class="btn btn-preset btn-tts-preview-voice-single" style="padding: 4px 8px; font-size: 0.75rem;" data-lang="${lang}">Озвучить этот язык</button>
                </div>
            `;

            if (splitMode) {
                // Split paragraphs by newline to render separate editing rows
                const paragraphs = text.split("\n").map(p => p.trim()).filter(p => p.length > 0);
                innerContent += `<div class="tts-paragraphs-container" style="display: flex; flex-direction: column; gap: 10px; margin-top: 6px;">`;
                paragraphs.forEach((paraText, idx) => {
                    let speakerOptions = "";
                    ttsSpeakers.forEach(sp => {
                        const selected = sp.id === paraSpeakerIds[idx] ? "selected" : "";
                        speakerOptions += `<option value="${sp.id}" ${selected}>${escapeHtml(sp.name)}</option>`;
                    });

                    innerContent += `
                        <div class="tts-paragraph-row" style="display: flex; gap: 12px; align-items: flex-start; background: rgba(255,255,255,0.01); border: 1px solid rgba(255,255,255,0.03); border-radius: var(--radius-xs); padding: 8px;">
                            <div style="display: flex; flex-direction: column; gap: 4px; align-items: center; justify-content: center; min-width: 32px; padding-top: 8px;">
                                <span style="font-size: 0.75rem; color: rgba(255,255,255,0.3); font-weight: 600;">№${idx + 1}</span>
                            </div>
                            <div style="display: flex; flex-direction: column; gap: 4px; width: 110px;">
                                <span style="font-size: 0.7rem; color: rgba(255,255,255,0.4); font-weight: 600; text-align: center;">Спикер</span>
                                <select class="tts-paragraph-speaker-select hybrid-segment-speaker-select" style="width: 100%;" data-index="${idx}">
                                    ${speakerOptions}
                                </select>
                            </div>
                            <div style="flex: 1;">
                                <textarea class="tts-paragraph-input" style="width: 100%; min-height: 40px; height: auto; padding: 8px; background: rgba(0,0,0,0.25); border: 1px solid var(--border); border-radius: var(--radius-xs); color: var(--text-primary); font-family: var(--font); font-size: 0.85rem; resize: none; overflow-y: hidden; outline: none; line-height: 1.4;" placeholder="Текст абзаца...">${paraText}</textarea>
                            </div>
                            <div style="display: flex; flex-direction: column; gap: 4px; width: 90px;">
                                <span style="font-size: 0.7rem; color: rgba(255,255,255,0.4); font-weight: 600; text-align: center;">Время (сек)</span>
                                <input type="number" step="0.1" min="0" class="tts-paragraph-dur" style="width: 100%; background: rgba(0,0,0,0.25); border: 1px solid var(--border); border-radius: var(--radius-xs); color: var(--text-primary); padding: 4px 8px; text-align: center; font-size: 0.8rem; font-weight: 600;" placeholder="Авто">
                            </div>
                        </div>
                    `;
                });
                innerContent += `</div>`;
            } else {
                innerContent += `
                    <textarea class="tts-textarea preview-textarea" style="width: 100%; min-height: 80px; padding: 10px; background: rgba(0,0,0,0.2); border: 1px solid var(--border); border-radius: var(--radius-xs); color: var(--text-primary); font-family: var(--font); font-size: 0.85rem; resize: none; overflow-y: hidden; outline: none; line-height: 1.4;" data-lang="${lang}">${text}</textarea>
                `;
            }

            card.innerHTML = innerContent;
            list.appendChild(card);
        }

        $("#tts-step-translation-preview").classList.remove("hidden");
        $("#tts-step-translation-preview").scrollIntoView({behavior: "smooth"});

        // Auto-expand textareas for visual premium quality
        list.querySelectorAll(".tts-paragraph-input, .preview-textarea").forEach(ta => {
            const adjustHeight = () => {
                ta.style.height = 'auto';
                ta.style.height = ta.scrollHeight + 'px';
            };
            ta.addEventListener("input", adjustHeight);
            // Pre-expand instantly
            setTimeout(adjustHeight, 0);
        });

        // Add listeners for individual voicing buttons
        list.querySelectorAll(".btn-tts-preview-voice-single").forEach(btn => {
            btn.addEventListener("click", () => {
                const lang = btn.dataset.lang;
                const card = btn.closest(".translation-preview-card");
                
                let compiledVal;
                if (splitMode) {
                    compiledVal = [];
                    card.querySelectorAll(".tts-paragraph-row").forEach(row => {
                        const txt = row.querySelector(".tts-paragraph-input").value.trim();
                        const durVal = row.querySelector(".tts-paragraph-dur").value.trim();
                        const dur = durVal ? parseFloat(durVal) : null;
                        
                        const spSel = row.querySelector(".tts-paragraph-speaker-select");
                        let voiceId = null;
                        if (spSel) {
                            const spId = parseInt(spSel.value);
                            const speaker = ttsSpeakers.find(sp => sp.id === spId);
                            if (speaker) voiceId = speaker.voiceId;
                        }
                        
                        compiledVal.push({ text: txt, target_duration: dur, voice_id: voiceId });
                    });
                } else {
                    compiledVal = card.querySelector(".preview-textarea").value.trim();
                }
                
                launchTTSFinal({ [lang]: compiledVal }, [lang]);
            });
        });
    }

    // ─── TTS Progress ───────────────────────────────────────────
    function showTTSProgress(langs) {
        $$(".tts-section.step").forEach(s => s.classList.add("disabled"));
        const progressEl = $("#tts-step-progress");
        progressEl.classList.remove("hidden");
        progressEl.scrollIntoView({behavior: "smooth"});

        const grid = $("#tts-progress-grid");
        grid.innerHTML = "";
        for (const lang of langs) {
            const info = languages[lang] || {flag: "🌐", name: lang};
            const card = document.createElement("div");
            card.className = "progress-card";
            card.id = `tts-progress-${lang}`;
            card.innerHTML = `
                <div class="progress-card-top">
                    <div class="progress-lang-row">
                        <span class="progress-code-badge">${lang.toUpperCase()}</span>
                        <span class="progress-lang-name">${info.name}</span>
                    </div>
                    <span class="progress-status-badge" id="tts-status-text-${lang}">В очереди...</span>
                </div>
                <div class="tts-translated-text" id="tts-translated-${lang}" style="display:none; margin: 4px 0; font-size: 0.78rem; color: rgba(255,255,255,0.7); background: rgba(0,0,0,0.2); padding: 6px 8px; border-radius: 4px;"></div>
                <div class="progress-actions" id="tts-actions-${lang}"></div>
            `;
            grid.appendChild(card);
        }
        updateTTSProgressBar(0, langs.length);
    }

    function startTTSPolling() {
        if (ttsPollTimer) clearInterval(ttsPollTimer);
        ttsPollTimer = setInterval(pollTTSStatus, 2500);
        pollTTSStatus();
    }

    async function pollTTSStatus() {
        if (!ttsSessionId) return;
        try {
            const resp = await fetch(`/api/tts/status/${ttsSessionId}`);
            const data = await resp.json();
            if (data.error) return;

            let completed = 0, failed = 0, total = Object.keys(data).length;

            for (const [lang, info] of Object.entries(data)) {
                const card = $(`#tts-progress-${lang}`);
                const statusEl = $(`#tts-status-text-${lang}`);
                const actionsEl = $(`#tts-actions-${lang}`);
                const translatedEl = $(`#tts-translated-${lang}`);
                if (!card || !statusEl) continue;

                card.classList.remove("processing", "completed", "failed");

                // Show translated text if available
                if (info.translated_text && translatedEl) {
                    translatedEl.style.display = "block";
                    translatedEl.textContent = info.translated_text.length > 100
                        ? info.translated_text.slice(0, 100) + "..."
                        : info.translated_text;
                }

                switch (info.status) {
                    case "queued":
                        statusEl.textContent = "В очереди...";
                        break;
                    case "translating":
                        card.classList.add("processing");
                        statusEl.textContent = "🤖 Переводится...";
                        break;
                    case "generating":
                        card.classList.add("processing");
                        statusEl.textContent = "🎙️ Озвучивается...";
                        break;
                    case "completed":
                        card.classList.add("completed");
                        statusEl.textContent = "✓ Готово";
                        completed++;
                        if (!actionsEl.hasChildNodes()) {
                            const mediaUrl = `/api/tts/download/${ttsSessionId}/${lang}`;
                            let buttons = `<audio controls preload="none" class="card-audio-player" src="${mediaUrl}?inline=1"></audio>`;
                            buttons += `<a class="btn-download btn-download-primary" href="${mediaUrl}" download><span>🎵</span> Скачать MP3</a>`;
                            if (info.has_srt) {
                                buttons += ` <a class="btn-download" href="/api/tts/transcript/${ttsSessionId}/${lang}" download><span>📝</span> SRT</a>`;
                            }
                            buttons += ` <button class="btn-download btn-regenerate" onclick="window.regenerateTTSLang('${lang}')" type="button" title="Перегенерировать только этот язык"><span>🔄</span></button>`;
                            buttons += ` <button class="btn-download btn-folder" onclick="openOutputFolder('${ttsSessionId}')" type="button" title="Открыть папку в Проводнике Windows"><span>📂</span> Папка</button>`;
                            actionsEl.innerHTML = buttons;
                        }
                        break;
                    case "failed":
                        card.classList.add("failed");
                        statusEl.textContent = "✕ " + (info.error || "Ошибка");
                        failed++;
                        if (!actionsEl.querySelector(".btn-regenerate")) {
                            actionsEl.innerHTML = `<button class="btn-download btn-regenerate" onclick="window.regenerateTTSLang('${lang}')" type="button"><span>🔄</span> Повторить</button>`;
                        }
                        break;
                }
            }

            updateTTSProgressBar(completed + failed, total);

            if (completed + failed === total) {
                clearInterval(ttsPollTimer);
                ttsPollTimer = null;
                $("#tts-progress-subtitle").innerHTML = `Завершено: ${completed} готово, ${failed} ошибок &nbsp;&bull;&nbsp; <a href="javascript:void(0)" onclick="openOutputFolder('${ttsSessionId}')" style="color: #10b981; text-decoration: underline; font-weight: 600;">📂 Открыть папку outputs</a>`;
                const btn = $("#btn-tts-launch");
                btn.disabled = false;
                btn.innerHTML = '<span class="btn-launch-icon">✨</span> Запустить снова';
                $$(".tts-section.step").forEach(s => s.classList.remove("disabled"));
                updateTTSSteps();
            } else {
                $("#tts-progress-subtitle").textContent = `Обработка: ${completed} из ${total}...`;
            }
        } catch (err) {
            console.error("TTS poll error:", err);
        }
    }

    function updateTTSProgressBar(done, total) {
        const pct = total > 0 ? Math.round((done / total) * 100) : 0;
        $("#tts-progress-bar").style.width = pct + "%";
        $("#tts-progress-text").textContent = `${done} / ${total}`;
    }

    // ═══════════════════════════════════════════════════════════════
    // ─── HYBRID MODE ──────────────────────────────────────────────
    // ═══════════════════════════════════════════════════════════════

    let hybridElKeyValid = false;
    let hybridOaiKeyValid = false;
    let hybridFile = null;
    let hybridSelectedLangs = new Set();
    let hybridSessionId = null;
    let hybridPollTimer = null;
    let hybridVoices = [];

    function initHybridMode() {
        const savedEl = localStorage.getItem("elevenlabs_api_key");
        const savedOai = localStorage.getItem("openai_api_key");
        if (savedEl) $("#hybrid-elevenlabs-key").value = savedEl;
        if (savedOai) $("#hybrid-openai-key").value = savedOai;

        renderHybridLangsGrid();
        setupHybridEvents();

        if (savedEl) validateHybridElKey();
        if (savedOai) validateHybridOaiKey();
    }

    let hybridEventsSetup = false;
    function setupHybridEvents() {
        if (hybridEventsSetup) return;
        hybridEventsSetup = true;

        $("#btn-validate-hybrid-el").addEventListener("click", validateHybridElKey);
        $("#btn-validate-hybrid-oai").addEventListener("click", validateHybridOaiKey);

        // File upload
        const zone = $("#hybrid-upload-zone");
        const fileInput = $("#hybrid-file-input");
        zone.addEventListener("click", () => fileInput.click());
        zone.addEventListener("dragover", e => { e.preventDefault(); zone.classList.add("drag-over"); });
        zone.addEventListener("dragleave", () => zone.classList.remove("drag-over"));
        zone.addEventListener("drop", e => {
            e.preventDefault(); zone.classList.remove("drag-over");
            if (e.dataTransfer.files.length) setHybridFile(e.dataTransfer.files[0]);
        });
        fileInput.addEventListener("change", () => {
            if (fileInput.files.length) setHybridFile(fileInput.files[0]);
        });
        $("#btn-hybrid-remove-file").addEventListener("click", () => {
            hybridFile = null;
            $("#hybrid-file-info").classList.add("collapsed");
            $("#hybrid-upload-zone").classList.remove("collapsed");
            updateHybridSteps();
        });

        // Speed
        const hSpd = $("#hybrid-speed");
        hSpd.addEventListener("input", () => {
            const val = parseFloat(hSpd.value);
            const lbl = $("#hybrid-speed-label");
            lbl.textContent = val.toFixed(2) + "×";
            lbl.style.color = val < 0.95 ? "#60a5fa" : val > 1.05 ? "#fbbf24" : "#f59e0b";
        });

        const hDur = $("#hybrid-target-duration");
        if (hDur) {
            hDur.addEventListener("input", () => {
                const hint = $("#hybrid-duration-hint");
                if (hint) hint.style.display = hDur.value ? "block" : "none";
            });
        }

        // Hybrid Subtitle controls toggle visibility
        const hybridCreateSubsCheck = $("#hybrid-create-subtitles");
        if (hybridCreateSubsCheck) {
            const toggleWrapper = () => {
                const wrapper = $("#hybrid-subtitle-controls-wrapper");
                if (wrapper) {
                    wrapper.style.display = hybridCreateSubsCheck.checked ? "flex" : "none";
                }
            };
            hybridCreateSubsCheck.addEventListener("change", toggleWrapper);
            toggleWrapper(); // run once initially
        }

        // Presets
        $$(".hybrid-preset").forEach(btn => {
            btn.addEventListener("click", () => {
                const countAttr = btn.dataset.count;
                applyHybridPreset(countAttr === "all" ? 999 : parseInt(countAttr));
            });
        });

        const hyModelSel = $("#hybrid-model-select");
        if (hyModelSel) {
            hyModelSel.addEventListener("change", () => updateHybridSteps());
        }
        const hyTransMode = $("#hybrid-trans-mode");
        const hyCustomWrap = $("#hybrid-custom-prompt-wrap");
        if (hyTransMode && hyCustomWrap) {
            hyTransMode.addEventListener("change", () => {
                hyCustomWrap.classList.toggle("hidden", hyTransMode.value !== "custom");
            });
        }

        // Launch
        $("#btn-hybrid-launch").addEventListener("click", launchHybrid);

        $("#btn-hybrid-preview-cancel").addEventListener("click", () => {
            $("#hybrid-step-translation-preview").classList.add("hidden");
        });

        $("#btn-hybrid-preview-submit").addEventListener("click", () => {
            const compiled = getCompiledHybridTranslations();
            launchHybridFinal(compiled, Array.from(hybridSelectedLangs));
        });

        // Hybrid Voice Settings sliders
        const hSliders = [
            { id: "hybrid-stability", label: "val-hybrid-stability", suffix: "%" },
            { id: "hybrid-similarity", label: "val-hybrid-similarity", suffix: "%" },
            { id: "hybrid-style", label: "val-hybrid-style", suffix: "%" }
        ];

        hSliders.forEach(s => {
            const el = document.getElementById(s.id);
            if (el) {
                el.addEventListener("input", () => {
                    document.getElementById(s.label).textContent = el.value + s.suffix;
                });
            }
        });

        // Hybrid Voice filter events
        const hyGenFilter = $("#hybrid-gender-filter");
        if (hyGenFilter) {
            hyGenFilter.addEventListener("change", () => populateFilteredVoices("hybrid"));
        }
        const hyAgeFilter = $("#hybrid-age-filter");
        if (hyAgeFilter) {
            hyAgeFilter.addEventListener("change", () => populateFilteredVoices("hybrid"));
        }
        const btnHyPreview = $("#btn-hybrid-voice-preview");
        if (btnHyPreview) {
            btnHyPreview.addEventListener("click", () => toggleVoicePreview("hybrid"));
        }
        const hyVoiceSel = $("#hybrid-voice-select");
        if (hyVoiceSel) {
            hyVoiceSel.addEventListener("change", () => {
                stopActivePreview();
                updateHybridSteps();
                updateSpeakersState("hybrid");
            });
        }

        const btnHyAddSpeaker = $("#btn-hybrid-add-speaker");
        if (btnHyAddSpeaker) {
            btnHyAddSpeaker.addEventListener("click", () => {
                renderSpeakerRow("hybrid", hybridNextSpeakerId++);
            });
        }
    }

    function setHybridFile(file) {
        hybridFile = file;
        hybridFileDuration = null;
        $("#hybrid-file-name").textContent = file.name;
        const mb = (file.size / 1024 / 1024).toFixed(1);
        $("#hybrid-file-size").textContent = mb + " MB";
        $("#hybrid-file-info").classList.remove("collapsed");
        $("#hybrid-upload-zone").classList.add("collapsed");
        $("#hybrid-file-status").textContent = "✓ Файл загружен";
        $("#hybrid-file-status").className = "step-status valid";

        detectMediaDuration(file, (dur) => {
            hybridFileDuration = dur;
            updateHybridSteps();
        });

        updateHybridSteps();
    }

    async function validateHybridElKey() {
        const key = $("#hybrid-elevenlabs-key").value.trim();
        if (!key) return;
        const btn = $("#btn-validate-hybrid-el");
        btn.disabled = true; btn.textContent = "...";
        try {
            const resp = await fetch("/api/validate-key", { method: "POST",
                headers: {"Content-Type": "application/json"}, body: JSON.stringify({api_key: key}) });
            const data = await resp.json();
            hybridElKeyValid = !!data.valid;
            if (hybridElKeyValid) {
                localStorage.setItem("elevenlabs_api_key", key);
                if (data.models && Array.isArray(data.models)) {
                    updateModelsUI(data.models);
                }
                loadHybridVoices(key);
            }
        } catch { hybridElKeyValid = false; }
        btn.disabled = false; btn.textContent = "Проверить";
        updateHybridKeysStatus(); updateHybridSteps();
    }

    async function validateHybridOaiKey() {
        const key = $("#hybrid-openai-key").value.trim();
        if (!key) return;
        const btn = $("#btn-validate-hybrid-oai");
        btn.disabled = true; btn.textContent = "...";
        try {
            const resp = await fetch("/api/validate-openai-key", { method: "POST",
                headers: {"Content-Type": "application/json"}, body: JSON.stringify({api_key: key}) });
            const data = await resp.json();
            hybridOaiKeyValid = !!data.valid;
            if (hybridOaiKeyValid) localStorage.setItem("openai_api_key", key);
        } catch { hybridOaiKeyValid = false; }
        btn.disabled = false; btn.textContent = "Проверить";
        updateHybridKeysStatus(); updateHybridSteps();
    }

    function updateHybridKeysStatus() {
        const st = $("#hybrid-keys-status");
        const info = $("#hybrid-keys-info");
        if (hybridElKeyValid && hybridOaiKeyValid) {
            st.textContent = "✓ Оба ключа OK"; st.className = "step-status valid";
            info.classList.remove("collapsed");
        } else {
            st.textContent = hybridElKeyValid ? "ElevenLabs ✓" : hybridOaiKeyValid ? "OpenAI ✓" : "";
            st.className = "step-status"; info.classList.add("collapsed");
        }
    }

    async function loadHybridVoices(apiKey) {
        const sel = $("#hybrid-voice-select");
        sel.innerHTML = '<option value="">— Загрузка... —</option>';
        try {
            const resp = await fetch("/api/voices", { method: "POST",
                headers: {"Content-Type": "application/json"}, body: JSON.stringify({api_key: apiKey}) });
            const data = await resp.json();
            hybridVoices = data.voices || [];
            
            // Reset filters to default
            $("#hybrid-gender-filter").value = "all";
            $("#hybrid-age-filter").value = "all";
            
            populateFilteredVoices("hybrid");
            renderSpeaker1Row("hybrid");
            updateSpeakersState("hybrid");
        } catch { sel.innerHTML = '<option value="">— Ошибка —</option>'; }
    }

    function renderHybridLangsGrid() {
        const grid = $("#hybrid-langs-grid");
        if (!grid) return;
        if (Object.keys(languages).length === 0) return; // Wait for languages
        if (grid.querySelectorAll(".lang-item").length > 0) return; // Already rendered

        grid.innerHTML = "";
        for (const [code, lang] of Object.entries(languages)) {
            const item = document.createElement("div");
            item.className = "lang-item";
            item.dataset.code = code;
            item.innerHTML = `
                <div class="lang-checkbox"></div>
                <span class="lang-flag">${lang.flag}</span>
                <div class="lang-info-mini">
                    <span class="lang-name">${lang.name}</span>
                    <span class="lang-code-tag">${code}</span>
                </div>
                <button class="btn-quick-translate" title="Запустить гибрид только для этого языка">🔄</button>
            `;
            item.addEventListener("click", (e) => {
                if (e.target.closest(".btn-quick-translate")) {
                    e.stopPropagation();
                    launchSingleHybrid(code);
                    return;
                }
                if (hybridSelectedLangs.has(code)) hybridSelectedLangs.delete(code);
                else hybridSelectedLangs.add(code);
                updateHybridLangUI(); updateHybridSteps();
            });
            grid.appendChild(item);
        }
    }

    async function launchSingleHybrid(code) {
        if (!hybridElKeyValid || !hybridOaiKeyValid || !hybridFile) {
            alert("Проверьте ключи и загрузите файл!");
            return;
        }
        hybridSelectedLangs.clear();
        hybridSelectedLangs.add(code);
        updateHybridLangUI();
        await launchHybrid();
    }

    function applyHybridPreset(count) {
        hybridSelectedLangs.clear();
        if (count > 0) Object.keys(languages).slice(0, count).forEach(c => hybridSelectedLangs.add(c));
        updateHybridLangUI(); updateHybridSteps();
    }

    function updateHybridLangUI() {
        $("#hybrid-langs-grid").querySelectorAll(".lang-item").forEach(item => {
            const sel = hybridSelectedLangs.has(item.dataset.code);
            item.classList.toggle("selected", sel);
            item.querySelector(".lang-checkbox").textContent = sel ? "✓" : "";
        });
        $("#hybrid-selected-count").textContent = hybridSelectedLangs.size;
        $$(".hybrid-preset").forEach(btn => {
            const countAttr = btn.dataset.count;
            const isAll = countAttr === "all" && hybridSelectedLangs.size === Object.keys(languages).length;
            const isExact = parseInt(countAttr) === hybridSelectedLangs.size;
            btn.classList.toggle("active", isAll || isExact);
        });
        const st = $("#hybrid-langs-status");
        if (hybridSelectedLangs.size > 0) { st.textContent = `✓ ${hybridSelectedLangs.size} языков`; st.className = "step-status valid"; }
        else { st.textContent = ""; st.className = "step-status"; }
    }

    function updateHybridSteps() {
        const bothKeys = hybridElKeyValid && hybridOaiKeyValid;
        const hasFile = !!hybridFile;
        const hasVoice = !!($("#hybrid-voice-select").value);

        $("#hybrid-step-file").classList.toggle("disabled", !bothKeys);
        $("#hybrid-step-langs").classList.toggle("disabled", !bothKeys || !hasFile);
        const canLaunch = bothKeys && hasFile && hasVoice && hybridSelectedLangs.size > 0;
        $("#hybrid-step-launch").classList.toggle("disabled", !canLaunch);

        if (canLaunch) {
            $("#hybrid-summary-file").textContent = hybridFile.name;
            const sv = hybridVoices.find(v => v.voice_id === $("#hybrid-voice-select").value);
            $("#hybrid-summary-voice").textContent = sv ? sv.name : "—";
            const lns = Array.from(hybridSelectedLangs).map(c => (languages[c] ? languages[c].flag + " " + languages[c].name : c));
            $("#hybrid-summary-langs").textContent = lns.join(", ");

            const est = calculateEstimatedCredits("hybrid");
            const sumEl = $("#hybrid-summary-credits");
            if (sumEl) sumEl.textContent = `~${est.credits.toLocaleString()} кредитов`;
            const badgeDetail = $("#hybrid-credits-detail");
            if (badgeDetail) badgeDetail.textContent = est.text;
        }
    }

    let hybridPreviewData = null;

    async function launchHybrid() {
        if (!hybridElKeyValid || !hybridOaiKeyValid || !hybridFile) {
            alert("Проверьте ключи и загрузите файл!");
            return;
        }
        if (hybridSelectedLangs.size === 0) {
            alert("Выберите хотя бы один язык!");
            return;
        }

        const previewChecked = $("#hybrid-preview-translation") && $("#hybrid-preview-translation").checked;
        if (previewChecked) {
            const btn = $("#btn-hybrid-launch");
            btn.disabled = true;
            btn.innerHTML = '<span class="spinner" style="width:18px;height:18px;border-width:2px;"></span> 🎧 Whisper + 🤖 ChatGPT...';

            const fd = new FormData();
            fd.append("file", hybridFile);
            fd.append("openai_key", $("#hybrid-openai-key").value.trim());
            fd.append("elevenlabs_key", $("#hybrid-elevenlabs-key").value.trim());
            fd.append("languages", Array.from(hybridSelectedLangs).join(","));
            fd.append("source_lang", $("#hybrid-source-lang").value);
            fd.append("translation_mode", $("#hybrid-trans-mode").value);
            fd.append("custom_prompt", $("#hybrid-custom-prompt") ? $("#hybrid-custom-prompt").value.trim() : "");
            fd.append("glossary", $("#hybrid-glossary") ? $("#hybrid-glossary").value.trim() : "");
            fd.append("openai_model", $("#hybrid-openai-model") ? $("#hybrid-openai-model").value : "gpt-6-luna");
            fd.append("stt_engine", $("#hybrid-stt-engine") ? $("#hybrid-stt-engine").value : "scribe_v2");
            fd.append("diarize", $("#hybrid-diarize") && $("#hybrid-diarize").checked ? "true" : "false");
            fd.append("isolate_voice", $("#hybrid-isolate-voice") && $("#hybrid-isolate-voice").checked ? "true" : "false");

            try {
                const resp = await fetch("/api/hybrid/translate", { method: "POST", body: fd });
                const data = await resp.json();
                if (data.error) {
                    alert("Ошибка перевода: " + data.error);
                    btn.disabled = false;
                    btn.innerHTML = '<span class="btn-launch-icon">🔄</span> Запустить гибридный дубляж';
                    return;
                }
                btn.disabled = false;
                btn.innerHTML = '<span class="btn-launch-icon">🔄</span> Запустить гибридный дубляж';
                showHybridPreview(data);
            } catch (err) {
                alert("Ошибка перевода: " + err.message);
                btn.disabled = false;
                btn.innerHTML = '<span class="btn-launch-icon">🔄</span> Запустить гибридный дубляж';
            }
            return;
        }

        await launchHybridFinal(null, Array.from(hybridSelectedLangs));
    }

    let lastHybridConfig = null;

    async function launchHybridFinal(customTranslations, languagesList) {
        const btn = $("#btn-hybrid-launch");
        btn.disabled = true;
        btn.innerHTML = '<span class="spinner" style="width:18px;height:18px;border-width:2px;"></span> Отправка...';

        const fd = new FormData();
        if (hybridPreviewData && hybridPreviewData.file_path) {
            fd.append("file_path", hybridPreviewData.file_path);
        } else {
            fd.append("file", hybridFile);
        }
        fd.append("elevenlabs_key", $("#hybrid-elevenlabs-key").value.trim());
        fd.append("openai_key", $("#hybrid-openai-key").value.trim());
        fd.append("languages", languagesList.join(","));
        fd.append("source_lang", $("#hybrid-source-lang").value);
        fd.append("translation_mode", $("#hybrid-trans-mode").value);
        fd.append("custom_prompt", $("#hybrid-custom-prompt") ? $("#hybrid-custom-prompt").value.trim() : "");
        fd.append("glossary", $("#hybrid-glossary") ? $("#hybrid-glossary").value.trim() : "");
        fd.append("openai_model", $("#hybrid-openai-model") ? $("#hybrid-openai-model").value : "gpt-6-luna");
        fd.append("stt_engine", $("#hybrid-stt-engine") ? $("#hybrid-stt-engine").value : "scribe_v2");
        fd.append("diarize", $("#hybrid-diarize") && $("#hybrid-diarize").checked ? "true" : "false");
        fd.append("isolate_voice", $("#hybrid-isolate-voice") && $("#hybrid-isolate-voice").checked ? "true" : "false");
        fd.append("speaker_voices", JSON.stringify(getSpeakerVoicesMap("hybrid")));
        fd.append("voice_id", $("#hybrid-voice-select").value);
        fd.append("model_id", $("#hybrid-model-select").value);
        fd.append("stability", parseFloat($("#hybrid-stability").value) / 100);
        fd.append("similarity", parseFloat($("#hybrid-similarity").value) / 100);
        fd.append("style", parseFloat($("#hybrid-style").value) / 100);
        fd.append("use_boost", $("#hybrid-use-boost").checked ? "true" : "false");
        fd.append("speed", $("#hybrid-speed").value);
        const dur = $("#hybrid-target-duration").value;
        if (dur) fd.append("target_duration", dur);
        fd.append("max_words_per_sub", domHybridMaxWordsSlider ? domHybridMaxWordsSlider.value : "0");
        const hybridSubOpts = getSmartSubOptions("hybrid");
        fd.append("sub_options", JSON.stringify(hybridSubOpts));
        fd.append("create_subtitles", $("#hybrid-create-subtitles").checked ? "true" : "false");

        if (customTranslations) {
            fd.append("translations", JSON.stringify(customTranslations));
        }

        lastHybridConfig = {
            elevenlabs_key: $("#hybrid-elevenlabs-key").value.trim(),
            openai_key: $("#hybrid-openai-key").value.trim(),
            file_path: (hybridPreviewData && hybridPreviewData.file_path) ? hybridPreviewData.file_path : "",
            source_lang: $("#hybrid-source-lang").value,
            translation_mode: $("#hybrid-trans-mode").value,
            custom_prompt: $("#hybrid-custom-prompt") ? $("#hybrid-custom-prompt").value.trim() : "",
            glossary: $("#hybrid-glossary") ? $("#hybrid-glossary").value.trim() : "",
            openai_model: $("#hybrid-openai-model") ? $("#hybrid-openai-model").value : "gpt-6-luna",
            stt_engine: $("#hybrid-stt-engine") ? $("#hybrid-stt-engine").value : "scribe_v2",
            diarize: $("#hybrid-diarize") ? $("#hybrid-diarize").checked : true,
            isolate_voice: $("#hybrid-isolate-voice") ? $("#hybrid-isolate-voice").checked : false,
            speaker_voices: getSpeakerVoicesMap("hybrid"),
            voice_id: $("#hybrid-voice-select").value,
            model_id: $("#hybrid-model-select").value,
            stability: parseFloat($("#hybrid-stability").value) / 100,
            similarity: parseFloat($("#hybrid-similarity").value) / 100,
            style: parseFloat($("#hybrid-style").value) / 100,
            use_boost: $("#hybrid-use-boost").checked,
            speed: parseFloat($("#hybrid-speed").value) || 1.0,
            target_duration: dur ? parseFloat(dur) : null,
            max_words_per_sub: domHybridMaxWordsSlider ? parseInt(domHybridMaxWordsSlider.value) : 0,
            sub_options: hybridSubOpts,
            create_subtitles: $("#hybrid-create-subtitles").checked,
            translations: customTranslations || null,
        };

        try {
            const resp = await fetch("/api/hybrid/start", { method: "POST", body: fd });
            const data = await resp.json();
            if (data.error) {
                alert("Ошибка: " + data.error);
                btn.disabled = false;
                btn.innerHTML = '<span class="btn-launch-icon">🔄</span> Запустить гибридный дубляж';
                return;
            }
            $("#hybrid-step-translation-preview").classList.add("hidden");
            hybridSessionId = data.session_id;
            if (data.file_path && lastHybridConfig) {
                lastHybridConfig.file_path = data.file_path;
            }
            showHybridProgress(data.languages);
            startHybridPolling();
        } catch (err) {
            alert("Ошибка: " + err.message);
            btn.disabled = false;
            btn.innerHTML = '<span class="btn-launch-icon">🔄</span> Запустить гибридный дубляж';
        }
    }

    function showHybridPreview(data) {
        const list = $("#hybrid-preview-list");
        list.innerHTML = "";
        hybridPreviewData = data;

        // Автоматически создаём строки спикеров, если Scribe v2 нашёл > 1 speaker_id
        const detectedSpeakers = [];
        const srcSegs = data.segments || [];
        srcSegs.forEach(s => {
            if (s.speaker_id && !detectedSpeakers.includes(s.speaker_id)) {
                detectedSpeakers.push(s.speaker_id);
            }
        });
        while (hybridSpeakers.length < detectedSpeakers.length) {
            renderSpeakerRow("hybrid", hybridNextSpeakerId++);
        }

        for (const [lang, segments] of Object.entries(data.translations)) {
            const info = languages[lang] || {flag: "🌐", name: lang};
            const card = document.createElement("div");
            card.className = "hybrid-preview-card";
            card.style = "background: rgba(255,255,255,0.02); border: 1px solid var(--border); border-radius: var(--radius-sm); overflow: hidden; margin-bottom: 10px;";
            
            let segmentsHtml = "";
            segments.forEach((seg, idx) => {
                const startStr = formatTime(seg.start);
                const endStr = formatTime(seg.end);
                const detectedIdx = seg.speaker_id ? detectedSpeakers.indexOf(seg.speaker_id) : -1;
                const mappedSpeaker = (detectedIdx >= 0 && hybridSpeakers[detectedIdx]) ? hybridSpeakers[detectedIdx] : null;
                
                let speakerOptions = "";
                hybridSpeakers.forEach(sp => {
                    const isSelected = seg.voice_id
                        ? seg.voice_id === sp.voiceId
                        : (mappedSpeaker ? mappedSpeaker.id === sp.id : sp.id === 1);
                    const selected = isSelected ? "selected" : "";
                    speakerOptions += `<option value="${sp.id}" ${selected}>${escapeHtml(sp.name)}</option>`;
                });

                segmentsHtml += `
                    <div class="segment-edit-row" style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px;">
                        <span style="font-size: 0.75rem; color: var(--text-muted); min-width: 90px; text-align: center; background: rgba(0,0,0,0.2); padding: 4px 6px; border-radius: 4px;">${startStr} - ${endStr}</span>
                        <select class="hybrid-segment-speaker-select" data-lang="${lang}" data-index="${idx}">
                            ${speakerOptions}
                        </select>
                        <input type="text" class="hybrid-segment-input" style="flex: 1; padding: 8px 12px; background: rgba(255,255,255,0.03); border: 1px solid var(--border); border-radius: var(--radius-xs); color: var(--text-primary); font-family: var(--font); font-size: 0.82rem;" value="${escapeHtml(seg.text)}" data-lang="${lang}" data-index="${idx}">
                    </div>
                `;
            });

            card.innerHTML = `
                <div class="hybrid-preview-header" style="padding: 12px 16px; background: rgba(255,255,255,0.04); display: flex; align-items: center; justify-content: space-between; cursor: pointer; border-bottom: 1px solid var(--border);" data-lang="${lang}">
                    <div style="display: flex; align-items: center; gap: 8px;">
                        <span style="font-size: 1.3rem;">${info.flag}</span>
                        <span style="font-weight: 600; font-size: 0.88rem;">${info.name}</span>
                        <span style="font-size: 0.75rem; color: var(--text-muted); background: rgba(255,255,255,0.04); padding: 2px 6px; border-radius: 4px;">${segments.length} сегментов</span>
                    </div>
                    <div style="display: flex; align-items: center; gap: 10px;">
                        <button class="btn btn-preset btn-hybrid-preview-voice-single" style="padding: 4px 8px; font-size: 0.75rem;" data-lang="${lang}">Озвучить этот язык</button>
                        <span class="collapse-arrow" id="hybrid-arrow-${lang}" style="transition: transform 0.2s;">▼</span>
                    </div>
                </div>
                <div class="hybrid-preview-content" id="hybrid-content-${lang}" style="padding: 14px; display: none; flex-direction: column; gap: 10px;">
                    ${segmentsHtml}
                </div>
            `;

            // Toggle collapse
            const header = card.querySelector(".hybrid-preview-header");
            header.addEventListener("click", (e) => {
                if (e.target.closest(".btn-hybrid-preview-voice-single")) return;
                const content = card.querySelector(".hybrid-preview-content");
                const arrow = card.querySelector(".collapse-arrow");
                const isHidden = content.style.display === "none";
                content.style.display = isHidden ? "flex" : "none";
                arrow.style.transform = isHidden ? "rotate(180deg)" : "rotate(0deg)";
            });

            // Add listener for individual voicing
            card.querySelector(".btn-hybrid-preview-voice-single").addEventListener("click", () => {
                const lang = header.dataset.lang;
                const compiledTranslations = getCompiledHybridTranslations(lang);
                launchHybridFinal(compiledTranslations, [lang]);
            });

            list.appendChild(card);
        }

        $("#hybrid-step-translation-preview").classList.remove("hidden");
        $("#hybrid-step-translation-preview").scrollIntoView({behavior: "smooth"});
    }

    function getCompiledHybridTranslations(targetLang) {
        const list = $("#hybrid-preview-list");
        const result = {};

        // Get the languages to compile
        const langs = targetLang ? [targetLang] : Array.from(hybridSelectedLangs);

        for (const lang of langs) {
            const segments = JSON.parse(JSON.stringify(hybridPreviewData.translations[lang]));
            const inputs = list.querySelectorAll(`input[data-lang="${lang}"]`);
            inputs.forEach(input => {
                const idx = parseInt(input.dataset.index);
                segments[idx].text = input.value.trim();
                
                const row = input.closest(".segment-edit-row");
                const spSel = row.querySelector(".hybrid-segment-speaker-select");
                if (spSel) {
                    const spId = parseInt(spSel.value);
                    const speaker = hybridSpeakers.find(sp => sp.id === spId);
                    if (speaker) {
                        segments[idx].voice_id = speaker.voiceId;
                    }
                }
            });
            result[lang] = segments;
        }
        return result;
    }

    function formatTime(secs) {
        const m = Math.floor(secs / 60);
        const s = Math.floor(secs % 60);
        const ms = Math.round((secs % 1) * 100);
        return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}.${ms.toString().padStart(2, '0')}`;
    }

    function escapeHtml(str) {
        return str
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    function showHybridProgress(langs) {
        $$(".hybrid-section.step").forEach(s => s.classList.add("disabled"));
        const pe = $("#hybrid-step-progress");
        pe.classList.remove("hidden"); pe.scrollIntoView({behavior: "smooth"});

        const grid = $("#hybrid-progress-grid"); grid.innerHTML = "";
        for (const lang of langs) {
            const info = languages[lang] || {flag: "🌐", name: lang};
            const card = document.createElement("div");
            card.className = "progress-card"; card.id = `hybrid-progress-${lang}`;
            card.innerHTML = `
                <div class="progress-card-top">
                    <div class="progress-lang-row">
                        <span class="progress-code-badge">${lang.toUpperCase()}</span>
                        <span class="progress-lang-name">${info.name}</span>
                    </div>
                    <span class="progress-status-badge" id="hybrid-status-${lang}">В очереди...</span>
                </div>
                <div class="progress-actions" id="hybrid-actions-${lang}"></div>`;
            grid.appendChild(card);
        }
        updateHybridBar(0, langs.length);
    }

    function startHybridPolling() {
        if (hybridPollTimer) clearInterval(hybridPollTimer);
        hybridPollTimer = setInterval(pollHybridStatus, 3000);
        pollHybridStatus();
    }

    async function pollHybridStatus() {
        if (!hybridSessionId) return;
        try {
            const resp = await fetch(`/api/hybrid/status/${hybridSessionId}`);
            const data = await resp.json();
            if (data.error) return;

            const meta = data._meta || {};
            let completed = 0, failed = 0, total = 0;

            for (const [key, info] of Object.entries(data)) {
                if (key === "_meta") continue;
                total++;
                const card = $(`#hybrid-progress-${key}`);
                const st = $(`#hybrid-status-${key}`);
                const acts = $(`#hybrid-actions-${key}`);
                if (!card || !st) continue;

                card.classList.remove("processing", "completed", "failed");

                switch (info.status) {
                    case "queued":
                        st.textContent = meta.status === "transcribing" ? "🎧 Whisper транскрибирует..." : "В очереди...";
                        if (meta.status === "transcribing") card.classList.add("processing");
                        break;
                    case "translating":
                        card.classList.add("processing");
                        st.textContent = `🤖 Переводится... (${info.segments_count} сегм.)`;
                        break;
                    case "generating":
                        card.classList.add("processing");
                        st.textContent = `🎙️ Озвучивается... (${info.segments_count} сегм.)`;
                        break;
                    case "completed":
                        card.classList.add("completed");
                        st.textContent = "✓ Готово";
                        completed++;
                        if (!acts.hasChildNodes()) {
                            const mediaUrl = `/api/hybrid/download/${hybridSessionId}/${key}`;
                            let buttons = `<audio controls preload="none" class="card-audio-player" src="${mediaUrl}?inline=1"></audio>`;
                            buttons += `<a class="btn-download btn-download-primary" href="${mediaUrl}" download><span>🎵</span> Скачать MP3</a>`;
                            if (info.has_srt) {
                                buttons += ` <a class="btn-download" href="/api/hybrid/transcript/${hybridSessionId}/${key}" download><span>📝</span> SRT</a>`;
                            }
                            buttons += ` <button class="btn-download btn-regenerate" onclick="window.regenerateHybridLang('${key}')" type="button" title="Перегенерировать только этот язык"><span>🔄</span></button>`;
                            buttons += ` <button class="btn-download btn-folder" onclick="openOutputFolder('${hybridSessionId}')" type="button" title="Открыть папку в Проводнике Windows"><span>📂</span> Папка</button>`;
                            acts.innerHTML = buttons;
                        }
                        break;
                    case "failed":
                        card.classList.add("failed");
                        st.textContent = "✕ " + (info.error || "Ошибка");
                        failed++;
                        if (!acts.querySelector(".btn-regenerate")) {
                            acts.innerHTML = `<button class="btn-download btn-regenerate" onclick="window.regenerateHybridLang('${key}')" type="button"><span>🔄</span> Повторить</button>`;
                        }
                        break;
                }
            }

            updateHybridBar(completed + failed, total);

            if (completed + failed === total && total > 0) {
                clearInterval(hybridPollTimer); hybridPollTimer = null;
                $("#hybrid-progress-subtitle").innerHTML = `Завершено: ${completed} готово, ${failed} ошибок &nbsp;&bull;&nbsp; <a href="javascript:void(0)" onclick="openOutputFolder('${hybridSessionId}')" style="color: #f59e0b; text-decoration: underline; font-weight: 600;">📂 Открыть папку outputs</a>`;
                const btn = $("#btn-hybrid-launch");
                btn.disabled = false;
                btn.innerHTML = '<span class="btn-launch-icon">🔄</span> Запустить снова';
                $$(".hybrid-section.step").forEach(s => s.classList.remove("disabled"));
                updateHybridSteps();
            } else {
                $("#hybrid-progress-subtitle").textContent = meta.status === "transcribing"
                    ? "🎧 Транскрипция через Whisper..."
                    : `Обработка: ${completed} из ${total}...`;
            }
        } catch (err) { console.error("Hybrid poll error:", err); }
    }

    function updateHybridBar(done, total) {
        const pct = total > 0 ? Math.round((done / total) * 100) : 0;
        $("#hybrid-progress-bar").style.width = pct + "%";
        $("#hybrid-progress-text").textContent = `${done} / ${total}`;
    }

    // ─── Voice Previews and Filtering Helpers ───────────────────
    function populateFilteredVoices(mode) {
        const voices = mode === "tts" ? ttsVoices : hybridVoices;
        const sel = $(`#${mode}-voice-select`);
        const genderVal = $(`#${mode}-gender-filter`).value; // "all", "male", "female"
        const ageVal = $(`#${mode}-age-filter`).value; // "all", "young", "middle_aged", "old"

        const currentSelection = sel.value;

        // Filter voices
        const filtered = voices.filter(v => {
            const labels = v.labels || {};
            
            // Gender match
            if (genderVal !== "all") {
                const gender = (labels.gender || "").toLowerCase();
                if (gender !== genderVal) return false;
            }

            // Age match
            if (ageVal !== "all") {
                const age = (labels.age || "").toLowerCase();
                if (ageVal === "young" && !age.includes("young")) return false;
                if (ageVal === "middle_aged" && !age.includes("middle") && !age.includes("mid")) return false;
                if (ageVal === "old" && !age.includes("old") && !age.includes("senior")) return false;
            }

            return true;
        });

        // Repopulate
        sel.innerHTML = filtered.length > 0
            ? `<option value="">— Выберите голос (${filtered.length}) —</option>`
            : '<option value="">— Нет подходящих голосов —</option>';

        for (const v of filtered) {
            const cat = v.category ? ` (${v.category})` : "";
            sel.innerHTML += `<option value="${v.voice_id}">${v.name}${cat}</option>`;
        }

        // Restore selection if it still exists in the filtered list
        if (filtered.some(v => v.voice_id === currentSelection)) {
            sel.value = currentSelection;
        } else {
            sel.value = "";
        }
        
        // Update steps after repopulating voice select
        if (mode === "tts") {
            updateTTSSteps();
        } else {
            updateHybridSteps();
        }
    }

    function toggleVoicePreview(mode) {
        const sel = $(`#${mode}-voice-select`);
        const btn = $(`#btn-${mode}-voice-preview`);
        const voiceId = sel.value;

        if (!voiceId) {
            alert("Выберите голос из списка, чтобы прослушать!");
            return;
        }

        const voices = mode === "tts" ? ttsVoices : hybridVoices;
        const voice = voices.find(v => v.voice_id === voiceId);

        if (!voice || !voice.preview_url) {
            alert("Для этого голоса нет аудио-превью!");
            return;
        }

        // If the same preview is playing, stop it
        if (activePreviewAudio && activePreviewButton === btn) {
            stopActivePreview();
            return;
        }

        // If another preview is playing, stop it first
        if (activePreviewAudio) {
            stopActivePreview();
        }

        // Start new audio
        btn.textContent = "⏹️";
        btn.title = "Остановить";
        btn.classList.add("pulse");

        activePreviewButton = btn;
        activePreviewAudio = new Audio(voice.preview_url);
        
        activePreviewAudio.play().catch(err => {
            console.error("Audio playback error:", err);
            stopActivePreview();
        });

        activePreviewAudio.onended = () => {
            stopActivePreview();
        };
    }

    // ─── Speaker Manager Helpers ───────────────────────────────
    let ttsNextSpeakerId = 2;
    let hybridNextSpeakerId = 2;
    let ttsSpeakers = [];
    let hybridSpeakers = [];

    function renderSpeaker1Row(mode) {
        const list = $(`#${mode}-speakers-list`);
        if (!list) return;
        
        let s1Row = list.querySelector(`.speaker-row[data-speaker-id="1"]`);
        if (!s1Row) {
            s1Row = document.createElement("div");
            s1Row.className = "speaker-row";
            s1Row.dataset.speakerId = "1";
            s1Row.style.gridTemplateColumns = "140px 1fr";
            s1Row.innerHTML = `
                <span style="font-weight:700; font-size:0.85rem; color:var(--accent-light);">Спикер 1</span>
                <span style="color:var(--text-muted); font-size:0.8rem;">(Основной голос, выбранный выше)</span>
            `;
            list.appendChild(s1Row);
        }
    }

    function renderSpeakerRow(mode, speakerId, name = "") {
        const list = $(`#${mode}-speakers-list`);
        if (!list) return;

        const rowName = name || `Спикер ${speakerId}`;
        const row = document.createElement("div");
        row.className = "speaker-row";
        row.dataset.speakerId = speakerId;
        row.innerHTML = `
            <input type="text" class="speaker-name-input" value="${rowName}" style="font-weight:600; color:var(--text-primary);">
            <select class="speaker-gender-filter" style="font-size: 0.75rem; padding: 2px 4px; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); border-radius: 4px; color: var(--text-primary); cursor: pointer;">
                <option value="all">Пол: Все</option>
                <option value="male">Мужской</option>
                <option value="female">Женский</option>
            </select>
            <select class="speaker-age-filter" style="font-size: 0.75rem; padding: 2px 4px; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); border-radius: 4px; color: var(--text-primary); cursor: pointer;">
                <option value="all">Возраст: Все</option>
                <option value="young">Молодой</option>
                <option value="middle_aged">Средний</option>
                <option value="old">Пожилой</option>
            </select>
            <select class="speaker-select" style="padding: 6px 10px; background: var(--bg-input); border: 1px solid var(--border); border-radius: var(--radius-xs); color: var(--text-primary); font-family: var(--font); font-size: 0.82rem; outline: none; cursor: pointer;"></select>
            <button class="btn btn-preset btn-speaker-preview" style="padding:0; min-width:34px; height:34px;" type="button">🔊</button>
            <button class="btn btn-preset btn-speaker-delete" style="padding:0; min-width:34px; height:34px;" type="button">❌</button>
        `;

        const voiceSelect = row.querySelector(".speaker-select");
        const genFilter = row.querySelector(".speaker-gender-filter");
        const ageFilter = row.querySelector(".speaker-age-filter");
        
        function populateRowVoices() {
            const voicesList = mode === "tts" ? ttsVoices : hybridVoices;
            const currentSelection = voiceSelect.value;
            voiceSelect.innerHTML = "";
            
            const filtered = voicesList.filter(v => {
                if (genFilter.value !== "all" && v.labels && v.labels.gender !== genFilter.value) return false;
                if (ageFilter.value !== "all" && v.labels && v.labels.age !== ageFilter.value) return false;
                return true;
            });
            
            filtered.forEach(v => {
                const cat = v.category ? ` [${v.category}]` : "";
                const opt = document.createElement("option");
                opt.value = v.voice_id;
                opt.textContent = `${v.name}${cat}`;
                voiceSelect.appendChild(opt);
            });
            
            if (filtered.some(v => v.voice_id === currentSelection)) {
                voiceSelect.value = currentSelection;
            }
            updateSpeakersState(mode);
        }

        genFilter.addEventListener("change", populateRowVoices);
        ageFilter.addEventListener("change", populateRowVoices);
        voiceSelect.addEventListener("change", () => updateSpeakersState(mode));
        
        populateRowVoices();

        row.querySelector(".btn-speaker-delete").addEventListener("click", () => {
            row.remove();
            updateSpeakersState(mode);
        });

        row.querySelector(".speaker-name-input").addEventListener("input", () => {
            updateSpeakersState(mode);
        });

        row.querySelector(".btn-speaker-preview").addEventListener("click", () => {
            const voiceId = voiceSelect.value;
            if (!voiceId) return;
            
            const btn = row.querySelector(".btn-speaker-preview");
            const voicesList = mode === "tts" ? ttsVoices : hybridVoices;
            const voice = voicesList.find(v => v.voice_id === voiceId);
            
            if (!voice || !voice.preview_url) {
                alert("Превью недоступно для этого голоса.");
                return;
            }

            if (activePreviewAudio && activePreviewButton === btn) {
                stopActivePreview();
                return;
            }

            stopActivePreview();
            
            btn.classList.add("pulse");
            activePreviewButton = btn;
            activePreviewAudio = new Audio(voice.preview_url);
            activePreviewAudio.play();
            
            activePreviewAudio.onended = () => {
                btn.classList.remove("pulse");
                activePreviewAudio = null;
                activePreviewButton = null;
            };
        });

        list.appendChild(row);
        updateSpeakersState(mode);
    }

    function updateSpeakersState(mode) {
        const list = $(`#${mode}-speakers-list`);
        if (!list) return;

        const speakers = [];
        
        const mainVoiceSelect = $(`#${mode}-voice-select`);
        const mainVoiceId = mainVoiceSelect ? mainVoiceSelect.value : "";
        speakers.push({
            id: 1,
            name: "Спикер 1",
            voiceId: mainVoiceId
        });

        const rows = list.querySelectorAll(".speaker-row");
        rows.forEach(row => {
            const id = parseInt(row.dataset.speakerId);
            if (id === 1) return;
            const nameInput = row.querySelector(".speaker-name-input");
            const voiceSelect = row.querySelector(".speaker-select");
            speakers.push({
                id: id,
                name: nameInput.value.trim() || `Спикер ${id}`,
                voiceId: voiceSelect.value
            });
        });

        if (mode === "tts") {
            ttsSpeakers = speakers;
        } else {
            hybridSpeakers = speakers;
            updateHybridSegmentsSpeakerDropdowns();
        }
    }

    function getSpeakerVoicesMap(mode) {
        const speakers = mode === "tts" ? ttsSpeakers : hybridSpeakers;
        const map = {};
        speakers.forEach(sp => {
            if (sp.name && sp.voiceId) {
                map[sp.name] = sp.voiceId;
            }
        });
        return map;
    }

    function updateHybridSegmentsSpeakerDropdowns() {
        const list = $("#hybrid-preview-list");
        if (!list) return;

        const dropdowns = list.querySelectorAll(".hybrid-segment-speaker-select");
        dropdowns.forEach(spSel => {
            const currentVal = spSel.value;
            spSel.innerHTML = "";
            
            hybridSpeakers.forEach(sp => {
                const opt = document.createElement("option");
                opt.value = sp.id;
                opt.textContent = sp.name;
                if (sp.id.toString() === currentVal) {
                    opt.selected = true;
                }
                spSel.appendChild(opt);
            });
        });
    }

    function parseTtsSpeakersFromScript(scriptText) {
        const paragraphs = scriptText.split("\n").map(p => p.trim()).filter(p => p.length > 0);
        const result = [];
        let lastSpeakerId = 1;

        paragraphs.forEach(para => {
            const match = para.match(/^\[?([^\]:]+)\]?:\s*(.*)/) || para.match(/^\[([^\]]+)\]\s*(.*)/);
            if (match) {
                const label = match[1].trim();
                const speaker = ttsSpeakers.find(sp => sp.name.toLowerCase() === label.toLowerCase());
                if (speaker) {
                    lastSpeakerId = speaker.id;
                }
            }
            result.push(lastSpeakerId);
        });
        return result;
    }

    function cleanTtsScript(scriptText) {
        const paragraphs = scriptText.split("\n").map(p => p.trim()).filter(p => p.length > 0);
        const cleaned = paragraphs.map(para => {
            const match = para.match(/^\[?([^\]:]+)\]?:\s*(.*)/) || para.match(/^\[([^\]]+)\]\s*(.*)/);
            if (match) {
                const label = match[1].trim();
                const isSpeaker = ttsSpeakers.some(sp => sp.name.toLowerCase() === label.toLowerCase());
                if (isSpeaker) {
                    return match[2].trim();
                }
            }
            return para;
        });
        return cleaned.join("\n\n");
    }

    function stopActivePreview() {
        if (activePreviewAudio) {
            activePreviewAudio.pause();
            activePreviewAudio = null;
        }
        if (activePreviewButton) {
            activePreviewButton.textContent = "🔊";
            activePreviewButton.title = "Прослушать голос";
            activePreviewButton.classList.remove("pulse");
            activePreviewButton = null;
        }
    }

    // ─── v4.0 Pro: Prompt Presets, Batch ZIP/Export, Regenerate & History ───
    async function loadPromptPresets() {
        try {
            const resp = await fetch("/api/prompts");
            const data = await resp.json();
            const custom = data.custom || [];
            ["#tts-trans-mode", "#hybrid-trans-mode"].forEach(selId => {
                const sel = $(selId);
                if (!sel) return;
                sel.querySelectorAll("option[data-custom-preset='1']").forEach(o => o.remove());
                const customOpt = sel.querySelector("option[value='custom']");
                custom.forEach(p => {
                    const opt = document.createElement("option");
                    opt.value = p.id;
                    opt.textContent = "⭐ " + p.name;
                    opt.dataset.customPreset = "1";
                    if (customOpt) sel.insertBefore(opt, customOpt);
                    else sel.appendChild(opt);
                });
            });
        } catch (err) {
            console.warn("Failed to load prompt presets:", err);
        }
    }

    async function saveCustomPromptPreset() {
        const promptText = $("#tts-custom-prompt") ? $("#tts-custom-prompt").value.trim() : "";
        if (!promptText) {
            alert("Введите текст промпта для сохранения!");
            return;
        }
        const name = prompt("Название пресета промпта:", "Мой пресет");
        if (!name || !name.trim()) return;
        try {
            const resp = await fetch("/api/prompts", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ name: name.trim(), prompt: promptText }),
            });
            const data = await resp.json();
            if (data.error) {
                alert("Ошибка: " + data.error);
                return;
            }
            await loadPromptPresets();
            if (data.preset && $("#tts-trans-mode")) {
                $("#tts-trans-mode").value = data.preset.id;
                $("#tts-custom-prompt-wrap")?.classList.add("hidden");
            }
            showExportToast("Пресет сохранён: " + name.trim());
        } catch (err) {
            alert("Ошибка сохранения пресета: " + err.message);
        }
    }

    function triggerBatchZip(sessionType, sessionId) {
        if (!sessionId) {
            alert("Сначала дождитесь создания сессии.");
            return;
        }
        window.location.href = `/api/download-zip/${encodeURIComponent(sessionType)}/${encodeURIComponent(sessionId)}`;
    }

    async function triggerBatchExportAll(sessionType, sessionId) {
        if (!sessionId) {
            alert("Сессия не найдена.");
            return;
        }
        const exportInput = $("#export-folder-input");
        const exportDir = exportInput ? exportInput.value.trim() : "";
        if (!exportDir) {
            alert("Укажите «Папку экспорта перевода» в самом верху страницы!");
            exportInput?.focus();
            return;
        }
        try {
            const resp = await fetch("/api/export-all", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    session_type: sessionType,
                    session_id: sessionId,
                    export_dir: exportDir,
                }),
            });
            const data = await resp.json();
            if (data.error) {
                alert("Ошибка массового экспорта: " + data.error);
                return;
            }
            showExportToast(data.message);
        } catch (err) {
            alert("Ошибка соединения: " + err.message);
        }
    }

    if ($("#btn-dubbing-zip")) $("#btn-dubbing-zip").addEventListener("click", () => triggerBatchZip("dubbing", currentSessionId));
    if ($("#btn-tts-zip")) $("#btn-tts-zip").addEventListener("click", () => triggerBatchZip("tts", ttsSessionId));
    if ($("#btn-hybrid-zip")) $("#btn-hybrid-zip").addEventListener("click", () => triggerBatchZip("hybrid", hybridSessionId));

    if ($("#btn-dubbing-export-all")) $("#btn-dubbing-export-all").addEventListener("click", () => triggerBatchExportAll("dubbing", currentSessionId));
    if ($("#btn-tts-export-all")) $("#btn-tts-export-all").addEventListener("click", () => triggerBatchExportAll("tts", ttsSessionId));
    if ($("#btn-hybrid-export-all")) $("#btn-hybrid-export-all").addEventListener("click", () => triggerBatchExportAll("hybrid", hybridSessionId));

    window.regenerateTTSLang = async function(lang) {
        if (!ttsSessionId || !lastTtsPayload) return;
        const card = $(`#tts-progress-${lang}`);
        const statusEl = $(`#tts-status-text-${lang}`);
        const actionsEl = $(`#tts-actions-${lang}`);
        if (card) card.classList.remove("completed", "failed");
        if (statusEl) statusEl.textContent = "🔄 Перегенерация...";
        if (actionsEl) actionsEl.innerHTML = "";

        const body = Object.assign({}, lastTtsPayload, {
            session_id: ttsSessionId,
            lang: lang,
            languages: [lang],
        });
        try {
            const resp = await fetch("/api/tts/regenerate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
            });
            const data = await resp.json();
            if (data.error) {
                alert("Ошибка перегенерации: " + data.error);
                return;
            }
            startTTSPolling();
        } catch (err) {
            alert("Ошибка соединения: " + err.message);
        }
    };

    window.regenerateHybridLang = async function(lang) {
        if (!hybridSessionId || !lastHybridConfig) return;
        if (!lastHybridConfig.file_path && !lastHybridConfig.translations) {
            alert("Для перегенерации гибрида используйте предпросмотр перевода или перезапустите сессию.");
            return;
        }
        const card = $(`#hybrid-progress-${lang}`);
        const statusEl = $(`#hybrid-status-${lang}`);
        const actionsEl = $(`#hybrid-actions-${lang}`);
        if (card) card.classList.remove("completed", "failed");
        if (statusEl) statusEl.textContent = "🔄 Перегенерация...";
        if (actionsEl) actionsEl.innerHTML = "";

        const body = Object.assign({}, lastHybridConfig, {
            session_id: hybridSessionId,
            lang: lang,
        });
        try {
            const resp = await fetch("/api/hybrid/regenerate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
            });
            const data = await resp.json();
            if (data.error) {
                alert("Ошибка перегенерации: " + data.error);
                return;
            }
            startHybridPolling();
        } catch (err) {
            alert("Ошибка соединения: " + err.message);
        }
    };

    async function fetchSessionHistory() {
        const container = $("#history-list");
        if (!container) return;
        container.innerHTML = '<div style="color:var(--text-secondary);font-size:0.88rem;">Загрузка истории...</div>';
        try {
            const resp = await fetch("/api/sessions");
            const data = await resp.json();
            renderSessionHistory(data.sessions || []);
        } catch (err) {
            container.innerHTML = `<div style="color:var(--error);">Ошибка загрузки истории: ${escapeHtml(err.message)}</div>`;
        }
    }

    function renderSessionHistory(sessions) {
        const container = $("#history-list");
        if (!container) return;
        if (!sessions.length) {
            container.innerHTML = '<div style="color:var(--text-muted);font-size:0.88rem;padding:12px;">Сохранённых сессий пока нет.</div>';
            return;
        }

        container.innerHTML = "";
        sessions.forEach(sess => {
            const card = document.createElement("div");
            card.className = "history-card";
            const dtStr = sess.created_at ? new Date(sess.created_at).toLocaleString("ru-RU") : "";
            const typeClass = `type-${sess.type}`;

            let filesHtml = "";
            (sess.items || []).forEach(item => {
                const lInfo = languages[item.lang] || { flag: "🌐", name: item.lang.toUpperCase() };
                const playerHtml = item.ext === ".mp4"
                    ? `<video controls preload="none" class="card-video-player" src="${item.preview_url}"></video>`
                    : `<audio controls preload="none" class="card-audio-player" src="${item.preview_url}"></audio>`;
                const srtLink = item.srt_url
                    ? `<a class="btn-download" href="${item.srt_url}" download>📝 SRT</a>`
                    : "";
                filesHtml += `
                    <div class="history-file-item">
                        <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.82rem;font-weight:600;">
                            <span>${lInfo.flag} ${escapeHtml(lInfo.name)} (${item.lang})</span>
                            <span style="font-size:0.72rem;color:var(--text-muted);">${item.ext}</span>
                        </div>
                        ${playerHtml}
                        <div style="display:flex;gap:6px;flex-wrap:wrap;">
                            <a class="btn-download btn-download-primary" href="${item.download_url}" download>⬇ Скачать</a>
                            ${srtLink}
                        </div>
                    </div>
                `;
            });

            card.innerHTML = `
                <div class="history-card-header">
                    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                        <span class="history-badge ${typeClass}">${escapeHtml(sess.type)}</span>
                        <strong style="font-size:0.9rem;">${escapeHtml(sess.source_name || sess.session_id)}</strong>
                        <span style="font-size:0.76rem;color:var(--text-muted);">${escapeHtml(dtStr)}</span>
                    </div>
                    <div class="batch-actions-row">
                        <a class="btn btn-preset" style="padding:4px 10px;font-size:0.76rem;" href="${sess.zip_url}">📦 ZIP</a>
                        <button class="btn btn-preset btn-history-export" style="padding:4px 10px;font-size:0.76rem;" type="button">🚀 Экспорт всех</button>
                        <button class="btn btn-preset" style="padding:4px 10px;font-size:0.76rem;" onclick="openOutputFolder('${sess.session_id}')" type="button">📂 Папка</button>
                        <button class="btn btn-preset btn-history-delete" style="padding:4px 10px;font-size:0.76rem;color:#f87171;" type="button">🗑️</button>
                    </div>
                </div>
                <div class="history-files-grid">${filesHtml}</div>
            `;

            card.querySelector(".btn-history-export")?.addEventListener("click", () => triggerBatchExportAll(sess.type, sess.session_id));
            card.querySelector(".btn-history-delete")?.addEventListener("click", () => deleteSession(sess.session_id));
            container.appendChild(card);
        });
    }

    async function deleteSession(sessionId) {
        if (!confirm(`Удалить сессию ${sessionId} с диска?`)) return;
        try {
            const resp = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
            const data = await resp.json();
            if (data.error) {
                alert("Ошибка удаления: " + data.error);
                return;
            }
            fetchSessionHistory();
        } catch (err) {
            alert("Ошибка соединения: " + err.message);
        }
    }

    if ($("#btn-refresh-history")) {
        $("#btn-refresh-history").addEventListener("click", fetchSessionHistory);
    }

    // ─── Init (after all state variables and handlers are initialized) ──
    fetchLanguages();
    loadPromptPresets();
    setupEventListeners();

    const savedKey = localStorage.getItem("elevenlabs_api_key");
    if (savedKey) {
        domApiKey.value = savedKey;
        validateApiKey();
    }

})();
