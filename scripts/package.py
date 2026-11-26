"""Create a clean source + prebuilt-frontend distribution, excluding research data."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {".venv","node_modules","data","logs","__pycache__",".pytest_cache",".git",".env"}


def package(destination):
    if not (ROOT/"frontend/dist/index.html").exists():
        raise RuntimeError("Build the frontend before packaging")
    files = []
    for file in sorted(ROOT.rglob("*")):
        relative = file.relative_to(ROOT)
        if not file.is_file() or any(part in EXCLUDED for part in relative.parts) or file.suffix in (".pyc",".zip"):
            continue
        # Include source/documentation roots only; never sweep arbitrary personal files.
        if relative.parts[0] not in {"backend","frontend","tests","scripts","docs"} and len(relative.parts)>1:
            continue
        if len(relative.parts)==1 and not (file.suffix==".md" or file.name in {"requirements.txt","requirements-lock.txt","requirements-dev.txt","start.bat","pytest.ini",".env.example",".gitignore"}):
            continue
        files.append((file,relative))
    hashes = {str(relative).replace("\\","/"):hashlib.sha256(file.read_bytes()).hexdigest() for file,relative in files}
    destination.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(destination,"w",zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for file,relative in files:
            archive.write(file,"noesis/"+str(relative).replace("\\","/"))
        archive.writestr("noesis/MANIFEST.sha256.json",json.dumps(hashes,indent=2))
    with zipfile.ZipFile(destination) as archive:
        assert archive.testzip() is None
        for relative,digest in hashes.items():
            assert hashlib.sha256(archive.read("noesis/"+relative)).hexdigest()==digest
    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    destination.with_suffix(".sha256.txt").write_text(f"{digest}  {destination.name}\n",encoding="utf-8")
    print(json.dumps({"archive":str(destination),"files":len(files),"bytes":destination.stat().st_size,"sha256":digest,"verified":True},indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=ROOT.parent/"NOESIS-0.1.0-Windows.zip")
    package(parser.parse_args().output.resolve())
