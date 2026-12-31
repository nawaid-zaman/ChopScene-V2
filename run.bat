@echo off
setlocal
cd /d "%~dp0"
if exist "ChopSceneEnv\ready.txt" goto start
rem Set up by an older version, before ready.txt existed: nothing to do again.
"ChopSceneEnv\Scripts\python.exe" -c "import uvicorn, fastapi, whisper, faster_whisper, cv2, yt_dlp, openai, psutil" >nul 2>nul && (echo ok> "ChopSceneEnv\ready.txt" & goto start)

rem ChopScene's packages exist for Python 3.12, 3.13 and 3.14. Newer versions do not have all of them yet.
set "PY="
for %%V in (3.14 3.13 3.12) do if not defined PY py -%%V -c "" >nul 2>nul && set "PY=py -%%V"
if not defined PY python -c "import sys; sys.exit(not (3, 12) <= sys.version_info[:2] <= (3, 14))" >nul 2>nul && set "PY=python"
if not defined PY goto nopython

echo First run: setting up ChopScene. This takes about 10 minutes...
%PY% -m venv --clear ChopSceneEnv || (echo Could not create the Python environment. & pause & exit /b 1)
"ChopSceneEnv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto broken
rem MediaPipe goes in without its own OpenCV: it would clash with the headless one. Optional, tracking works without it.
"ChopSceneEnv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-deps mediapipe==1.5.0
echo ok> "ChopSceneEnv\ready.txt"

:start
echo Starting ChopScene on http://localhost:8765  (close this window to stop it)
rem Open the page as soon as ChopScene answers, not before.
start "" /b "ChopSceneEnv\Scripts\python.exe" -c "import socket, time, webbrowser; ok = any(socket.socket().connect_ex(('127.0.0.1', 8765)) == 0 or time.sleep(0.5) for _ in range(240)); ok and webbrowser.open('http://localhost:8765')"
"ChopSceneEnv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8765
exit /b

:nopython
echo.
echo ChopScene needs Python 3.14 (3.13 and 3.12 also work). To get it, open a terminal and run:
echo.
echo     winget install Python.Python.3.14
echo.
echo Then start run.bat again.
pause
exit /b 1

:broken
echo.
echo The setup did not finish. Check the internet connection, then start run.bat again: it begins anew.
pause
exit /b 1
