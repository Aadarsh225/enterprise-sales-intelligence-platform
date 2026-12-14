# Security

This page summarises how NexaSales protects accounts, data and secrets, and what to check before running it in production. Each control links to where it is implemented and tested.

## Authentication

| Control | Details |
|---|---|
| Password storage | Hashed with Argon2 (`pwdlib`). Plain-text passwords are never stored, logged or audited. |
| Password rules | 8–128 characters; names at least 2 characters (`app/schemas/user.py`). |
| Tokens | Access tokens are JWTs signed with HS256, valid for `ACCESS_TOKEN_EXPIRE_MINUTES` (default 30). |
| Sessions (refresh tokens) | Signing in also returns a random 256-bit refresh token, exchanged at `POST /auth/refresh` for a new access token. See the notes below. Implemented in `app/services/refresh_tokens.py`. |
| Session in the browser | Both tokens are kept in **HttpOnly, SameSite=Strict** cookies set by the Next.js server, and are `Secure` over HTTPS. JavaScript in the page can't read them, and neither token is ever in a response body to the browser (`app/api/auth/login/route.ts`). The proxy and gateway refresh an expiring access token before continuing (`lib/server/refresh.ts`). |
| Cross-site requests | State-changing requests through the web app's gateway must come from the same origin (`lib/server/backend.ts`). |
| Sign-in throttling | After **5 failed sign-ins for one email within 15 minutes**, further attempts for that email get `429 Too Many Requests` with `Retry-After` until the window passes. See the note below. Implemented in `app/services/login_throttle.py`. |
| Account enumeration | Unknown emails and wrong passwords get the same 401 message, after the same Argon2 work, so neither the message nor the response time reveals whether an email is registered. |
| Inactive accounts | Refused at sign-in (403) and on every request. |
| Password reset | Only from the server: `python -m app.cli set-password --email X` asks for the new password twice without echoing it. There is no reset over the web. |

Notes on sessions:
- Only a SHA-256 hash of each refresh token is stored (`refresh_tokens` table).
- A session lasts at most `REFRESH_TOKEN_EXPIRE_DAYS` (default 7) from sign-in, and refreshing never extends it.
- Every refresh replaces the refresh token. If a replaced token is presented again more than `REFRESH_TOKEN_REUSE_GRACE_SECONDS` (default 30) later, the token was probably copied:
  - the whole session is revoked;
  - the event is audited as `REFRESH_TOKEN_REUSED`.
- Inside the grace period, a second request with the same token gets a new access token only. This covers two browser requests refreshing at once.
- Sessions end when:
  - the user signs out (that session only);
  - the account is deactivated (all of its sessions);
  - the password is reset with `set-password` (all of its sessions).
- An access token already issued stays valid until it expires (at most 30 minutes). A deactivated account is still refused on every request, because each request checks the account.

Notes on sign-in throttling:
- The count comes from the audit log, so it holds across API workers and restarts.
- A successful sign-in clears the count.
- Refused attempts are audited but not counted, so an attacker can't extend a lock past one window after they stop.
- Configure it with `LOGIN_MAX_FAILURES` (0 disables it) and `LOGIN_LOCKOUT_MINUTES`.

## Authorisation

Access is role-based, with four roles: **ADMIN**, **MANAGER**, **SALES** and **ANALYST**. Every endpoint declares the roles it allows (`require_role`), and the API enforces them. The sidebar hides pages a role can't use, but that is only a convenience, not the protection.

- Anyone who can reach the web app can create an account on the **Create account** page (`/register`), but a new account has **no role** and can use nothing until an administrator assigns one. Administrators do this on the **Users** page (`/users`) or from the server:

  ```powershell
  python -m app.cli assign-role --email someone@example.com --role ANALYST
  ```

- On the **Users** page administrators can also deactivate an account. A deactivated user can't sign in, and any open session stops working on its next request. Their records and history are kept.
- Two rules protect administrator access. Both are enforced by the API and the CLI:
  - you can't remove your own ADMIN role or deactivate yourself;
  - the last active administrator can't lose the ADMIN role or be deactivated.
- Order prices are checked on the server. SALES must use the product's catalogue price. When editing an order, they may also keep a price already stored on that order. Only MANAGER and ADMIN can agree a different price.
- The audit log, Users and System status pages are open to ADMIN only.
- `tests/test_permissions.py` and `e2e/check_rbac.mjs` check the full role matrix.

## Data protection

| Control | Details |
|---|---|
| Audit trail | Creates, updates, deletes, sign-ins, sign-outs and role changes are recorded with the user, IP address and changed fields (ADMIN only, `/audit`). A role change records the account, the role and where it was made (`via` is `api` or `cli`). |
| Database errors | Responses never include SQL, driver messages or connection details. Unhandled errors return a generic 500. |
| Reporting access | Power BI uses the read-only `nexasales_bi` role, which can read only the `bi` schema views (`power-bi/create_bi_reader.sql`). |
| Logs | No query strings, headers, request bodies, tokens, passwords or exception messages. Database URLs are masked. See [monitoring.md](monitoring.md). |
| Caching | Every API response is sent with `Cache-Control: no-store`. |

## HTTP security headers

| Header | API | Web app |
|---|---|---|
| `X-Content-Type-Options` | `nosniff` | `nosniff` |
| `X-Frame-Options` | `DENY` | `DENY` |
| `Content-Security-Policy` | `frame-ancestors 'none'` | `frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'` |
| `Referrer-Policy` | `no-referrer` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | camera, microphone and geolocation off | same |
| `Strict-Transport-Security` | Set it at the HTTPS proxy | `max-age=31536000; includeSubDomains` (browsers apply it over HTTPS only) |

Two more things are suppressed: the API image runs Uvicorn with `--no-server-header`, and the web app sends no `X-Powered-By`.

The web app's CSP doesn't restrict scripts, because Next.js uses inline scripts. A nonce-based script policy is a possible future step.

## Secrets and configuration

- Secrets come only from environment variables or an ignored `.env` file. Never commit them, and never put them in `NEXT_PUBLIC_*` variables.
- **The API refuses to start in production** (`APP_ENV=production`) when:
  - `JWT_SECRET_KEY` is shorter than 32 characters or is the example placeholder; or
  - `DEBUG` is on.
- Generate a JWT secret:

  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```

- Docker Compose refuses to start without `DB_PASSWORD` and `JWT_SECRET_KEY`.
- The images contain no `.env` files and run as non-root users.
- CI uses throwaway secrets generated per run and masked in the logs. No repository secrets are stored.

## Dependencies

- **CI dependency audit:** every push and pull request runs `pip-audit` on `backend/requirements.txt` and `npm audit --audit-level=high` on the frontend. The job fails on a known vulnerability.
- **Dependabot** (`.github/dependabot.yml`) opens weekly update pull requests for pip, npm, GitHub Actions and the Docker base images. Each one goes through CI.
- Python dependencies are pinned exactly, and npm uses `package-lock.json`.

## Production checklist

- [ ] Serve the web app over **HTTPS only**, and terminate TLS at a proxy or the cloud platform.
- [ ] Set `APP_ENV=production` with a fresh `JWT_SECRET_KEY` and a strong `DB_PASSWORD`. Keep them in a secret store such as Azure Key Vault or Container Apps secrets.
- [ ] Don't expose the API or PostgreSQL publicly. Only the web app needs a public endpoint, because the browser talks to the API through it.
- [ ] Enable automated PostgreSQL backups and test a restore.
- [ ] Create a personal ADMIN account, and remove or deactivate test accounts.
- [ ] Ship `LOG_FORMAT=json` logs to a collector, and alert on `ERROR` and database health (see [monitoring.md](monitoring.md)).
- [ ] Review Dependabot pull requests weekly.

## Reporting a vulnerability

Don't open a public issue. Contact the repository owner privately through GitHub, with steps to reproduce.
