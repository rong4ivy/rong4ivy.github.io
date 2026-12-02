# rong4ivy.github.io

Personal academic homepage + CV of Rong Wang — https://rong4ivy.github.io

## Updating

1. Edit `cv.yaml` (the only content file).
2. Run `python3 build.py` → regenerates `index.html`, `Rong_Wang_CV.pdf` (public) and
   `Rong_Wang_CV_private.pdf` (with phone; git-ignored, for applications).
3. `git add -A && git commit -m "Update CV" && git push`

Layout/styling lives in `templates/index.html.j2` (screen + print CSS).
Requires Python 3 with `pyyaml` and `jinja2`, and Google Chrome for the PDF.
