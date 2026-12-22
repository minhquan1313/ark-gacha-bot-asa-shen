@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
set "SETUP_MODE=%~1"
call :refreshPath
set "PYTHON_TRIED="

:checkPython
echo Checking Python...
set "PYTHON_COMMAND=python"
python --version >nul 2>&1 && goto pythonReady
set "PYTHON_COMMAND=py"
py --version >nul 2>&1 && goto pythonReady
if defined PYTHON_TRIED goto failed
if /i "%SETUP_MODE%"=="/update" (
  echo Python not found. Run setup.bat manually first.
  exit /b 1
)
set "PYTHON_TRIED=1"
echo Python not found. Downloading installer...
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.11.1/python-3.11.1-amd64.exe' -OutFile (Join-Path $env:TEMP 'python-3.11.1.exe')"
if errorlevel 1 goto failed
echo Select Add Python to PATH in the installer.
start "" /wait "%TEMP%\python-3.11.1.exe"
if errorlevel 1 goto failed
call :refreshPath
goto checkPython

:pythonReady
%PYTHON_COMMAND% --version
echo Checking Git...
git --version && goto gitReady
if /i "%SETUP_MODE%"=="/update" (
  echo Git not found. Run setup.bat manually first.
  exit /b 1
)
echo Git not found. Downloading installer...
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; $release = Invoke-RestMethod -Uri 'https://api.github.com/repos/git-for-windows/git/releases/latest'; $asset = $release.assets | Where-Object { $_.name -match '^Git-.*-64-bit\.exe$' } | Select-Object -First 1; if (-not $asset) { throw 'Git installer asset not found.' }; Invoke-WebRequest -UseBasicParsing -Uri $asset.browser_download_url -OutFile (Join-Path $env:TEMP 'git-installer.exe')"
if errorlevel 1 goto failed
echo Installing Git...
start "" /wait "%TEMP%\git-installer.exe" /VERYSILENT /NORESTART
if errorlevel 1 goto failed
del "%TEMP%\git-installer.exe" >nul 2>&1
call :refreshPath
echo Verifying Git...
git --version || goto failed

:gitReady
:: create virtual environment
if not exist "venv" (
  echo venv not exist, creating...
  %PYTHON_COMMAND% -m venv venv
  if errorlevel 1 (
    echo Failed to create virtual environment with Python. Ensure Python is installed and accessible.
    if /I not "%SETUP_MODE%"=="/update" pause
    exit /b 1
  )
  
  echo Virtual environment created successfully.
  ) else (
  echo Virtual environment already exists.
)

call venv\Scripts\activate.bat
if errorlevel 1 exit /b 1

python -m pip install --upgrade pip
if errorlevel 1 exit /b 1

echo Installing dependencies...
if defined GBOT_PROGRESS (
  python -m pip install --help | findstr /i /c:"raw" >nul
  if not errorlevel 1 set "PIP_PROGRESS_BAR=raw"
)
python -m pip install -r requirements.txt
if errorlevel 1 exit /b 1

echo Setup finished.
if /I not "%SETUP_MODE%"=="/update" pause

exit /b 0

:failed
echo Setup failed. Check the messages above and verify Python and Git in PATH.
if /i not "%SETUP_MODE%"=="/update" pause
exit /b 1

:refreshPath
for /f "delims=" %%P in ('powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')"') do set "PATH=%PATH%;%%P"
for %%D in ("%ProgramFiles%\Git\cmd" "%LocalAppData%\Programs\Git\cmd") do if exist "%%~D\git.exe" (
  set "PATH=%%~D;%PATH%"
  exit /b 0
)
exit /b 0
