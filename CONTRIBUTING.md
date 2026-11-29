# Contributing to Stream2Shorts AI

Thanks for helping make long-video clipping free and local!

## Ground rules

1. **Legal & ethical first.** No DRM/CAPTCHA/login/premium bypass code, no
   scraping behind auth, no code that encourages clipping content without the
   creator's permission. PRs adding such behavior will be rejected.
2. **Local-first.** New features must work without any API key. Optional
   integrations (Gemini, Pexels) must degrade gracefully.
3. **Tests travel with features.** Every bug fix or feature needs a test in
   `tests/`. The e2e suite uses ffmpeg-generated synthetic videos — no real
   videos, no network.

## Dev setup

```bash
git clone <your fork> && cd stream2shorts-ai
make setup          # backend + frontend deps (needs ffmpeg on PATH)
make test           # backend pytest (fast, no models downloaded)
make test-frontend  # vitest
make typecheck lint build
```

## Code style

- Backend: Python 3.10+, type hints where practical, docstrings on public
  functions, no globals beyond `app/config.py`.
- Frontend: TypeScript strict, functional components, Tailwind utility
  classes, no inline styles.
- Keep functions small; the pipeline modules are intentionally independent —
  each stage imports the previous stage's data structures, nothing else.

## Commit / PR checklist

- [ ] `make test` passes locally
- [ ] `make typecheck && make lint && make build` pass
- [ ] New endpoints documented in `docs/API.md`
- [ ] No secrets, no `data/` artifacts, no model files committed
- [ ] Copyright notice texts (`config.COPYRIGHT_NOTICE`,
      `config.DOWNLOAD_BLOCKED_MSG`) left verbatim

## Good first issues

Look for labels `good first issue`, `help wanted`. Ideas: more crop modes,
Twitch/Kick upload support (file only), additional caption languages,
benchmark harness for moment detection quality.
