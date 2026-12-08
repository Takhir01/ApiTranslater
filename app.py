"""
ElevenLabs Dubbing Web App
Веб-приложение для автоматического дубляжа аудио/видео на 10 языков
через ElevenLabs Dubbing API.
"""

import os
import sys
import copy
import re
import shutil
import subprocess
import json
import time
import threading
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from flask import Flask, request, jsonify, send_from_directory, Response
import requests as http_requests

app = Flask(__name__, static_folder="static", template_folder="templates")

# Папка для загруженных и обработанных файлов
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
OUTPUT_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

# Хранилище задач в памяти
# { session_id: { lang: { dubbing_id, status, error, file_path, srt_path } } }
dubbing_tasks = {}
tasks_lock = threading.Lock()

# ─── Поддерживаемые языки (24 языка ElevenLabs) ──────────────────────
SUPPORTED_LANGUAGES = {
    "en":    {"name": "Английский",    "nameEn": "English",    "flag": "🇬🇧"},
    "fr":    {"name": "Французский",   "nameEn": "French",     "flag": "🇫🇷"},
    "de":    {"name": "Немецкий",      "nameEn": "German",     "flag": "🇩🇪"},
    "es":    {"name": "Испанский",     "nameEn": "Spanish",    "flag": "🇪🇸"},
    "it":    {"name": "Итальянский",   "nameEn": "Italian",    "flag": "🇮🇹"},
    "tr":    {"name": "Турецкий",      "nameEn": "Turkish",    "flag": "🇹🇷"},
    "pl":    {"name": "Польский",      "nameEn": "Polish",     "flag": "🇵🇱"},
    "ru":    {"name": "Русский",       "nameEn": "Russian",    "flag": "🇷🇺"},
    "uk":    {"name": "Украинский",    "nameEn": "Ukrainian",  "flag": "🇺🇦"},
    "pt":    {"name": "Португальский", "nameEn": "Portuguese", "flag": "🇵🇹"},
    "ja":    {"name": "Японский",      "nameEn": "Japanese",   "flag": "🇯🇵"},
    "zh":    {"name": "Китайский",     "nameEn": "Chinese",    "flag": "🇨🇳"},
    "ko":    {"name": "Корейский",     "nameEn": "Korean",     "flag": "🇰🇷"},
    "hi":    {"name": "Хинди",         "nameEn": "Hindi",      "flag": "🇮🇳"},
    "ar":    {"name": "Арабский",      "nameEn": "Arabic",     "flag": "🇸🇦"},
    "nl":    {"name": "Нидерландский", "nameEn": "Dutch",      "flag": "🇳🇱"},
    "id":    {"name": "Индонезийский", "nameEn": "Indonesian", "flag": "🇮🇩"},
    "vi":    {"name": "Вьетнамский",   "nameEn": "Vietnamese", "flag": "🇻🇳"},
    "sv":    {"name": "Шведский",      "nameEn": "Swedish",    "flag": "🇸🇪"},
    "cs":    {"name": "Чешский",       "nameEn": "Czech",      "flag": "🇨🇿"},
    "el":    {"name": "Греческий",     "nameEn": "Greek",      "flag": "🇬🇷"},
    "he":    {"name": "Иврит",         "nameEn": "Hebrew",     "flag": "🇮🇱"},
    "ro":    {"name": "Румынский",     "nameEn": "Romanian",   "flag": "🇷🇴"},
    "th":    {"name": "Тайский",       "nameEn": "Thai",       "flag": "🇹🇭"},
}

DEFAULT_MODELS = [
    {
        "model_id": "eleven_v4",
        "name": "Eleven v4 (Флагман 2026)",
        "description": "Новейшая флагманская модель: сверхвыразительность, естественные дыхания и эмоции, 90+ языков",
        "can_do_text_to_speech": True,
        "is_default": True,
        "cost_multiplier": 1.0,
    },
    {
        "model_id": "eleven_v4_turbo",
        "name": "Eleven v4 Turbo (Сверхбыстрая v4)",
        "description": "Флагманская выразительность с ультранизкой задержкой, 90+ языков",
        "can_do_text_to_speech": True,
        "cost_multiplier": 0.5,
    },
    {
        "model_id": "eleven_v3",
        "name": "Eleven v3 (Выразительная)",
        "description": "Глубокое понимание контекста, драматические интонации, 70+ языков",
        "can_do_text_to_speech": True,
        "cost_multiplier": 1.0,
    },
    {
        "model_id": "eleven_v3_conversational",
        "name": "Eleven v3 Conversational (Диалоговая)",
        "description": "Оптимизирована для диалогов, динамичных бесед и подкастов",
        "can_do_text_to_speech": True,
        "cost_multiplier": 1.0,
    },
    {
        "model_id": "eleven_flash_v2_5",
        "name": "Flash v2.5 (Сверхбыстрая, 0.5x кредитов)",
        "description": "Ультранизкая задержка (~75мс), 32 языка, двойная экономия кредитов",
        "can_do_text_to_speech": True,
        "cost_multiplier": 0.5,
    },
    {
        "model_id": "eleven_turbo_v2_5",
        "name": "Turbo v2.5 (Баланс качества и скорости)",
        "description": "Высокое качество озвучки с низкой задержкой, 32 языка",
        "can_do_text_to_speech": True,
        "cost_multiplier": 0.5,
    },
    {
        "model_id": "eleven_multilingual_v2",
        "name": "Multilingual v2 (Классическая стабильная)",
        "description": "Проверенный временем стандарт для закадрового голоса и длинных текстов, 29 языков",
        "can_do_text_to_speech": True,
        "cost_multiplier": 1.0,
    },
]

ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"
OPENAI_BASE = "https://api.openai.com/v1"
DEFAULT_TTS_MODEL = "eleven_v4"
DEFAULT_OPENAI_CHAT_MODEL = "gpt-6-luna"
FALLBACK_OPENAI_CHAT_MODEL = "gpt-4o-mini"
DEFAULT_OPENAI_STT_MODEL = "gpt-transcribe"
FALLBACK_OPENAI_STT_MODEL = "whisper-1"
MAX_RETRIES = 5
POLL_INTERVAL = 10  # секунд


def _find_ffmpeg():
    """Возвращает путь к локальному ffmpeg.exe или системному ffmpeg."""
    ffmpeg_bin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg.exe")
    return ffmpeg_bin if os.path.exists(ffmpeg_bin) else "ffmpeg"


def _open_dir_in_os(target):
    """Открывает папку в файловом менеджере ОС."""
    if os.name == "nt":
        os.startfile(target)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


def _safe_filename(filename):
    """Очищает имя файла от path traversal и недопустимых символов Windows, сохраняя Unicode."""
    name = os.path.basename(filename or "")
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(". ")
    return name or "upload.bin"


def _safe_path_in_dir(base_dir, *parts):
    """Возвращает безопасный путь внутри base_dir или None при попытке выхода за пределы."""
    if not parts or any(not p for p in parts):
        return None
    base_real = os.path.realpath(base_dir)
    target_real = os.path.realpath(os.path.join(base_real, *parts))
    try:
        if os.path.commonpath([base_real, target_real]) == base_real and target_real != base_real:
            return target_real
    except ValueError:
        return None
    return None

LOGICLIKE_GUIDE = """
Ты — профессиональный переводчик рекламных текстов для видеороликов. Твоя задача — адаптировать текст на целевой язык для озвучки нейтив-спикерами.

ПРАВИЛА АДАПТАЦИИ:
1. СОХРАНЕНИЕ СМЫСЛА: Сохраняй связь фразы с визуалом. Если в кадре что-то «переворачивается», «горит», «ломается» — соответствующее ключевое слово должно остаться в переводе.
2. ТАЙМИНГ И ДЛИНА: Цель — РАВНОЕ ВРЕМЯ НАЧИТКИ, а не равное количество слогов. Если фраза получается длиннее — сокращай: убирай вспомогательные слова, выбирай короткие синонимы.
3. ЕСТЕСТВЕННОСТЬ: Никаких дословных калек. Фраза должна звучать так, как сказал бы носитель в естественной рекламной речи. Используй локальную идиоматику.
4. ИГРА СЛОВ И РИФМЫ: Не пытайся сохранить рифму механически. Ищи локальную игру слов или звучный контраст. Лучше понятная и естественная фраза, чем мёртвая рифма.
5. ОБРАЩЕНИЕ: Используй НЕФОРМАЛЬНОЕ обращение («ты», du, tú, tu, sen, ти, 你, 너 и т.д.) — это стандарт для рекламы.
6. РЕГИОНАЛЬНЫЕ ВАРИАНТЫ:
   - Португальский — нейтральный (Бразилия/Португалия).
   - Испанский — нейтральный (Латинская Америка/Испания).
   - Китайский (zh) — современный разговорный рекламный стиль (упрощенный китайский).
   - Японский (ja) — энергичный и живой тон, принятый в мобильной рекламе.
   - Корейский (ko) — естественный разговорный тон (haeyo-che/banmal в зависимости от контекста).
   - Арабский (ar) — понятный Modern Standard Arabic с динамичной живой подачей.

ФОРМАТ ОТВЕТА:
Верни ТОЛЬКО JSON, без комментариев и вступлений.
"""

# Хранилище TTS-задач
# { session_id: { lang: { status, error, translated_text, file_path } } }
tts_tasks = {}

# Хранилище Гибрид-задач
# { session_id: { _meta: {...}, lang: { status, error, segments_count } } }
hybrid_tasks = {}


# ─── Маршруты ───────────────────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory("templates", "index.html")


def _fetch_elevenlabs_models(api_key=None):
    """Возвращает список доступных моделей ElevenLabs (сначала проверенные флагманские пресеты, затем модели из API)."""
    if not api_key:
        return DEFAULT_MODELS
    try:
        resp = http_requests.get(
            f"{ELEVENLABS_BASE}/models",
            headers={"xi-api-key": api_key},
            timeout=10,
        )
        if resp.status_code == 200:
            raw_models = resp.json()
            if isinstance(raw_models, list):
                known_ids = {m["model_id"] for m in DEFAULT_MODELS}
                result = list(DEFAULT_MODELS)
                for rm in raw_models:
                    mid = rm.get("model_id")
                    if mid and mid not in known_ids and rm.get("can_do_text_to_speech", True):
                        result.append({
                            "model_id": mid,
                            "name": rm.get("name", mid),
                            "description": rm.get("description", ""),
                            "can_do_text_to_speech": True,
                            "cost_multiplier": 0.5 if ("flash" in mid.lower() or "turbo" in mid.lower()) else 1.0,
                        })
                return result
    except Exception as e:
        print(f"[WARN] Error fetching models from ElevenLabs API: {e}")
    return DEFAULT_MODELS


@app.route("/api/languages")
def get_languages():
    """Список поддерживаемых языков."""
    return jsonify(SUPPORTED_LANGUAGES)


@app.route("/api/models", methods=["GET", "POST"])
def get_models():
    """Список поддерживаемых и доступных моделей ElevenLabs."""
    api_key = ""
    if request.method == "POST":
        data = request.get_json() or {}
        api_key = data.get("api_key", "").strip()
    else:
        api_key = request.args.get("api_key", "").strip()
    return jsonify({"models": _fetch_elevenlabs_models(api_key)})


@app.route("/api/validate-key", methods=["POST"])
def validate_key():
    """Проверка валидности API-ключа ElevenLabs."""
    data = request.get_json() or {}
    api_key = data.get("api_key", "").strip()
    if not api_key:
        return jsonify({"valid": False, "error": "API-ключ не указан"}), 400

    try:
        resp = http_requests.get(
            f"{ELEVENLABS_BASE}/user",
            headers={"xi-api-key": api_key},
            timeout=10,
        )
        if resp.status_code == 200:
            user_data = resp.json()
            subscription = user_data.get("subscription", {})
            return jsonify({
                "valid": True,
                "tier": subscription.get("tier", "unknown"),
                "character_count": subscription.get("character_count", 0),
                "character_limit": subscription.get("character_limit", 0),
                "models": _fetch_elevenlabs_models(api_key),
            })
        
        # Если /v1/user вернул ошибку, проверяем /v1/models (на случай restricted permissions)
        models_resp = http_requests.get(
            f"{ELEVENLABS_BASE}/models",
            headers={"xi-api-key": api_key},
            timeout=10,
        )
        if models_resp.status_code == 200:
            return jsonify({
                "valid": True,
                "tier": "active",
                "character_count": 0,
                "character_limit": 0,
                "models": _fetch_elevenlabs_models(api_key),
            })

        err_msg = f"HTTP {resp.status_code}"
        try:
            err_json = resp.json()
            if isinstance(err_json.get("detail"), dict):
                err_msg = err_json["detail"].get("message") or err_json["detail"].get("status") or str(err_json["detail"])
            elif isinstance(err_json.get("detail"), str):
                err_msg = err_json["detail"]
            elif "message" in err_json:
                err_msg = err_json["message"]
        except Exception:
            if resp.text:
                err_msg = resp.text[:100]

        return jsonify({"valid": False, "error": f"Ошибка ElevenLabs ({err_msg})"}), 401
    except Exception as e:
        return jsonify({"valid": False, "error": str(e)}), 500


@app.route("/api/start", methods=["POST"])
def start_dubbing():
    """Запуск дубляжа: принимает файл, API-ключ и список языков."""
    api_key = request.form.get("api_key", "").strip()
    languages = request.form.get("languages", "")
    source_lang = request.form.get("source_lang", "en").strip()
    num_speakers = int(request.form.get("num_speakers", "1"))
    drop_bg_audio = request.form.get("drop_bg_audio") == "true"
    highest_res = request.form.get("highest_res") == "true"
    dubbing_mode = request.form.get("dubbing_mode", "v2").strip()  # v2 (флагманский) или v1 (legacy)
    max_words_per_sub = int(request.form.get("max_words_per_sub", "0"))  # 0 = оригинал API
    create_subtitles = request.form.get("create_subtitles") == "true"
    try:
        cloning_strength = float(request.form.get("cloning_strength", "7.0"))
    except (ValueError, TypeError):
        cloning_strength = 7.0
    disable_voice_cloning = request.form.get("disable_voice_cloning") == "true"
    use_profanity_filter = request.form.get("use_profanity_filter") == "true"

    if not api_key:
        return jsonify({"error": "API-ключ не указан"}), 400

    if "file" not in request.files:
        return jsonify({"error": "Файл не загружен"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "Пустое имя файла"}), 400

    lang_list = [l.strip() for l in languages.split(",") if l.strip()]
    if not lang_list:
        return jsonify({"error": "Не выбрано ни одного языка"}), 400

    # Сохраняем файл
    filename = _safe_filename(file.filename)
    file_path = os.path.join(UPLOAD_FOLDER, filename)
    file.save(file_path)

    # Определяем content_type
    ext = os.path.splitext(filename)[1].lower()
    content_types = {
        ".mp4": "video/mp4",
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".m4a": "audio/mp4",
        ".webm": "video/webm",
        ".ogg": "audio/ogg",
    }
    content_type = content_types.get(ext, "application/octet-stream")

    # Создаём сессию
    session_id = f"session_{int(time.time() * 1000)}"

    with tasks_lock:
        dubbing_tasks[session_id] = {}
        for lang in lang_list:
            dubbing_tasks[session_id][lang] = {
                "dubbing_id": None,
                "status": "queued",
                "error": None,
            }

    # Запускаем дубляжи в фоне
    thread = threading.Thread(
        target=_run_dubbing_batch,
        args=(session_id, file_path, content_type, api_key, source_lang, num_speakers, lang_list, drop_bg_audio, highest_res, max_words_per_sub, create_subtitles, dubbing_mode, cloning_strength, disable_voice_cloning, use_profanity_filter),
        daemon=True,
    )
    thread.start()

    return jsonify({"session_id": session_id, "languages": lang_list})


@app.route("/api/status/<session_id>")
def get_status(session_id):
    """Получить статус всех дубляжей в сессии."""
    with tasks_lock:
        tasks = dubbing_tasks.get(session_id)
    if tasks is None:
        return jsonify({"error": "Сессия не найдена"}), 404
    return jsonify(tasks)


# Карта алиасов языков/стран (на случай передачи 2-буквенного кода страны вместо кода языка)
LANG_ALIASES = {
    "vn": "vi",
    "kr": "ko",
    "ua": "uk",
    "jp": "ja",
    "cn": "zh",
    "cz": "cs",
    "gr": "el",
    "se": "sv",
    "il": "he",
    "gb": "en",
    "sa": "ar",
}

def _get_lang_candidates(lang):
    """Возвращает список вариантов кода языка с учётом алиасов."""
    target_langs = [lang]
    alias = LANG_ALIASES.get(lang.lower())
    if alias and alias not in target_langs:
        target_langs.append(alias)
    for k, v in LANG_ALIASES.items():
        if v == lang.lower() and k not in target_langs:
            target_langs.append(k)
    return target_langs


@app.route("/api/open-folder", methods=["GET", "POST"])
@app.route("/api/open-folder/<session_id>", methods=["GET", "POST"])
def open_folder(session_id=None):
    """Открыть папку outputs или конкретную сессию в Проводнике Windows (Explorer) / Finder."""
    target = OUTPUT_FOLDER
    if session_id:
        sess_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
        if not sess_dir:
            return jsonify({"success": False, "error": "Некорректный ID сессии"}), 400
        if os.path.exists(sess_dir):
            target = sess_dir
    os.makedirs(target, exist_ok=True)

    # Авто-конвертация FLAC в MP3 в целевой папке
    if target and os.path.exists(target):
        ffmpeg_bin = _find_ffmpeg()
        try:
            for root, _, files in os.walk(target):
                for f in files:
                    if f.endswith(".flac"):
                        base_f = os.path.splitext(f)[0]
                        mp3_f = os.path.join(root, f"{base_f}.mp3")
                        if not os.path.exists(mp3_f):
                            subprocess.run([ffmpeg_bin, "-y", "-i", os.path.join(root, f), "-q:a", "0", mp3_f], capture_output=True, timeout=15)
        except Exception:
            pass

    try:
        _open_dir_in_os(target)
        return jsonify({"success": True, "path": target})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/download/<session_id>/<lang>")
def download_audio(session_id, lang):
    """Скачать готовый медиафайл (mp4, mp3, flac, wav и любые поддерживаемые)."""
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir):
        return jsonify({"error": "Сессия не найдена"}), 404

    target_langs = _get_lang_candidates(lang)

    # Приоритет: mp4 -> mp3 -> flac -> wav
    for cur_lang in target_langs:
        for ext in [".mp4", ".mp3", ".flac", ".wav", ".m4a", ".webm", ".ogg"]:
            file_path = os.path.join(session_dir, f"dubbed_{cur_lang}{ext}")
            if os.path.exists(file_path):
                # Если это FLAC, отдаем или конвертируем в MP3
                if ext == ".flac":
                    mp3_path = os.path.join(session_dir, f"dubbed_{cur_lang}.mp3")
                    if not os.path.exists(mp3_path):
                        ffmpeg_bin = _find_ffmpeg()
                        try:
                            subprocess.run([ffmpeg_bin, "-y", "-i", file_path, "-q:a", "0", mp3_path], capture_output=True, timeout=30)
                        except Exception:
                            pass
                    if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 100:
                        return send_from_directory(session_dir, f"dubbed_{cur_lang}.mp3", as_attachment=True)
                return send_from_directory(session_dir, os.path.basename(file_path), as_attachment=True)

    # Резервный поиск любого файла dubbed_{cur_lang}.* (кроме srt)
    for cur_lang in target_langs:
        for fname in os.listdir(session_dir):
            if fname.startswith(f"dubbed_{cur_lang}.") and not fname.endswith(".srt"):
                return send_from_directory(session_dir, fname, as_attachment=True)

    return jsonify({"error": "Файл не найден"}), 404


@app.route("/api/transcript/<session_id>/<lang>")
def download_transcript(session_id, lang):
    """Скачать субтитры SRT."""
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir):
        return jsonify({"error": "Сессия не найдена"}), 404

    for cur_lang in _get_lang_candidates(lang):
        file_path = os.path.join(session_dir, f"subs_{cur_lang}.srt")
        if os.path.exists(file_path):
            return send_from_directory(session_dir, f"subs_{cur_lang}.srt", as_attachment=True)

    return jsonify({"error": "Файл субтитров не найден"}), 404


# ─── TTS-режим: Текст → ChatGPT → ElevenLabs TTS ───────────────────────

@app.route("/api/voices", methods=["POST"])
def get_voices():
    """Получить список голосов ElevenLabs."""
    data = request.get_json()
    api_key = data.get("api_key", "").strip()
    if not api_key:
        return jsonify({"error": "API-ключ не указан"}), 400
    try:
        resp = http_requests.get(
            f"{ELEVENLABS_BASE}/voices",
            headers={"xi-api-key": api_key},
            timeout=15,
        )
        if resp.status_code == 200:
            voices = resp.json().get("voices", [])
            result = []
            for v in voices:
                result.append({
                    "voice_id": v.get("voice_id"),
                    "name": v.get("name"),
                    "category": v.get("category", ""),
                    "labels": v.get("labels", {}),
                    "preview_url": v.get("preview_url", ""),
                })
            return jsonify({"voices": result})
        return jsonify({"error": f"HTTP {resp.status_code}"}), resp.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/validate-openai-key", methods=["POST"])
def validate_openai_key():
    """Проверка OpenAI API-ключа."""
    data = request.get_json()
    api_key = data.get("api_key", "").strip()
    if not api_key:
        return jsonify({"valid": False, "error": "Ключ не указан"}), 400
    try:
        resp = http_requests.get(
            f"{OPENAI_BASE}/models",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=10,
        )
        if resp.status_code == 200:
            return jsonify({"valid": True})
        return jsonify({"valid": False, "error": f"HTTP {resp.status_code}"}), 401
    except Exception as e:
        return jsonify({"valid": False, "error": str(e)}), 500


@app.route("/api/tts/translate", methods=["POST"])
def tts_translate():
    """Перевод текста через ChatGPT перед озвучкой."""
    data = request.get_json() or {}
    openai_key = data.get("openai_key", "").strip()
    text = data.get("text", "").strip()
    languages = data.get("languages", [])
    source_lang = data.get("source_lang", "en")
    translation_mode = data.get("translation_mode", "simple")
    openai_model = (data.get("openai_model") or "").strip() or None
    split_by_paragraphs = data.get("split_by_paragraphs", True)

    if not openai_key:
        return jsonify({"error": "Не указан API-ключ OpenAI"}), 400
    if not text:
        return jsonify({"error": "Текст пуст"}), 400
    if not languages:
        return jsonify({"error": "Не выбраны языки"}), 400

    source_lang_name = SUPPORTED_LANGUAGES.get(source_lang, {}).get("nameEn", source_lang)
    lang_names_map = {}
    for lang in languages:
        lang_names_map[lang] = SUPPORTED_LANGUAGES.get(lang, {}).get("nameEn", lang)

    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    if split_by_paragraphs and len(paragraphs) > 1:
        translations = _translate_paragraphs_with_chatgpt(
            paragraphs, openai_key, source_lang_name, lang_names_map, translation_mode, openai_model=openai_model
        )
    else:
        translations = _translate_with_chatgpt(
            text, openai_key, source_lang_name, lang_names_map, translation_mode, openai_model=openai_model
        )

    if translations is None:
        return jsonify({"error": "Не удалось перевести текст через ChatGPT"}), 500

    return jsonify({"translations": translations})


@app.route("/api/tts/start", methods=["POST"])
def start_tts():
    """Запуск TTS: текст → ChatGPT перевод → ElevenLabs озвучка."""
    data = request.get_json() or {}
    elevenlabs_key = data.get("elevenlabs_key", "").strip()
    openai_key = data.get("openai_key", "").strip()
    text = data.get("text", "").strip()
    languages = data.get("languages", [])
    source_lang = data.get("source_lang", "en")
    translation_mode = data.get("translation_mode", "simple")
    openai_model = (data.get("openai_model") or "").strip() or None
    voice_id = data.get("voice_id", "")
    model_id = data.get("model_id", DEFAULT_TTS_MODEL)
    stability = float(data.get("stability", 0.5))
    similarity = float(data.get("similarity", 0.75))
    style = float(data.get("style", 0.0))
    use_boost = data.get("use_boost", True)
    speed = float(data.get("speed", 1.0))
    target_duration = data.get("target_duration")  # секунды или None
    if target_duration is not None:
        target_duration = float(target_duration)

    translations = data.get("translations")
    speaker_voices = data.get("speaker_voices")
    max_words_per_sub = int(data.get("max_words_per_sub", 0))
    split_by_paragraphs = data.get("split_by_paragraphs", True)
    create_subtitles = data.get("create_subtitles", True)

    # Ограничиваем параметры
    speed = max(0.3, min(3.0, speed))
    stability = max(0.0, min(1.0, stability))
    similarity = max(0.0, min(1.0, similarity))
    style = max(0.0, min(1.0, style))

    if not elevenlabs_key:
        return jsonify({"error": "Не указан API-ключ ElevenLabs"}), 400
    if not translations and not openai_key:
        return jsonify({"error": "Не указан API-ключ OpenAI"}), 400
    if not text and not translations:
        return jsonify({"error": "Текст пуст"}), 400
    if not languages:
        return jsonify({"error": "Не выбраны языки"}), 400
    if not voice_id:
        return jsonify({"error": "Не выбран голос"}), 400

    session_id = f"tts_{int(time.time() * 1000)}"

    with tasks_lock:
        tts_tasks[session_id] = {}
        for lang in languages:
            # Превращаем translations в текстовое представление для статуса, если передан список
            raw_text = None
            if translations:
                t_val = translations.get(lang)
                if isinstance(t_val, list):
                    raw_text = "\n\n".join([item.get("text", "") for item in t_val])
                else:
                    raw_text = t_val

            tts_tasks[session_id][lang] = {
                "status": "queued",
                "error": None,
                "translated_text": raw_text,
                "has_srt": False,
            }

    thread = threading.Thread(
        target=_run_tts_batch,
        args=(session_id, text, elevenlabs_key, openai_key,
              source_lang, languages, voice_id, speed, target_duration,
              model_id, stability, similarity, style, use_boost, translation_mode,
              translations, max_words_per_sub, split_by_paragraphs, create_subtitles, speaker_voices, openai_model),
        daemon=True,
    )
    thread.start()

    return jsonify({"session_id": session_id, "languages": languages})


@app.route("/api/tts/status/<session_id>")
def get_tts_status(session_id):
    """Статус TTS-задач."""
    with tasks_lock:
        tasks = tts_tasks.get(session_id)
    if tasks is None:
        return jsonify({"error": "Сессия не найдена"}), 404
    return jsonify(tasks)


@app.route("/api/tts/download/<session_id>/<lang>")
def download_tts_audio(session_id, lang):
    """Скачать TTS аудиофайл."""
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir):
        return jsonify({"error": "Сессия не найдена"}), 404

    for cur_lang in _get_lang_candidates(lang):
        for ext in [".mp3", ".wav", ".flac", ".ogg", ".m4a"]:
            file_path = os.path.join(session_dir, f"tts_{cur_lang}{ext}")
            if os.path.exists(file_path):
                return send_from_directory(session_dir, os.path.basename(file_path), as_attachment=True)
    return jsonify({"error": "Файл не найден"}), 404


@app.route("/api/tts/transcript/<session_id>/<lang>")
def download_tts_transcript(session_id, lang):
    """Скачать субтитры SRT для TTS."""
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir):
        return jsonify({"error": "Сессия не найдена"}), 404

    for cur_lang in _get_lang_candidates(lang):
        for fname in [f"tts_{cur_lang}.srt", f"subs_{cur_lang}.srt"]:
            file_path = os.path.join(session_dir, fname)
            if os.path.exists(file_path):
                return send_from_directory(session_dir, fname, as_attachment=True)
    return jsonify({"error": "Файл субтитров не найден"}), 404


@app.route("/api/export", methods=["POST"])
def export_file():
    """Копирует сгенерированные файлы (аудио, видео, SRT) в локальную папку проекта."""
    from datetime import datetime

    data = request.get_json() or {}
    session_type = data.get("session_type", "tts")
    session_id = data.get("session_id", "").strip()
    lang = data.get("lang", "").strip()
    export_dir = data.get("export_dir", "").strip()

    if not session_id or not lang:
        return jsonify({"error": "Не указаны session_id или lang"}), 400
    if not export_dir:
        return jsonify({"error": "Не указан абсолютный путь к папке экспорта"}), 400

    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir):
        return jsonify({"error": "Сессия не найдена"}), 404

    # Создаем имя подпапки с числом и временем создания перевода (из session_id)
    digits = re.findall(r"\d+", session_id)
    if digits:
        try:
            ts = float(digits[0]) / 1000.0
            dt = datetime.fromtimestamp(ts)
            folder_name = dt.strftime("%Y-%m-%d_%H-%M-%S")
        except Exception:
            folder_name = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    else:
        folder_name = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    # Итоговая папка внутри указанной папки экспорта
    final_export_dir = os.path.join(export_dir, folder_name)

    if not os.path.exists(final_export_dir):
        try:
            os.makedirs(final_export_dir, exist_ok=True)
        except Exception as e:
            return jsonify({"error": f"Не удалось создать папку экспорта: {str(e)}"}), 400

    # Определяем пути исходных файлов с учетом алиасов и реальных имен
    src_media_path = None
    src_srt_path = None
    ext = ".mp3"
    lang_candidates = _get_lang_candidates(lang)

    if session_type == "tts":
        media_prefixes = [f"tts_{c}" for c in lang_candidates]
        media_exts = [".mp3", ".wav", ".flac", ".ogg", ".m4a"]
        srt_names = [name for c in lang_candidates for name in (f"tts_{c}.srt", f"subs_{c}.srt")]
    elif session_type == "hybrid":
        media_prefixes = [f"hybrid_{c}" for c in lang_candidates]
        media_exts = [".mp3", ".wav", ".flac", ".ogg", ".m4a"]
        srt_names = [name for c in lang_candidates for name in (f"hybrid_{c}.srt", f"subs_{c}.srt")]
    else:  # dubbing
        media_prefixes = [f"dubbed_{c}" for c in lang_candidates]
        media_exts = [".mp4", ".mp3", ".flac", ".wav", ".m4a", ".webm", ".ogg"]
        srt_names = [name for c in lang_candidates for name in (f"subs_{c}.srt", f"dubbed_{c}.srt")]

    for prefix in media_prefixes:
        for cand_ext in media_exts:
            cand_path = os.path.join(session_dir, f"{prefix}{cand_ext}")
            if os.path.exists(cand_path):
                if session_type == "dubbing" and cand_ext == ".flac":
                    mp3_path = os.path.join(session_dir, f"{prefix}.mp3")
                    if not os.path.exists(mp3_path):
                        ffmpeg_bin = _find_ffmpeg()
                        try:
                            subprocess.run([ffmpeg_bin, "-y", "-i", cand_path, "-q:a", "0", mp3_path], capture_output=True, timeout=30)
                        except Exception:
                            pass
                    if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 100:
                        cand_path = mp3_path
                src_media_path = cand_path
                ext = os.path.splitext(cand_path)[1]
                break
        if src_media_path:
            break

    for sname in srt_names:
        cand_srt = os.path.join(session_dir, sname)
        if os.path.exists(cand_srt):
            src_srt_path = cand_srt
            break

    copied_files = []
    errors = []

    # Копируем медиафайл (если существует)
    if src_media_path and os.path.exists(src_media_path):
        dst_media_name = f"{lang}{ext}"
        dst_media_path = os.path.join(final_export_dir, dst_media_name)
        try:
            shutil.copy2(src_media_path, dst_media_path)
            copied_files.append(dst_media_name)
        except Exception as e:
            errors.append(f"Ошибка копирования медиа: {str(e)}")

    # Копируем SRT файл (если существует)
    if src_srt_path and os.path.exists(src_srt_path):
        dst_srt_name = f"{lang}.srt"
        dst_srt_path = os.path.join(final_export_dir, dst_srt_name)
        try:
            shutil.copy2(src_srt_path, dst_srt_path)
            copied_files.append(dst_srt_name)
        except Exception as e:
            errors.append(f"Ошибка копирования SRT: {str(e)}")

    if not copied_files:
        return jsonify({"error": f"Исходные файлы не найдены для экспорта. Ошибки: {'; '.join(errors)}" if errors else "Файлы не найдены"}), 404

    # Открываем папку в файловом менеджере ОС для мгновенного доступа пользователя
    try:
        _open_dir_in_os(os.path.abspath(final_export_dir))
    except Exception as e:
        print(f"[WARN] Failed to open folder: {e}")

    if errors:
        return jsonify({
            "success": True,
            "copied_files": copied_files,
            "message": f"Частично скопировано: {', '.join(copied_files)}. Проблемы: {'; '.join(errors)}"
        })

    return jsonify({
        "success": True,
        "copied_files": copied_files,
        "message": f"Успешно экспортировано: {', '.join(copied_files)}"
    })



# ─── Фоновая логика TTS ─────────────────────────────────────────────────

def _parse_script_paragraphs(text, speaker_voices, default_voice_id):
    """
    Разбирает сценарий с тегами спикеров на абзацы и сопоставляет им нужные voice_id.
    Возвращает список словарей: [{'text': cleaned_text, 'voice_id': voice_id}, ...]
    """
    import re
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    result = []
    last_voice_id = default_voice_id

    for p in paragraphs:
        # Регулярка для тегов типа [Спикер 1], Спикер 2:, [Speaker X]
        match = re.match(r"^\[?([^\]:]+)\]?:\s*(.*)", p) or re.match(r"^\[([^\]]+)\]\s*(.*)", p)
        if match:
            label = match.group(1).strip()
            content = match.group(2).strip()
            # Пробуем найти голос для спикера
            is_speaker = False
            if speaker_voices and label in speaker_voices:
                last_voice_id = speaker_voices[label]
                is_speaker = True
            elif speaker_voices and label.lower() in {k.lower(): v for k, v in speaker_voices.items()}:
                # Регистронезависимый поиск
                lower_map = {k.lower(): v for k, v in speaker_voices.items()}
                last_voice_id = lower_map[label.lower()]
                is_speaker = True
            
            if is_speaker:
                result.append({"text": content, "voice_id": last_voice_id})
            else:
                result.append({"text": p, "voice_id": last_voice_id})
        else:
            result.append({"text": p, "voice_id": last_voice_id})
    return result


def _run_tts_batch(session_id, text, elevenlabs_key, openai_key,
                   source_lang, lang_list, voice_id, speed=1.0, target_duration=None,
                   model_id=DEFAULT_TTS_MODEL, stability=0.5, similarity=0.75, style=0.0, use_boost=True,
                   translation_mode="simple", translations=None, max_words_per_sub=0,
                   split_by_paragraphs=True, create_subtitles=True, speaker_voices=None, openai_model=None):
    """Переводит текст через ChatGPT, затем озвучивает через ElevenLabs TTS."""
    session_dir = os.path.join(OUTPUT_FOLDER, session_id)
    os.makedirs(session_dir, exist_ok=True)

    # Шаг 1: перевести текст на все языки одним запросом к ChatGPT (если не переданы готовые переводы)
    if translations is None:
        source_lang_name = SUPPORTED_LANGUAGES.get(source_lang, {}).get("nameEn", source_lang)
        lang_names_map = {}
        for lang in lang_list:
            lang_names_map[lang] = SUPPORTED_LANGUAGES.get(lang, {}).get("nameEn", lang)

        parsed_paras = _parse_script_paragraphs(text, speaker_voices, voice_id)
        cleaned_texts = [p["text"] for p in parsed_paras]

        if split_by_paragraphs and len(cleaned_texts) > 1:
            translated_dict = _translate_paragraphs_with_chatgpt(
                cleaned_texts, openai_key, source_lang_name, lang_names_map, translation_mode, openai_model=openai_model
            )
            if translated_dict:
                translations = {}
                for lang in lang_list:
                    trans_text = translated_dict.get(lang, "")
                    trans_paras = [p.strip() for p in trans_text.split("\n") if p.strip()]
                    lang_translations = []
                    for i in range(len(parsed_paras)):
                        para_txt = trans_paras[i] if i < len(trans_paras) else ""
                        lang_translations.append({
                            "text": para_txt,
                            "voice_id": parsed_paras[i]["voice_id"]
                        })
                    translations[lang] = lang_translations
            else:
                translations = None
        else:
            cleaned_text = "\n\n".join(cleaned_texts)
            translations = _translate_with_chatgpt(
                cleaned_text, openai_key, source_lang_name, lang_names_map, translation_mode, openai_model=openai_model
            )

        if translations is None:
            with tasks_lock:
                for lang in lang_list:
                    tts_tasks[session_id][lang]["status"] = "failed"
                    tts_tasks[session_id][lang]["error"] = "Ошибка перевода ChatGPT"
            return

    # Шаг 2: озвучить каждый перевод через ElevenLabs TTS параллельно
    def generate_one(lang):
        translated = translations.get(lang, "")
        if not translated:
            return lang, {"error": "Перевод не получен"}

        # Текстовое представление перевода для вывода в статус
        raw_text = None
        if isinstance(translated, list):
            raw_text = "\n\n".join([item.get("text", "") for item in translated])
        else:
            raw_text = translated

        with tasks_lock:
            tts_tasks[session_id][lang]["status"] = "translating"
            tts_tasks[session_id][lang]["translated_text"] = raw_text

        # ─── ВАРИАНТ 1: Разбивка по абзацам ───
        if split_by_paragraphs:
            # 1. Превращаем перевод в список объектов с текстом и целевой длительностью
            if isinstance(translated, list):
                # Из фронтенда пришел массив: [{"text": "...", "target_duration": float/None}, ...]
                paragraphs = translated
            else:
                # Из авто-перевода пришла строка: бьем по переносам
                paras = [p.strip() for p in translated.split("\n") if p.strip()]
                paragraphs = [{"text": p, "target_duration": None} for p in paras]
            
            if not paragraphs:
                return lang, {"error": "Нет текста для озвучки"}

            lang_dir = os.path.join(session_dir, lang)
            os.makedirs(lang_dir, exist_ok=True)

            with tasks_lock:
                tts_tasks[session_id][lang]["status"] = "generating"

            # 2. Выясняем, есть ли индивидуальные тайминги
            has_per_para_dur = any(p.get("target_duration") is not None for p in paragraphs)

            segment_durations = []
            srt_paths = []

            # Сценарий А: Есть глобальная целевая длительность, но нет индивидуальных секунд
            if target_duration and target_duration > 0 and not has_per_para_dur:
                # Делаем пробный запуск всех сегментов на натуральной скорости (1.0)
                trial_durs = []
                for i, para in enumerate(paragraphs):
                    seg_path = os.path.join(lang_dir, f"seg_{i:04d}.mp3")
                    seg_srt = os.path.join(lang_dir, f"seg_{i:04d}.srt") if create_subtitles else None
                    
                    seg_voice_id = para.get("voice_id") or voice_id
                    res = _generate_tts(para["text"], elevenlabs_key, seg_voice_id, lang_dir, f"seg_{i:04d}",
                                        speed=1.0, target_duration=None,
                                        model_id=model_id, stability=stability, similarity=similarity,
                                        style=style, use_boost=use_boost, srt_path=seg_srt, max_words_per_sub=max_words_per_sub)
                    if res.get("error"):
                        return lang, {"error": f"Ошибка пробного синтеза абзаца {i+1}: {res['error']}"}
                    
                    actual_dur = _get_mp3_duration(seg_path)
                    trial_durs.append(actual_dur if actual_dur else 1.0)

                total_natural_dur = sum(trial_durs)
                if total_natural_dur <= 0:
                    total_natural_dur = 1.0
                # Перегенерируем сегменты пропорционально масштабу (переиспользуем пробный файл при близкой длительности)
                for i, para in enumerate(paragraphs):
                    seg_target_dur = trial_durs[i] * (target_duration / total_natural_dur)
                    seg_path = os.path.join(lang_dir, f"seg_{i:04d}.mp3")
                    seg_srt = os.path.join(lang_dir, f"seg_{i:04d}.srt") if create_subtitles else None
                    
                    seg_voice_id = para.get("voice_id") or voice_id
                    res = _generate_tts(para["text"], elevenlabs_key, seg_voice_id, lang_dir, f"seg_{i:04d}",
                                        speed=speed, target_duration=seg_target_dur,
                                        model_id=model_id, stability=stability, similarity=similarity,
                                        style=style, use_boost=use_boost, srt_path=seg_srt, max_words_per_sub=max_words_per_sub,
                                        known_natural_duration=trial_durs[i])
                    if res.get("error"):
                        return lang, {"error": f"Ошибка масштабирования абзаца {i+1}: {res['error']}"}
                    
                    actual_dur = _get_mp3_duration(seg_path)
                    segment_durations.append(actual_dur if actual_dur else seg_target_dur)
                    if create_subtitles:
                        srt_paths.append(seg_srt)

            # Сценарий Б: Есть индивидуальные тайминги для абзацев ИЛИ таймингов нет вообще
            else:
                for i, para in enumerate(paragraphs):
                    seg_path = os.path.join(lang_dir, f"seg_{i:04d}.mp3")
                    seg_srt = os.path.join(lang_dir, f"seg_{i:04d}.srt") if create_subtitles else None
                    seg_target = para.get("target_duration")

                    seg_voice_id = para.get("voice_id") or voice_id
                    res = _generate_tts(para["text"], elevenlabs_key, seg_voice_id, lang_dir, f"seg_{i:04d}",
                                        speed=speed, target_duration=seg_target,
                                        model_id=model_id, stability=stability, similarity=similarity,
                                        style=style, use_boost=use_boost, srt_path=seg_srt, max_words_per_sub=max_words_per_sub)
                    if res.get("error"):
                        return lang, {"error": f"Ошибка синтеза абзаца {i+1}: {res['error']}"}

                    actual_dur = _get_mp3_duration(seg_path)
                    segment_durations.append(actual_dur if actual_dur else (seg_target if seg_target else 1.0))
                    if create_subtitles:
                        srt_paths.append(seg_srt)

            # Склеиваем аудиодорожки абзацев
            out_audio_path = os.path.join(session_dir, f"tts_{lang}.mp3")
            _concatenate_mp3_segments(lang_dir, len(paragraphs), out_audio_path)

            # Склеиваем SRT-файлы
            if create_subtitles:
                out_srt_path = os.path.join(session_dir, f"tts_{lang}.srt")
                _merge_srt_files(srt_paths, out_srt_path, segment_durations)

            return lang, {"ok": True}

        # ─── ВАРИАНТ 2: Обычная генерация (в один блок) ───
        else:
            with tasks_lock:
                tts_tasks[session_id][lang]["status"] = "generating"

            srt_path = os.path.join(session_dir, f"tts_{lang}.srt") if create_subtitles else None
            result = _generate_tts(translated, elevenlabs_key, voice_id, session_dir, lang,
                                   speed=speed, target_duration=target_duration,
                                   model_id=model_id, stability=stability, similarity=similarity,
                                   style=style, use_boost=use_boost, srt_path=srt_path, max_words_per_sub=max_words_per_sub)
            return lang, result

    with tasks_lock:
        for lang in lang_list:
            if lang in translations:
                # Определяем сырой текст для отображения статуса очереди
                t_val = translations.get(lang, "")
                raw_text = None
                if isinstance(t_val, list):
                    raw_text = "\n\n".join([item.get("text", "") for item in t_val])
                else:
                    raw_text = t_val

                tts_tasks[session_id][lang]["status"] = "generating"
                tts_tasks[session_id][lang]["translated_text"] = raw_text
            else:
                tts_tasks[session_id][lang]["status"] = "failed"
                tts_tasks[session_id][lang]["error"] = "Перевод не получен"

    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(generate_one, lang)
                   for lang in lang_list if lang in translations]
        for future in as_completed(futures):
            lang, result = future.result()
            with tasks_lock:
                if result.get("error"):
                    tts_tasks[session_id][lang]["status"] = "failed"
                    tts_tasks[session_id][lang]["error"] = result["error"]
                else:
                    tts_tasks[session_id][lang]["status"] = "completed"
                    srt_path = os.path.join(session_dir, f"tts_{lang}.srt")
                    tts_tasks[session_id][lang]["has_srt"] = os.path.exists(srt_path) and create_subtitles


def _strip_markdown_fences(content):
    content = (content or "").strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[1] if "\n" in content else content[3:]
        if content.endswith("```"):
            content = content[:-3]
        content = content.strip()
    return content


def _call_openai_chat(openai_key, messages, model=None, json_mode=True, temperature=0.3, timeout=120):
    """Вызов OpenAI Chat Completions с json_mode и автоматическим фолбэком при несовместимых параметрах/моделях."""
    target_model = (model or DEFAULT_OPENAI_CHAT_MODEL).strip() or DEFAULT_OPENAI_CHAT_MODEL
    tried_models = [target_model]
    if target_model != FALLBACK_OPENAI_CHAT_MODEL:
        tried_models.append(FALLBACK_OPENAI_CHAT_MODEL)

    for cur_model in tried_models:
        use_temp = temperature is not None
        use_json_mode = json_mode

        for _ in range(3):
            payload = {
                "model": cur_model,
                "messages": messages,
            }
            if use_temp:
                payload["temperature"] = temperature
            if use_json_mode:
                payload["response_format"] = {"type": "json_object"}

            try:
                resp = http_requests.post(
                    f"{OPENAI_BASE}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {openai_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=timeout,
                )
            except Exception as e:
                print(f"[ERROR] OpenAI chat exception ({cur_model}): {e}")
                break

            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"]["content"]
                return _strip_markdown_fences(content)

            err_text = resp.text[:400].lower()
            print(f"[WARN] OpenAI chat HTTP {resp.status_code} ({cur_model}): {resp.text[:300]}")

            if resp.status_code == 400:
                retried_param = False
                if use_temp and "temperature" in err_text:
                    use_temp = False
                    retried_param = True
                if use_json_mode and "response_format" in err_text:
                    use_json_mode = False
                    retried_param = True
                if retried_param:
                    continue

            if resp.status_code == 404 or (resp.status_code == 400 and "model" in err_text):
                print(f"[WARN] Model {cur_model} unavailable, trying fallback if present.")
                break

            break

    return None


def _translate_paragraphs_with_chatgpt(paragraphs, openai_key, source_lang_name, lang_names_map, translation_mode="simple", openai_model=None):
    """
    Переводит список абзацев через ChatGPT, возвращая словарь с переводами.
    Ответ гарантированно сохраняет структуру и количество абзацев.
    """
    system_prompt = "You are a professional translator. Always respond with valid JSON object only."
    if translation_mode == "logiclike":
        system_prompt = LOGICLIKE_GUIDE + "\nAlways respond with valid JSON object only."

    lang_instructions = ", ".join(
        [f'{code} ({name})' for code, name in lang_names_map.items()]
    )

    numbered_paras = "\n".join([f"{i+1}. {p}" for i, p in enumerate(paragraphs)])

    prompt = (
        f"Translate the following numbered paragraphs from {source_lang_name} into these languages: "
        f"{lang_instructions}.\n\n"
        f"Return ONLY a valid JSON object where keys are the language codes "
        f"({', '.join(lang_names_map.keys())}) and values are JSON arrays of translated strings. "
        f"The arrays MUST have exactly the same length ({len(paragraphs)}) and order as the input paragraphs.\n"
        f"Do not include numbers or any other explanation in the output.\n\n"
        f"Paragraphs to translate:\n{numbered_paras}"
    )

    content = _call_openai_chat(
        openai_key,
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        model=openai_model,
        json_mode=True,
        temperature=0.3,
        timeout=120,
    )
    if not content:
        return None

    try:
        data = json.loads(content)
        validated = {}
        for lang in lang_names_map.keys():
            if lang in data and isinstance(data[lang], list) and len(data[lang]) == len(paragraphs):
                validated[lang] = "\n\n".join(data[lang])
            else:
                print(f"[WARN] Incomplete translation for language {lang}. Fallback.")
                return None
        return validated
    except Exception as e:
        print(f"[ERROR] ChatGPT paragraph translation parse exception: {e}")
        return None


def _translate_with_chatgpt(text, openai_key, source_lang_name, lang_names_map, translation_mode="simple", openai_model=None):
    """Переводит текст на несколько языков через OpenAI ChatGPT."""
    system_prompt = "You are a professional translator. Always respond with valid JSON only."
    if translation_mode == "logiclike":
        system_prompt = LOGICLIKE_GUIDE + "\nAlways respond with valid JSON only."

    lang_instructions = ", ".join(
        [f'{code} ({name})' for code, name in lang_names_map.items()]
    )
    prompt = (
        f"Translate the following text from {source_lang_name} into these languages: "
        f"{lang_instructions}.\n\n"
        f"Return ONLY a valid JSON object where keys are the language codes "
        f"({', '.join(lang_names_map.keys())}) and values are the translated texts.\n"
        f"Do not include any explanation, only the JSON.\n\n"
        f"Text to translate:\n{text}"
    )

    content = _call_openai_chat(
        openai_key,
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        model=openai_model,
        json_mode=True,
        temperature=0.3,
        timeout=120,
    )
    if not content:
        return None

    try:
        return json.loads(content)
    except Exception as e:
        print(f"[ERROR] ChatGPT translation parse exception: {e}")
        return None


def _adjust_audio_speed_ffmpeg(file_path, target_duration):
    import subprocess
    current_dur = _get_mp3_duration(file_path)
    if not current_dur or current_dur <= 0 or not target_duration or target_duration <= 0:
        return
    
    factor = current_dur / target_duration
    if abs(factor - 1.0) < 0.01:
        return  # Close enough, do not process
    
    # Calculate atempo filter chain
    filters = []
    current = factor
    while current > 2.0:
        filters.append("atempo=2.0")
        current /= 2.0
    while current < 0.5:
        filters.append("atempo=0.5")
        current /= 0.5
    if abs(current - 1.0) > 1e-4:
        filters.append(f"atempo={current:.4f}")
    
    filter_str = ",".join(filters)
    if not filter_str:
        return

    # Call local ffmpeg.exe
    ffmpeg_path = _find_ffmpeg()
        
    temp_out = file_path + ".temp.mp3"
    
    # Standard startupinfo to hide CMD window on Windows
    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0 # SW_HIDE
        
    cmd = [
        ffmpeg_path,
        "-y",
        "-i", file_path,
        "-filter:a", filter_str,
        "-vn",
        temp_out
    ]
    
    try:
        res = subprocess.run(cmd, startupinfo=startupinfo, capture_output=True, text=True, check=True)
        if os.path.exists(temp_out):
            # Replace the original file with the speed adjusted one
            try:
                os.remove(file_path)
            except Exception:
                pass
            os.rename(temp_out, file_path)
            print(f"[FFMPEG] Successfully adjusted audio speed from {current_dur:.3f}s to {target_duration:.3f}s (factor: {factor:.3f})")
    except Exception as e:
        print(f"[FFMPEG ERROR] Failed to adjust speed: {e}")
        if os.path.exists(temp_out):
            try:
                os.remove(temp_out)
            except Exception:
                pass


def _parse_srt_time(time_str):
    time_str = time_str.strip().replace(",", ".")
    parts = time_str.split(":")
    if len(parts) == 3:
        h, m, s = parts
        return float(h) * 3600 + float(m) * 60 + float(s)
    return 0.0


def _scale_srt_timestamps(srt_path, scale_factor):
    if not os.path.exists(srt_path) or scale_factor == 1.0:
        return
    
    try:
        with open(srt_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
            
        new_lines = []
        for line in lines:
            if "-->" in line:
                parts = line.split("-->")
                if len(parts) == 2:
                    start_sec = _parse_srt_time(parts[0])
                    end_sec = _parse_srt_time(parts[1])
                    
                    new_start = start_sec * scale_factor
                    new_end = end_sec * scale_factor
                    
                    line = f"{_fmt_srt_time(new_start)} --> {_fmt_srt_time(new_end)}\n"
            new_lines.append(line)
            
        with open(srt_path, "w", encoding="utf-8") as f:
            f.writelines(new_lines)
        print(f"[SRT] Scaled timestamps in {srt_path} by factor {scale_factor:.4f}")
    except Exception as e:
        print(f"[SRT ERROR] Failed to scale SRT: {e}")


def _merge_srt_files(srt_paths, output_path, durations):
    """
    Объединяет несколько файлов SRT в один, сдвигая временные метки
    каждого последующего файла на сумму длительностей предыдущих сегментов.
    """
    try:
        merged_blocks = []
        cumulative_time = 0.0
        block_counter = 1
        
        for idx, srt_path in enumerate(srt_paths):
            if not srt_path or not os.path.exists(srt_path):
                if idx < len(durations):
                    cumulative_time += durations[idx]
                continue
                
            try:
                with open(srt_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read().strip()
                
                if not content:
                    if idx < len(durations):
                        cumulative_time += durations[idx]
                    continue
                    
                raw_blocks = content.split("\n\n")
                for r_block in raw_blocks:
                    lines = r_block.strip().split("\n")
                    if len(lines) >= 3:
                        time_line = lines[1]
                        text_lines = lines[2:]
                        
                        if "-->" in time_line:
                            parts = time_line.split("-->")
                            if len(parts) == 2:
                                start_sec = _parse_srt_time(parts[0])
                                end_sec = _parse_srt_time(parts[1])
                                
                                new_start = start_sec + cumulative_time
                                new_end = end_sec + cumulative_time
                                
                                new_time_line = f"{_fmt_srt_time(new_start)} --> {_fmt_srt_time(new_end)}"
                                
                                merged_blocks.append(
                                    f"{block_counter}\n{new_time_line}\n" + "\n".join(text_lines)
                                )
                                block_counter += 1
            except Exception as e:
                print(f"[SRT MERGE ERROR] Failed to parse segment {idx}: {e}")
                
            if idx < len(durations):
                cumulative_time += durations[idx]
                
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n\n".join(merged_blocks))
        print(f"[SRT] Successfully merged {len(srt_paths)} SRT files into {output_path}")
    except Exception as e:
        print(f"[SRT MERGE GLOBAL ERROR] {e}")


def _generate_tts(text, api_key, voice_id, output_dir, lang, speed=1.0, target_duration=None,
                  model_id=DEFAULT_TTS_MODEL, stability=0.5, similarity=0.75, style=0.0, use_boost=True,
                  srt_path=None, max_words_per_sub=0, known_natural_duration=None):
    """Генерирует аудио через ElevenLabs TTS API с оптимизацией числа вызовов."""
    if lang.startswith("seg_"):
        out_path = os.path.join(output_dir, f"{lang}.mp3")
    else:
        out_path = os.path.join(output_dir, f"tts_{lang}.mp3")

    if target_duration and target_duration > 0:
        # Шаг 1: Если уже есть файл натуральной скорости (из сценария А), переиспользуем его
        if known_natural_duration is not None and known_natural_duration > 0 and os.path.exists(out_path):
            actual_dur = known_natural_duration
        else:
            result = _call_tts_api(text, api_key, voice_id, out_path, speed=1.0,
                                   model_id=model_id, stability=stability, similarity=similarity,
                                   style=style, use_boost=use_boost, srt_path=srt_path, max_words_per_sub=max_words_per_sub)
            if result.get("error"):
                return result
            actual_dur = _get_mp3_duration(out_path)

        # Шаг 2: Если длительность уже в пределах ±5% от целевой, пропускаем повторный платный запрос
        if actual_dur and actual_dur > 0:
            needed_factor = actual_dur / target_duration
            if abs(needed_factor - 1.0) <= 0.05:
                if abs(actual_dur - target_duration) > 0.015:
                    print(f"[TTS] {lang}: natural={actual_dur:.3f}s within 5% of target={target_duration:.3f}s -> ffmpeg match only")
                    _adjust_audio_speed_ffmpeg(out_path, target_duration)
                    if srt_path and os.path.exists(srt_path):
                        _scale_srt_timestamps(srt_path, target_duration / actual_dur)
                return {"ok": True}

            el_speed = max(0.7, min(1.2, needed_factor))
            print(f"[TTS] {lang}: natural={actual_dur:.3f}s, target={target_duration:.3f}s, native_speed={el_speed:.2f}")
            result = _call_tts_api(text, api_key, voice_id, out_path, speed=el_speed,
                                   model_id=model_id, stability=stability, similarity=similarity,
                                   style=style, use_boost=use_boost, srt_path=srt_path, max_words_per_sub=max_words_per_sub)
            if result.get("error"):
                return result

            new_dur = _get_mp3_duration(out_path)
            if new_dur and new_dur > 0 and abs(new_dur - target_duration) > 0.015:
                print(f"[TTS] Precise matching via ffmpeg: current={new_dur:.3f}s, target={target_duration:.3f}s")
                _adjust_audio_speed_ffmpeg(out_path, target_duration)
                if srt_path and os.path.exists(srt_path):
                    _scale_srt_timestamps(srt_path, target_duration / new_dur)
            return result
        return {"ok": True}
    else:
        # Без target_duration: используем переданный speed
        result = _call_tts_api(text, api_key, voice_id, out_path, speed=speed,
                               model_id=model_id, stability=stability, similarity=similarity,
                               style=style, use_boost=use_boost, srt_path=srt_path, max_words_per_sub=max_words_per_sub)
        if result.get("error"):
            return result

        # Если переданный speed выходит за границы [0.7, 1.2], дотягиваем остаток через ffmpeg
        if abs(speed - 1.0) > 0.01:
            clamped_speed = max(0.7, min(1.2, speed))
            rem_factor = speed / clamped_speed
            if abs(rem_factor - 1.0) > 0.01:
                actual_dur = _get_mp3_duration(out_path)
                if actual_dur and actual_dur > 0:
                    ffmpeg_target = actual_dur / rem_factor
                    print(f"[TTS] Speed outside native bounds. Applying ffmpeg speedup: target_dur={ffmpeg_target:.3f}s (rem_factor={rem_factor:.3f})")
                    _adjust_audio_speed_ffmpeg(out_path, ffmpeg_target)
                    if srt_path and os.path.exists(srt_path):
                        _scale_srt_timestamps(srt_path, 1.0 / rem_factor)
        return result


def _call_tts_api(text, api_key, voice_id, out_path, speed=1.0,
                  model_id=DEFAULT_TTS_MODEL, stability=0.5, similarity=0.75, style=0.0, use_boost=True,
                  srt_path=None, max_words_per_sub=0):
    """Непосредственный вызов ElevenLabs TTS API."""
    import base64

    clamped_speed = max(0.7, min(1.2, speed))
    payload = {
        "text": text,
        "model_id": model_id,
        "voice_settings": {
            "stability": stability,
            "similarity_boost": similarity,
            "style": style,
            "use_speaker_boost": use_boost,
            "speed": round(clamped_speed, 2),
        },
    }

    # ── Вариант 1: Запрос с временными метками (если передан srt_path) ──
    if srt_path:
        url_timestamps = f"{ELEVENLABS_BASE}/text-to-speech/{voice_id}/with-timestamps"
        headers_json = {
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        for attempt in range(MAX_RETRIES):
            try:
                resp = http_requests.post(url_timestamps, headers=headers_json, json=payload, timeout=120)
                if resp.status_code == 200:
                    data = resp.json()
                    audio_b64 = data.get("audio_base64")
                    alignment = data.get("alignment") or data.get("normalized_alignment")
                    
                    if audio_b64 and alignment:
                        audio_bytes = base64.b64decode(audio_b64)
                        with open(out_path, "wb") as f:
                            f.write(audio_bytes)
                        
                        words = _parse_alignment_to_words(alignment)
                        srt_content = _build_dynamic_srt_from_words(words, max_words_per_sub)
                        with open(srt_path, "w", encoding="utf-8") as f:
                            f.write(srt_content)
                            
                        return {"ok": True}
                    else:
                        print("[WARN] ElevenLabs timestamp response missing audio or alignment, falling back.")
                        break
                elif resp.status_code == 429:
                    time.sleep(min(60, 10 * (attempt + 1)))
                    continue
                else:
                    print(f"[WARN] ElevenLabs timestamps API failed (HTTP {resp.status_code}): {resp.text[:200]}, falling back.")
                    break
            except Exception as e:
                print(f"[WARN] ElevenLabs timestamps API exception: {e}, falling back.")
                break

    # ── Вариант 2: Стандартный вызов (фолбэк или когда srt_path не нужен) ──
    url_standard = f"{ELEVENLABS_BASE}/text-to-speech/{voice_id}"
    headers_stream = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }

    for attempt in range(MAX_RETRIES):
        try:
            resp = http_requests.post(url_standard, headers=headers_stream, json=payload,
                                      timeout=120, stream=True)
            if resp.status_code == 200:
                with open(out_path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=8192):
                        f.write(chunk)
                return {"ok": True}
            elif resp.status_code == 429:
                time.sleep(min(60, 10 * (attempt + 1)))
                continue
            else:
                return {"error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
        except Exception as e:
            if attempt < MAX_RETRIES - 1:
                time.sleep(5)
                continue
            return {"error": str(e)}
    return {"error": "Превышено число попыток"}


def _get_mp3_duration(file_path):
    """
    Вычисляет точную длительность MP3 файла в секундах,
    анализируя MPEG-фреймы (поддерживает CBR и VBR).
    """
    try:
        with open(file_path, "rb") as f:
            data = f.read()
    except Exception:
        return None

    offset = 0
    if data.startswith(b"ID3"):
        if len(data) >= 10:
            size_bytes = data[6:10]
            tag_size = (size_bytes[0] << 21) | (size_bytes[1] << 14) | (size_bytes[2] << 7) | size_bytes[3]
            offset = 10 + tag_size
            if (data[5] & 0x10) != 0:
                offset += 10

    bitrates = {
        (1, 1): [0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448, -1],
        (1, 2): [0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, -1],
        (1, 3): [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, -1],
        (2, 1): [0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256, -1],
        (2, 2): [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, -1],
        (2, 3): [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, -1]
    }

    samplerates = {
        1: [44100, 48000, 32000, -1],
        2: [22050, 24000, 16000, -1],
        2.5: [11025, 12000, 8000, -1]
    }

    samples_per_frame = {
        (1, 1): 384,
        (1, 2): 1152,
        (1, 3): 1152,
        (2, 1): 384,
        (2, 2): 1152,
        (2, 3): 576
    }

    total_samples = 0
    sample_rate = None
    data_len = len(data)

    while offset < data_len - 4:
        b1 = data[offset]
        b2 = data[offset+1]
        
        if b1 == 0xFF and (b2 & 0xE0) == 0xE0:
            version_bits = (b2 & 0x18) >> 3
            layer_bits = (b2 & 0x06) >> 1
            
            if version_bits == 0:
                version = 2.5
            elif version_bits == 2:
                version = 2
            elif version_bits == 3:
                version = 1
            else:
                offset += 1
                continue
                
            if layer_bits == 1:
                layer = 3
            elif layer_bits == 2:
                layer = 2
            elif layer_bits == 3:
                layer = 1
            else:
                offset += 1
                continue
                
            b3 = data[offset+2]
            bitrate_idx = (b3 & 0xF0) >> 4
            sr_idx = (b3 & 0x0C) >> 2
            padding_bit = (b3 & 0x02) >> 1
            
            ver_key = 1 if version == 1 else 2
            try:
                bitrate_list = bitrates[(ver_key, layer)]
                br = bitrate_list[bitrate_idx] * 1000
                sr_list = samplerates[version]
                sr = sr_list[sr_idx]
            except (KeyError, IndexError):
                offset += 1
                continue
                
            if br <= 0 or sr <= 0:
                offset += 1
                continue
                
            if layer == 1:
                frame_len = int((12 * br / sr + padding_bit) * 4)
            else:
                s_per_f = samples_per_frame[(ver_key, layer)]
                frame_len = int(s_per_f * br / (8 * sr) + padding_bit)
                
            if frame_len <= 0:
                offset += 1
                continue
                
            total_samples += samples_per_frame[(ver_key, layer)]
            sample_rate = sr
            offset += frame_len
        else:
            next_sync = data.find(b"\xff", offset + 1)
            if next_sync == -1:
                break
            offset = next_sync

    if total_samples > 0 and sample_rate:
        return total_samples / sample_rate
    return None


# ─── Гибрид: Аудио → Whisper → ChatGPT → TTS ────────────────────────────

@app.route("/api/hybrid/translate", methods=["POST"])
def hybrid_translate():
    """Транскрипция и перевод сегментов через Whisper и ChatGPT перед озвучкой."""
    openai_key = request.form.get("openai_key", "").strip()
    languages = request.form.get("languages", "")
    source_lang = request.form.get("source_lang", "en").strip()
    translation_mode = request.form.get("translation_mode", "simple").strip()
    openai_model = (request.form.get("openai_model") or "").strip() or None

    if not openai_key:
        return jsonify({"error": "Не указан API-ключ OpenAI"}), 400
    if "file" not in request.files:
        return jsonify({"error": "Файл не загружен"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "Пустое имя файла"}), 400

    lang_list = [l.strip() for l in languages.split(",") if l.strip()]
    if not lang_list:
        return jsonify({"error": "Не выбрано ни одного языка"}), 400

    # Создаем сессионное имя файла
    session_prefix = f"hybrid_preview_{int(time.time() * 1000)}_"
    filename = session_prefix + _safe_filename(file.filename)
    file_path = os.path.join(UPLOAD_FOLDER, filename)
    file.save(file_path)

    # 1.  Транскрибируем STT (gpt-transcribe / whisper-1)
    segments = _whisper_transcribe(file_path, openai_key, source_lang)
    if segments is None:
        return jsonify({"error": "Не удалось распознать аудио через Whisper"}), 500

    # 2.  Переводим ChatGPT сегменты
    translated_by_lang = {}
    for lang in lang_list:
        lang_name = SUPPORTED_LANGUAGES.get(lang, {}).get("nameEn", lang)
        src_name = SUPPORTED_LANGUAGES.get(source_lang, {}).get("nameEn", source_lang)
        translated_segs = _translate_segments_chatgpt(
            segments, openai_key, src_name, lang, lang_name, translation_mode, openai_model=openai_model
        )
        if translated_segs:
            translated_by_lang[lang] = translated_segs
        else:
            return jsonify({"error": f"Не удалось перевести сегменты на язык: {lang}"}), 500

    return jsonify({
        "file_path": file_path,
        "segments": segments,
        "translations": translated_by_lang
    })


@app.route("/api/hybrid/start", methods=["POST"])
def start_hybrid():
    """Гибридный режим: файл → Whisper → ChatGPT → ElevenLabs TTS."""
    elevenlabs_key = request.form.get("elevenlabs_key", "").strip()
    openai_key = request.form.get("openai_key", "").strip()
    languages = request.form.get("languages", "")
    source_lang = request.form.get("source_lang", "en").strip()
    translation_mode = request.form.get("translation_mode", "simple").strip()
    openai_model = (request.form.get("openai_model") or "").strip() or None
    voice_id = request.form.get("voice_id", "").strip()
    model_id = request.form.get("model_id", DEFAULT_TTS_MODEL).strip() or DEFAULT_TTS_MODEL
    stability = float(request.form.get("stability", "0.5"))
    similarity = float(request.form.get("similarity", "0.75"))
    style = float(request.form.get("style", "0.0"))
    use_boost = request.form.get("use_boost") == "true"
    speed = float(request.form.get("speed", "1.0"))
    speed = max(0.3, min(3.0, speed))
    target_duration = request.form.get("target_duration")
    if target_duration:
        target_duration = float(target_duration)
    else:
        target_duration = None
    max_words_per_sub = int(request.form.get("max_words_per_sub", "0"))
    create_subtitles = request.form.get("create_subtitles") == "true"

    speaker_voices = None
    speaker_voices_json = request.form.get("speaker_voices")
    if speaker_voices_json:
        try:
            speaker_voices = json.loads(speaker_voices_json)
        except Exception as e:
            print(f"[WARN] Parsing speaker_voices JSON: {e}")

    # Мы разрешаем не указывать openai_key, если переданы готовые переводы
    translations_json = request.form.get("translations")
    if not translations_json and not openai_key:
        return jsonify({"error": "Не указаны API-ключи"}), 400
    if not elevenlabs_key:
        return jsonify({"error": "Не указан API-ключ ElevenLabs"}), 400

    # Проверяем файл или путь к файлу (путь обязан находиться внутри UPLOAD_FOLDER)
    file_path = request.form.get("file_path", "").strip()
    if file_path:
        upload_real = os.path.realpath(UPLOAD_FOLDER)
        target_real = os.path.realpath(file_path)
        try:
            if os.path.commonpath([upload_real, target_real]) != upload_real or target_real == upload_real:
                return jsonify({"error": "Недопустимый путь к файлу"}), 400
        except ValueError:
            return jsonify({"error": "Недопустимый путь к файлу"}), 400
        file_path = target_real
    else:
        if "file" not in request.files:
            return jsonify({"error": "Файл не загружен"}), 400
        file = request.files["file"]
        if not file.filename:
            return jsonify({"error": "Пустое имя файла"}), 400
        filename = _safe_filename(file.filename)
        file_path = os.path.join(UPLOAD_FOLDER, filename)
        file.save(file_path)

    # Если передан файл-путь, проверим что он существует
    if not os.path.exists(file_path):
        return jsonify({"error": f"Файл не найден на сервере: {file_path}"}), 400

    lang_list = [l.strip() for l in languages.split(",") if l.strip()]
    if not lang_list:
        return jsonify({"error": "Не выбрано ни одного языка"}), 400
    if not voice_id:
        return jsonify({"error": "Не выбран голос"}), 400

    session_id = f"hybrid_{int(time.time() * 1000)}"

    translations = None
    segments = None
    if translations_json:
        try:
            translations_data = json.loads(translations_json)
            # Структура: { lang: [ {start, end, text}, ... ] }
            translations = translations_data
            if translations:
                first_lang = list(translations.keys())[0]
                segments = translations[first_lang]
        except Exception as e:
            print(f"[ERROR] Parsing translations JSON: {e}")

    with tasks_lock:
        hybrid_tasks[session_id] = {"_meta": {"status": "transcribing"}}
        for lang in lang_list:
            hybrid_tasks[session_id][lang] = {
                "status": "queued",
                "error": None,
                "segments_count": len(segments) if segments else 0,
                "has_srt": False,
            }

    thread = threading.Thread(
        target=_run_hybrid_batch,
        args=(session_id, file_path, elevenlabs_key, openai_key,
              source_lang, lang_list, voice_id, speed, target_duration,
              model_id, stability, similarity, style, use_boost, translation_mode,
              segments, translations, max_words_per_sub, create_subtitles, openai_model, speaker_voices),
        daemon=True,
    )
    thread.start()

    return jsonify({"session_id": session_id, "languages": lang_list})


@app.route("/api/hybrid/status/<session_id>")
def get_hybrid_status(session_id):
    with tasks_lock:
        tasks = hybrid_tasks.get(session_id)
    if tasks is None:
        return jsonify({"error": "Сессия не найдена"}), 404
    return jsonify(tasks)


@app.route("/api/hybrid/download/<session_id>/<lang>")
def download_hybrid_audio(session_id, lang):
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir):
        return jsonify({"error": "Сессия не найдена"}), 404

    for cur_lang in _get_lang_candidates(lang):
        for ext in [".mp3", ".wav", ".flac", ".ogg", ".m4a"]:
            file_path = os.path.join(session_dir, f"hybrid_{cur_lang}{ext}")
            if os.path.exists(file_path):
                return send_from_directory(session_dir, os.path.basename(file_path), as_attachment=True)
    return jsonify({"error": "Файл не найден"}), 404


@app.route("/api/hybrid/transcript/<session_id>/<lang>")
def download_hybrid_srt(session_id, lang):
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir):
        return jsonify({"error": "Сессия не найдена"}), 404

    for cur_lang in _get_lang_candidates(lang):
        for fname in [f"hybrid_{cur_lang}.srt", f"subs_{cur_lang}.srt"]:
            file_path = os.path.join(session_dir, fname)
            if os.path.exists(file_path):
                return send_from_directory(session_dir, fname, as_attachment=True)
    return jsonify({"error": "Файл не найден"}), 404


# ─── Фоновая логика гибрида ─────────────────────────────────────────────

def _run_hybrid_batch(session_id, file_path, elevenlabs_key, openai_key,
                      source_lang, lang_list, voice_id, speed, target_duration=None,
                      model_id=DEFAULT_TTS_MODEL, stability=0.5, similarity=0.75, style=0.0, use_boost=True,
                      translation_mode="simple", segments=None, translations=None, max_words_per_sub=0, create_subtitles=True,
                      openai_model=None, speaker_voices=None):
    """Whisper/STT → ChatGPT translate segments → ElevenLabs TTS → combine."""
    session_dir = os.path.join(OUTPUT_FOLDER, session_id)
    os.makedirs(session_dir, exist_ok=True)

    # Шаг 1: Транскрибируем (если не переданы готовые переводы)
    if segments is None:
        if translations:
            first_key = next(iter(translations))
            segments = translations[first_key]
        else:
            with tasks_lock:
                hybrid_tasks[session_id]["_meta"]["status"] = "transcribing"

            segments = _whisper_transcribe(file_path, openai_key, source_lang)
            if segments is None:
                with tasks_lock:
                    hybrid_tasks[session_id]["_meta"]["status"] = "failed"
                    for lang in lang_list:
                        hybrid_tasks[session_id][lang]["status"] = "failed"
                        hybrid_tasks[session_id][lang]["error"] = "Ошибка транскрипции аудио"
                return

    base_segments = copy.deepcopy(segments)

    with tasks_lock:
        hybrid_tasks[session_id]["_meta"]["status"] = "translating"
        hybrid_tasks[session_id]["_meta"]["segments"] = len(base_segments)

    # Шаг 2: Для каждого языка — перевести сегменты и озвучить без мутации общих объектов
    def process_language(lang):
        try:
            lang_base_segments = base_segments
            if not lang_base_segments and translations and lang in translations:
                lang_base_segments = copy.deepcopy(translations[lang])

            with tasks_lock:
                hybrid_tasks[session_id][lang]["status"] = "translating"
                hybrid_tasks[session_id][lang]["segments_count"] = len(lang_base_segments) if lang_base_segments else 0

            # Перевод всех сегментов одним запросом (или берем изолированную копию готового)
            if translations and lang in translations:
                translated_segs = copy.deepcopy(translations[lang])
            else:
                lang_name = SUPPORTED_LANGUAGES.get(lang, {}).get("nameEn", lang)
                src_name = SUPPORTED_LANGUAGES.get(source_lang, {}).get("nameEn", source_lang)
                translated_segs = _translate_segments_chatgpt(
                    lang_base_segments, openai_key, src_name, lang, lang_name, translation_mode, openai_model=openai_model
                )

            if not translated_segs:
                return lang, {"error": "Ошибка перевода сегментов"}

            with tasks_lock:
                hybrid_tasks[session_id][lang]["status"] = "generating"

            # Озвучиваем каждый сегмент с подгонкой под длительность
            lang_dir = os.path.join(session_dir, lang)
            os.makedirs(lang_dir, exist_ok=True)

            total_original_dur = (
                max(0.1, lang_base_segments[-1]["end"] - lang_base_segments[0]["start"])
                if lang_base_segments else 1.0
            )

            current_time = 0.0
            for i, seg in enumerate(translated_segs):
                if i < len(lang_base_segments):
                    orig_dur = max(0.2, lang_base_segments[i]["end"] - lang_base_segments[i]["start"])
                else:
                    orig_dur = max(0.2, float(seg.get("end", 1.0)) - float(seg.get("start", 0.0)))

                if target_duration:
                    seg_target_dur = orig_dur * (target_duration / total_original_dur)
                else:
                    seg_target_dur = orig_dur

                seg_path = os.path.join(lang_dir, f"seg_{i:04d}.mp3")
                seg_voice_id = seg.get("voice_id") or voice_id
                result = _generate_tts(
                    seg["text"], elevenlabs_key, seg_voice_id, lang_dir, f"seg_{i:04d}",
                    speed=speed, target_duration=seg_target_dur,
                    model_id=model_id, stability=stability,
                    similarity=similarity, style=style, use_boost=use_boost
                )
                if result.get("error"):
                    print(f"[HYBRID] {lang} seg {i} failed: {result['error']}")

                actual_dur = _get_mp3_duration(seg_path)
                if not actual_dur:
                    actual_dur = seg_target_dur

                seg["start"] = current_time
                seg["end"] = current_time + actual_dur
                current_time += actual_dur

            # Собираем финальный MP3 (конкатенация)
            _concatenate_mp3_segments(lang_dir, len(translated_segs),
                                      os.path.join(session_dir, f"hybrid_{lang}.mp3"))

            # Генерируем SRT
            if create_subtitles:
                _build_hybrid_srt(translated_segs,
                                  os.path.join(session_dir, f"hybrid_{lang}.srt"),
                                  max_words_per_sub=max_words_per_sub)

            return lang, {"ok": True}
        except Exception as e:
            return lang, {"error": str(e)}

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(process_language, lang) for lang in lang_list]
        for future in as_completed(futures):
            lang, result = future.result()
            with tasks_lock:
                if result.get("error"):
                    hybrid_tasks[session_id][lang]["status"] = "failed"
                    hybrid_tasks[session_id][lang]["error"] = result["error"]
                else:
                    hybrid_tasks[session_id][lang]["status"] = "completed"
                    srt_path = os.path.join(session_dir, f"hybrid_{lang}.srt")
                    hybrid_tasks[session_id][lang]["has_srt"] = os.path.exists(srt_path) and create_subtitles

    with tasks_lock:
        hybrid_tasks[session_id]["_meta"]["status"] = "done"


def _whisper_transcribe(file_path, openai_key, source_lang):
    """Транскрибировать аудио через OpenAI Transcriptions API (gpt-transcribe -> whisper-1 fallback)."""
    stt_models = [DEFAULT_OPENAI_STT_MODEL]
    if FALLBACK_OPENAI_STT_MODEL not in stt_models:
        stt_models.append(FALLBACK_OPENAI_STT_MODEL)

    for stt_model in stt_models:
        try:
            data_fields = {
                "model": stt_model,
                "response_format": "verbose_json",
                "timestamp_granularities[]": "segment",
            }
            if source_lang and source_lang != "auto":
                data_fields["language"] = source_lang

            with open(file_path, "rb") as f:
                resp = http_requests.post(
                    f"{OPENAI_BASE}/audio/transcriptions",
                    headers={"Authorization": f"Bearer {openai_key}"},
                    files={"file": (os.path.basename(file_path), f)},
                    data=data_fields,
                    timeout=300,
                )

            if resp.status_code != 200:
                print(f"[WARN] OpenAI STT ({stt_model}) failed: HTTP {resp.status_code} {resp.text[:250]}")
                continue

            data = resp.json()
            segments = []
            for seg in data.get("segments", []):
                segments.append({
                    "start": float(seg.get("start", 0)),
                    "end": float(seg.get("end", 0)),
                    "text": seg.get("text", "").strip(),
                })
            if segments:
                return segments
            print(f"[WARN] OpenAI STT ({stt_model}) returned no segments, trying fallback if available.")
        except Exception as e:
            print(f"[WARN] OpenAI STT ({stt_model}) exception: {e}")

    return None


def _translate_segments_chatgpt(segments, openai_key, src_lang_name, lang_code, lang_name, translation_mode="simple", openai_model=None):
    """Переводит список сегментов через ChatGPT."""
    system_prompt = "You are a professional translator. Always respond with valid JSON object only."
    if translation_mode == "logiclike":
        system_prompt = LOGICLIKE_GUIDE + f"\nTranslate specifically to {lang_name}. Always respond with valid JSON object only."

    seg_texts = [s["text"] for s in segments]
    numbered = "\n".join([f"{i+1}. {t}" for i, t in enumerate(seg_texts)])

    prompt = (
        f"Translate each numbered line from {src_lang_name} to {lang_name}.\n"
        f'Return ONLY a valid JSON object with a single key "translations" containing an array of translated strings (same order, exact length {len(segments)}).\n'
        f"Do not include numbers or explanations.\n\n"
        f"{numbered}"
    )

    content = _call_openai_chat(
        openai_key,
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        model=openai_model,
        json_mode=True,
        temperature=0.3,
        timeout=120,
    )
    if not content:
        return None

    try:
        parsed = json.loads(content)
        if isinstance(parsed, dict):
            translations = parsed.get("translations")
        elif isinstance(parsed, list):
            translations = parsed
        else:
            translations = None

        if not isinstance(translations, list) or len(translations) != len(segments):
            return None

        result = []
        for i, seg in enumerate(segments):
            result.append({
                "start": seg["start"],
                "end": seg["end"],
                "text": translations[i],
            })
        return result
    except Exception as e:
        print(f"[ERROR] Segment translation: {e}")
        return None


def _concatenate_mp3_segments(lang_dir, count, output_path):
    """Конкатенация MP3-сегментов в один файл через ffmpeg."""
    # Сначала проверяем, есть ли сегменты
    segments = []
    for i in range(count):
        seg_path = os.path.join(lang_dir, f"seg_{i:04d}.mp3")
        if os.path.exists(seg_path):
            segments.append(seg_path)
            
    if not segments:
        print("[ERROR] No segments found to concatenate")
        return
        
    # Если сегмент всего один, просто копируем его
    if len(segments) == 1:
        try:
            shutil.copy2(segments[0], output_path)
            return
        except Exception as e:
            print(f"[ERROR] Single segment copy: {e}")
            return

    # Записываем список файлов для ffmpeg concat demuxer
    list_path = os.path.join(lang_dir, "concat_list.txt")
    try:
        with open(list_path, "w", encoding="utf-8") as f:
            for seg in segments:
                safe_path = seg.replace("'", "'\\''")
                f.write(f"file '{safe_path}'\n")
    except Exception as e:
        print(f"[ERROR] Writing concat list: {e}")
        return

    ffmpeg_path = _find_ffmpeg()

    # Перекодируем в один чистый MP3 файл. Это гарантирует создание правильного единого MPEG-заголовка,
    # который Adobe After Effects, Audition и Premiere Pro прочитают без ошибок в длительности!
    cmd = [
        ffmpeg_path,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", list_path,
        "-c:a", "libmp3lame",
        "-q:a", "2",
        output_path
    ]

    try:
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            startupinfo=startupinfo,
            check=True
        )
        print(f"[INFO] MP3 concatenation completed via ffmpeg: {output_path}")
    except subprocess.CalledProcessError as e:
        stderr_output = e.stderr.decode('utf-8', errors='ignore')
        print(f"[ERROR] Ffmpeg concatenation failed: {e}\nStderr: {stderr_output}")
        
        # Резервный вариант на случай сбоя ffmpeg - бинарная склейка
        print("[WARN] Falling back to raw binary concatenation...")
        try:
            with open(output_path, "wb") as out:
                for seg_path in segments:
                    with open(seg_path, "rb") as seg:
                        out.write(seg.read())
        except Exception as ex:
            print(f"[ERROR] Binary concatenation fallback failed: {ex}")
    finally:
        # Чистим временный файл списка
        if os.path.exists(list_path):
            try:
                os.remove(list_path)
            except Exception as e:
                print(f"[WARN] Failed to delete temporary list file: {e}")

def _parse_alignment_to_words(alignment):
    """
    Группирует посимвольные тайминги ElevenLabs в слова с границами.
    """
    characters = alignment.get("characters", [])
    starts = alignment.get("character_start_times_seconds", [])
    ends = alignment.get("character_end_times_seconds", [])
    
    words = []
    current_word_chars = []
    current_start = None
    current_end = None
    
    for char, start, end in zip(characters, starts, ends):
        if char.isspace() or char in [" ", "\t", "\n", "\r"]:
            if current_word_chars:
                words.append({
                    "text": "".join(current_word_chars),
                    "start": current_start,
                    "end": current_end
                })
                current_word_chars = []
                current_start = None
                current_end = None
        else:
            if current_start is None:
                current_start = start
            current_end = end
            current_word_chars.append(char)
            
    if current_word_chars:
        words.append({
            "text": "".join(current_word_chars),
            "start": current_start,
            "end": current_end
        })
        
    return words


def _build_dynamic_srt_from_words(words, max_words=0):
    """
    Строит форматированный SRT из списка слов с таймингами.
    Если max_words == 0, группирует по знакам препинания (. ! ?) или до 8 слов.
    Если max_words > 0, группирует по max_words слов.
    """
    if not words:
        return ""
        
    chunks = []
    current_chunk = []
    
    for w in words:
        current_chunk.append(w)
        text = w["text"]
        
        end_chunk = False
        if max_words > 0:
            if len(current_chunk) >= max_words:
                end_chunk = True
        else:
            has_ending_punc = any(text.endswith(p) for p in [".", "!", "?", "...", "»"])
            if has_ending_punc or len(current_chunk) >= 8:
                end_chunk = True
                
        if end_chunk:
            chunks.append(current_chunk)
            current_chunk = []
            
    if current_chunk:
        chunks.append(current_chunk)
        
    lines = []
    for idx, chunk in enumerate(chunks, start=1):
        start_time = chunk[0]["start"]
        end_time = chunk[-1]["end"]
        chunk_text = " ".join(w["text"] for w in chunk)
        
        lines.append(str(idx))
        lines.append(f"{_fmt_srt_time(start_time)} --> {_fmt_srt_time(end_time)}")
        lines.append(chunk_text)
        lines.append("")
        
    return "\n".join(lines)


def _split_segments_to_dynamic_srt(segments, max_words=0):
    """Генерирует SRT из сегментов [{start, end, text}], опционально разбивая по max_words с весами по длине слов."""
    if not segments:
        return ""

    if max_words > 0:
        all_words = []
        for seg in segments:
            text = (seg.get("text") or "").strip()
            if not text:
                continue
            words_in_seg = text.split()
            if not words_in_seg:
                continue

            start = float(seg.get("start", 0.0))
            end = float(seg.get("end", start))
            duration = max(0.0, end - start)
            weights = [max(len(w), 1) for w in words_in_seg]
            total_weight = sum(weights)

            cursor = start
            for word_text, weight in zip(words_in_seg, weights):
                word_dur = duration * (weight / total_weight) if total_weight > 0 else 0.0
                all_words.append({
                    "text": word_text,
                    "start": cursor,
                    "end": cursor + word_dur,
                })
                cursor += word_dur

        return _build_dynamic_srt_from_words(all_words, max_words)

    lines = []
    idx = 1
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        lines.append(str(idx))
        lines.append(f"{_fmt_srt_time(float(seg.get('start', 0.0)))} --> {_fmt_srt_time(float(seg.get('end', 0.0)))}")
        lines.append(text)
        lines.append("")
        idx += 1
    return "\n".join(lines)


def _split_srt_text_by_max_words(srt_text, max_words):
    """Разбивает существующий SRT-текст на более короткие блоки по max_words слов."""
    if not srt_text or max_words <= 0:
        return srt_text

    normalized = srt_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return srt_text

    segments = []
    for raw_block in re.split(r"\n\s*\n", normalized):
        lines = [line.strip() for line in raw_block.split("\n") if line.strip()]
        time_idx = -1
        for i, line in enumerate(lines):
            if "-->" in line:
                time_idx = i
                break
        if time_idx == -1 or time_idx + 1 >= len(lines):
            continue
        parts = lines[time_idx].split("-->")
        if len(parts) != 2:
            continue
        start_sec = _parse_srt_time(parts[0])
        end_sec = _parse_srt_time(parts[1])
        text = " ".join(lines[time_idx + 1 :]).strip()
        if text:
            segments.append({"start": start_sec, "end": end_sec, "text": text})

    if not segments:
        return srt_text
    return _split_segments_to_dynamic_srt(segments, max_words)


def _build_hybrid_srt(segments, output_path, max_words_per_sub=0):
    """Генерирует SRT-файл из переведённых сегментов с возможностью динамического разбиения."""
    srt_content = _split_segments_to_dynamic_srt(segments, max_words_per_sub)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(srt_content)



# ─── Фоновая логика дубляжа ─────────────────────────────────────────────

def _run_dubbing_batch(session_id, file_path, content_type, api_key, source_lang, num_speakers, lang_list, drop_bg_audio, highest_res, max_words_per_sub=0, create_subtitles=True, dubbing_mode="v2", cloning_strength=7.0, disable_voice_cloning=False, use_profanity_filter=False):
    """Запускает дубляж для всех языков параллельно (единый проект для v2), затем опрашивает статус."""
    headers = {"xi-api-key": api_key}

    # Шаг 1: отправляем запросы на дубляж
    if dubbing_mode == "v2":
        project_id = _create_dubbing_v2_project(
            file_path, content_type, headers, source_lang,
            cloning_strength=cloning_strength,
            disable_voice_cloning=disable_voice_cloning,
            use_profanity_filter=use_profanity_filter,
        )
        if project_id:
            print(f"[INFO] Single Dubbing v2 Project created for batch ({len(lang_list)} langs): {project_id}")

            def add_lang(lang):
                return lang, _add_dubbing_v2_language(project_id, lang, headers)

            with ThreadPoolExecutor(max_workers=3) as pool:
                futures = [pool.submit(add_lang, lang) for lang in lang_list]
                for future in as_completed(futures):
                    lang, result = future.result()
                    with tasks_lock:
                        if result.get("error"):
                            dubbing_tasks[session_id][lang]["status"] = "failed"
                            dubbing_tasks[session_id][lang]["error"] = result["error"]
                        else:
                            dubbing_tasks[session_id][lang]["dubbing_id"] = result["dubbing_id"]
                            dubbing_tasks[session_id][lang]["language_id"] = result.get("language_id")
                            dubbing_tasks[session_id][lang]["is_v2_project"] = True
                            dubbing_tasks[session_id][lang]["status"] = "processing"
        else:
            print("[WARN] Dubbing v2 Project creation failed, falling back to legacy v1 per language.")
            dubbing_mode = "v1"

    if dubbing_mode != "v2":
        def submit_one(lang):
            return lang, _submit_dubbing(file_path, content_type, headers, source_lang, num_speakers, lang, drop_bg_audio, highest_res, "v1", cloning_strength, disable_voice_cloning, use_profanity_filter)

        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = [pool.submit(submit_one, lang) for lang in lang_list]
            for future in as_completed(futures):
                lang, result = future.result()
                with tasks_lock:
                    if result.get("error"):
                        dubbing_tasks[session_id][lang]["status"] = "failed"
                        dubbing_tasks[session_id][lang]["error"] = result["error"]
                    else:
                        dubbing_tasks[session_id][lang]["dubbing_id"] = result["dubbing_id"]
                        dubbing_tasks[session_id][lang]["language_id"] = result.get("language_id")
                        dubbing_tasks[session_id][lang]["is_v2_project"] = result.get("is_v2_project", False)
                        dubbing_tasks[session_id][lang]["status"] = "processing"

    # Шаг 2: опрашиваем статусы до завершения всех
    pending = set()
    with tasks_lock:
        for lang in lang_list:
            if dubbing_tasks[session_id][lang]["status"] == "processing":
                pending.add(lang)

    session_dir = os.path.join(OUTPUT_FOLDER, session_id)
    os.makedirs(session_dir, exist_ok=True)

    while pending:
        time.sleep(POLL_INTERVAL)
        done = set()
        for lang in list(pending):
            with tasks_lock:
                dubbing_id = dubbing_tasks[session_id][lang]["dubbing_id"]
                language_id = dubbing_tasks[session_id][lang].get("language_id")
                is_v2 = dubbing_tasks[session_id][lang].get("is_v2_project", False)

            status_data = _check_dubbing_status(dubbing_id, headers, lang=lang, language_id=language_id, is_v2_project=is_v2)
            status = status_data.get("status", "unknown")

            if status == "dubbed":
                # Скачиваем субтитры
                has_srt = False
                if create_subtitles:
                    has_srt = _download_dubbed_transcript(dubbing_id, lang, headers, session_dir, max_words_per_sub, language_id=language_id, is_v2_project=is_v2)

                # Скачиваем аудио/медиафайл
                downloaded_ext = _download_dubbed_audio(dubbing_id, lang, headers, session_dir, language_id=language_id, is_v2_project=is_v2)
                audio_ok = bool(downloaded_ext)

                with tasks_lock:
                    if audio_ok:
                        dubbing_tasks[session_id][lang]["status"] = "completed"
                        dubbing_tasks[session_id][lang]["ext"] = downloaded_ext
                        dubbing_tasks[session_id][lang]["has_srt"] = has_srt
                    elif has_srt:
                        # Если субтитры успешно скачались, но аудио задержалось, отдаем SRT пользователю
                        dubbing_tasks[session_id][lang]["status"] = "completed"
                        dubbing_tasks[session_id][lang]["ext"] = None
                        dubbing_tasks[session_id][lang]["has_srt"] = True
                        dubbing_tasks[session_id][lang]["error"] = "Аудио недоступно, субтитры готовы"
                    else:
                        dubbing_tasks[session_id][lang]["status"] = "failed"
                        dubbing_tasks[session_id][lang]["error"] = "Ошибка скачивания медиафайла"

                done.add(lang)

            elif status == "failed":
                with tasks_lock:
                    dubbing_tasks[session_id][lang]["status"] = "failed"
                    dubbing_tasks[session_id][lang]["error"] = status_data.get("error", "Дубляж не удался")
                done.add(lang)

        pending -= done


def _create_dubbing_v2_project(file_path, content_type, headers, source_lang, cloning_strength=7.0, disable_voice_cloning=False, use_profanity_filter=False):
    """Создать проект дубляжа через Dubbing v2 Projects API (POST /v1/dubbing/project).
    Не передаём num_speakers (модель v2 определяет спикеров автоматически и может отклонять этот параметр).
    """
    create_project_url = f"{ELEVENLABS_BASE}/dubbing/project"
    for attempt in range(MAX_RETRIES):
        try:
            with open(file_path, "rb") as f:
                files = {
                    "file": (os.path.basename(file_path), f, content_type),
                }
                project_data = {
                    "name": f"Dubbing_v2_{os.path.basename(file_path)}",
                    "model_id": "dubbing_v2",
                    "cloning_strength": str(cloning_strength),
                }
                if disable_voice_cloning:
                    project_data["disable_voice_cloning"] = "true"
                if use_profanity_filter:
                    project_data["use_profanity_filter"] = "true"
                if source_lang and source_lang != "auto":
                    project_data["source_language"] = source_lang

                print(f"[DEBUG] Creating Dubbing v2 Project: {create_project_url}")
                print(f"[DEBUG] Project data: {project_data}")
                resp = http_requests.post(create_project_url, headers=headers, files=files, data=project_data, timeout=120)
                print(f"[DEBUG] Project create response {resp.status_code}: {resp.text[:500]}")

            if resp.status_code in (200, 201):
                body = resp.json()
                project_id = body.get("project_id")
                print(f"[INFO] Dubbing v2 Project created: {project_id}")
                return project_id
            elif resp.status_code == 429:
                time.sleep(min(60, 10 * (attempt + 1)))
                continue
            elif resp.status_code >= 500:
                time.sleep(min(30, 5 * (attempt + 1)))
                continue
            else:
                print(f"[WARN] Dubbing v2 Projects API failed HTTP {resp.status_code}: {resp.text[:300]}")
                break
        except Exception as e:
            print(f"[ERROR] Dubbing v2 Project attempt {attempt+1} error: {e}")
            if attempt < MAX_RETRIES - 1:
                time.sleep(5)
                continue
            break

    return None


def _add_dubbing_v2_language(project_id, target_lang, headers):
    """Добавить целевой язык в существующий Dubbing v2 Project."""
    add_lang_url = f"{ELEVENLABS_BASE}/dubbing/project/{project_id}/language"
    lang_payload = {"target_language": target_lang}
    for attempt in range(MAX_RETRIES):
        try:
            print(f"[DEBUG] Adding language {target_lang}: POST {add_lang_url}")
            resp_lang = http_requests.post(add_lang_url, headers=headers, json=lang_payload, timeout=60)
            print(f"[DEBUG] Add language response {resp_lang.status_code}: {resp_lang.text[:500]}")
            if resp_lang.status_code in (200, 201):
                lang_body = resp_lang.json()
                language_id = lang_body.get("language_id") or lang_body.get("id")
                print(f"[INFO] Language {target_lang} added: language_id={language_id}")
                return {"dubbing_id": project_id, "language_id": language_id, "is_v2_project": True}
            elif resp_lang.status_code == 429:
                time.sleep(min(60, 10 * (attempt + 1)))
                continue
            elif resp_lang.status_code >= 500:
                time.sleep(min(30, 5 * (attempt + 1)))
                continue
            else:
                return {"error": f"HTTP {resp_lang.status_code}: {resp_lang.text[:200]}"}
        except Exception as e:
            if attempt < MAX_RETRIES - 1:
                time.sleep(5)
                continue
            return {"error": str(e)}
    return {"error": f"Не удалось добавить язык {target_lang}"}


def _submit_dubbing_v2_project(file_path, content_type, headers, source_lang, target_lang, cloning_strength=7.0, disable_voice_cloning=False, use_profanity_filter=False):
    """Создать проект Dubbing v2 для одного языка (обёртка для обратной совместимости)."""
    project_id = _create_dubbing_v2_project(
        file_path, content_type, headers, source_lang,
        cloning_strength=cloning_strength,
        disable_voice_cloning=disable_voice_cloning,
        use_profanity_filter=use_profanity_filter,
    )
    if not project_id:
        return None
    res = _add_dubbing_v2_language(project_id, target_lang, headers)
    if res.get("error"):
        return None
    return res


def _submit_dubbing(file_path, content_type, headers, source_lang, num_speakers, target_lang, drop_bg_audio, highest_res, dubbing_mode="v2", cloning_strength=7.0, disable_voice_cloning=False, use_profanity_filter=False):
    """Отправить файл на дубляж в один язык."""
    # Если выбрана Dubbing v2 — используем Projects API
    if dubbing_mode == "v2":
        v2_res = _submit_dubbing_v2_project(file_path, content_type, headers, source_lang, target_lang, cloning_strength, disable_voice_cloning, use_profanity_filter)
        if v2_res and v2_res.get("dubbing_id"):
            print(f"[INFO] Dubbing v2 Project launched for {target_lang}: {v2_res['dubbing_id']}")
            return v2_res

    # Legacy эндпоинт (v1 или fallback)
    url = f"{ELEVENLABS_BASE}/dubbing"
    for attempt in range(MAX_RETRIES):
        try:
            with open(file_path, "rb") as f:
                files = {
                    "file": (os.path.basename(file_path), f, content_type),
                }
                data = {
                    "target_lang": target_lang,
                    "source_lang": source_lang,
                    "num_speakers": num_speakers,
                    "drop_background_audio": "true" if drop_bg_audio else "false",
                    "highest_resolution": "true" if highest_res else "false",
                }
                if disable_voice_cloning:
                    data["disable_voice_cloning"] = "true"
                if use_profanity_filter:
                    data["use_profanity_filter"] = "true"
                if dubbing_mode == "v1":
                    data["model_id"] = "dubbing_v1"

                print(f"[DEBUG] Submitting legacy dubbing to {url} with data: {data}")
                resp = http_requests.post(url, headers=headers, files=files, data=data, timeout=120)
                print(f"[DEBUG] ElevenLabs response {resp.status_code}: {resp.text[:300]}")

            if resp.status_code == 200:
                body = resp.json()
                dubbing_id = body.get("dubbing_id")
                print(f"[INFO] Legacy dubbing created for {target_lang}: {dubbing_id}")
                return {"dubbing_id": dubbing_id, "language_id": None, "is_v2_project": False}
            elif resp.status_code == 429:
                time.sleep(min(60, 10 * (attempt + 1)))
                continue
            elif resp.status_code >= 500:
                time.sleep(min(30, 5 * (attempt + 1)))
                continue
            else:
                return {"error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
        except Exception as e:
            if attempt < MAX_RETRIES - 1:
                time.sleep(5)
                continue
            return {"error": str(e)}
    return {"error": "Превышено число попыток"}


def _check_dubbing_status(dubbing_id, headers, lang=None, language_id=None, is_v2_project=False):
    """Проверить статус дубляжа.
    Для v2: GET /v1/dubbing/project/{project_id} -> status: queued/processing/ready/failed
    Для v1: GET /v1/dubbing/{dubbing_id} -> status: dubbed/dubbing/failed
    """
    if is_v2_project:
        # Для v2 важнее статус конкретного языка (project может быть ready, а язык еще генерируется)
        if language_id:
            url_lt = f"{ELEVENLABS_BASE}/dubbing/project/{dubbing_id}/language/{language_id}"
            try:
                resp = http_requests.get(url_lt, headers=headers, timeout=15)
                print(f"[DEBUG] v2 language status {url_lt} -> {resp.status_code}")
                if resp.status_code == 200:
                    lt_data = resp.json()
                    st = lt_data.get("status", "").lower()
                    print(f"[DEBUG] v2 language status: {st}")
                    if st in ["ready", "completed", "dubbed"]:
                        return {"status": "dubbed", "data": lt_data}
                    elif st == "failed":
                        return {"status": "failed", "error": lt_data.get("error", "Language failed")}
                    else:
                        return {"status": "processing"}
            except Exception as e:
                print(f"[WARN] v2 language status error: {e}")
            
            # Если проверяем конкретный язык, ждем его готовности
            return {"status": "processing"}

        # Fallback: проверяем статус проекта (если language_id почему-то нет)
        url_proj = f"{ELEVENLABS_BASE}/dubbing/project/{dubbing_id}"
        try:
            resp = http_requests.get(url_proj, headers=headers, timeout=15)
            print(f"[DEBUG] v2 project status check {url_proj} -> {resp.status_code}")
            if resp.status_code == 200:
                proj_data = resp.json()
                st = proj_data.get("status", "").lower()
                print(f"[DEBUG] v2 project status: {st}")
                if st == "ready":
                    return {"status": "dubbed", "data": proj_data}
                elif st == "failed":
                    err = proj_data.get("error")
                    err_msg = err if isinstance(err, str) else (err.get("message", "Failed") if isinstance(err, dict) else "Failed")
                    return {"status": "failed", "error": err_msg}
                else:
                    return {"status": "processing"}
        except Exception as e:
            print(f"[WARN] v2 project status error: {e}")

        return {"status": "processing"}

    # v1 Legacy: стандартный эндпоинт
    url_std = f"{ELEVENLABS_BASE}/dubbing/{dubbing_id}"
    try:
        resp = http_requests.get(url_std, headers=headers, timeout=15)
        if resp.status_code == 200:
            return resp.json()
        return {"status": "unknown", "error": f"HTTP {resp.status_code}"}
    except Exception as e:
        return {"status": "unknown", "error": str(e)}


def _download_dubbed_audio(dubbing_id, lang, headers, output_dir, language_id=None, is_v2_project=False):
    """Скачать готовый медиафайл."""
    # 1. Dubbing v2: получаем signed URL из language
    if is_v2_project and language_id:
        try:
            url_lt = f"{ELEVENLABS_BASE}/dubbing/project/{dubbing_id}/language/{language_id}"
            resp_lt = http_requests.get(url_lt, headers=headers, timeout=15)
            print(f"[DEBUG] v2 language for download {url_lt} -> {resp_lt.status_code}")
            if resp_lt.status_code == 200:
                lt_data = resp_lt.json()
                print(f"[DEBUG] v2 language data keys: {list(lt_data.keys())}")
                outputs = lt_data.get("outputs") or {}
                print(f"[DEBUG] v2 language outputs: {outputs}")
                # Ищем URL для скачивания в outputs
                download_url = None
                if isinstance(outputs, dict):
                    for key in ["lossless_audio", "audio", "video", "media", "url"]:
                        if key in outputs and outputs[key]:
                            download_url = outputs[key]
                            break
                elif isinstance(outputs, list) and len(outputs) > 0:
                    download_url = outputs[0] if isinstance(outputs[0], str) else outputs[0].get("url")
                
                if download_url:
                    print(f"[DEBUG] Downloading v2 audio from signed URL: {download_url[:100]}...")
                    resp_dl = http_requests.get(download_url, timeout=120, stream=True)
                    if resp_dl.status_code == 200:
                        ct = resp_dl.headers.get("Content-Type", "").lower()
                        ext = ".mp4" if ("video" in ct or "mp4" in ct) else ".mp3"
                        if "wav" in ct or "x-wav" in ct: ext = ".wav"
                        if "flac" in ct: ext = ".flac"
                        
                        out_path = os.path.join(output_dir, f"dubbed_{lang}{ext}")
                        total_bytes = 0
                        is_flac = False
                        with open(out_path, "wb") as f:
                            for chunk in resp_dl.iter_content(chunk_size=8192):
                                if chunk:
                                    if total_bytes == 0 and chunk.startswith(b"fLaC"):
                                        is_flac = True
                                    f.write(chunk)
                                    total_bytes += len(chunk)
                        
                        if is_flac and ext != ".flac":
                            new_path = os.path.join(output_dir, f"dubbed_{lang}.flac")
                            if os.path.exists(new_path):
                                os.remove(new_path)
                            os.rename(out_path, new_path)
                            out_path = new_path
                            ext = ".flac"

                        if total_bytes > 100:
                            print(f"[SUCCESS] Downloaded v2 media for {lang} ({total_bytes} bytes) -> {out_path}")
                            # Автоматически конвертируем FLAC в MP3 для совместимости со всеми редакторами и плеерами
                            if ext == ".flac":
                                mp3_path = os.path.join(output_dir, f"dubbed_{lang}.mp3")
                                ffmpeg_bin = _find_ffmpeg()
                                try:
                                    subprocess.run([ffmpeg_bin, "-y", "-i", out_path, "-q:a", "0", mp3_path], capture_output=True, timeout=30)
                                    if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 100:
                                        print(f"[FFMPEG] Converted FLAC to MP3 for {lang} -> {mp3_path}")
                                        ext = ".mp3"
                                except Exception as conv_err:
                                    print(f"[WARN] FLAC to MP3 conversion failed: {conv_err}")
                            return ext
                else:
                    print(f"[DEBUG] No download URL found in v2 outputs: {outputs}")
        except Exception as e:
            print(f"[WARN] v2 signed URL download error: {e}")

    # 2. Стандартные эндпоинты (v1 legacy + fallback)
    endpoints = [
        f"{ELEVENLABS_BASE}/dubbing/{dubbing_id}/audio/{lang}",
        f"{ELEVENLABS_BASE}/dubbing/resource/{dubbing_id}/{lang}",
    ]

    for attempt in range(3):
        for url in endpoints:
            try:
                resp = http_requests.get(url, headers=headers, timeout=60, stream=True)
                if resp.status_code == 200:
                    content_type = resp.headers.get("Content-Type", "").lower()
                    if "video" in content_type or "mp4" in content_type:
                        ext = ".mp4"
                    elif "wav" in content_type or "x-wav" in content_type:
                        ext = ".wav"
                    else:
                        ext = ".mp3"

                    out_path = os.path.join(output_dir, f"dubbed_{lang}{ext}")
                    total_bytes = 0
                    with open(out_path, "wb") as f:
                        for chunk in resp.iter_content(chunk_size=8192):
                            if chunk:
                                f.write(chunk)
                                total_bytes += len(chunk)

                    if total_bytes > 100:
                        print(f"[SUCCESS] Downloaded media for {lang} ({total_bytes} bytes) -> {out_path}")
                        return ext
            except Exception as e:
                print(f"[ERROR] Download media attempt {attempt+1} failed for {lang} ({url}): {e}")

        time.sleep(3)

    return None


def _download_dubbed_transcript(dubbing_id, lang, headers, output_dir, max_words_per_sub=0, language_id=None, is_v2_project=False):
    """Скачать субтитры SRT для Dubbing v2 и v1 с поддержкой динамической разбивки (max_words_per_sub)."""
    out_path = os.path.join(output_dir, f"subs_{lang}.srt")

    # 1. Dubbing v2 Project Transcript (через /language/)
    if is_v2_project and language_id:
        try:
            url_v2_sub = f"{ELEVENLABS_BASE}/dubbing/project/{dubbing_id}/language/{language_id}/transcript"
            resp = http_requests.get(url_v2_sub, headers=headers, timeout=30)
            print(f"[DEBUG] v2 transcript {url_v2_sub} -> {resp.status_code}")
            if resp.status_code == 200 and len(resp.content) > 10:
                try:
                    data = resp.json()
                    srt_content = None
                    if max_words_per_sub and max_words_per_sub > 0:
                        srt_content = _build_dynamic_srt(data, max_words_per_sub)
                        if not srt_content:
                            segs = []
                            for seg in data.get("segments", []):
                                text = (seg.get("translation") or seg.get("text") or seg.get("source_text") or "").strip()
                                if text:
                                    segs.append({
                                        "start": float(seg.get("start_s", seg.get("start", 0))),
                                        "end": float(seg.get("end_s", seg.get("end", 0))),
                                        "text": text,
                                    })
                            srt_content = _split_segments_to_dynamic_srt(segs, max_words_per_sub)
                    else:
                        segments = data.get("segments", [])
                        srt_lines = []
                        for i, seg in enumerate(segments, 1):
                            start_time = _fmt_srt_time(seg.get("start_s", seg.get("start", 0)))
                            end_time = _fmt_srt_time(seg.get("end_s", seg.get("end", 0)))
                            text = (seg.get("translation") or seg.get("text") or seg.get("source_text") or "").strip()
                            if text:
                                srt_lines.append(f"{i}\n{start_time} --> {end_time}\n{text}\n")
                        srt_content = "\n".join(srt_lines)

                    if srt_content:
                        with open(out_path, "w", encoding="utf-8") as f:
                            f.write(srt_content)
                        print(f"[SUCCESS] v2 SRT saved for {lang} (max_words={max_words_per_sub})")
                        return True
                except ValueError:
                    srt_text = resp.text
                    if max_words_per_sub and max_words_per_sub > 0:
                        srt_text = _split_srt_text_by_max_words(srt_text, max_words_per_sub)
                    with open(out_path, "w", encoding="utf-8") as f:
                        f.write(srt_text)
                    print(f"[SUCCESS] Downloaded v2 SRT transcript for {lang}")
                    return True
        except Exception as e:
            print(f"[WARN] v2 transcript download failed: {e}")

    # 2. Legacy endpoint (v1 или fallback)
    url = f"{ELEVENLABS_BASE}/dubbing/{dubbing_id}/transcript/{lang}"
    try:
        if max_words_per_sub and max_words_per_sub > 0:
            try:
                resp_json = http_requests.get(url, headers=headers, timeout=30, params={"format_type": "json"})
                if resp_json.status_code == 200 and len(resp_json.content) > 10:
                    srt_content = _build_dynamic_srt(resp_json.json(), max_words_per_sub)
                    if srt_content:
                        with open(out_path, "w", encoding="utf-8") as f:
                            f.write(srt_content)
                        return True
            except Exception as e:
                print(f"[WARN] Legacy JSON transcript fallback to SRT: {e}")

        resp = http_requests.get(url, headers=headers, timeout=30, params={"format_type": "srt"})
        if resp.status_code == 200 and len(resp.content) > 10:
            if max_words_per_sub and max_words_per_sub > 0:
                srt_text = _split_srt_text_by_max_words(resp.text, max_words_per_sub)
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(srt_text)
            else:
                with open(out_path, "wb") as f:
                    f.write(resp.content)
            return True
    except Exception:
        pass
    return False


def _build_dynamic_srt(data, max_words):
    """Собрать SRT из JSON-ответа ElevenLabs, группируя слова по max_words.
    
    JSON-структура ElevenLabs:
    {
      "utterances": [
        {
          "words": [
            {"text": "Hello", "start_s": 0.14, "end_s": 0.55},
            ...
          ]
        }
      ]
    }
    """
    all_words = []

    # Извлекаем все слова из всех utterances
    utterances = data.get("utterances", data.get("segments", []))
    if not utterances and isinstance(data, list):
        utterances = data

    for utt in utterances:
        words_list = utt.get("words", [])
        for w in words_list:
            text = w.get("text", "").strip()
            start = w.get("start_s", w.get("start", 0))
            end = w.get("end_s", w.get("end", 0))
            if text:
                all_words.append({"text": text, "start": float(start), "end": float(end)})

    if not all_words:
        return None

    # Группируем слова по max_words
    segments = []
    for i in range(0, len(all_words), max_words):
        chunk = all_words[i : i + max_words]
        seg_start = chunk[0]["start"]
        seg_end = chunk[-1]["end"]
        seg_text = " ".join(w["text"] for w in chunk)
        segments.append((seg_start, seg_end, seg_text))

    # Генерируем SRT
    lines = []
    for idx, (start, end, text) in enumerate(segments, start=1):
        lines.append(str(idx))
        lines.append(f"{_fmt_srt_time(start)} --> {_fmt_srt_time(end)}")
        lines.append(text)
        lines.append("")

    return "\n".join(lines)


def _fmt_srt_time(seconds):
    """Форматировать секунды в SRT-таймкод: HH:MM:SS,mmm (без переполнения 1000мс)."""
    total_ms = max(0, int(round(float(seconds) * 1000)))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# ─── Запуск ──────────────────────────────────────────────────────────────

def open_browser(app_port=5000):
    """Открыть браузер через 1.5 секунды после старта."""
    time.sleep(1.5)
    webbrowser.open(f"http://localhost:{app_port}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    # Можно передать порт через аргумент командной строки
    port = 5000
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            pass

    host = os.environ.get("HOST", "127.0.0.1")
    threading.Thread(target=open_browser, args=(port,), daemon=True).start()

    print(f"\n[*] ElevenLabs Dubbing App started on http://{host}:{port}!")
    print(f"[*] Open in browser: http://localhost:{port}\n")
    app.run(host=host, port=port, debug=False)
