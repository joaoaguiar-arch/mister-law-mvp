# Contributing to Mister Law

Thank you for contributing.

## Development Setup

1. Create a virtual environment.
2. Install dependencies:

```bash
pip install -e ".[dev]"
```

3. Run checks locally before opening a PR:

```bash
ruff check .
mypy src tests
pytest
```

## Branch Strategy

- `main`: production-ready history
- `develop`: integration branch
- `feature/<scope>`: feature work
- `hotfix/<scope>`: urgent fixes

## Commit Style

Use clear, imperative commit messages:

- `feat(parser): add robust question boundary detection`
- `fix(qa): prevent false duplicate detection`
- `docs(readme): clarify global product positioning`

## Pull Requests

- Keep scope focused.
- Explain problem, solution, and validation.
- Link related issues.
- Include risks and rollback notes for behavioral changes.
