"""Idempotent, space-safe local installation and foreground application launcher."""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(arguments, cwd=ROOT):
    logging.info("Running %s", " ".join(map(str,arguments)))
    process = subprocess.Popen(list(map(str,arguments)),cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace")
    for line in process.stdout:
        logging.info(line.rstrip())
    if process.wait():
        raise RuntimeError(f"Command failed (exit {process.returncode}). See logs/bootstrap.log; check connectivity and retry start.bat.")


def port_available(port):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1",port))
            return True
        except OSError:
            return False


def choose_port(preferred):
    for port in range(preferred,min(preferred+30,65536)):
        if port_available(port):
            return port
    raise RuntimeError("No free local port found. Close another NOESIS instance or set NOESIS_PORT to a free port.")


def prepare():
    if sys.version_info[:2] != (3,12):
        raise RuntimeError("Python 3.12 is required for this pinned distribution. Run start.bat to select or install it.")
    for name in ("data","logs"):
        (ROOT/name).mkdir(exist_ok=True)
    if not PYTHON.exists():
        logging.info("Creating isolated Python environment. No AI models will be downloaded.")
        venv.EnvBuilder(with_pip=True).create(VENV)
    lock = ROOT / "requirements-lock.txt"
    requirements = lock if lock.is_file() else ROOT / "requirements.txt"
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    stamp = VENV / ".noesis-dependencies"
    valid = subprocess.run([str(PYTHON),"-c","import fastapi,uvicorn,httpx,keyring,pydantic"],capture_output=True).returncode == 0
    if not valid or not stamp.exists() or stamp.read_text() != digest:
        logging.info("Installing pinned runtime dependencies from the Python package index over HTTPS.")
        run([PYTHON,"-m","pip","install","--disable-pip-version-check","-r",requirements])
        stamp.write_text(digest)
    else:
        logging.info("Pinned dependencies already installed; skipping installation.")
    if not (ROOT / "frontend/dist/index.html").is_file():
        import shutil
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            raise RuntimeError("The prebuilt interface is missing. Extract the complete distribution, or install Node.js 20.19+ for a source build.")
        run([npm,"ci","--no-audit","--no-fund"],ROOT / "frontend")
        run([npm,"run","build"],ROOT / "frontend")
    env = {**os.environ,"PYTHONPATH":str(ROOT / "backend")}
    result = subprocess.run([str(PYTHON),"-m","noesis.initialize"],cwd=ROOT,env=env,text=True,capture_output=True)
    if result.returncode:
        raise RuntimeError("Database initialization failed: " + result.stderr[-1500:])
    logging.info(result.stdout.strip())


def main():
    parser = argparse.ArgumentParser(description="Install and launch NOESIS")
    parser.add_argument("--check",action="store_true",help="Prepare and verify installation without starting a server")
    parser.add_argument("--no-browser",action="store_true")
    args = parser.parse_args()
    (ROOT / "logs").mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(message)s",handlers=[logging.StreamHandler(),logging.FileHandler(ROOT / "logs/bootstrap.log",encoding="utf-8")])
    try:
        prepare()
        if args.check:
            logging.info("NOESIS installation check passed.")
            return 0
        preferred = int(os.environ.get("NOESIS_PORT","8765"))
        if not 1024 <= preferred <= 65535:
            raise ValueError("NOESIS_PORT must be between 1024 and 65535")
        port = choose_port(preferred)
        url = f"http://127.0.0.1:{port}"
        logging.info("Opening %s — leave this window open; press Ctrl+C to stop.",url)
        if not args.no_browser and os.environ.get("NOESIS_NO_BROWSER") != "1":
            def open_when_ready():
                for _ in range(80):
                    try:
                        with urllib.request.urlopen(url+"/api/health",timeout=1) as response:
                            if json.load(response).get("status") == "ok":
                                webbrowser.open(url)
                                return
                    except Exception:
                        time.sleep(0.25)
            threading.Thread(target=open_when_ready,daemon=True).start()
        env = {**os.environ,"PYTHONPATH":str(ROOT / "backend"),"PYTHONUNBUFFERED":"1"}
        child = subprocess.Popen([str(PYTHON),"-m","uvicorn","noesis.app:create_app","--factory","--host","127.0.0.1","--port",str(port),"--no-access-log"],cwd=ROOT,env=env)
        try:
            return child.wait()
        except KeyboardInterrupt:
            logging.info("Stopping NOESIS. In-flight work will require explicit recovery.")
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait(timeout=5)
            return 0
    except Exception as exc:
        logging.error("%s",exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
