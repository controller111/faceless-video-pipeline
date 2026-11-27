#!/usr/bin/env python3
"""Fetch free stock clips from Pexels or Pixabay into assets/footage/.

No API key? The script skips downloading and assemble_video.py falls back
to whatever is already in assets/footage/ (put your own clips there).
"""
import argparse, json, os, sys
from pathlib import Path

import requests

UA = {"User-Agent": "faceless-pipeline/1.0"}


def pexels(keyword, count, key):
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": key, **UA},
        params={"query": keyword, "per_page": count, "orientation": "landscape"},
        timeout=30,
    )
    r.raise_for_status()
    urls = []
    for v in r.json().get("videos", []):
        files = sorted(v.get("video_files", []), key=lambda f: f.get("width", 0))
        hd = next((f for f in files if 1280 <= f.get("width", 0) <= 1920), files[-1] if files else None)
        if hd:
            urls.append(hd["link"])
    return urls


def pixabay(keyword, count, key):
    r = requests.get(
        "https://pixabay.com/api/videos/",
        params={"key": key, "q": keyword, "per_page": count},
        headers=UA,
        timeout=30,
    )
    r.raise_for_status()
    return [h["videos"]["medium"]["url"] for h in r.json().get("hits", []) if "medium" in h.get("videos", {})]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--out-dir", default="assets/footage")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    source = cfg.get("footage_source", "pexels")
    keywords = cfg.get("footage_keywords", ["money"])
    count = int(cfg.get("clips_count", 8))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    key = os.environ.get("PEXELS_API_KEY") if source == "pexels" else os.environ.get("PIXABAY_API_KEY")
    if not key:
        print(f"[skip] no API key for {source}; using local clips in {out} if present")
        return 0

    per_kw = max(1, count // max(1, len(keywords)) + 1)
    manifest = []
    i = 0
    for kw in keywords:
        try:
            urls = pexels(kw, per_kw, key) if source == "pexels" else pixabay(kw, per_kw, key)
        except Exception as e:
            print(f"[warn] '{kw}' failed: {e}", file=sys.stderr)
            continue
        for u in urls:
            if i >= count:
                break
            dest = out / f"clip_{i:03d}.mp4"
            data = requests.get(u, headers=UA, timeout=120).content
            dest.write_bytes(data)
            manifest.append({"file": str(dest), "keyword": kw, "source_url": u})
            print(f"[ok] {dest} <- {kw}")
            i += 1
        if i >= count:
            break

    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] {len(manifest)} clips in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
