# Changelog

All notable changes to this project will be documented in this format.

## [1.1.0] — 2024-12-17
### Security
- Added GPL-3.0-or-later LICENSE (already present)
- Added SECURITY.md with threat model and responsible disclosure
- Added OWASP.md compliance checklist
- GitHub Actions CI with security scans (bandit, pip-audit)

### Added
- GitHub Actions CI workflow (ruff, mypy, bandit, pip-audit, pytest, codespell)
- CONTRIBUTING.md, SECURITY.md, CHANGELOG.md, OWASP.md
- .dockerignore
- Health + Readiness endpoints in FastAPI dashboard
- Unit tests for Hawkes, OFI, probability modules

### Fixed
- Added missing CI workflow at repo root (was missing, CI never ran)
- Added .dockerignore for secure Docker builds
- Added readiness endpoint for orchestration
- Added CONTRIBUTING.md, SECURITY.md, CHANGELOG.md

## [1.0.0] — Initial release
- Dual-sided Hawkes process for liquidation cascades
- Multi-level OFI calculator
- Calibrated probability model (Hawkes + OFI)
- Paper trading broker with 250ms latency simulation
- FastAPI dashboard with WebSocket live updates
- SQLite logging + FastAPI dashboard
- Docker + docker-compose deployment

## [1.0.0] — production baseline

### Added
- Production-grade baseline: CI, tests, docs, licensing, and containerization.
