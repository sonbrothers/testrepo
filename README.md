# Subdomain Finder Web Application

A lightweight Python web app that finds subdomains for a given domain using:
- Certificate Transparency logs (`crt.sh`)
- DNS checks against a common subdomain wordlist

The server is built with Python's standard library (`http.server`) so it has no external runtime dependencies.

## Deploy on localhost

Run directly on your machine (binds to `127.0.0.1` by default):

```bash
python app.py
```

Then open: `http://localhost:8000`

### Optional host/port override

```bash
HOST=127.0.0.1 PORT=8000 python app.py
```

## Deploy with Docker (localhost)

```bash
docker compose up --build -d
```

Then open: `http://localhost:8000`

## API

`POST /api/find-subdomains`

```json
{
  "domain": "example.com"
}
```
