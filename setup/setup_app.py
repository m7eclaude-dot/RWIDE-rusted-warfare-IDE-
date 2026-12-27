"""RWIDE setup: installs RWIDE, a shortcut and (optionally) Ollama with the RWIDE AI helpers.

Run with a window: python setup/setup_app.py
Without a window:  python setup/setup_app.py --cli [--model small|medium|large|none]
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(HERE))
from rwide import ai  # noqa: E402

FROZEN = bool(getattr(sys, "frozen", False))
INSTALL = (Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "RWIDE"
           if os.name == "nt" else Path.home() / ".local" / "share" / "rwide")
MODEL_NOTES = {"small": "about 1 GB, fastest, best for 8 GB RAM without a GPU",
               "medium": "about 2 GB, smarter, slower", "large": "about 4.7 GB, needs 16 GB RAM",
               "none": "no AI for now"}


def install_app(log):
    INSTALL.mkdir(parents=True, exist_ok=True)
    if FROZEN:
        exe = "RWIDE.exe" if os.name == "nt" else "RWIDE"
        shutil.copy2(HERE / exe, INSTALL / exe)
        command = f'"{INSTALL / exe}"'
    else:
        shutil.copytree(HERE / "rwide", INSTALL / "rwide", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__"))
        python = Path(sys.executable).with_name("python.exe") if os.name == "nt" else Path(sys.executable)
        command = f'"{python}" -m rwide'
    desktop = Path.home() / "Desktop"
    if os.name == "nt":
        launcher = INSTALL / "RWIDE.bat"
        launcher.write_text(f'@echo off\ncd /d "{INSTALL}"\n{command}\n', encoding="mbcs")
        desktop = _windows_desktop() or desktop
        shortcut = desktop / "RWIDE.bat"
        shortcut.write_text(f'@echo off\ncall "{launcher}"\n', encoding="mbcs")
    else:
        launcher = INSTALL / "rwide.sh"
        launcher.write_text(f'#!/bin/sh\ncd "{INSTALL}" && exec {command} "$@"\n', encoding="utf-8")
        launcher.chmod(0o755)
        desktop.mkdir(exist_ok=True)
        shortcut = desktop / ("RWIDE.command" if sys.platform == "darwin" else "RWIDE.desktop")
        shortcut.write_text(f'#!/bin/sh\nexec "{launcher}"\n' if sys.platform == "darwin" else
                            f'[Desktop Entry]\nType=Application\nName=RWIDE\nTerminal=true\nExec="{launcher}"\n',
                            encoding="utf-8")
        shortcut.chmod(0o755)
    log(f"Installed to {INSTALL}\nShortcut: {shortcut}")


def _windows_desktop():
    """The real Desktop folder (it moves when OneDrive backup is on)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            return Path(os.path.expandvars(winreg.QueryValueEx(key, "Desktop")[0]))
    except OSError:
        return None


def find_ollama():
    found = shutil.which("ollama")
    if found:
        return found
    guess = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    return str(guess) if guess.is_file() else None


def run(command, log):
    log("> " + " ".join(command))
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace", creationflags=flags) as process:
        last = ""
        for line in process.stdout:
            line = line.strip()
            if line and line[:40] != last[:40]:
                log(line[-200:])
                last = line
    if process.returncode:
        raise RuntimeError(f"Command failed with code {process.returncode}.")


def ensure_running(ollama, log):
    if ai.status()["running"]:
        return
    log("Starting Ollama...")
    subprocess.Popen([ollama, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(30):
        time.sleep(1)
        if ai.status()["running"]:
            return
    raise RuntimeError("Ollama did not start. Open the Ollama app, then press Install again.")


def install_ai(size, log):
    ollama = find_ollama()
    if not ollama and os.name == "nt" and shutil.which("winget"):
        run(["winget", "install", "-e", "--id", "Ollama.Ollama", "--accept-source-agreements",
             "--accept-package-agreements"], log)
        ollama = find_ollama()
    if not ollama:
        webbrowser.open("https://ollama.com/download")
        raise RuntimeError("Install Ollama from the page that opened, then run this setup again.")
    ensure_running(ollama, log)
    base = ai.BASE_MODELS[size]
    run([ollama, "pull", base], log)
    with tempfile.TemporaryDirectory() as folder:
        for role in ai.ROLES:
            path = Path(folder) / role
            path.write_text(ai.modelfile(role, base), encoding="utf-8")
            run([ollama, "create", role, "-f", str(path)], log)
    log("AI helpers ready: " + ", ".join(ai.ROLES))


def setup(size, log):
    install_app(log)
    if size != "none":
        install_ai(size, log)
    log("Setup finished.")


def window():
    import tkinter as tk
    from tkinter import scrolledtext

    root = tk.Tk()
    root.title("RWIDE Setup")
    root.geometry("620x480")
    tk.Label(root, text="RWIDE Setup", font=("Segoe UI", 18, "bold")).pack(pady=(14, 2))
    tk.Label(root, text="Installs RWIDE and a desktop shortcut. Pick the local AI to download:").pack()
    size = tk.StringVar(value="small")
    for key, note in MODEL_NOTES.items():
        label = f"{ai.BASE_MODELS[key]}: {note}" if key in ai.BASE_MODELS else note
        tk.Radiobutton(root, text=label, variable=size, value=key).pack(anchor="w", padx=80)
    box = scrolledtext.ScrolledText(root, height=12, state="disabled")

    def log(text):
        def write():
            box.configure(state="normal")
            box.insert("end", text + "\n")
            box.see("end")
            box.configure(state="disabled")
        root.after(0, write)

    def work(choice):
        try:
            setup(choice, log)
        except Exception as error:  # show the reason instead of closing
            log(f"Problem: {error}")
        root.after(0, lambda: button.configure(state="normal"))

    def start():
        button.configure(state="disabled")
        threading.Thread(target=work, args=(size.get(),), daemon=True).start()

    button = tk.Button(root, text="Install", width=18, command=start)
    button.pack(pady=8)
    box.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", action="store_true")
    parser.add_argument("--model", choices=list(MODEL_NOTES), default="small")
    args = parser.parse_args()
    if args.cli:
        setup(args.model, print)
    else:
        window()
