@echo off
setlocal
cd /d "%~dp0"
if not exist "ChopSceneEnv\Scripts\python.exe" (
  python -c "import sys; sys.exit(sys.version_info < (3, 12))" || (echo Python 3.12 or newer is required. Get it from python.org, then run this again. & pause & exit /b 1)
  echo First run: setting up ChopScene. This takes a few minutes...
  python -m venv ChopSceneEnv || (echo Could not create the Python environment. & pause & exit /b 1)
  "ChopSceneEnv\Scripts\python.exe" -m pip install -r requirements.txt || (pause & exit /b 1)
  rem MediaPipe goes in without its own OpenCV: it would clash with the headless one. Optional, tracking works without it.
  "ChopSceneEnv\Scripts\python.exe" -m pip install --no-deps mediapipe==1.5.0
)
echo Starting ChopScene on http://localhost:8765  (close this window to stop it)
start "" cmd /c "timeout /t 3 >nul & start http://localhost:8765"
"ChopSceneEnv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8765
