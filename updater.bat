@echo off
setlocal EnableExtensions DisableDelayedExpansion
if /i "%~2"=="__logged" (
  setlocal EnableDelayedExpansion
  set "MODE=%~1"
  goto :execute
)
set "MODE=%~1"
if not defined MODE set "MODE=/update"
if /i not "%MODE%"=="/check" if /i not "%MODE%"=="/update" goto :usage_error
set "UPDATE_ROOT=%~dp0"
set "UPDATE_LOG=%~dp0source\logs\updater.log"
if not exist "%~dp0source\logs" mkdir "%~dp0source\logs"
echo Update log: "%UPDATE_LOG%"
set "UPDATE_SELF=%~f0"
set "PYTHONUNBUFFERED=1"
set "GBOT_PROGRESS=1"
rem Run a snapshot so Git can replace the original batch file during checkout.
setlocal EnableDelayedExpansion
(
powershell.exe -NoLogo -NoProfile -Command ^
  "$ErrorActionPreference='Stop'; $rc=1; $tmp=Join-Path $env:TEMP ([guid]::NewGuid().ToString()+'.bat');" ^
  "function LogLine([string]$line) { [Console]::WriteLine($line); [IO.File]::AppendAllText($env:UPDATE_LOG,$line+[Environment]::NewLine,[Text.UTF8Encoding]::new($false)) }" ^
  "try { Copy-Item -LiteralPath $env:UPDATE_SELF -Destination $tmp; LogLine ('[{0}] [UPDATE] Starting {1}' -f (Get-Date),$env:MODE);" ^
  "$cmd='call '+[char]34+$tmp+[char]34+' '+$env:MODE+' __logged 2>&1';" ^
  "$active=$false; $clock=[Diagnostics.Stopwatch]::StartNew();" ^
  "& $env:ComSpec /d /c $cmd | ForEach-Object {" ^
  "if ($_ -match '^\s*Progress (\d+) of (\d+)\s*$') { $n=[long]$Matches[1]; $t=[long]$Matches[2];" ^
  "if (-not $active -or $clock.ElapsedMilliseconds -ge 150 -or $n -eq $t) { $clock.Restart(); $active=$true;" ^
  "if ($t -gt 0) { $f=[Math]::Min(1.0,($n/$t)); $k=[int][Math]::Floor(24*$f); $msg='[{0}{1}] {2,3}{3}  {4:N1} / {5:N1} MB' -f ('#'*$k),('-'*(24-$k)),[Math]::Floor(100*$f),[char]37,($n/1e6),($t/1e6) }" ^
  "else { $msg='Downloaded {0:N1} MB' -f ($n/1e6) };" ^
  "if (-not [Console]::IsOutputRedirected) { [Console]::Write(([string][char]13)+$msg.PadRight(65)) } }" ^
  "} else { if ($active) { [Console]::WriteLine(); $active=$false }; LogLine $_ } }; $rc=$LASTEXITCODE; if ($active) { [Console]::WriteLine() };" ^
  "LogLine ('[{0}] [UPDATE] Finished {1}, exit code {2}' -f (Get-Date),$env:MODE,$rc) } catch { [Console]::Error.WriteLine($_.Exception.Message); $rc=1 } finally { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }; exit $rc"
exit /b !errorlevel!
)

:execute
if not defined UPDATE_ROOT exit /b 1
cd /d "%UPDATE_ROOT%" || exit /b 1

:: Trust this installation without changing global Git config.
if not defined GIT_CONFIG_COUNT set "GIT_CONFIG_COUNT=0"
set "GIT_CONFIG_KEY_%GIT_CONFIG_COUNT%=safe.directory"
set "GIT_CONFIG_VALUE_%GIT_CONFIG_COUNT%=%CD:\=/%"
set /a GIT_CONFIG_COUNT+=1 >nul

:: Default branch and remote repository.
set "BRANCH=stable_before_qml"
set "REMOTE_URL=https://github.com/minhquan1313/ark-gacha-bot-asa-shen.git"

echo Target branch: %BRANCH%

:: Initialize repository if necessary.
if not exist ".git\" (
  echo Git repository not found.
  echo Initializing repository...

  git init
  if errorlevel 1 goto :git_error

  git remote add origin "%REMOTE_URL%"
  if errorlevel 1 goto :git_error
)

:: Fetch the configured remote branch.
echo Fetching latest changes from %BRANCH%...

git fetch --progress origin "+refs/heads/%BRANCH%:refs/remotes/origin/%BRANCH%"
if errorlevel 1 goto :git_error

:: Detect the current branch.
set "CURRENT_BRANCH="

for /f "delims=" %%B in (
  'git symbolic-ref --short -q HEAD 2^>nul'
) do set "CURRENT_BRANCH=%%B"

if not defined CURRENT_BRANCH set "CURRENT_BRANCH=DETACHED_HEAD"

echo Current branch: !CURRENT_BRANCH!

:: Check whether the target local branch exists.
set "BRANCH_EXISTS=0"

git show-ref --verify --quiet "refs/heads/%BRANCH%"
if not errorlevel 1 set "BRANCH_EXISTS=1"

:: Check mode must not modify the working tree.
if /I "%MODE%"=="/check" (
  echo UPDATE_MANIFEST_BEGIN

  git show origin/%BRANCH%:manifest.json
  if errorlevel 1 goto :git_error

  echo UPDATE_MANIFEST_END

  if not "!CURRENT_BRANCH!"=="%BRANCH%" (
    echo UPDATE_AVAILABLE
    endlocal & exit /b 10
  )

  if "!BRANCH_EXISTS!"=="0" (
    echo UPDATE_AVAILABLE
    endlocal & exit /b 10
  )

  set "UPDATE_COUNT="

  for /f %%C in (
    'git rev-list --count HEAD..origin/%BRANCH%'
  ) do set "UPDATE_COUNT=%%C"

  if not defined UPDATE_COUNT goto :git_error

  if not "!UPDATE_COUNT!"=="0" (
    echo UPDATE_AVAILABLE
    endlocal & exit /b 10
  )

  echo UP_TO_DATE
  endlocal & exit /b 0
)

if /I not "%MODE%"=="/update" goto :usage_error

:: Determine whether the repository has an existing commit.
set "HAS_HEAD=0"

git rev-parse --verify HEAD >nul 2>&1
if not errorlevel 1 set "HAS_HEAD=1"

:: Switch to the configured branch when necessary.
if not "!CURRENT_BRANCH!"=="%BRANCH%" goto :switch_branch
if "!BRANCH_EXISTS!"=="0" goto :switch_branch

echo Already on the target branch.
goto :check_changes

:switch_branch
echo Switching to branch %BRANCH%...

:: Back up local changes before switching branches.
if "!HAS_HEAD!"=="1" (
  echo Backing up local changes, if any...

  git stash push --include-untracked -m "GBot updater branch switch backup"
  if errorlevel 1 goto :git_error
)

if "!BRANCH_EXISTS!"=="1" (
  echo Checking out existing local branch...

  git checkout --progress "%BRANCH%"
  if errorlevel 1 goto :git_error
) else (
  echo Creating local branch from origin/%BRANCH%...

  if "!HAS_HEAD!"=="0" (
    git checkout --progress -f -B "%BRANCH%" "origin/%BRANCH%"
  ) else (
    git checkout --progress -b "%BRANCH%" --track "origin/%BRANCH%"
  )

  if errorlevel 1 goto :git_error
)

echo Successfully switched to %BRANCH%.

:check_changes
:: Ensure the local branch tracks the configured remote branch.
git branch --set-upstream-to="origin/%BRANCH%" "%BRANCH%"
if errorlevel 1 goto :git_error

echo Checking for updates...

set "UPDATE_COUNT="

for /f %%C in (
  'git rev-list --count HEAD..origin/%BRANCH%'
) do set "UPDATE_COUNT=%%C"

if not defined UPDATE_COUNT goto :git_error

if "!UPDATE_COUNT!"=="0" (
  echo Already up to date!
  goto :setup_and_restart
)

echo Found !UPDATE_COUNT! new commit(s).

:: Preserve local edits before applying updates.
echo Backing up local changes, if any...

git stash push --include-untracked -m "GBot updater backup"
if errorlevel 1 goto :git_error

echo Applying updates...

git merge --ff-only "origin/%BRANCH%"
if errorlevel 1 goto :git_error

echo Update complete.
goto :setup_and_restart

:setup_and_restart
echo Installing dependencies before restart...
call "%UPDATE_ROOT%setup.bat" /update
if errorlevel 1 (
  echo Setup failed. The app was not restarted. See the update log and rerun updater.bat.
  endlocal & exit /b 1
)
@REM  call "%UPDATE_ROOT%run.bat"
set "RESTART_EXIT=!ERRORLEVEL!"
endlocal & exit /b %RESTART_EXIT%

:usage_error
echo Usage: updater.bat /check or updater.bat /update
endlocal & exit /b 1

:git_error
echo.
echo Git update operation failed. See the error above.
endlocal & exit /b 1
