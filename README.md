# Natural Language Database Query Visualizer

Ask questions in plain English — get SQL, results, and charts. A hybrid Python/C# microservice that converts natural language to SQL using an LLM, executes queries against BigQuery or SQLite, and automatically generates the right visualization for each result.

---

## Architecture

```
Browser
  │  (natural language query)
  ▼
FastAPI (Python)                     ← orchestration layer
  │
  ├──► LLM (Ollama / OpenAI / Anthropic)   → SQL generation
  │
  ├──► SqlGuardService (C# ASP.NET Core)   → SQL validation (optional)
  │         └── AST-based forbidden-op detection
  │
  ├──► Database (BigQuery or SQLite)       → execution + cost estimate
  │
  └──► Plotly / Matplotlib                 → chart type auto-detection
           └──► Base64 PNG or interactive Plotly JSON
```

**SQL validation runs two layers:**
1. Python `sqlglot` AST parser — detects `DROP`, `DELETE`, `INSERT`, `UPDATE`, `ALTER`, `TRUNCATE` via parse tree, not regex
2. (Optional) C# `SqlGuardService` — secondary validation microservice over HTTP

---

## Quickstart

### 1. Clone and install

```bash
git clone <repo>
cd database-queryvisualizer
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env — minimum required: choose DB_TYPE and LLM_PROVIDER
```

### 3. Create a sample database (SQLite mode)

```bash
python create_sample_db.py    # creates data/chinook.db
```

### 4. Run

```bash
python database-queryvisualizer.py
open http://localhost:8000
```

---

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_TYPE` | `sqlite` | `sqlite` or `bigquery` |
| `LLM_PROVIDER` | `ollama` | `ollama` (free), `openai`, or `anthropic` |
| `OLLAMA_MODEL` | `llama3.2` | Any model installed in Ollama |
| `OPENAI_API_KEY` | — | Required for OpenAI provider |
| `ANTHROPIC_API_KEY` | — | Required for Anthropic provider |
| `USE_CSHARP_VALIDATOR` | `false` | Set `true` to enable the C# secondary validator |
| `BIGQUERY_PROJECT_ID` | — | Required for BigQuery mode |

Full options in `.env.example`.

---

## Example Queries

```
"Show me total sales by country, sorted by revenue"
→ SELECT country, SUM(total) AS revenue FROM invoices GROUP BY country ORDER BY revenue DESC
→ Bar chart: Revenue by Country

"What's the distribution of track lengths?"
→ SELECT milliseconds/60000.0 as minutes FROM tracks
→ Histogram: Track Duration Distribution

"List the top 10 artists by number of albums"
→ SELECT a.Name, COUNT(al.AlbumId) as Albums FROM artists a JOIN albums al ...
→ Horizontal bar chart: Albums per Artist
```

---

## SQL Safety

All queries are validated before execution:

- **Forbidden operations**: `DROP`, `DELETE`, `INSERT`, `UPDATE`, `ALTER`, `TRUNCATE`, `EXEC`, `GRANT`, `REVOKE` — detected via AST traversal (not regex)
- **BigQuery cost estimation**: dry-run returns bytes processed before any query runs
- **Query rewriting**: LLM prompt instructs `SELECT`-only output; model is reminded of schema on every request
- **Session isolation**: each session gets its own query history; no cross-session data leakage

---

## Multi-Language Architecture

This project intentionally uses two languages to demonstrate polyglot systems design:

| Component | Language | Why |
|-----------|----------|-----|
| API + orchestration | Python (FastAPI) | Async I/O, rich ML ecosystem, rapid prototyping |
| SQL guard microservice | C# (ASP.NET Core 8) | Strongly typed, production-grade SQL parsing, .NET ecosystem |

The C# service communicates with the Python layer over HTTP. It can be disabled (`USE_CSHARP_VALIDATOR=false`) to run Python-only.

---

## Running the C# Validator (optional)

```bash
cd SqlGuardService
dotnet run
# Listens on http://localhost:5001
```

---

## Project Structure

```
database-queryvisualizer/
├── database-queryvisualizer.py   # FastAPI app (main entry point)
├── frontend/                     # HTML/CSS/JS dashboard
├── SqlGuardService/              # C# SQL validation microservice
├── create_sample_db.py           # SQLite sample database generator
├── requirements.txt
├── .env.example
└── SUMMARY.md                    # Detailed architecture documentation
```

See `SUMMARY.md` for full technical documentation including API reference.
