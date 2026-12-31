"""Cloudflare/local production build: generated data is mandatory, never stale."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
for command in (
    [sys.executable, "scripts/build_related.py"],
    [sys.executable, "scripts/build_ask_index.py"],
    [sys.executable, "scripts/build_responsive_images.py"],
    [sys.executable, "scripts/build_taxonomy.py"],
    [sys.executable, "scripts/validate_story_data.py"],
    ["npx", "gulp", "build"],
):
    subprocess.run(command, cwd=ROOT, check=True)
