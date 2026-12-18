# 3.6.1-beta

- `node --check static/food-exchange.js`: passed.
- `python -m py_compile inspect_transfer.py`: passed.
- Five diagnostic metadata/redaction assertions: passed.
- Authenticated portal, actual transfer and full regression suite: not tested for this patch.

# UniDesk 3.6.0 Beta — test results

- Python: 98 tests passed (`PYTHONPATH=.:tests python -m unittest discover -s tests -p 'test_*.py'`). Inherited suites initially failed a legacy test prohibiting all Cache Storage; the test was updated to verify the intentionally new public-only cache, with behavioral tests added in JS. Existing mocked notification tests emitted warnings but passed.
- JavaScript: all nine inherited `.cjs` suites plus `tests/mobile.cjs` passed. New suite exercises AES-GCM snapshot round trip, wrong passphrase, tampering, expiry/deletion and public-only SW cache; API, private file and POST routes are not intercepted. Syntax checks passed for new and modified JS.
- New backend coverage: public offline shell, unavailable Push default, endpoint allowlist, subscription/account isolation, quiet hours, mock delivery/deduplication/logout and gone subscription cleanup. Push transport was mocked; pywebpush was not installed in this environment.
- Local live HTTP smoke passed (`tests/live_http.py`). Chromium real browser flow was attempted, but environment returned `ERR_BLOCKED_BY_ADMINISTRATOR` on localhost. Actual visual/mobile layout, native installation, service worker lifecycle in browsers, real push providers, PostgreSQL, Docker, Telegram and real university operations remain unverified.
- Offline snapshot is optional/read-only, stored encrypted with separate passphrase, and expires on subsequent checks after 24h. No private HTTP response is cached; no writes are queued. Remote session revocation cannot erase a disconnected device. Push is optional, disabled unless configured, tied to active session and sends generic content only.

## 3.6.2 direct transfer
- 3 dedicated local SQLite/API tests passed; no real AUT transfer. Recipient list, encrypted storage, consent, per-account isolation, update/delete, and mocked preflight without official success.
- Local HTTP smoke test passed. JS syntax checked; prior JS suites executed successfully.
- Live AUT transfer form and final write API, response format, PostgreSQL, and browser UI are not verified. Direct transfer currently uses the official page for the final operation.

## 3.7.0 chat reliability
- 6 focused Python tests (`PYTHONPATH=. python tests/test_chat_transport.py`) passed with real SQLite and direct service calls. Includes concurrent idempotency, conflict, permission checks, read-only polling, rate limit and acknowledgment after closure.
- 11 Node suites passed, including `tests/exchange-chat.cjs` (simulated DOM; automatic updates, draft preservation, retry nonce, hidden/closed polling).
- Full Python regression and live HTTP/browser/PostgreSQL/load tests not run: jdatetime and psycopg missing; dependency installation failed. No real university operations performed.

## 3.8.0 realtime chat
- 39 Python tests passed: `PYTHONPATH=.:tests python -m unittest test_chat_transport test_realtime test_food_plus_rules test_moodle test_update`. Includes 8 new authenticated WebSocket/HTTP ASGI tests with real SQLite, session and membership revocation, origin/page-token validation, user limits, topic isolation, post-commit signaling and rejection of client write frames.
- 1 additional TCP loopback smoke test passed (`PYTHONPATH=.:tests python tests/realtime_wire.py`): real Uvicorn, actual WebSocket handshake and authenticated HTTP mutation consumed by a second account.
- All 12 JavaScript suites passed, including mocked WebSocket reconnect, heartbeat watchdog, URL and token separation, request timeout, fallback/push refresh, draft retention and retry nonce. All Python sources compiled.
- Full Python regression passed: 115 tests (`PYTHONPATH=.:tests python -m unittest discover -s tests -p "test_*.py"`), including the focused tests above. Existing mocked notification tests emitted warnings but passed. Real browser, university, Docker/Caddy, PostgreSQL and load tests remain unverified. jdatetime and psycopg were unavailable; the dependency install attempt failed, but the available mocked/local suite completed. No official university reservation/transfer was performed.
