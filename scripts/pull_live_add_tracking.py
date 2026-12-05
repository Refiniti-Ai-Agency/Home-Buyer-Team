"""Copy the live thehomebuyerteam.com site into ./dist and add the GA4 tag.

The GitHub copy of this repo is older than the live site (live was last
deployed around Sep 28, 2026; repo last changed Mar 3, 2026). So this script
mirrors what is live on Firebase Hosting, adds the GA4 tag to every page, and
leaves it in ./dist, ready for:
  npx firebase-tools deploy --only hosting --project home-buyer-team-01 --config firebase.live.json

Run from the repo root:  python3 scripts/pull_live_add_tracking.py
Optional: pass a different source, e.g. python3 scripts/pull_live_add_tracking.py http://localhost:8000
"""
from __future__ import annotations

import pathlib
import re
import shutil
import sys
import urllib.parse
import subprocess
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "dist"
BASE = (sys.argv[1] if len(sys.argv) > 1 else "https://home-buyer-team-01.web.app").rstrip("/")
GA_ID = "G-58HZ8KESVH"
SNIPPET = f"""    <!-- Google tag (GA4: Home Buyer Team - GA4, {GA_ID}) -->
    <script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>
    <script>
      window.dataLayer = window.dataLayer || [];
      function gtag(){{dataLayer.push(arguments);}}
      gtag('js', new Date());
      gtag('config', '{GA_ID}');
    </script>
"""

START = ["/index.html", "/about.html", "/contact.html", "/divorce.html", "/equity-audit.html",
         "/faq.html", "/foreclosure.html", "/landlord.html", "/probate.html", "/why-work-with-us.html",
         "/styles.css", "/scripts.js", "/preview.js"]
OPTIONAL = ["/robots.txt", "/sitemap.xml", "/favicon.ico", "/site.webmanifest", "/manifest.webmanifest",
            "/Home-Buyer-Team-Checklist.doc"]
# src="..", href="..", url(..), and quoted paths inside JS/CSS
REF_RE = re.compile(r"""(?:src|href|data-src|poster)\s*=\s*["']([^"'#?]+)|url\(\s*["']?([^"')#?]+)|["'](/?(?:Images|images|assets|img|fonts)/[^"'#?]+)["']""")
SKIP = ("http:", "https:", "//", "mailto:", "tel:", "data:", "javascript:")


def get(path: str) -> tuple[bytes, str]:
    url = BASE + urllib.parse.quote(path)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(), r.headers.get("Content-Type", "")


def refs(text: str, from_path: str) -> list[str]:
    found = []
    for groups in REF_RE.findall(text):
        for ref in groups:
            ref = ref.strip()
            if not ref or ref.startswith(SKIP):
                continue
            ref = urllib.parse.unquote(ref)
            path = urllib.parse.urljoin(from_path, ref)
            if pathlib.PurePosixPath(path).suffix:  # only files, not bare routes
                found.append(path)
    return found


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    index, _ = get("/index.html")
    if GA_ID.encode() in index:
        raise SystemExit("Live site already has the GA4 tag. Stopping so nothing gets doubled.")

    seen: set[str] = set()
    # Also try every file the repo knows about, in case a page loads it without a plain link.
    try:
        tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    except Exception:  # noqa: BLE001
        tracked = []
    extra = ["/" + t for t in tracked if t.startswith(("Images/", "images/", "assets/"))]
    OPTIONAL.extend(extra)
    queue = START + OPTIONAL
    missing = []
    while queue:
        p = queue.pop(0)
        if p in seen:
            continue
        seen.add(p)
        try:
            data, ctype = get(p)
        except Exception as e:  # noqa: BLE001
            if p not in OPTIONAL:
                missing.append(f"{p} ({e})")
            continue
        # The site rewrites unknown paths to index.html; skip those fakes.
        if p != "/index.html" and data == index:
            if p not in OPTIONAL:
                missing.append(f"{p} (not on live site)")
            continue
        if "text/html" in ctype and not p.endswith((".html", ".htm")):
            continue
        if p.endswith((".html", ".htm")):
            html = data.decode("utf-8")
            queue += refs(html, p)
            if "</head>" not in html:
                raise SystemExit(f"{p} has no </head>; stopping.")
            data = html.replace("</head>", SNIPPET + "</head>", 1).encode("utf-8")
        elif p.endswith((".css", ".js")):
            queue += refs(data.decode("utf-8", "ignore"), p)
        dest = OUT / p.lstrip("/")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        print("saved", p, len(data))

    pages = sorted(str(x.relative_to(OUT)) for x in OUT.rglob("*.html"))
    print(f"\n{len(pages)} pages tagged: {', '.join(pages)}")
    if missing:
        print("\nCould not copy (check these before deploying):")
        for m in missing:
            print("  -", m)
    print("\nDone. Next:  npx firebase-tools deploy --only hosting --project home-buyer-team-01 --config firebase.live.json")


if __name__ == "__main__":
    main()
