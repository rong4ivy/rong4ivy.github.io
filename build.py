#!/usr/bin/env python3
"""Build the homepage and the PDF CV from cv.yaml.

    python3 build.py           # index.html + Rong_Wang_CV.pdf (public) + Rong_Wang_CV_private.pdf (with phone)
    python3 build.py --no-pdf  # index.html only

Needs: pyyaml, jinja2, and Google Chrome (for the PDF).
"""
import datetime
import shutil
import subprocess
import sys
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

ROOT = Path(__file__).resolve().parent
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "chromium",
]


def format_authors(authors: str, me: str, corresponding: bool) -> Markup:
    names = [a.strip() for a in authors.split(";") if a.strip()]
    out = []
    for n in names:
        if n == me:
            out.append(Markup('<span class="me">{}{}</span>').format(n, "*" if corresponding else ""))
        else:
            out.append(escape(n))
    if len(out) == 1:
        return out[0]
    return Markup(", ").join(out[:-1]) + Markup(", &amp; ") + out[-1]


def make_pub(me):
    def pub(p) -> Markup:
        parts = [format_authors(p["authors"], me, p.get("corresponding", False)),
                 Markup(" ({}). ").format(p["year"])]
        title = escape(p["title"].rstrip("."))
        link = p.get("url") or (f"https://doi.org/{p['doi']}" if p.get("doi") else None)
        parts.append(Markup('<a href="{}">{}</a>').format(link, title) if link else title)
        parts.append(Markup(" ") if p["title"].rstrip().endswith(("?", "!")) else Markup(". "))
        if p.get("venue"):
            v = Markup('<span class="venue">{}</span>').format(p["venue"])
            if p.get("volume"):
                v += Markup(", <i>{}</i>").format(p["volume"])
            if p.get("pages"):
                v += Markup(", {}").format(p["pages"])
            parts.append(v + Markup("."))
        for t in (p.get("lang"), p.get("note")):
            if t:
                parts.append(Markup('<span class="tag">{}</span>').format(t))
        return Markup("<li>") + Markup("").join(parts) + Markup("</li>")
    return pub


def render(cv, print_mode: bool, with_phone: bool = False) -> str:
    env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                      autoescape=select_autoescape(["html", "j2"]),
                      trim_blocks=True, lstrip_blocks=True)
    pubs = {}
    for p in cv["publications"]:
        pubs.setdefault(p["section"], []).append(p)
    for lst in pubs.values():
        lst.sort(key=lambda p: -int(p["year"]))  # stable: keeps file order within a year
    for key in ("journal", "conference", "preprint", "earlier"):
        pubs.setdefault(key, [])
    return env.get_template("index.html.j2").render(
        cv=cv, c=cv["contact"], pubs=pubs, pub=make_pub(cv["me"]), print=print_mode, with_phone=with_phone,
        updated=datetime.date.today().strftime("%B %Y"))


def find_chrome():
    for c in CHROME_CANDIDATES:
        if Path(c).exists() or shutil.which(c):
            return c
    return None


def main():
    cv = yaml.safe_load((ROOT / "cv.yaml").read_text(encoding="utf-8"))
    private = ROOT / "private.yaml"   # git-ignored: e.g.  phone: "+49 ..."
    if private.exists():
        cv["contact"].update(yaml.safe_load(private.read_text(encoding="utf-8")) or {})
    (ROOT / "index.html").write_text(render(cv, False), encoding="utf-8")
    print("✓ index.html")

    if "--no-pdf" in sys.argv:
        return
    chrome = find_chrome()
    if not chrome:
        sys.exit("Chrome not found — install Google Chrome or run with --no-pdf")
    # public PDF (linked from the website) has no phone; private one is for applications
    for fname, with_phone in (("Rong_Wang_CV.pdf", False), ("Rong_Wang_CV_private.pdf", True)):
        tmp = ROOT / "_cv_print.html"
        tmp.write_text(render(cv, True, with_phone), encoding="utf-8")
        pdf = ROOT / fname
        subprocess.run([chrome, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf}", tmp.as_uri()],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tmp.unlink()
        print(f"✓ {fname}" + ("  (with phone — not uploaded)" if with_phone else ""))

if __name__ == "__main__":
    main()
