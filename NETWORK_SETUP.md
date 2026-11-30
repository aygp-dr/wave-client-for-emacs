# Network Setup

## The server listens on localhost only

Every start command in this repo (`gmake dev`, `gmake server`,
`gmake server-synth`, `gmake server-corpus`, `gmake mock-server`,
`uv run wave-client-server`, the demo scripts and CI) listens on `127.0.0.1`.
Other machines can't connect.

The mock server accepts any user name without a password, so anyone who can
reach its port can read and change every wave. No setting or environment
variable in this repo makes these commands listen on the network. The only way
is to run uvicorn yourself with a different `--host`. Only do that when the
task needs it, on a network you trust, and stop the server when you finish. If
a container needs a port, publish it as `127.0.0.1:PORT:PORT`.

`tests/unit/test_loopback_default.py` fails if a default opens to the network:

```bash
uv run --extra test pytest --no-cov tests/unit/test_loopback_default.py
```

## Environment variables

Server:

- `WAVE_DATABASE_URL`: where to store the SQLite database

Emacs client:

- `WAVE_CLIENT_USER`: your Wave user name
- `WAVE_CLIENT_DOMAIN`: domain suffix (usually empty for local)
- `WAVE_SERVER_URL`: HTTP endpoint to connect to
- `WAVE_WS_URL`: WebSocket endpoint to connect to

These four only tell the client where to connect. They don't change where the
server listens. `.env.nexushive-remote` points the client at another machine,
and that won't work with the default server.

## Run both on one machine

```bash
cp .env.nexushive-local .env

# Terminal 1: start the server
gmake server

# Terminal 2: start the Emacs client
gmake dashboard
# or
emacs -nw -Q -l init.el
```

Check it:

```bash
curl http://127.0.0.1:9898/health
curl http://127.0.0.1:9898/api/inbox
```
