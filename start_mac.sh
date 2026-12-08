#!/bin/bash

# ElevenLabs Dubbing App - Mac Starter
# Этот скрипт настроит окружение и запустит приложение на Mac.

echo ""
echo " ========================================"
echo "   ElevenLabs Dubbing App (Mac Setup)"
echo " ========================================"
echo ""

# Проверка Python 3
if ! command -v python3 &> /dev/null; then
    echo " [!] Python 3 не найден. Пожалуйста, установите его с python.org"
    exit 1
fi

# Создание виртуального окружения, если его нет
if [ ! -d "venv" ]; then
    echo " [*] Создание виртуального окружения (venv)..."
    python3 -m venv venv
    echo " [*] Установка зависимостей (Flask, requests)..."
    ./venv/bin/pip install -r requirements.txt
fi

echo " [*] Запуск сервера..."
echo " [*] Приложение откроется в браузере автоматически"
echo " [*] Адрес: http://localhost:5001"
echo " [*] Нажмите Ctrl+C для выхода"
echo ""

# Запуск на порту 5001 (т.к. 5000 на Mac часто занят AirPlay)
./venv/bin/python app.py 5001
