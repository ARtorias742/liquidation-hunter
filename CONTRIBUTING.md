# Contributing to Liquidation Hunter

Thank you for your interest in contributing! This project follows production-grade standards.

## Development Setup

1. Fork and clone the repository
2. Install Python 3.10+ (see [python.org/downloads](https://python.org/downloads/))
3. Install development tools:
   ```bash
   pip install -r requirements-dev.txt
   # Or manually:
   pip install ruff mypy bandit pip-audit pytest pytest-cov pytest-asyncio pytest-mock pre-commit codespell
   ```

## Code Style

- **Python**: Ruff for linting/formatting (configured in `pyproject.toml`)
- **Type Checking**: MyPy (strict mode)
- **Security**: Bandit + pip-audit
- **Tests**: Pytest with asyncio support
- Run `ruff check . && ruff format --check . && mypy src/ && pytest -v` before committing

## Testing

```bash
# Unit tests
pytest -v

# With coverage
pytest -v --cov=src --cov-report=term-missing --cov-fail-under=50

# Type checking
mypy src/

# Security scans
bandit -r src/
pip-audit -r requirements.txt

# All checks
ruff check . && ruff format --check . && mypy src/ && pytest -v
```

All tests must pass with `-race` flag before PR.

## Commit Convention

Use conventional commits:
- `feat:` new feature
- `fix:` bug fix
- `docs:` documentation
- `test:` tests
- `refactor:` code restructuring
- `chore:` maintenance
- `perf:` performance improvements

## Pull Request Process

1. Create a feature branch from `main`
2. Make changes with tests
3. Run all quality checks (see Testing section)
4. Ensure CI passes (GitHub Actions: lint, type-check, tests, security)
5. Open PR with description of changes
6. Code review required before merge

## Security

- Never commit secrets (`.env`, API keys, certificates)
- Report vulnerabilities via GitHub Security Advisories
- See `SECURITY.md` for details
