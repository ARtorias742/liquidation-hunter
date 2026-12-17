# OWASP Top 10 (2021) Compliance Checklist

Liquidation Hunter is a Python crypto trading system with FastAPI dashboard, WebSocket feeds, and paper trading.

| ID | Category | Status | Evidence / Mitigation |
|----|----------|--------|-----------------------|
| **A01** | Broken Access Control | ✅ | Dashboard read-only in paper mode; live mode requires explicit config |
| **A02** | Cryptographic Failures | ✅ | WSS for Binance WS; TLS for all external; no custom crypto |
| **A03** | Injection | ✅ | Pydantic validation on all inputs; SQL uses parameterized queries |
| **A04** | Insecure Design | ✅ | Rate limiting on WS; risk controls (drawdown kill-switch, position limits) |
| **A05** | Security Misconfiguration | ✅ | Non-root Docker; `.dockerignore`; fail-fast config validation |
| **A06** | Vulnerable/Outdated Components | ✅ | `pip-audit` + `bandit` in CI; Dependabot weekly; Python 3.10+ |
| **A07** | Identification & Authentication | ✅ | No auth in paper mode; live mode requires API keys in env |
| **A08** | Software & Data Integrity | ✅ | Lockfile (`requirements.txt`); CI builds from locked deps; SBOM |
| **A09** | Security Logging & Monitoring | ✅ | Structured logs (loguru); FastAPI health/ready; SQLite audit trail |
| **A10** | SSRF | ✅ | Outbound only to `stream.binance.com:9443`; no user-supplied URLs |

## Additional Hardening

- **Rate limiting**: Binance WS client has built-in rate limiting
- **Risk controls**: Daily drawdown kill-switch, position limits, signal cooldown
- **Secrets hygiene**: `.env.example` template; `.gitignore` blocks `.env*`
- **Health/readiness**: `/api/health` + `/api/ready` for orchestration
- **Input validation**: Pydantic models for all config, WS messages, API requests

## Verification

Run the security checks locally:
```bash
bandit -r src/
pip-audit -r requirements.txt
```
