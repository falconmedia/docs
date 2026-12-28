# Falcon Media Docs

Source of https://docs.falconmedia.nl: documentation for the open-source modules in the
[falconmedia](https://github.com/falconmedia) GitHub organisation.

`scripts/build_modules.py` reads every public, non-archived repository in the organisation and
writes one page per repository from its README (plus its GitHub wiki, when it has one) and the
navigation in `mkdocs.yml`. Site settings live in `mkdocs.base.yml`. GitHub Actions builds and
deploys the site on every push to `main` and once a day.

A repository whose name extends another one is an add-on and becomes a subpage of it:
`magento2-agentic-checkout-mollie` is published at `/modules/magento2-agentic-checkout/mollie/`, and its
former address redirects there.

## Local build

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
GITHUB_TOKEN=$(gh auth token) .venv/bin/python scripts/build_modules.py
.venv/bin/mkdocs serve
```

Exclude a repository by adding its name to `EXCLUDE` in `scripts/build_modules.py`.
