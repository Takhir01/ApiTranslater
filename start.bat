@echo off
chcp 65001 >nul 2>&1
title ElevenLabs Dubbing App
echo.
echo ========================================
echo   ElevenLabs Dubbing App - Запуск
echo ========================================
echo.

set "PYTHON_EXE=python"

if exist "%~dp0python\python.exe" (
    set "PYTHON_EXE=%~dp0python\python.exe"
    goto :start_app
)

if exist "%~dp0dist\ElevenLabsDubbing\python\python.exe" (
    set "PYTHON_EXE=%~dp0dist\ElevenLabsDubbing\python\python.exe"
    goto :start_app
)

:: Проверяем системный Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ОШИБКА] Python не найден! Установите Python 3.10+ с python.org
    echo Скачайте: https://www.python.org/downloads/
    pause
    exit /b 1
)

:: Устанавливаем зависимости
echo [1/2] Проверяю зависимости...
python -m pip install -r "%~dp0requirements.txt" --quiet
if errorlevel 1 (
    echo [ПРЕДУПРЕЖДЕНИЕ] Не удалось обновить зависимости через pip, пробую запустить...
)

:start_app
echo [2/2] Запускаю сервер...
echo.
echo ==========================================
echo   Приложение откроется в браузере
echo   Адрес: http://localhost:5000
echo   Для остановки нажмите Ctrl+C
echo ==========================================
echo.

"%PYTHON_EXE%" "%~dp0app.py"

pause
