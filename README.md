# rong4ivy.github.io

Personal academic homepage + CV of Rong Wang — https://rong4ivy.github.io

## Updating

1. Edit `cv.yaml` (the only content file).
2. Run `python3 build.py` → regenerates
   - academic site `index.html` + `Rong_Wang_CV.pdf` (4 pp)
   - industry site `industry/index.html` + `industry/Rong_Wang_Resume.pdf` (2 pp) — not linked
     from the academic site, `noindex`; it links back to the academic CV
   - `*_private.pdf` versions with phone (from git-ignored `private.yaml`), for applications
3. `git add -A && git commit -m "Update CV" && git push`

Templates: `templates/index.html.j2` (academic), `templates/industry.html.j2`; shared CSS in `assets/style.css`.
Requires Python 3 with `pyyaml` and `jinja2`, and Google Chrome for the PDF.
