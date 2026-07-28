# Contract examples — session-vault

Smoke against a running Mapper:

```bash
PORT=$(cat session-dev (this app/)/run/vault_api.port 2>/dev/null || echo 8790)
curl -sS "http://127.0.0.1:${PORT}/api/health"
curl -sS "http://127.0.0.1:${PORT}/api/catalog" | head -c 400
```

Add fixtures here when SV-008 lands (`qa-dev/briefs/session-vault/`).
