import os
import shutil
import zipfile

base_dir = os.path.dirname(os.path.abspath(__file__))
dist_dir = os.path.join(base_dir, "dist", "ElevenLabsDubbing")
zip_path = os.path.join(base_dir, "dist", "ElevenLabsDubbing_Portable_v3.5_Universal.zip")

print(f"[*] Packaging portable distribution from {dist_dir}...")

# Ensure dist directories exist and clean stale user uploads/outputs
os.makedirs(dist_dir, exist_ok=True)
for clean_sub in ("uploads", "output"):
    sub_path = os.path.join(dist_dir, clean_sub)
    if os.path.exists(sub_path):
        shutil.rmtree(sub_path, ignore_errors=True)
    os.makedirs(sub_path, exist_ok=True)

# Copy updated app files
shutil.copy2(os.path.join(base_dir, "app.py"), os.path.join(dist_dir, "app.py"))
shutil.copy2(os.path.join(base_dir, "README.md"), os.path.join(dist_dir, "README.md"))
shutil.copy2(os.path.join(base_dir, "requirements.txt"), os.path.join(dist_dir, "requirements.txt"))
shutil.copy2(os.path.join(base_dir, "start_mac.sh"), os.path.join(dist_dir, "start_mac.sh"))
start_bat_src = os.path.join(base_dir, "start.bat")
if os.path.exists(start_bat_src):
    shutil.copy2(start_bat_src, os.path.join(dist_dir, "start.bat"))

# Copy launcher bat
bat_content = """@echo off
chcp 65001 >nul 2>&1
title ElevenLabs Dubbing App v3.5 Pro
echo.
echo  ========================================
echo    ElevenLabs Dubbing App v3.5 Pro
echo  ========================================
echo.
echo  [*] Starting server...
echo  [*] App will open in browser
echo  [*] Address: http://localhost:5000
echo  [*] Press Ctrl+C to stop
echo.
"%~dp0python\\python.exe" "%~dp0app.py"
pause
"""
with open(os.path.join(dist_dir, "Start ElevenLabs Dubbing.bat"), "w", encoding="utf-8") as f:
    f.write(bat_content)

shutil.copytree(os.path.join(base_dir, "templates"), os.path.join(dist_dir, "templates"), dirs_exist_ok=True)
shutil.copytree(os.path.join(base_dir, "static"), os.path.join(dist_dir, "static"), dirs_exist_ok=True)

ffmpeg_src = os.path.join(base_dir, "ffmpeg.exe")
if os.path.exists(ffmpeg_src):
    print("    Copying ffmpeg.exe...")
    shutil.copy2(ffmpeg_src, os.path.join(dist_dir, "ffmpeg.exe"))

# Create zip
if os.path.exists(zip_path):
    os.remove(zip_path)

print(f"Creating zip {zip_path}...")
with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
    for root, dirs, files in os.walk(dist_dir):
        for file in files:
            file_path = os.path.join(root, file)
            arcname = os.path.relpath(file_path, os.path.dirname(dist_dir))
            zipf.write(file_path, arcname)

size_mb = os.path.getsize(zip_path) / (1024 * 1024)
print(f"ZIP SUCCESSFUL: {zip_path} ({size_mb:.1f} MB)")
