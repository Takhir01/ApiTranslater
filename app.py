"""
ElevenLabs Dubbing Web App
Веб-приложение для автоматического дубляжа аудио/видео на 10 языков
через ElevenLabs Dubbing API.
"""

import os
import sys
import io
import copy
import re
import shutil
import subprocess
import zipfile
import json
import time
import threading
import webbrowser
from datetime import datetime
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
USER_PRESETS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_presets.json")


def _load_user_presets():
    """Читает пользовательские пресеты промптов из user_presets.json."""
    if not os.path.exists(USER_PRESETS_PATH):
        return []
    try:
        with open(USER_PRESETS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_user_presets(presets):
    """Сохраняет пользовательские пресеты промптов в user_presets.json."""
    with open(USER_PRESETS_PATH, "w", encoding="utf-8") as f:
        json.dump(presets, f, ensure_ascii=False, indent=2)


def _parse_glossary(glossary):
    """Разбирает строку/список глоссария (через запятую или перенос строки) в список уникальных терминов."""
    if not glossary:
        return []
    if isinstance(glossary, list):
        raw_items = [str(x).strip() for x in glossary]
    else:
        raw_items = re.split(r"[,\n;]+", str(glossary))
    seen = set()
    terms = []
    for item in raw_items:
        t = item.strip()
        if t and t.lower() not in seen:
            seen.add(t.lower())
            terms.append(t)
    return terms


def _resolve_translation_system_prompt(translation_mode="simple", custom_prompt=None, glossary=None, extra_instruction=""):
    """Собирает системный промпт из пресета/кастомного текста, правил audio-tags и глоссария."""
    base_prompt = PROMPT_PRESETS["simple"]["prompt"]
    mode = (translation_mode or "simple").strip()

    if mode == "custom" and custom_prompt and custom_prompt.strip():
        base_prompt = custom_prompt.strip()
    elif mode in PROMPT_PRESETS:
        base_prompt = PROMPT_PRESETS[mode]["prompt"]
    else:
        for p in _load_user_presets():
            if p.get("id") == mode and p.get("prompt"):
                base_prompt = p["prompt"].strip()
                break

    parts = [base_prompt]
    parts.append(
        "Preserve any bracketed ElevenLabs audio/emotion tags such as [laughs], [whispers], "
        "[sighs], [excited], [curious], [pauses] verbatim in the appropriate places."
    )

    terms = _parse_glossary(glossary)
    if terms:
        parts.append(
            "DO NOT translate, transliterate, or alter these brand names / terms — keep them exact: "
            + ", ".join(terms)
            + "."
        )

    if extra_instruction:
        parts.append(extra_instruction.strip())

    return "\n\n".join(parts)


def _save_session_meta(session_id, meta_dict):
    """Сохраняет метаданные сессии в output/<session_id>/meta.json (без API-ключей)."""
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return
    os.makedirs(session_dir, exist_ok=True)
    meta_path = os.path.join(session_dir, "meta.json")
    tmp_path = meta_path + ".tmp"
    safe_meta = dict(meta_dict)
    safe_meta.setdefault("session_id", session_id)
    safe_meta.setdefault("created_at", int(time.time() * 1000))
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(safe_meta, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, meta_path)
    except Exception as e:
        print(f"[WARN] Failed to save meta.json for {session_id}: {e}")


def _load_session_meta(session_dir):
    """Читает meta.json сессии, если он существует."""
    meta_path = os.path.join(session_dir, "meta.json")
    if os.path.exists(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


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

PROMPT_PRESETS = {
    "simple": {
        "name": "Стандартный",
        "prompt": "You are a professional translator.",
    },
    "logiclike": {
        "name": "💎 LogicLike (Креатив)",
        "prompt": LOGICLIKE_GUIDE.strip(),
    },
    "shorts": {
        "name": "⚡ Shorts / Reels (Динамичный)",
        "prompt": (
            "Ты — сценарист вирусных коротких видео (Shorts/Reels/TikTok). "
            "Переводи максимально живо, разговорно и лаконично: сильный хук в первой фразе, "
            "короткие ритмичные предложения под быструю начитку, без канцелярита и дословных калек."
        ),
    },
    "corporate": {
        "name": "🏢 Официальный / B2B",
        "prompt": (
            "Ты — профессиональный переводчик делового и корпоративного видеоконтента. "
            "Сохраняй уважительный, ясный, уверенный тон и точную отраслевую терминологию."
        ),
    },
}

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
    """Проверка валидности API-ключа ElevenLabs (включая Restricted-ключи без user_read)."""
    data = request.get_json() or {}
    api_key = data.get("api_key", "").strip()
    if not api_key:
        return jsonify({"valid": False, "error": "API-ключ не указан"}), 400

    try:
        headers = {"xi-api-key": api_key}
        resp = http_requests.get(f"{ELEVENLABS_BASE}/user", headers=headers, timeout=10)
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

        detail_status = ""
        err_msg = f"HTTP {resp.status_code}"
        try:
            err_json = resp.json()
            detail = err_json.get("detail")
            if isinstance(detail, dict):
                detail_status = str(detail.get("status") or "")
                err_msg = detail.get("message") or detail_status or str(detail)
            elif isinstance(detail, str):
                err_msg = detail
            elif "message" in err_json:
                err_msg = err_json["message"]
        except Exception:
            if resp.text:
                err_msg = resp.text[:100]

        is_missing_perm = (
            detail_status.lower() == "missing_permissions"
            or "missing the permission" in err_msg.lower()
        )

        # Fallback для restricted-ключей без права user_read: проверяем /v1/models или /v1/voices
        for probe_url, fetch_models in (
            (f"{ELEVENLABS_BASE}/models", True),
            (f"{ELEVENLABS_BASE}/voices", False),
        ):
            try:
                probe_resp = http_requests.get(probe_url, headers=headers, timeout=10)
                if probe_resp.status_code == 200:
                    return jsonify({
                        "valid": True,
                        "tier": "Restricted (активен)",
                        "character_count": 0,
                        "character_limit": 0,
                        "models": _fetch_elevenlabs_models(api_key) if fetch_models else DEFAULT_MODELS,
                    })
            except Exception:
                pass

        # ElevenLabs возвращает invalid_api_key для неверного ключа и missing_permissions только для подлинного restricted-ключа
        if resp.status_code in (401, 403) and is_missing_perm:
            return jsonify({
                "valid": True,
                "tier": "Restricted (без user_read)",
                "character_count": 0,
                "character_limit": 0,
                "models": DEFAULT_MODELS,
            })

        return jsonify({"valid": False, "error": f"Ошибка ElevenLabs ({err_msg})"}), 401
    except Exception as e:
        return jsonify({"valid": False, "error": str(e)}), 500


@app.route("/api/prompts", methods=["GET"])
def get_prompts():
    """Возвращает встроенные и пользовательские пресеты промптов."""
    builtin = [
        {"id": k, "name": v["name"], "prompt": v["prompt"]}
        for k, v in PROMPT_PRESETS.items()
    ]
    return jsonify({"builtin": builtin, "custom": _load_user_presets()})


@app.route("/api/prompts", methods=["POST"])
def save_prompt_preset():
    """Сохраняет или обновляет пользовательский пресет промпта."""
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    prompt_text = (data.get("prompt") or "").strip()
    preset_id = (data.get("id") or "").strip()

    if not name or not prompt_text:
        return jsonify({"error": "Название и текст промпта не могут быть пустыми"}), 400

    if not preset_id:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_").lower()
        preset_id = f"custom_{slug or 'preset'}_{int(time.time())}"

    presets = _load_user_presets()
    updated = False
    for p in presets:
        if p.get("id") == preset_id:
            p["name"] = name
            p["prompt"] = prompt_text
            updated = True
            break
    if not updated:
        presets.append({"id": preset_id, "name": name, "prompt": prompt_text})

    _save_user_presets(presets)
    return jsonify({"success": True, "preset": {"id": preset_id, "name": name, "prompt": prompt_text}, "custom": presets})


@app.route("/api/prompts/<preset_id>", methods=["DELETE"])
def delete_prompt_preset(preset_id):
    """Удаляет пользовательский пресет промпта."""
    presets = _load_user_presets()
    new_presets = [p for p in presets if p.get("id") != preset_id]
    if len(new_presets) == len(presets):
        return jsonify({"error": "Пресет не найден"}), 404
    _save_user_presets(new_presets)
    return jsonify({"success": True, "custom": new_presets})


def _isolate_audio_elevenlabs(input_path, api_key, output_path):
    """Очищает речь от фоновой музыки и шума через ElevenLabs Audio Isolation API."""
    if not api_key or not os.path.exists(input_path):
        return None
    url = f"{ELEVENLABS_BASE}/audio-isolation"
    try:
        with open(input_path, "rb") as f:
            resp = http_requests.post(
                url,
                headers={"xi-api-key": api_key},
                files={"audio": (os.path.basename(input_path), f)},
                stream=True,
                timeout=300,
            )
        if resp.status_code == 200:
            total = 0
            with open(output_path, "wb") as out:
                for chunk in resp.iter_content(chunk_size=8192):
                    if chunk:
                        out.write(chunk)
                        total += len(chunk)
            if total > 100:
                print(f"[INFO] Audio Isolation succeeded ({total} bytes) -> {output_path}")
                return output_path
        else:
            print(f"[WARN] Audio Isolation HTTP {resp.status_code}: {resp.text[:250]}")
    except Exception as e:
        print(f"[WARN] Audio Isolation exception: {e}")
    return None


@app.route("/api/isolate-audio", methods=["POST"])
def api_isolate_audio():
    """Автономная очистка голоса от музыки и шумов через ElevenLabs Audio Isolation."""
    api_key = request.form.get("api_key", "").strip()
    if not api_key:
        return jsonify({"error": "API-ключ ElevenLabs не указан"}), 400
    if "file" not in request.files:
        return jsonify({"error": "Файл не загружен"}), 400
    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "Пустое имя файла"}), 400

    safe_name = _safe_filename(file.filename)
    in_path = os.path.join(UPLOAD_FOLDER, f"iso_in_{int(time.time() * 1000)}_{safe_name}")
    file.save(in_path)

    session_id = f"isolated_{int(time.time() * 1000)}"
    sess_dir = os.path.join(OUTPUT_FOLDER, session_id)
    os.makedirs(sess_dir, exist_ok=True)
    out_path = os.path.join(sess_dir, "isolated.mp3")

    res = _isolate_audio_elevenlabs(in_path, api_key, out_path)
    if not res:
        return jsonify({"error": "Не удалось очистить аудио через Audio Isolation API"}), 500

    _save_session_meta(session_id, {
        "type": "isolated",
        "source_name": safe_name,
        "languages": ["isolated"],
    })
    return jsonify({
        "session_id": session_id,
        "download_url": f"/api/isolated/{session_id}",
        "preview_url": f"/api/isolated/{session_id}?inline=1",
    })


@app.route("/api/isolated/<session_id>")
def download_isolated_audio(session_id):
    """Скачать или прослушать очищенный файл."""
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir) or not os.path.exists(os.path.join(session_dir, "isolated.mp3")):
        return jsonify({"error": "Файл не найден"}), 404
    inline = request.args.get("inline") == "1"
    return send_from_directory(session_dir, "isolated.mp3", as_attachment=not inline)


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
    sub_options = _parse_sub_options(request.form, is_form=True)
    max_words_per_sub = sub_options["max_words"]
    try:
        cloning_strength = float(request.form.get("cloning_strength", "7.0"))
    except (ValueError, TypeError):
        cloning_strength = 7.0
    disable_voice_cloning = request.form.get("disable_voice_cloning") == "true"
    use_profanity_filter = request.form.get("use_profanity_filter") == "true"
    isolate_voice = request.form.get("isolate_voice") == "true"
    glossary = request.form.get("glossary", "").strip()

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
    _save_session_meta(session_id, {
        "type": "dubbing",
        "source_name": filename,
        "source_lang": source_lang,
        "languages": lang_list,
        "dubbing_mode": dubbing_mode,
        "glossary": glossary,
        "isolate_voice": isolate_voice,
    })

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
        args=(session_id, file_path, content_type, api_key, source_lang, num_speakers, lang_list, drop_bg_audio, highest_res, max_words_per_sub, create_subtitles, dubbing_mode, cloning_strength, disable_voice_cloning, use_profanity_filter, isolate_voice, glossary, sub_options),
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
    inline = request.args.get("inline") == "1"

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
                        return send_from_directory(session_dir, f"dubbed_{cur_lang}.mp3", as_attachment=not inline)
                return send_from_directory(session_dir, os.path.basename(file_path), as_attachment=not inline)

    # Резервный поиск любого файла dubbed_{cur_lang}.* (кроме srt)
    for cur_lang in target_langs:
        for fname in os.listdir(session_dir):
            if fname.startswith(f"dubbed_{cur_lang}.") and not fname.endswith(".srt"):
                return send_from_directory(session_dir, fname, as_attachment=not inline)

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
    custom_prompt = (data.get("custom_prompt") or "").strip() or None
    glossary = (data.get("glossary") or "").strip() or None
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
            paragraphs, openai_key, source_lang_name, lang_names_map, translation_mode,
            openai_model=openai_model, custom_prompt=custom_prompt, glossary=glossary
        )
    else:
        translations = _translate_with_chatgpt(
            text, openai_key, source_lang_name, lang_names_map, translation_mode,
            openai_model=openai_model, custom_prompt=custom_prompt, glossary=glossary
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
    custom_prompt = (data.get("custom_prompt") or "").strip() or None
    glossary = (data.get("glossary") or "").strip() or None
    openai_model = (data.get("openai_model") or "").strip() or None
    voice_id = data.get("voice_id", "")
    model_id = data.get("model_id", DEFAULT_TTS_MODEL)
    stability = float(data.get("stability", 0.5))
    similarity = float(data.get("similarity", 0.75))
    style = float(data.get("style", 0.0))
    use_boost = data.get("use_boost", True)
    use_dialogue_api = bool(data.get("use_dialogue_api", False))
    speed = float(data.get("speed", 1.0))
    target_duration = data.get("target_duration")  # секунды или None
    if target_duration is not None:
        target_duration = float(target_duration)

    translations = data.get("translations")
    speaker_voices = data.get("speaker_voices")
    max_words_per_sub = int(data.get("max_words_per_sub", 0))
    split_by_paragraphs = data.get("split_by_paragraphs", True)
    create_subtitles = data.get("create_subtitles", True)
    sub_options = _parse_sub_options(data, is_form=False)
    max_words_per_sub = sub_options["max_words"]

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
    _save_session_meta(session_id, {
        "type": "tts",
        "source_name": (text[:60].replace("\n", " ") + ("..." if len(text) > 60 else "")) if text else "TTS",
        "source_lang": source_lang,
        "languages": languages,
        "model_id": model_id,
        "translation_mode": translation_mode,
        "glossary": glossary or "",
        "use_dialogue_api": use_dialogue_api,
    })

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
              translations, max_words_per_sub, split_by_paragraphs, create_subtitles,
              speaker_voices, openai_model, glossary, custom_prompt, use_dialogue_api, sub_options),
        daemon=True,
    )
    thread.start()

    return jsonify({"session_id": session_id, "languages": languages})


@app.route("/api/tts/regenerate", methods=["POST"])
def regenerate_tts_lang():
    """Перегенерирует один язык в существующей TTS-сессии."""
    data = request.get_json() or {}
    session_id = (data.get("session_id") or "").strip()
    lang = (data.get("lang") or "").strip()
    elevenlabs_key = (data.get("elevenlabs_key") or "").strip()
    openai_key = (data.get("openai_key") or "").strip()
    text = (data.get("text") or "").strip()
    source_lang = data.get("source_lang", "en")
    translation_mode = data.get("translation_mode", "simple")
    custom_prompt = (data.get("custom_prompt") or "").strip() or None
    glossary = (data.get("glossary") or "").strip() or None
    openai_model = (data.get("openai_model") or "").strip() or None
    voice_id = data.get("voice_id", "")
    model_id = data.get("model_id", DEFAULT_TTS_MODEL)
    stability = max(0.0, min(1.0, float(data.get("stability", 0.5))))
    similarity = max(0.0, min(1.0, float(data.get("similarity", 0.75))))
    style = max(0.0, min(1.0, float(data.get("style", 0.0))))
    use_boost = data.get("use_boost", True)
    use_dialogue_api = bool(data.get("use_dialogue_api", False))
    speed = max(0.3, min(3.0, float(data.get("speed", 1.0))))
    target_duration = data.get("target_duration")
    if target_duration is not None:
        target_duration = float(target_duration)
    translations = data.get("translations")
    speaker_voices = data.get("speaker_voices")
    max_words_per_sub = int(data.get("max_words_per_sub", 0))
    split_by_paragraphs = data.get("split_by_paragraphs", True)
    create_subtitles = data.get("create_subtitles", True)
    sub_options = _parse_sub_options(data, is_form=False)
    max_words_per_sub = sub_options["max_words"]

    if not session_id or not lang:
        return jsonify({"error": "Не указаны session_id или lang"}), 400
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not elevenlabs_key or not voice_id:
        return jsonify({"error": "Не указаны ElevenLabs ключ или голос"}), 400
    if not translations and not openai_key:
        return jsonify({"error": "Не указан API-ключ OpenAI"}), 400

    with tasks_lock:
        if session_id not in tts_tasks:
            tts_tasks[session_id] = {}
        tts_tasks[session_id][lang] = {
            "status": "queued",
            "error": None,
            "translated_text": tts_tasks[session_id].get(lang, {}).get("translated_text"),
            "has_srt": False,
        }

    thread = threading.Thread(
        target=_run_tts_batch,
        args=(session_id, text, elevenlabs_key, openai_key,
              source_lang, [lang], voice_id, speed, target_duration,
              model_id, stability, similarity, style, use_boost, translation_mode,
              translations, max_words_per_sub, split_by_paragraphs, create_subtitles,
              speaker_voices, openai_model, glossary, custom_prompt, use_dialogue_api, sub_options),
        daemon=True,
    )
    thread.start()
    return jsonify({"session_id": session_id, "lang": lang, "status": "queued"})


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

    inline = request.args.get("inline") == "1"
    for cur_lang in _get_lang_candidates(lang):
        for ext in [".mp3", ".wav", ".flac", ".ogg", ".m4a"]:
            file_path = os.path.join(session_dir, f"tts_{cur_lang}{ext}")
            if os.path.exists(file_path):
                return send_from_directory(session_dir, os.path.basename(file_path), as_attachment=not inline)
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


def _collect_session_files(session_dir, session_type):
    """Собирает итоговые медиафайлы и субтитры в папке сессии по языкам."""
    if not os.path.exists(session_dir):
        return {}
    if session_type == "tts":
        prefix = "tts_"
        srt_prefixes = ("tts_", "subs_")
    elif session_type == "hybrid":
        prefix = "hybrid_"
        srt_prefixes = ("hybrid_", "subs_")
    elif session_type == "isolated":
        iso_path = os.path.join(session_dir, "isolated.mp3")
        if os.path.exists(iso_path):
            return {"isolated": {"media": iso_path, "ext": ".mp3", "srt": None}}
        return {}
    else:
        prefix = "dubbed_"
        srt_prefixes = ("subs_", "dubbed_")

    files_by_lang = {}
    entries = sorted(os.listdir(session_dir))
    media_exts = [".mp4", ".mp3", ".wav", ".flac", ".m4a", ".webm", ".ogg"]

    for fname in entries:
        fpath = os.path.join(session_dir, fname)
        if not os.path.isfile(fpath):
            continue
        if fname.startswith(prefix) and not fname.endswith(".srt"):
            stem, ext = os.path.splitext(fname)
            if ext.lower() not in media_exts:
                continue
            lang = stem[len(prefix):]
            cur = files_by_lang.setdefault(lang, {"media": None, "ext": None, "srt": None})
            # Предпочитаем mp4/mp3 над flac
            if cur["media"] is None or (cur["ext"] == ".flac" and ext.lower() == ".mp3"):
                cur["media"] = fpath
                cur["ext"] = ext.lower()

    for fname in entries:
        fpath = os.path.join(session_dir, fname)
        if not os.path.isfile(fpath) or not fname.endswith(".srt"):
            continue
        for sp in srt_prefixes:
            if fname.startswith(sp):
                lang = os.path.splitext(fname)[0][len(sp):]
                cur = files_by_lang.setdefault(lang, {"media": None, "ext": None, "srt": None})
                if cur["srt"] is None:
                    cur["srt"] = fpath
                break

    return files_by_lang


@app.route("/api/download-zip/<session_type>/<session_id>")
def download_session_zip(session_type, session_id):
    """Скачать все готовые медиафайлы и SRT сессии одним ZIP-архивом."""
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir):
        return jsonify({"error": "Сессия не найдена"}), 404

    files_by_lang = _collect_session_files(session_dir, session_type)
    if not files_by_lang:
        return jsonify({"error": "Файлы для архивации не найдены"}), 404

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for lang, item in sorted(files_by_lang.items()):
            media_path = item.get("media")
            srt_path = item.get("srt")
            if media_path and os.path.exists(media_path):
                ext = item.get("ext") or os.path.splitext(media_path)[1]
                zf.write(media_path, arcname=f"{lang}{ext}")
            if srt_path and os.path.exists(srt_path):
                zf.write(srt_path, arcname=f"{lang}.srt")
    buf.seek(0)

    safe_zip_name = _safe_filename(f"{session_id}.zip")
    return Response(
        buf.getvalue(),
        mimetype="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_zip_name}"'},
    )


@app.route("/api/export-all", methods=["POST"])
def export_all_files():
    """Пакетный экспорт всех готовых языков сессии в указанную папку проекта."""
    data = request.get_json() or {}
    session_type = data.get("session_type", "dubbing")
    session_id = (data.get("session_id") or "").strip()
    export_dir = (data.get("export_dir") or "").strip()

    if not session_id:
        return jsonify({"error": "Не указан session_id"}), 400
    if not export_dir:
        return jsonify({"error": "Не указан путь к папке экспорта"}), 400

    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir):
        return jsonify({"error": "Сессия не найдена"}), 404

    files_by_lang = _collect_session_files(session_dir, session_type)
    if not files_by_lang:
        return jsonify({"error": "Нет готовых файлов для экспорта"}), 404

    digits = re.findall(r"\d+", session_id)
    folder_name = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    if digits:
        try:
            folder_name = datetime.fromtimestamp(float(digits[0]) / 1000.0).strftime("%Y-%m-%d_%H-%M-%S")
        except Exception:
            pass

    final_export_dir = os.path.join(export_dir, folder_name)
    try:
        os.makedirs(final_export_dir, exist_ok=True)
    except Exception as e:
        return jsonify({"error": f"Не удалось создать папку экспорта: {str(e)}"}), 400

    copied_files = []
    errors = []
    ffmpeg_bin = _find_ffmpeg()

    for lang, item in sorted(files_by_lang.items()):
        media_path = item.get("media")
        ext = item.get("ext") or ""
        if media_path and os.path.exists(media_path):
            if session_type == "dubbing" and ext == ".flac":
                mp3_path = os.path.join(session_dir, f"dubbed_{lang}.mp3")
                if not os.path.exists(mp3_path):
                    try:
                        subprocess.run([ffmpeg_bin, "-y", "-i", media_path, "-q:a", "0", mp3_path], capture_output=True, timeout=30)
                    except Exception:
                        pass
                if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 100:
                    media_path = mp3_path
                    ext = ".mp3"
            dst_name = f"{lang}{ext}"
            try:
                shutil.copy2(media_path, os.path.join(final_export_dir, dst_name))
                copied_files.append(dst_name)
            except Exception as e:
                errors.append(f"{dst_name}: {e}")

        srt_path = item.get("srt")
        if srt_path and os.path.exists(srt_path):
            dst_srt = f"{lang}.srt"
            try:
                shutil.copy2(srt_path, os.path.join(final_export_dir, dst_srt))
                copied_files.append(dst_srt)
            except Exception as e:
                errors.append(f"{dst_srt}: {e}")

    if not copied_files:
        return jsonify({"error": f"Не удалось экспортировать файлы: {'; '.join(errors)}"}), 500

    try:
        _open_dir_in_os(os.path.abspath(final_export_dir))
    except Exception as e:
        print(f"[WARN] Failed to open export folder: {e}")

    return jsonify({
        "success": True,
        "copied_files": copied_files,
        "folder": final_export_dir,
        "message": f"Экспортировано файлов: {len(copied_files)} -> {final_export_dir}",
    })


@app.route("/api/sessions", methods=["GET"])
def list_sessions():
    """Возвращает список прошлых сессий из output/ для вкладки История."""
    sessions = []
    if not os.path.exists(OUTPUT_FOLDER):
        return jsonify({"sessions": []})

    for name in os.listdir(OUTPUT_FOLDER):
        sess_dir = os.path.join(OUTPUT_FOLDER, name)
        if not os.path.isdir(sess_dir):
            continue

        meta = _load_session_meta(sess_dir)
        sess_type = meta.get("type")
        if not sess_type:
            if name.startswith("tts_"):
                sess_type = "tts"
            elif name.startswith("hybrid_"):
                sess_type = "hybrid"
            elif name.startswith("isolated_"):
                sess_type = "isolated"
            else:
                sess_type = "dubbing"

        created_at = meta.get("created_at")
        if not created_at:
            digits = re.findall(r"\d+", name)
            if digits:
                try:
                    created_at = int(digits[0])
                except Exception:
                    created_at = int(os.path.getmtime(sess_dir) * 1000)
            else:
                created_at = int(os.path.getmtime(sess_dir) * 1000)

        files_by_lang = _collect_session_files(sess_dir, sess_type)
        if not files_by_lang:
            continue

        items = []
        for lang, fdata in sorted(files_by_lang.items()):
            if sess_type == "tts":
                dl_url = f"/api/tts/download/{name}/{lang}"
                srt_url = f"/api/tts/transcript/{name}/{lang}" if fdata.get("srt") else None
            elif sess_type == "hybrid":
                dl_url = f"/api/hybrid/download/{name}/{lang}"
                srt_url = f"/api/hybrid/transcript/{name}/{lang}" if fdata.get("srt") else None
            elif sess_type == "isolated":
                dl_url = f"/api/isolated/{name}"
                srt_url = None
            else:
                dl_url = f"/api/download/{name}/{lang}"
                srt_url = f"/api/transcript/{name}/{lang}" if fdata.get("srt") else None

            items.append({
                "lang": lang,
                "ext": fdata.get("ext") or ".mp3",
                "has_media": bool(fdata.get("media")),
                "has_srt": bool(fdata.get("srt")),
                "download_url": dl_url,
                "preview_url": f"{dl_url}?inline=1",
                "srt_url": srt_url,
            })

        sessions.append({
            "session_id": name,
            "type": sess_type,
            "source_name": meta.get("source_name") or name,
            "created_at": created_at,
            "items": items,
            "zip_url": f"/api/download-zip/{sess_type}/{name}",
        })

    sessions.sort(key=lambda s: s["created_at"], reverse=True)
    return jsonify({"sessions": sessions[:50]})


@app.route("/api/sessions/<session_id>", methods=["DELETE"])
def delete_session(session_id):
    """Удаляет сессию с диска и из памяти."""
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not os.path.exists(session_dir):
        return jsonify({"error": "Сессия не найдена"}), 404

    try:
        shutil.rmtree(session_dir)
    except Exception as e:
        return jsonify({"error": f"Не удалось удалить папку сессии: {e}"}), 500

    with tasks_lock:
        dubbing_tasks.pop(session_id, None)
        tts_tasks.pop(session_id, None)
        hybrid_tasks.pop(session_id, None)

    return jsonify({"success": True})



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


def _generate_dialogue_tts(inputs_list, api_key, output_dir, lang, model_id=DEFAULT_TTS_MODEL,
                           srt_path=None, max_words_per_sub=0, language_code=None, speed=1.0, target_duration=None,
                           sub_options=None):
    """Генерирует естественный мультилинейный диалог через ElevenLabs Text-to-Dialogue API."""
    import base64

    clean_inputs = [
        {"text": (item.get("text") or "").strip(), "voice_id": item.get("voice_id")}
        for item in inputs_list
        if (item.get("text") or "").strip() and item.get("voice_id")
    ]
    if not clean_inputs:
        return {"error": "Нет реплик для диалога"}

    dlg_model = model_id if model_id in ("eleven_v4", "eleven_v3") else "eleven_v4"

    # Разбиваем на чанки до ~1800 символов (лимит API ~2000 символов на запрос)
    batches = []
    cur_batch = []
    cur_len = 0
    for item in clean_inputs:
        item_len = len(item["text"])
        if cur_batch and cur_len + item_len > 1800:
            batches.append(cur_batch)
            cur_batch = [item]
            cur_len = item_len
        else:
            cur_batch.append(item)
            cur_len += item_len
    if cur_batch:
        batches.append(cur_batch)

    out_audio_path = os.path.join(output_dir, f"tts_{lang}.mp3")
    lang_dir = os.path.join(output_dir, lang)
    os.makedirs(lang_dir, exist_ok=True)
    batch_srts = []
    batch_durs = []

    for b_idx, batch in enumerate(batches):
        seg_mp3 = out_audio_path if len(batches) == 1 else os.path.join(lang_dir, f"seg_{b_idx:04d}.mp3")
        seg_srt = srt_path if len(batches) == 1 else (os.path.join(lang_dir, f"seg_{b_idx:04d}.srt") if srt_path else None)

        payload = {"model_id": dlg_model, "inputs": batch}
        if language_code:
            payload["language_code"] = language_code

        url = f"{ELEVENLABS_BASE}/text-to-dialogue/with-timestamps" if seg_srt else f"{ELEVENLABS_BASE}/text-to-dialogue"
        headers = {
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json" if seg_srt else "audio/mpeg",
        }

        ok_batch = False
        last_err = "Ошибка Text-to-Dialogue API"
        for attempt in range(MAX_RETRIES):
            try:
                resp = http_requests.post(url, headers=headers, json=payload, timeout=120, stream=not seg_srt)
                if resp.status_code == 200:
                    if seg_srt:
                        body = resp.json()
                        audio_b64 = body.get("audio_base64")
                        alignment = body.get("alignment") or body.get("normalized_alignment")
                        if not audio_b64:
                            last_err = "Отсутствует audio_base64 в ответе Text-to-Dialogue"
                            break
                        with open(seg_mp3, "wb") as f:
                            f.write(base64.b64decode(audio_b64))
                        if alignment:
                            words = _parse_alignment_to_words(alignment)
                            eff_lang = language_code or lang
                            srt_content = _build_dynamic_srt_from_words(words, max_words_per_sub, lang=eff_lang, sub_options=sub_options)
                            with open(seg_srt, "w", encoding="utf-8") as f:
                                f.write(srt_content)
                    else:
                        with open(seg_mp3, "wb") as f:
                            for chunk in resp.iter_content(chunk_size=8192):
                                if chunk:
                                    f.write(chunk)
                    ok_batch = True
                    break
                elif resp.status_code == 429:
                    time.sleep(min(60, 10 * (attempt + 1)))
                    continue
                else:
                    last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
                    break
            except Exception as e:
                last_err = str(e)
                if attempt < MAX_RETRIES - 1:
                    time.sleep(3)
                    continue
                break

        if not ok_batch:
            return {"error": last_err}

        if len(batches) > 1:
            dur = _get_mp3_duration(seg_mp3) or 1.0
            batch_durs.append(dur)
            if seg_srt:
                batch_srts.append(seg_srt)

    if len(batches) > 1:
        _concatenate_mp3_segments(lang_dir, len(batches), out_audio_path)
        if srt_path and batch_srts:
            opts = _normalize_sub_options(max_words_per_sub, sub_options)
            _merge_srt_files(batch_srts, srt_path, batch_durs, gap_fill=opts["gap_fill"])

    actual_dur = _get_mp3_duration(out_audio_path)
    if actual_dur and actual_dur > 0:
        if target_duration and target_duration > 0 and abs(actual_dur - target_duration) > 0.015:
            _adjust_audio_speed_ffmpeg(out_audio_path, target_duration)
            if srt_path and os.path.exists(srt_path):
                _scale_srt_timestamps(srt_path, target_duration / actual_dur)
        elif abs(speed - 1.0) > 0.01:
            new_target = actual_dur / speed
            _adjust_audio_speed_ffmpeg(out_audio_path, new_target)
            if srt_path and os.path.exists(srt_path):
                _scale_srt_timestamps(srt_path, 1.0 / speed)

    return {"ok": True}


def _run_tts_batch(session_id, text, elevenlabs_key, openai_key,
                   source_lang, lang_list, voice_id, speed=1.0, target_duration=None,
                   model_id=DEFAULT_TTS_MODEL, stability=0.5, similarity=0.75, style=0.0, use_boost=True,
                   translation_mode="simple", translations=None, max_words_per_sub=0,
                   split_by_paragraphs=True, create_subtitles=True, speaker_voices=None, openai_model=None,
                   glossary=None, custom_prompt=None, use_dialogue_api=False, sub_options=None):
    """Переводит текст через ChatGPT, затем озвучивает через ElevenLabs TTS (или Text-to-Dialogue)."""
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
                cleaned_texts, openai_key, source_lang_name, lang_names_map, translation_mode,
                openai_model=openai_model, custom_prompt=custom_prompt, glossary=glossary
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
                cleaned_text, openai_key, source_lang_name, lang_names_map, translation_mode,
                openai_model=openai_model, custom_prompt=custom_prompt, glossary=glossary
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

            # Опция Text-to-Dialogue API для диалогов (2+ абзацев)
            if use_dialogue_api and len(paragraphs) >= 2:
                dlg_inputs = [
                    {"text": p.get("text", ""), "voice_id": p.get("voice_id") or voice_id}
                    for p in paragraphs
                ]
                dlg_srt = os.path.join(session_dir, f"tts_{lang}.srt") if create_subtitles else None
                dlg_res = _generate_dialogue_tts(
                    dlg_inputs, elevenlabs_key, session_dir, lang,
                    model_id=model_id, srt_path=dlg_srt, max_words_per_sub=max_words_per_sub,
                    language_code=lang, speed=speed, target_duration=target_duration,
                    sub_options=sub_options,
                )
                if dlg_res.get("ok"):
                    return lang, {"ok": True}
                print(f"[WARN] Text-to-Dialogue failed for {lang} ({dlg_res.get('error')}), falling back to standard TTS.")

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
                                        style=style, use_boost=use_boost, srt_path=seg_srt, max_words_per_sub=max_words_per_sub,
                                        target_lang=lang, sub_options=sub_options)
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
                                        known_natural_duration=trial_durs[i], target_lang=lang, sub_options=sub_options)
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
                                        style=style, use_boost=use_boost, srt_path=seg_srt, max_words_per_sub=max_words_per_sub,
                                        target_lang=lang, sub_options=sub_options)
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
                opts = _normalize_sub_options(max_words_per_sub, sub_options)
                _merge_srt_files(srt_paths, out_srt_path, segment_durations, gap_fill=opts["gap_fill"])

            return lang, {"ok": True}

        # ─── ВАРИАНТ 2: Обычная генерация (в один блок) ───
        else:
            with tasks_lock:
                tts_tasks[session_id][lang]["status"] = "generating"

            srt_path = os.path.join(session_dir, f"tts_{lang}.srt") if create_subtitles else None
            result = _generate_tts(translated, elevenlabs_key, voice_id, session_dir, lang,
                                   speed=speed, target_duration=target_duration,
                                   model_id=model_id, stability=stability, similarity=similarity,
                                   style=style, use_boost=use_boost, srt_path=srt_path, max_words_per_sub=max_words_per_sub,
                                   target_lang=lang, sub_options=sub_options)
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


def _translate_paragraphs_with_chatgpt(paragraphs, openai_key, source_lang_name, lang_names_map, translation_mode="simple", openai_model=None, custom_prompt=None, glossary=None):
    """
    Переводит список абзацев через ChatGPT, возвращая словарь с переводами.
    Ответ гарантированно сохраняет структуру и количество абзацев.
    """
    system_prompt = _resolve_translation_system_prompt(
        translation_mode, custom_prompt=custom_prompt, glossary=glossary,
        extra_instruction="Always respond with valid JSON object only."
    )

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


def _translate_with_chatgpt(text, openai_key, source_lang_name, lang_names_map, translation_mode="simple", openai_model=None, custom_prompt=None, glossary=None):
    """Переводит текст на несколько языков через OpenAI ChatGPT."""
    system_prompt = _resolve_translation_system_prompt(
        translation_mode, custom_prompt=custom_prompt, glossary=glossary,
        extra_instruction="Always respond with valid JSON only."
    )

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


def _merge_srt_files(srt_paths, output_path, durations, gap_fill=True):
    """
    Объединяет несколько файлов SRT в один, сдвигая временные метки
    каждого последующего файла на сумму длительностей предыдущих сегментов.
    При gap_fill=True заполняет короткие паузы (до 1.2с) между репликами.
    """
    try:
        cues = []
        cumulative_time = 0.0

        for idx, srt_path in enumerate(srt_paths):
            if not srt_path or not os.path.exists(srt_path):
                if idx < len(durations):
                    cumulative_time += durations[idx]
                continue

            try:
                with open(srt_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read().replace("\r\n", "\n").replace("\r", "\n").strip()

                if not content:
                    if idx < len(durations):
                        cumulative_time += durations[idx]
                    continue

                raw_blocks = re.split(r"\n\s*\n", content)
                for r_block in raw_blocks:
                    lines = [line.strip() for line in r_block.split("\n") if line.strip()]
                    time_idx = -1
                    for li, line in enumerate(lines):
                        if "-->" in line:
                            time_idx = li
                            break
                    if time_idx != -1 and time_idx + 1 < len(lines):
                        parts = lines[time_idx].split("-->")
                        if len(parts) == 2:
                            start_sec = _parse_srt_time(parts[0])
                            end_sec = _parse_srt_time(parts[1])
                            cues.append({
                                "start": start_sec + cumulative_time,
                                "end": end_sec + cumulative_time,
                                "text": "\n".join(lines[time_idx + 1:]),
                            })
            except Exception as e:
                print(f"[SRT MERGE ERROR] Failed to parse segment {idx}: {e}")

            if idx < len(durations):
                cumulative_time += durations[idx]

        if gap_fill and len(cues) > 1:
            for i in range(len(cues) - 1):
                gap = cues[i + 1]["start"] - cues[i]["end"]
                if gap > 0:
                    cues[i]["end"] += min(gap, 1.2)

        merged_blocks = []
        for idx, cue in enumerate(cues, start=1):
            time_line = f"{_fmt_srt_time(cue['start'])} --> {_fmt_srt_time(cue['end'])}"
            merged_blocks.append(f"{idx}\n{time_line}\n{cue['text']}")

        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n\n".join(merged_blocks))
        print(f"[SRT] Successfully merged {len(srt_paths)} SRT files into {output_path}")
    except Exception as e:
        print(f"[SRT MERGE GLOBAL ERROR] {e}")


def _generate_tts(text, api_key, voice_id, output_dir, lang, speed=1.0, target_duration=None,
                  model_id=DEFAULT_TTS_MODEL, stability=0.5, similarity=0.75, style=0.0, use_boost=True,
                  srt_path=None, max_words_per_sub=0, known_natural_duration=None,
                  target_lang=None, sub_options=None):
    """Генерирует аудио через ElevenLabs TTS API с оптимизацией числа вызовов."""
    if lang.startswith("seg_"):
        out_path = os.path.join(output_dir, f"{lang}.mp3")
    else:
        out_path = os.path.join(output_dir, f"tts_{lang}.mp3")

    eff_lang = target_lang or ("" if lang.startswith("seg_") else lang)

    if target_duration and target_duration > 0:
        # Шаг 1: Если уже есть файл натуральной скорости (из сценария А), переиспользуем его
        if known_natural_duration is not None and known_natural_duration > 0 and os.path.exists(out_path):
            actual_dur = known_natural_duration
        else:
            result = _call_tts_api(text, api_key, voice_id, out_path, speed=1.0,
                                   model_id=model_id, stability=stability, similarity=similarity,
                                   style=style, use_boost=use_boost, srt_path=srt_path,
                                   max_words_per_sub=max_words_per_sub,
                                   target_lang=eff_lang, sub_options=sub_options)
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
                                   style=style, use_boost=use_boost, srt_path=srt_path,
                                   max_words_per_sub=max_words_per_sub,
                                   target_lang=eff_lang, sub_options=sub_options)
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
                               style=style, use_boost=use_boost, srt_path=srt_path,
                               max_words_per_sub=max_words_per_sub,
                               target_lang=eff_lang, sub_options=sub_options)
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
                  srt_path=None, max_words_per_sub=0, target_lang="", sub_options=None):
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
                        srt_content = _build_dynamic_srt_from_words(
                            words, max_words_per_sub, lang=target_lang, sub_options=sub_options
                        )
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
    """Транскрипция и перевод сегментов через Scribe v2 / Whisper и ChatGPT перед озвучкой."""
    openai_key = request.form.get("openai_key", "").strip()
    elevenlabs_key = request.form.get("elevenlabs_key", "").strip()
    languages = request.form.get("languages", "")
    source_lang = request.form.get("source_lang", "en").strip()
    translation_mode = request.form.get("translation_mode", "simple").strip()
    custom_prompt = (request.form.get("custom_prompt") or "").strip() or None
    glossary = (request.form.get("glossary") or "").strip() or None
    openai_model = (request.form.get("openai_model") or "").strip() or None
    stt_engine = request.form.get("stt_engine", "").strip() or ("scribe_v2" if elevenlabs_key else "openai")
    diarize = request.form.get("diarize", "true").lower() != "false"
    isolate_voice = request.form.get("isolate_voice") == "true"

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

    work_path = file_path
    if isolate_voice and elevenlabs_key:
        iso_path = os.path.join(UPLOAD_FOLDER, f"iso_{filename}.mp3")
        if _isolate_audio_elevenlabs(file_path, elevenlabs_key, iso_path):
            work_path = iso_path

    # 1. Транскрибируем STT (Scribe v2 с диаризацией или OpenAI gpt-transcribe/whisper-1)
    segments = _transcribe_audio(
        work_path, stt_engine, elevenlabs_key, openai_key,
        source_lang=source_lang, diarize=diarize, glossary=glossary
    )
    if segments is None:
        return jsonify({"error": "Не удалось распознать аудио"}), 500

    # 2. Переводим ChatGPT сегменты
    translated_by_lang = {}
    for lang in lang_list:
        lang_name = SUPPORTED_LANGUAGES.get(lang, {}).get("nameEn", lang)
        src_name = SUPPORTED_LANGUAGES.get(source_lang, {}).get("nameEn", source_lang)
        translated_segs = _translate_segments_chatgpt(
            segments, openai_key, src_name, lang, lang_name, translation_mode,
            openai_model=openai_model, custom_prompt=custom_prompt, glossary=glossary
        )
        if translated_segs:
            translated_by_lang[lang] = translated_segs
        else:
            return jsonify({"error": f"Не удалось перевести сегменты на язык: {lang}"}), 500

    return jsonify({
        "file_path": work_path,
        "segments": segments,
        "translations": translated_by_lang
    })


@app.route("/api/hybrid/start", methods=["POST"])
def start_hybrid():
    """Гибридный режим: файл → Scribe v2 / Whisper → ChatGPT → ElevenLabs TTS."""
    elevenlabs_key = request.form.get("elevenlabs_key", "").strip()
    openai_key = request.form.get("openai_key", "").strip()
    languages = request.form.get("languages", "")
    source_lang = request.form.get("source_lang", "en").strip()
    translation_mode = request.form.get("translation_mode", "simple").strip()
    custom_prompt = (request.form.get("custom_prompt") or "").strip() or None
    glossary = (request.form.get("glossary") or "").strip() or None
    openai_model = (request.form.get("openai_model") or "").strip() or None
    stt_engine = request.form.get("stt_engine", "").strip() or ("scribe_v2" if elevenlabs_key else "openai")
    diarize = request.form.get("diarize", "true").lower() != "false"
    isolate_voice = request.form.get("isolate_voice") == "true"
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
    sub_options = _parse_sub_options(request.form, is_form=True)
    max_words_per_sub = sub_options["max_words"]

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
    _save_session_meta(session_id, {
        "type": "hybrid",
        "source_name": os.path.basename(file_path),
        "source_lang": source_lang,
        "languages": lang_list,
        "model_id": model_id,
        "stt_engine": stt_engine,
        "glossary": glossary or "",
        "isolate_voice": isolate_voice,
    })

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
              segments, translations, max_words_per_sub, create_subtitles, openai_model,
              speaker_voices, stt_engine, diarize, isolate_voice, glossary, custom_prompt, sub_options),
        daemon=True,
    )
    thread.start()

    return jsonify({"session_id": session_id, "languages": lang_list, "file_path": file_path})


@app.route("/api/hybrid/regenerate", methods=["POST"])
def regenerate_hybrid_lang():
    """Перегенерирует один язык в существующей Hybrid-сессии."""
    data = request.get_json() or {}
    session_id = (data.get("session_id") or "").strip()
    lang = (data.get("lang") or "").strip()
    elevenlabs_key = (data.get("elevenlabs_key") or "").strip()
    openai_key = (data.get("openai_key") or "").strip()
    source_lang = data.get("source_lang", "en")
    translation_mode = data.get("translation_mode", "simple")
    custom_prompt = (data.get("custom_prompt") or "").strip() or None
    glossary = (data.get("glossary") or "").strip() or None
    openai_model = (data.get("openai_model") or "").strip() or None
    stt_engine = (data.get("stt_engine") or "").strip() or ("scribe_v2" if elevenlabs_key else "openai")
    diarize = bool(data.get("diarize", True))
    isolate_voice = bool(data.get("isolate_voice", False))
    voice_id = (data.get("voice_id") or "").strip()
    model_id = (data.get("model_id") or DEFAULT_TTS_MODEL).strip() or DEFAULT_TTS_MODEL
    stability = max(0.0, min(1.0, float(data.get("stability", 0.5))))
    similarity = max(0.0, min(1.0, float(data.get("similarity", 0.75))))
    style = max(0.0, min(1.0, float(data.get("style", 0.0))))
    use_boost = bool(data.get("use_boost", True))
    speed = max(0.3, min(3.0, float(data.get("speed", 1.0))))
    target_duration = data.get("target_duration")
    target_duration = float(target_duration) if target_duration else None
    max_words_per_sub = int(data.get("max_words_per_sub", 0))
    create_subtitles = bool(data.get("create_subtitles", True))
    sub_options = _parse_sub_options(data, is_form=False)
    max_words_per_sub = sub_options["max_words"]
    speaker_voices = data.get("speaker_voices")
    translations = data.get("translations")
    file_path = (data.get("file_path") or "").strip()

    if not session_id or not lang:
        return jsonify({"error": "Не указаны session_id или lang"}), 400
    session_dir = _safe_path_in_dir(OUTPUT_FOLDER, session_id)
    if not session_dir:
        return jsonify({"error": "Некорректный ID сессии"}), 400
    if not elevenlabs_key or not voice_id:
        return jsonify({"error": "Не указаны ElevenLabs ключ или голос"}), 400
    if not translations and (not openai_key or not file_path):
        return jsonify({"error": "Недостаточно данных для перегенерации"}), 400

    if file_path:
        upload_real = os.path.realpath(UPLOAD_FOLDER)
        target_real = os.path.realpath(file_path)
        try:
            if os.path.commonpath([upload_real, target_real]) != upload_real:
                return jsonify({"error": "Недопустимый путь к файлу"}), 400
        except ValueError:
            return jsonify({"error": "Недопустимый путь к файлу"}), 400
        file_path = target_real

    segments = None
    if translations and lang in translations:
        segments = translations[lang]

    with tasks_lock:
        if session_id not in hybrid_tasks:
            hybrid_tasks[session_id] = {"_meta": {"status": "translating"}}
        hybrid_tasks[session_id][lang] = {
            "status": "queued",
            "error": None,
            "segments_count": len(segments) if segments else 0,
            "has_srt": False,
        }

    thread = threading.Thread(
        target=_run_hybrid_batch,
        args=(session_id, file_path, elevenlabs_key, openai_key,
              source_lang, [lang], voice_id, speed, target_duration,
              model_id, stability, similarity, style, use_boost, translation_mode,
              segments, translations, max_words_per_sub, create_subtitles, openai_model,
              speaker_voices, stt_engine, diarize, isolate_voice, glossary, custom_prompt, sub_options),
        daemon=True,
    )
    thread.start()
    return jsonify({"session_id": session_id, "lang": lang, "status": "queued"})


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

    inline = request.args.get("inline") == "1"
    for cur_lang in _get_lang_candidates(lang):
        for ext in [".mp3", ".wav", ".flac", ".ogg", ".m4a"]:
            file_path = os.path.join(session_dir, f"hybrid_{cur_lang}{ext}")
            if os.path.exists(file_path):
                return send_from_directory(session_dir, os.path.basename(file_path), as_attachment=not inline)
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

def _map_speaker_id_to_voice(speaker_id, speaker_voices, default_voice_id, speaker_order_map):
    """Сопоставляет speaker_id (например speaker_0, speaker_1) с выбранным пользователем голосом."""
    if not speaker_id:
        return default_voice_id

    if speaker_id not in speaker_order_map:
        speaker_order_map[speaker_id] = len(speaker_order_map)
    idx = speaker_order_map[speaker_id]

    if idx == 0 or not isinstance(speaker_voices, dict) or not speaker_voices:
        return default_voice_id

    for key_cand in (f"Спикер {idx + 1}", f"Speaker {idx + 1}", speaker_id):
        if key_cand in speaker_voices and speaker_voices[key_cand]:
            return speaker_voices[key_cand]

    values = [v for v in speaker_voices.values() if v]
    if idx < len(values):
        return values[idx]
    extra_voices = [v for v in values if v != default_voice_id]
    if extra_voices:
        return extra_voices[(idx - 1) % len(extra_voices)]
    return default_voice_id


def _scribe_transcribe(file_path, elevenlabs_key, source_lang="auto", diarize=True, tag_audio_events=False, glossary=None):
    """Транскрибирует аудио через ElevenLabs Scribe v2 (POST /v1/speech-to-text) с диаризацией."""
    if not elevenlabs_key or not os.path.exists(file_path):
        return None

    url = f"{ELEVENLABS_BASE}/speech-to-text"
    terms = _parse_glossary(glossary)
    use_keyterms = bool(terms)

    for _ in range(2):
        try:
            data_fields = {
                "model_id": "scribe_v2",
                "diarize": "true" if diarize else "false",
                "tag_audio_events": "true" if tag_audio_events else "false",
            }
            if source_lang and source_lang != "auto":
                data_fields["language_code"] = source_lang
            if use_keyterms:
                data_fields["keyterm_prompts"] = json.dumps(terms)

            with open(file_path, "rb") as f:
                resp = http_requests.post(
                    url,
                    headers={"xi-api-key": elevenlabs_key},
                    files={"file": (os.path.basename(file_path), f)},
                    data=data_fields,
                    timeout=300,
                )

            if resp.status_code in (400, 422) and use_keyterms and "keyterm" in resp.text.lower():
                use_keyterms = False
                continue

            if resp.status_code != 200:
                print(f"[WARN] Scribe v2 HTTP {resp.status_code}: {resp.text[:250]}")
                return None

            body = resp.json()
            raw_words = body.get("words") or []
            tokens = []
            for w in raw_words:
                w_type = w.get("type", "word")
                if w_type == "word" or (tag_audio_events and w_type == "audio_event"):
                    txt = (w.get("text") or "").strip()
                    if txt:
                        tokens.append({
                            "text": txt,
                            "start": float(w.get("start", 0.0)),
                            "end": float(w.get("end", 0.0)),
                            "speaker_id": w.get("speaker_id") or "speaker_0",
                        })

            if not tokens:
                full_text = (body.get("text") or "").strip()
                if full_text:
                    return [{"start": 0.0, "end": 5.0, "text": full_text, "speaker_id": "speaker_0"}]
                return None

            segments = []
            cur_words = []
            cur_start = None
            cur_end = None
            cur_speaker = None

            for tok in tokens:
                speaker_changed = cur_speaker is not None and tok["speaker_id"] != cur_speaker
                long_pause = cur_end is not None and (tok["start"] - cur_end) > 0.8
                sentence_end = (
                    cur_words
                    and len(cur_words) >= 3
                    and any(cur_words[-1].endswith(p) for p in (".", "!", "?", "…"))
                )
                too_long = len(cur_words) >= 18

                if cur_words and (speaker_changed or long_pause or sentence_end or too_long):
                    segments.append({
                        "start": cur_start,
                        "end": cur_end,
                        "text": " ".join(cur_words),
                        "speaker_id": cur_speaker or "speaker_0",
                    })
                    cur_words = []
                    cur_start = None

                if cur_start is None:
                    cur_start = tok["start"]
                    cur_speaker = tok["speaker_id"]
                cur_words.append(tok["text"])
                cur_end = tok["end"]

            if cur_words:
                segments.append({
                    "start": cur_start,
                    "end": cur_end,
                    "text": " ".join(cur_words),
                    "speaker_id": cur_speaker or "speaker_0",
                })

            return segments if segments else None
        except Exception as e:
            print(f"[WARN] Scribe v2 exception: {e}")
            return None

    return None


def _transcribe_audio(file_path, stt_engine, elevenlabs_key, openai_key, source_lang="auto", diarize=True, glossary=None):
    """Универсальный диспетчер STT: ElevenLabs Scribe v2 (с диаризацией) или OpenAI STT."""
    if stt_engine == "scribe_v2" and elevenlabs_key:
        segs = _scribe_transcribe(file_path, elevenlabs_key, source_lang=source_lang, diarize=diarize, glossary=glossary)
        if segs:
            return segs
        print("[WARN] Scribe v2 failed or returned empty; falling back to OpenAI STT.")
    if openai_key:
        return _whisper_transcribe(file_path, openai_key, source_lang)
    return None


def _run_hybrid_batch(session_id, file_path, elevenlabs_key, openai_key,
                      source_lang, lang_list, voice_id, speed, target_duration=None,
                      model_id=DEFAULT_TTS_MODEL, stability=0.5, similarity=0.75, style=0.0, use_boost=True,
                      translation_mode="simple", segments=None, translations=None, max_words_per_sub=0, create_subtitles=True,
                      openai_model=None, speaker_voices=None, stt_engine="scribe_v2", diarize=True, isolate_voice=False,
                      glossary=None, custom_prompt=None, sub_options=None):
    """Scribe v2 / Whisper → ChatGPT translate segments → ElevenLabs TTS → combine."""
    session_dir = os.path.join(OUTPUT_FOLDER, session_id)
    os.makedirs(session_dir, exist_ok=True)

    # Шаг 1: Транскрибируем (если не переданы готовые переводы)
    if segments is None:
        if translations:
            first_key = next(iter(translations))
            segments = translations[first_key]
        else:
            work_path = file_path
            if isolate_voice and elevenlabs_key and file_path:
                iso_path = os.path.join(UPLOAD_FOLDER, f"iso_{session_id}.mp3")
                if _isolate_audio_elevenlabs(file_path, elevenlabs_key, iso_path):
                    work_path = iso_path

            with tasks_lock:
                hybrid_tasks[session_id]["_meta"]["status"] = "transcribing"

            segments = _transcribe_audio(
                work_path, stt_engine, elevenlabs_key, openai_key,
                source_lang=source_lang, diarize=diarize, glossary=glossary
            )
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
                    lang_base_segments, openai_key, src_name, lang, lang_name, translation_mode,
                    openai_model=openai_model, custom_prompt=custom_prompt, glossary=glossary
                )

            if not translated_segs:
                return lang, {"error": "Ошибка перевода сегментов"}

            with tasks_lock:
                hybrid_tasks[session_id][lang]["status"] = "generating"

            # Озвучиваем каждый сегмент с подгонкой под длительность и диаризацией
            lang_dir = os.path.join(session_dir, lang)
            os.makedirs(lang_dir, exist_ok=True)

            total_original_dur = (
                max(0.1, lang_base_segments[-1]["end"] - lang_base_segments[0]["start"])
                if lang_base_segments else 1.0
            )

            speaker_order_map = {}
            seg_srts = []
            seg_durs = []
            current_time = 0.0

            for i, seg in enumerate(translated_segs):
                if i < len(lang_base_segments):
                    orig_dur = max(0.2, lang_base_segments[i]["end"] - lang_base_segments[i]["start"])
                    seg_speaker_id = seg.get("speaker_id") or lang_base_segments[i].get("speaker_id")
                else:
                    orig_dur = max(0.2, float(seg.get("end", 1.0)) - float(seg.get("start", 0.0)))
                    seg_speaker_id = seg.get("speaker_id")

                if target_duration:
                    seg_target_dur = orig_dur * (target_duration / total_original_dur)
                else:
                    seg_target_dur = orig_dur

                seg_path = os.path.join(lang_dir, f"seg_{i:04d}.mp3")
                seg_srt = os.path.join(lang_dir, f"seg_{i:04d}.srt") if create_subtitles else None
                seg_voice_id = seg.get("voice_id") or _map_speaker_id_to_voice(
                    seg_speaker_id, speaker_voices, voice_id, speaker_order_map
                )

                result = _generate_tts(
                    seg["text"], elevenlabs_key, seg_voice_id, lang_dir, f"seg_{i:04d}",
                    speed=speed, target_duration=seg_target_dur,
                    model_id=model_id, stability=stability,
                    similarity=similarity, style=style, use_boost=use_boost,
                    srt_path=seg_srt, max_words_per_sub=max_words_per_sub,
                    target_lang=lang, sub_options=sub_options,
                )
                if result.get("error"):
                    print(f"[HYBRID] {lang} seg {i} failed: {result['error']}")

                actual_dur = _get_mp3_duration(seg_path)
                if not actual_dur:
                    actual_dur = seg_target_dur

                seg["start"] = current_time
                seg["end"] = current_time + actual_dur
                current_time += actual_dur
                seg_durs.append(actual_dur)
                if seg_srt and os.path.exists(seg_srt):
                    seg_srts.append(seg_srt)

            # Собираем финальный MP3 (конкатенация)
            _concatenate_mp3_segments(lang_dir, len(translated_segs),
                                      os.path.join(session_dir, f"hybrid_{lang}.mp3"))

            # Генерируем точные пословные SRT (или fallback из сегментов)
            if create_subtitles:
                out_srt = os.path.join(session_dir, f"hybrid_{lang}.srt")
                opts = _normalize_sub_options(max_words_per_sub, sub_options)
                if len(seg_srts) == len(translated_segs) and len(seg_srts) > 0:
                    _merge_srt_files(seg_srts, out_srt, seg_durs, gap_fill=opts["gap_fill"])
                else:
                    _build_hybrid_srt(translated_segs, out_srt, max_words_per_sub=max_words_per_sub, lang=lang, sub_options=opts)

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


def _translate_segments_chatgpt(segments, openai_key, src_lang_name, lang_code, lang_name, translation_mode="simple", openai_model=None, custom_prompt=None, glossary=None):
    """Переводит список сегментов через ChatGPT, сохраняя speaker_id."""
    system_prompt = _resolve_translation_system_prompt(
        translation_mode, custom_prompt=custom_prompt, glossary=glossary,
        extra_instruction=f"Translate specifically to {lang_name}. Always respond with valid JSON object only."
    )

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
            item = {
                "start": seg["start"],
                "end": seg["end"],
                "text": translations[i],
            }
            if seg.get("speaker_id"):
                item["speaker_id"] = seg["speaker_id"]
            if seg.get("voice_id"):
                item["voice_id"] = seg["voice_id"]
            result.append(item)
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

# ─── Умные субтитры (Smart Subtitles Engine) ───────────────────────────

DEFAULT_SUB_OPTIONS = {
    "split_mode": "words",     # "words" | "chars"
    "max_words": 0,            # 0 = оригинал / авто
    "max_chars": 0,            # 12..75 при split_mode == "chars"
    "smart_layout": True,      # умный перенос: слабые слова, границы фраз, паузы >0.65с
    "text_case": "original",   # "original" | "uppercase" | "capitalize" | "lowercase"
    "strip_period": True,      # убирать точку в конце (многоточие ... и середину сохранять)
    "strip_comma": True,       # убирать , ; — – - 、 в конце (внутри сохранять)
    "enforce_brand": True,     # LogicLike -> Logic Like / LOGIC LIKE; ЛогикЛайк -> Логик Лайк
    "gap_fill": True,          # склейка коротких пауз между субтитрами до 1.2с
}

_WEAK_WORDS = {
    # English
    "a", "an", "the", "in", "on", "at", "to", "for", "of", "by", "with", "from",
    "into", "onto", "upon", "about", "as", "or", "and", "but", "nor", "yet", "so",
    "if", "that", "than", "is", "are", "was", "were", "be", "am", "has", "have", "had",
    "do", "does", "did", "can", "will", "may", "my", "your", "his", "her", "its", "our",
    "their", "this", "these", "those", "it", "he", "she", "we", "they", "you", "who", "not", "no",
    # Russian
    "в", "во", "на", "с", "со", "к", "ко", "у", "о", "об", "обо", "от", "ото", "до",
    "за", "из", "изо", "по", "под", "подо", "над", "при", "про", "без", "безо", "для",
    "через", "сквозь", "между", "среди", "перед", "после", "около", "вокруг", "вместо",
    "кроме", "и", "а", "но", "да", "или", "либо", "ни", "не", "бы", "б", "же", "ж",
    "ли", "ль", "то", "что", "как", "где", "кто", "чей", "мой", "твой", "наш", "ваш",
    "его", "её", "ее", "их", "это", "этот", "эта", "эти", "тот", "та", "те", "вот",
    "вон", "так", "уже", "еще", "ещё", "тут", "там", "сам", "она", "они", "оно", "мы",
    "вы", "ты", "я",
    # Ukrainian
    "у", "в", "на", "з", "із", "зі", "до", "від", "за", "по", "під", "над", "при", "про",
    "без", "для", "через", "між", "і", "й", "та", "але", "або", "чи", "не", "ні", "би",
    "б", "же", "ж", "це", "цей", "ця", "ці", "той", "та", "те", "ті", "що", "як", "де",
    "хто", "мій", "твій", "наш", "ваш", "його", "її", "їх", "він", "вона", "вони", "воно",
    "ми", "ви", "ти", "я",
    # German
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "einer", "eines",
    "in", "im", "an", "am", "auf", "aus", "bei", "mit", "nach", "seit", "von", "vom",
    "zu", "zum", "zur", "für", "gegen", "ohne", "um", "durch", "über", "unter", "vor",
    "hinter", "neben", "zwischen", "und", "oder", "aber", "denn", "sondern", "nicht",
    "kein", "keine", "ich", "du", "er", "sie", "es", "wir", "ihr", "mein", "dein", "sein",
    "unser", "euer",
    # French
    "le", "la", "les", "un", "une", "des", "du", "au", "aux", "de", "à", "en", "dans",
    "sur", "sous", "par", "pour", "avec", "sans", "chez", "vers", "entre", "et", "ou",
    "mais", "donc", "car", "ni", "ne", "pas", "je", "tu", "il", "elle", "on", "nous",
    "vous", "ils", "elles", "ce", "cet", "cette", "ces", "mon", "ma", "mes", "ton", "ta",
    "tes", "son", "sa", "ses", "qui", "que",
    # Spanish
    "el", "la", "los", "las", "un", "una", "unos", "unas", "al", "del", "de", "en",
    "a", "por", "para", "con", "sin", "sobre", "entre", "hacia", "desde", "hasta",
    "y", "e", "o", "u", "pero", "sino", "ni", "no", "que", "yo", "tú", "él", "ella",
    "nos", "se", "me", "te", "le", "les", "lo", "mi", "tu", "su", "mis", "tus", "sus",
    "este", "esta", "ese", "esa",
    # Portuguese
    "o", "a", "os", "as", "um", "uma", "uns", "umas", "do", "da", "dos", "das",
    "no", "na", "nos", "nas", "ao", "aos", "à", "às", "de", "em", "por", "para",
    "com", "sem", "sob", "sobre", "entre", "e", "ou", "mas", "nem", "não", "que",
    "eu", "tu", "ele", "ela", "nós", "se", "me", "te", "lhe", "meu", "minha", "seu",
    "sua", "este", "esta", "esse", "essa",
    # Italian
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "del", "dello", "della",
    "dei", "degli", "delle", "al", "allo", "alla", "dal", "nel", "sul", "col", "di",
    "a", "da", "in", "con", "su", "per", "tra", "fra", "e", "ed", "o", "ma", "né",
    "non", "che", "chi", "io", "tu", "lui", "lei", "noi", "voi", "loro", "mi", "ti",
    "si", "ci", "vi", "mio", "tuo", "suo",
    # Turkish
    "ve", "ile", "ama", "fakat", "veya", "yada", "için", "gibi", "kadar", "daha",
    "en", "çok", "az", "bir", "bu", "şu", "o", "biz", "siz", "onlar", "bunu", "şunu",
    "onu", "buna", "şuna", "ona", "de", "da", "te", "ta", "mi", "mı", "mu", "mü",
    "çünkü", "oysa", "madem", "hangi", "nasıl", "neden", "niçin",
    # Polish
    "w", "we", "z", "ze", "na", "do", "od", "o", "u", "po", "za", "pod", "nad",
    "przy", "przez", "przed", "bez", "dla", "między", "i", "a", "ale", "lecz", "lub",
    "albo", "czy", "ani", "nie", "to", "ten", "ta", "te", "że", "jak", "co", "kto",
    "gdzie", "mój", "twój", "nasz", "wasz", "jego", "jej", "ich", "ja", "ty", "on",
    "ona", "ono", "my", "wy", "oni", "one",
}


def _to_bool_opt(val, default=True):
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    if s in ("true", "1", "yes", "on"):
        return True
    if s in ("false", "0", "no", "off"):
        return False
    return default


def _parse_sub_options(source, is_form=False):
    """Извлекает настройки Smart Subtitles из request.form или JSON-объекта."""
    opts = dict(DEFAULT_SUB_OPTIONS)
    raw = None
    if source is None:
        return opts

    if is_form:
        sub_json = source.get("sub_options")
        if sub_json:
            try:
                raw = json.loads(sub_json)
            except Exception:
                raw = {}
        else:
            raw = {}
        flat_map = {
            "split_mode": source.get("sub_split_mode"),
            "max_words": source.get("max_words_per_sub"),
            "max_chars": source.get("max_chars_per_sub"),
            "smart_layout": source.get("sub_smart_layout"),
            "text_case": source.get("sub_text_case"),
            "strip_period": source.get("sub_strip_period"),
            "strip_comma": source.get("sub_strip_comma"),
            "enforce_brand": source.get("sub_enforce_brand"),
            "gap_fill": source.get("sub_gap_fill"),
        }
        for k, v in flat_map.items():
            if v is not None and k not in raw:
                raw[k] = v
    else:
        sub_obj = source.get("sub_options")
        raw = dict(sub_obj) if isinstance(sub_obj, dict) else {}
        if "max_words_per_sub" in source and "max_words" not in raw:
            raw["max_words"] = source.get("max_words_per_sub")
        if "max_chars_per_sub" in source and "max_chars" not in raw:
            raw["max_chars"] = source.get("max_chars_per_sub")

    if raw.get("split_mode") in ("words", "chars"):
        opts["split_mode"] = raw["split_mode"]
    try:
        opts["max_words"] = max(0, int(raw.get("max_words", opts["max_words"]) or 0))
    except (ValueError, TypeError):
        opts["max_words"] = 0
    try:
        opts["max_chars"] = max(0, int(raw.get("max_chars", opts["max_chars"]) or 0))
    except (ValueError, TypeError):
        opts["max_chars"] = 0

    if raw.get("text_case") in ("original", "uppercase", "capitalize", "lowercase"):
        opts["text_case"] = raw["text_case"]

    for b_key in ("smart_layout", "strip_period", "strip_comma", "enforce_brand", "gap_fill"):
        if b_key in raw and raw[b_key] is not None:
            opts[b_key] = _to_bool_opt(raw[b_key], opts[b_key])

    return opts


def _normalize_sub_options(max_words=0, sub_options=None):
    """Объединяет sub_options с legacy-параметром max_words."""
    opts = dict(DEFAULT_SUB_OPTIONS)
    if isinstance(sub_options, dict):
        opts.update(sub_options)
    elif max_words and int(max_words) > 0:
        opts["max_words"] = int(max_words)
        opts["split_mode"] = "words"
    return opts


def _is_turkish_text(text, lang=""):
    lang_norm = (lang or "").strip().lower().split("-")[0]
    if lang_norm == "tr":
        return True
    return bool(re.search(r"[ıİğüşöçĞÜŞÖÇ]", text or ""))


def _tr_upper(text):
    return (text or "").replace("i", "İ").replace("ı", "I").upper()


def _tr_lower(text):
    return (text or "").replace("I\u0307", "i").replace("İ", "i").replace("I", "ı").lower()


def _apply_text_case(text, lang="", case_mode="original"):
    """Форматирует регистр с поддержкой правил турецкого языка (i->İ, ı->I, İ->i, I->ı)."""
    if not text or case_mode == "original":
        return text or ""
    is_tr = _is_turkish_text(text, lang)

    if case_mode == "uppercase":
        return _tr_upper(text) if is_tr else text.upper()

    if case_mode == "lowercase":
        return _tr_lower(text) if is_tr else text.lower()

    if case_mode == "capitalize":
        parts = re.split(r"(\s+)", text)
        out = []
        for part in parts:
            if not part or part.isspace():
                out.append(part)
                continue
            def _cap_first(m):
                ch = m.group(2)
                return m.group(1) + (_tr_upper(ch) if is_tr else ch.upper())
            out.append(re.sub(r"^([^\w]*?)([^\W\d_])", _cap_first, part, count=1))
        return "".join(out)

    return text


def _clean_apostrophe_spaces(text):
    """Убирает лишние пробелы вокруг апострофов (c 'est -> c'est, l 'alphabet -> l'alphabet)."""
    if not text:
        return ""
    for _ in range(2):
        text = re.sub(r"([^\W\d_])\s+(['’ʻ])\s*([^\W\d_])", r"\1\2\3", text)
        text = re.sub(r"([^\W\d_])(['’ʻ])\s+([^\W\d_])", r"\1\2\3", text)
    return text


def _clean_trailing_punctuation(text, strip_period=True, strip_comma=True):
    """
    Убирает точку (и 。) / запятую (, ; — – - 、) на конце субтитра.
    Точки/запятые в середине фразы и многоточие (... / …) сохраняются.
    """
    t = (text or "").strip()
    if not t:
        return ""
    for _ in range(2):
        prev = t
        if strip_period and not t.endswith("...") and not t.endswith("…"):
            t = re.sub(r"[\.。]+$", "", t).strip()
        if strip_comma:
            t = re.sub(r"[,;—–\-、]+$", "", t).strip()
        if t == prev:
            break
    return t


def _enforce_brand_rules(text, case_mode="original"):
    """Нормализует упоминания бренда Logic Like / Логик Лайк согласно регистру."""
    if not text:
        return ""
    is_upper = (case_mode == "uppercase")
    target_ru = "ЛОГИК ЛАЙК" if is_upper else "Логик Лайк"
    target_en = "LOGIC LIKE" if is_upper else "Logic Like"
    text = re.sub(
        r"(?<![^\W\d_])(логик\s*лайк[а-яё]*|логиклайк[а-яё]*)(?![^\W\d_])",
        target_ru,
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"(?<![^\W\d_])(logic\s*like|logiclike)(?![^\W\d_])",
        target_en,
        text,
        flags=re.IGNORECASE,
    )
    return text


def _format_subtitle_text(text, lang="", sub_options=None):
    """Применяет все правила форматирования текста к одной реплике субтитров."""
    opts = _normalize_sub_options(0, sub_options)
    case_mode = opts.get("text_case", "original")
    res = _apply_text_case(text or "", lang=lang, case_mode=case_mode)
    res = _clean_apostrophe_spaces(res)
    res = _clean_trailing_punctuation(
        res,
        strip_period=opts.get("strip_period", True),
        strip_comma=opts.get("strip_comma", True),
    )
    if opts.get("enforce_brand", True):
        res = _enforce_brand_rules(res, case_mode=case_mode)
    return res.strip()


_WORD_EDGE_ALLOWED_RE = re.compile(r"[^\W\d_]|['’ʻ]")


def _strip_word_edge_punct(word):
    if not word:
        return ""
    start = 0
    end = len(word)
    while start < end and not _WORD_EDGE_ALLOWED_RE.match(word[start]):
        start += 1
    while end > start and not _WORD_EDGE_ALLOWED_RE.match(word[end - 1]):
        end -= 1
    return word[start:end]


def _is_cjk_non_korean(text):
    return bool(re.search(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]", text or ""))


def _is_weak_word(word):
    """Проверяет, является ли слово коротким/служебным (предлог, союз, артикль), которое нельзя оставлять висячим."""
    cleaned = _strip_word_edge_punct(word)
    if not cleaned:
        return False
    if _is_cjk_non_korean(cleaned):
        return False
    if len(cleaned) <= 2:
        return True
    return cleaned.lower() in _WEAK_WORDS or _tr_lower(cleaned) in _WEAK_WORDS


def _ends_with_sentence_boundary(word):
    return bool(re.search(r'[.!?。！？]["\'»”)\]]*$', (word or "").strip()))


def _ends_with_clause_boundary(word):
    return bool(re.search(r'([,;:—–\-]|、)["\'»”)\]]*$', (word or "").strip()))


def _join_chunk_words(words):
    out = ""
    for w in words:
        t = (w.get("text") or "").strip()
        if not t:
            continue
        if not out:
            out = t
        elif _is_cjk_non_korean(out[-1]) and _is_cjk_non_korean(t[0]):
            out += t
        else:
            out += " " + t
    return out


def _chunk_words_smart(all_words, max_words=0, max_chars=0, smart_layout=True, gap_fill=True, max_gap_fill=1.2):
    """
    Умная разбивка слов на субтитры (порт движка ae-submarker):
    - Границы предложений (.!?。！？)
    - Паузы > 0.65с между словами
    - Границы клауз (,;:—–-、) после минимум половины лимита слов
    - Запрет висячих предлогов/союзов на 10 языках (перенос до 2 слабых слов в следующий субтитр)
    - Бесшовная склейка пауз до 1.2с
    """
    valid_words = [
        {"text": (w.get("text") or "").strip(), "start": float(w.get("start", 0.0)), "end": float(w.get("end", 0.0))}
        for w in (all_words or [])
        if (w.get("text") or "").strip()
    ]
    if not valid_words:
        return []

    if (not max_words or max_words <= 0) and (not max_chars or max_chars <= 0):
        max_words = 8

    chunks = []
    chunk = []
    char_len = 0

    for w in valid_words:
        if chunk:
            prev = chunk[-1]
            is_sentence_end = _ends_with_sentence_boundary(prev["text"])
            is_pause = (w["start"] - prev["end"]) > 0.65
            min_words_for_clause = max(2, (max_words or 6) // 2)
            is_clause_end = bool(
                smart_layout
                and _ends_with_clause_boundary(prev["text"])
                and len(chunk) >= min_words_for_clause
            )
            if is_sentence_end or is_pause or is_clause_end:
                chunks.append({
                    "start": chunk[0]["start"],
                    "end": chunk[-1]["end"],
                    "text": _join_chunk_words(chunk),
                })
                chunk = []
                char_len = 0

        projected_len = char_len + (1 if chunk else 0) + len(w["text"])
        exceeds_words = bool(max_words and max_words > 0 and len(chunk) >= max_words)
        exceeds_chars = bool(max_chars and max_chars > 0 and projected_len > max_chars and len(chunk) > 0)

        if exceeds_words or exceeds_chars:
            carry_over = []
            if smart_layout and max_words != 1:
                popped = 0
                while len(chunk) >= 2 and popped < 2 and _is_weak_word(chunk[-1]["text"]):
                    carry_over.insert(0, chunk.pop())
                    popped += 1
            chunks.append({
                "start": chunk[0]["start"],
                "end": chunk[-1]["end"],
                "text": _join_chunk_words(chunk),
            })
            chunk = carry_over
            char_len = len(_join_chunk_words(chunk)) if chunk else 0

        if chunk:
            if _is_cjk_non_korean(chunk[-1]["text"][-1]) and _is_cjk_non_korean(w["text"][0]):
                char_len += len(w["text"])
            else:
                char_len += 1 + len(w["text"])
        else:
            char_len = len(w["text"])
        chunk.append(w)

    if chunk:
        chunks.append({
            "start": chunk[0]["start"],
            "end": chunk[-1]["end"],
            "text": _join_chunk_words(chunk),
        })

    if gap_fill and len(chunks) > 1:
        for i in range(len(chunks) - 1):
            gap = chunks[i + 1]["start"] - chunks[i]["end"]
            if gap > 0:
                chunks[i]["end"] += min(gap, max_gap_fill)

    return chunks


def _render_srt_cues(cues, lang="", sub_options=None):
    """Форматирует список реплик {start, end, text} в валидный SRT с очисткой текста."""
    lines = []
    idx = 1
    for cue in cues:
        formatted = _format_subtitle_text(cue.get("text", ""), lang=lang, sub_options=sub_options)
        if not formatted:
            continue
        lines.append(str(idx))
        lines.append(f"{_fmt_srt_time(cue['start'])} --> {_fmt_srt_time(cue['end'])}")
        lines.append(formatted)
        lines.append("")
        idx += 1
    return "\n".join(lines)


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


def _build_dynamic_srt_from_words(words, max_words=0, lang="", sub_options=None):
    """Строит форматированный SRT из списка слов с таймингами через Smart Subtitles Engine."""
    if not words:
        return ""

    opts = _normalize_sub_options(max_words, sub_options)
    if opts["split_mode"] == "chars" and opts["max_chars"] > 0:
        eff_max_words = 0
        eff_max_chars = opts["max_chars"]
    elif opts["max_words"] > 0:
        eff_max_words = opts["max_words"]
        eff_max_chars = 0
    else:
        eff_max_words = 8
        eff_max_chars = 0

    chunks = _chunk_words_smart(
        words,
        max_words=eff_max_words,
        max_chars=eff_max_chars,
        smart_layout=opts["smart_layout"],
        gap_fill=opts["gap_fill"],
    )
    return _render_srt_cues(chunks, lang=lang, sub_options=opts)


def _split_segments_to_dynamic_srt(segments, max_words=0, lang="", sub_options=None):
    """Генерирует SRT из сегментов [{start, end, text}] с поддержкой Smart Subtitles."""
    if not segments:
        return ""

    opts = _normalize_sub_options(max_words, sub_options)
    wants_split = (
        (opts["split_mode"] == "chars" and opts["max_chars"] > 0)
        or (opts["split_mode"] == "words" and opts["max_words"] > 0)
    )

    if wants_split:
        all_words = []
        for seg in segments:
            text = _clean_apostrophe_spaces((seg.get("text") or "").strip())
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

        return _build_dynamic_srt_from_words(all_words, opts["max_words"], lang=lang, sub_options=opts)

    cues = []
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        cues.append({
            "start": float(seg.get("start", 0.0)),
            "end": float(seg.get("end", 0.0)),
            "text": text,
        })

    if opts.get("gap_fill", True) and len(cues) > 1:
        for i in range(len(cues) - 1):
            gap = cues[i + 1]["start"] - cues[i]["end"]
            if gap > 0:
                cues[i]["end"] += min(gap, 1.2)

    return _render_srt_cues(cues, lang=lang, sub_options=opts)


def _split_srt_text_by_max_words(srt_text, max_words=0, lang="", sub_options=None):
    """Разбивает и форматирует существующий SRT-текст через Smart Subtitles Engine."""
    if not srt_text:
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
    return _split_segments_to_dynamic_srt(segments, max_words, lang=lang, sub_options=sub_options)


def _build_hybrid_srt(segments, output_path, max_words_per_sub=0, lang="", sub_options=None):
    """Генерирует SRT-файл из переведённых сегментов с поддержкой Smart Subtitles."""
    srt_content = _split_segments_to_dynamic_srt(segments, max_words_per_sub, lang=lang, sub_options=sub_options)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(srt_content)



# ─── Фоновая логика дубляжа ─────────────────────────────────────────────

def _run_dubbing_batch(session_id, file_path, content_type, api_key, source_lang, num_speakers, lang_list, drop_bg_audio, highest_res, max_words_per_sub=0, create_subtitles=True, dubbing_mode="v2", cloning_strength=7.0, disable_voice_cloning=False, use_profanity_filter=False, isolate_voice=False, glossary=None, sub_options=None):
    """Запускает дубляж для всех языков параллельно (единый проект для v2), затем опрашивает статус."""
    headers = {"xi-api-key": api_key}

    work_file_path = file_path
    work_content_type = content_type
    if isolate_voice:
        iso_path = os.path.join(UPLOAD_FOLDER, f"iso_{session_id}.mp3")
        if _isolate_audio_elevenlabs(file_path, api_key, iso_path):
            work_file_path = iso_path
            work_content_type = "audio/mpeg"

    # Шаг 1: отправляем запросы на дубляж
    if dubbing_mode == "v2":
        project_id = _create_dubbing_v2_project(
            work_file_path, work_content_type, headers, source_lang,
            cloning_strength=cloning_strength,
            disable_voice_cloning=disable_voice_cloning,
            use_profanity_filter=use_profanity_filter,
            glossary=glossary,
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
            return lang, _submit_dubbing(work_file_path, work_content_type, headers, source_lang, num_speakers, lang, drop_bg_audio, highest_res, "v1", cloning_strength, disable_voice_cloning, use_profanity_filter)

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
                    has_srt = _download_dubbed_transcript(dubbing_id, lang, headers, session_dir, max_words_per_sub, language_id=language_id, is_v2_project=is_v2, sub_options=sub_options)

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


def _create_dubbing_v2_project(file_path, content_type, headers, source_lang, cloning_strength=7.0, disable_voice_cloning=False, use_profanity_filter=False, glossary=None):
    """Создать проект дубляжа через Dubbing v2 Projects API (POST /v1/dubbing/project).
    Не передаём num_speakers (модель v2 определяет спикеров автоматически и может отклонять этот параметр).
    """
    create_project_url = f"{ELEVENLABS_BASE}/dubbing/project"
    terms = _parse_glossary(glossary)
    use_keyterms = bool(terms)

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
                if use_keyterms:
                    project_data["keyterms"] = json.dumps(terms)

                print(f"[DEBUG] Creating Dubbing v2 Project: {create_project_url}")
                print(f"[DEBUG] Project data: {project_data}")
                resp = http_requests.post(create_project_url, headers=headers, files=files, data=project_data, timeout=120)
                print(f"[DEBUG] Project create response {resp.status_code}: {resp.text[:500]}")

            if resp.status_code in (200, 201):
                body = resp.json()
                project_id = body.get("project_id")
                print(f"[INFO] Dubbing v2 Project created: {project_id}")
                return project_id
            elif resp.status_code in (400, 422) and use_keyterms and "keyterm" in resp.text.lower():
                print("[WARN] Dubbing v2 rejected keyterms, retrying without keyterms.")
                use_keyterms = False
                continue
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


def _download_dubbed_transcript(dubbing_id, lang, headers, output_dir, max_words_per_sub=0, language_id=None, is_v2_project=False, sub_options=None):
    """Скачать субтитры SRT для Dubbing v2 и v1 с поддержкой Smart Subtitles."""
    out_path = os.path.join(output_dir, f"subs_{lang}.srt")
    opts = _normalize_sub_options(max_words_per_sub, sub_options)
    needs_word_level = (
        (opts["split_mode"] == "chars" and opts["max_chars"] > 0)
        or (opts["split_mode"] == "words" and opts["max_words"] > 0)
    )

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
                    if needs_word_level:
                        srt_content = _build_dynamic_srt(data, opts["max_words"], lang=lang, sub_options=opts)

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
                        srt_content = _split_segments_to_dynamic_srt(segs, opts["max_words"], lang=lang, sub_options=opts)

                    if srt_content:
                        with open(out_path, "w", encoding="utf-8") as f:
                            f.write(srt_content)
                        print(f"[SUCCESS] v2 SRT saved for {lang} (mode={opts['split_mode']}, max_words={opts['max_words']}, max_chars={opts['max_chars']})")
                        return True
                except ValueError:
                    srt_text = _split_srt_text_by_max_words(resp.text, opts["max_words"], lang=lang, sub_options=opts)
                    with open(out_path, "w", encoding="utf-8") as f:
                        f.write(srt_text)
                    print(f"[SUCCESS] Downloaded v2 SRT transcript for {lang}")
                    return True
        except Exception as e:
            print(f"[WARN] v2 transcript download failed: {e}")

    # 2. Legacy endpoint (v1 или fallback)
    url = f"{ELEVENLABS_BASE}/dubbing/{dubbing_id}/transcript/{lang}"
    try:
        if needs_word_level:
            try:
                resp_json = http_requests.get(url, headers=headers, timeout=30, params={"format_type": "json"})
                if resp_json.status_code == 200 and len(resp_json.content) > 10:
                    srt_content = _build_dynamic_srt(resp_json.json(), opts["max_words"], lang=lang, sub_options=opts)
                    if srt_content:
                        with open(out_path, "w", encoding="utf-8") as f:
                            f.write(srt_content)
                        return True
            except Exception as e:
                print(f"[WARN] Legacy JSON transcript fallback to SRT: {e}")

        resp = http_requests.get(url, headers=headers, timeout=30, params={"format_type": "srt"})
        if resp.status_code == 200 and len(resp.content) > 10:
            srt_text = _split_srt_text_by_max_words(resp.text, opts["max_words"], lang=lang, sub_options=opts)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(srt_text)
            return True
    except Exception:
        pass
    return False


def _build_dynamic_srt(data, max_words=0, lang="", sub_options=None):
    """Собрать SRT из JSON-ответа ElevenLabs через Smart Subtitles Engine."""
    all_words = []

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

    return _build_dynamic_srt_from_words(all_words, max_words=max_words, lang=lang, sub_options=sub_options)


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
