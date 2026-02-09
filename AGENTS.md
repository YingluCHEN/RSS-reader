# Repository Guidelines

This repository is currently a blank scaffold with no source, build, or test tooling in place. The guidance below establishes conventions to keep initial contributions consistent and easy to extend.

## Project Structure & Module Organization

- Place application or library code in `src/`.
- Place automated tests in `tests/` (or alongside modules with clear suffixes).
- Put reusable scripts in `scripts/` and documentation in `docs/`.
- Store static files in `assets/`.

Keep modules small and focused; prefer one responsibility per file and group related modules under a feature folder (for example, `src/feeds/`, `src/clients/`).

## Build, Test, and Development Commands

No default commands are configured yet. When you introduce tooling, document the exact commands in `README.md`. Examples (replace with real commands once tooling exists):

- `npm run dev`: start a local development server.
- `npm test` or `pytest`: run automated tests.
- `npm run build` or `make build`: produce a production build.

## Coding Style & Naming Conventions

- Match the idiomatic style of the chosen language and add a formatter config at the repo root (for example, `.editorconfig`, `prettier`, `black`, or `gofmt`).
- Use `snake_case` for Python modules, `camelCase` for JS/TS variables, and `kebab-case` for markdown filenames.
- Keep public APIs and exported symbols documented with concise docstrings.

## Testing Guidelines

Testing infrastructure is not defined yet. When adding tests:

- Keep tests close to code (`src/foo.test.ts`) or under `tests/` (`tests/test_foo.py`).
- Name tests after the module they cover and keep fixtures in `tests/fixtures/`.
- Document how to run tests in `README.md` once a framework is chosen.

## Commit & Pull Request Guidelines

No commit history is available, so default to Conventional Commits (for example, `feat: add rss client`, `fix: handle empty feed`).

For pull requests, include a short summary, link the relevant issue or task, list tests run, and provide screenshots for any UI changes.

## Security & Configuration Tips

- Never commit secrets; use `.env` locally and provide `.env.example` templates.
- Add build artifacts and environment files to `.gitignore`.
