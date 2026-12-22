import os
import re
import threading
import time
from pathlib import Path

import psutil

ark_path: Path | None = None
_input_settings_cache: dict[str, dict[str, str]] = {}
_input_settings_lock = threading.Lock()


def path(process_name):
    print("finding path now source " + process_name)
    for proc in psutil.process_iter(attrs=["name", "exe"]):
        if proc.info["name"] == process_name:
            exe_path = proc.info["exe"]
            return Path(exe_path)


def get_base_path():
    global ark_path
    try:
        if ark_path is None:
            ark_exe_path = path("ArkAscended.exe")
            if ark_exe_path is None:
                raise FileNotFoundError("ArkAscended.exe process was not found")
            base_path = ark_exe_path.parents[3]
            ark_path = base_path
        return ark_path
    except Exception as e:
        print(f"{e} PLEASE OPEN UP ARK TO FIX THIS ERROR THEN RESTART THE SCRIPT")
        time.sleep(10)
        raise RuntimeError(f"{e} PLEASE OPEN UP ARK TO FIX THIS ERROR THEN RESTART THE SCRIPT") from e


def get_user_settings(setting_name):
    base_path = get_base_path()

    settings_path = os.path.join(base_path, "ShooterGame", "Saved", "Config", "Windows", "GameUserSettings.ini")
    if not os.path.exists(settings_path):
        raise FileNotFoundError(f"Settings file not found: {settings_path}")

    with open(settings_path, "r") as file:
        for line in file:
            if setting_name in line:
                key, value = line.strip().split("=")
                return value


def required_user_setting(setting_name: str):
    value = get_user_settings(setting_name)
    if value is None:
        raise KeyError(f"User setting not found: {setting_name}")
    return value


def get_look_lr_sens():
    return float(required_user_setting("LookLeftRightSensitivity"))


def get_look_ud_sens():
    return float(required_user_setting("LookUpDownSensitivity"))


def get_fov():
    return float(required_user_setting("FOVMultiplier"))


def get_input_settings(input_name: str, input_path: str | os.PathLike[str] | None = None):
    """Resolve a binding from Input.ini, loading each file only once per run."""
    if input_path is None:
        base_path = get_base_path()
        input_path = os.path.join(base_path, "ShooterGame", "Saved", "Config", "Windows", "input.ini")

    cache_path = os.path.normcase(os.path.abspath(input_path))
    with _input_settings_lock:
        if cache_path not in _input_settings_cache:
            if not os.path.exists(cache_path):
                raise FileNotFoundError(f"Input settings file not found: {input_path}")

            bindings = {}
            with open(cache_path, "r", encoding="utf-8", errors="replace") as file:
                for line in file:
                    line = line.strip()
                    if line.startswith("ConsoleKeys="):
                        bindings.setdefault("ConsoleKeys", line.split("=", 1)[1])
                        continue
                    match = re.match(
                        r'ActionMappings=\(ActionName="([^"]+)",.*Key=([A-Za-z0-9_]+)\)',
                        line,
                    )
                    if match:
                        bindings.setdefault(match.group(1), match.group(2))

            _input_settings_cache[cache_path] = bindings

        return _input_settings_cache[cache_path].get(input_name, input_name)
