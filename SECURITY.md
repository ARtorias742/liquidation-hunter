# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 1.x.x   | ✅                 |

## Reporting a Vulnerability

Please report security vulnerabilities via **GitHub Security Advisories** (not public issues):

1. Go to the repository's **Security** tab
2. Click **Report a vulnerability**
3. Provide details and impact assessment

We will acknowledge within 48 hours and provide a timeline for fixes.

## Security Practices

- **Secrets**: Never commit `.env`, API keys, certificates, or private keys
- **Dependencies**: `pip-audit` + `bandit` run in CI weekly
- **Encryption**: TLS for all external connections (Binance WS uses WSS)
- **Input validation**: Pydantic models validate all config and API inputs
- **Rate limiting**: Built-in rate limiting on Binance WS client
- **Risk controls**: Daily drawdown kill-switch, position limits, signal cooldown

## Threat Model

| Threat | Likelihood | Impact | Mitigation |
|--------|------------|--------|------------|
| API key theft | Medium | High | Keys only in `.env`, never in code; read-only keys for paper mode |
| Market manipulation signals | Low | Medium | Signal validation, cooldown, position limits |
| WebSocket injection | Low | High | WSS only, message schema validation |
| Dependency vulnerabilities | Medium | High | `pip-audit` + `bandit` in CI, Dependabot weekly |
| Paper→Live mode confusion | Medium | High | Explicit `EXECUTION_MODE` env, safety guards in code |

## Responsible Disclosure

We appreciate responsible disclosure and will credit reporters (unless anonymity requested).
