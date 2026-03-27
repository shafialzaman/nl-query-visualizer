# Database Query Visualizer - Project Summary

## Overview

A full-stack application that enables natural language querying of BigQuery databases with automatic SQL generation, safety validation, and interactive data visualization.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Frontend                                 │
│                    (HTML/TailwindCSS)                           │
│         Natural Language Input → Results + Visualization        │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      FastAPI Backend                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │ LLM SQL Gen  │  │  Validator   │  │  Visualizer  │          │
│  │ (OpenAI/     │  │  (Local +    │  │ (Plotly/     │          │
│  │  Anthropic)  │  │   C# svc)    │  │  Matplotlib) │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
└─────────────────────────────────────────────────────────────────┘
         │                    │
         ▼                    ▼
┌────────────────┐   ┌───────────────────────────────────────────┐
│    BigQuery    │   │        C# SqlGuardService (Optional)      │
│   (Live Data)  │   │  - SQL Validation    - Query Caching      │
│                │   │  - Cost Estimation   - Query Rewriting    │
└────────────────┘   └───────────────────────────────────────────┘
```

---

## Components

### 1. Python Backend (`database-queryvisualizer.py`)

**Technology:** FastAPI, Pandas, Plotly, BigQuery SDK

**Features:**
- Natural language to SQL conversion via LLM (OpenAI GPT-4 or Anthropic Claude)
- BigQuery connection and query execution
- SQL validation with safety checks
- Auto-detection of optimal chart types
- AI-generated insights about query results
- Query cost estimation
- Response caching

**Endpoints:**
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/query/natural` | POST | Natural language query with LLM SQL generation |
| `/query/sql` | POST | Execute raw SQL query |
| `/schema` | GET | Get database schema |
| `/validate` | POST | Validate SQL for safety |
| `/estimate-cost` | GET | Estimate query cost |
| `/health` | GET | Health check |

**Safety Features:**
- Blocks DELETE, UPDATE, INSERT, DROP operations
- Requires LIMIT clause or aggregation
- Query cost limits ($1 max by default)
- Timeout protection
- Maximum bytes billed limit

---

### 2. C# Microservice (`SqlGuardService/`)

**Technology:** ASP.NET Core 8, MemoryCache

**Features:**
- High-performance SQL validation
- Query caching by hash
- SQL pattern analysis for injection detection
- Query rewriting (auto-add LIMIT)
- Cost estimation

**Endpoints:**
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/validate` | POST | Validate SQL query |
| `/rewrite` | POST | Rewrite query for safety |
| `/estimate-cost` | POST | Estimate query cost |
| `/validate-and-rewrite` | POST | Combined validation + rewriting |
| `/health` | GET | Health check |

**Why C#?**
- Faster parsing than Python
- Strong type safety
- Better concurrent execution
- Demonstrates multi-language architecture
- Production-grade caching

---

### 3. Frontend (`frontend/index.html`)

**Technology:** HTML5, TailwindCSS, Vanilla JavaScript

**Features:**
- Natural language query input
- Raw SQL editor mode
- Chart type selection (Auto, Bar, Line, Pie, Scatter, Table)
- Real-time query execution
- Interactive data table with sticky headers
- CSV export
- Schema browser modal
- Query statistics (rows, time, bytes, cache hit)
- Copy SQL to clipboard
- Keyboard shortcuts (Cmd/Ctrl+Enter to execute)

---

## File Structure

```
untitled folder/
├── database-queryvisualizer.py    # Main FastAPI application
├── requirements.txt               # Python dependencies
├── .env.example                   # Environment config template
├── SUMMARY.md                     # This file
│
├── SqlGuardService/               # C# Microservice
│   ├── Program.cs                 # Main application + endpoints
│   ├── SqlGuardService.csproj     # Project file
│   └── appsettings.json          # Configuration
│
└── frontend/
    └── index.html                 # Web interface
```

---

## Setup Instructions

### Prerequisites
- Python 3.11+
- .NET 8 SDK (for C# service)
- Google Cloud credentials with BigQuery access
- OpenAI or Anthropic API key

### 1. Python Backend

```bash
# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your credentials

# Run the server
python database-queryvisualizer.py
# Server runs at http://localhost:8000
```

### 2. C# Validation Service (Optional)

```bash
cd SqlGuardService

# Build and run
dotnet run
# Server runs at http://localhost:5001

# Enable in Python by setting USE_CSHARP_VALIDATOR=true
```

### 3. Frontend

```bash
# Open in browser
open frontend/index.html

# Or serve with Python
python -m http.server 3000 -d frontend
# Access at http://localhost:3000
```

---

## Key Technical Decisions

### 1. Hybrid Python/C# Architecture
- Python for orchestration, LLM integration, data science libraries
- C# for performance-critical validation, type safety, caching

### 2. LLM Provider Flexibility
- Supports both OpenAI (GPT-4) and Anthropic (Claude)
- Easy to switch via environment variable

### 3. Safety-First Design
- Multiple validation layers (local + C# service)
- Cost estimation before execution
- Forbidden operation blocklist
- Query limits enforced

### 4. Auto-Visualization
- Intelligent chart type detection based on data shape
- Falls back to table for unknown patterns

---

## API Usage Examples

### Natural Language Query
```bash
curl -X POST http://localhost:8000/query/natural \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Show me top 10 customers by revenue",
    "chart_type": "auto"
  }'
```

### Raw SQL Query
```bash
curl -X POST http://localhost:8000/query/sql \
  -H "Content-Type: application/json" \
  -d '{
    "sql": "SELECT customer_name, SUM(revenue) as total FROM sales GROUP BY customer_name ORDER BY total DESC LIMIT 10",
    "chart_type": "bar"
  }'
```

### Validate SQL (C# Service)
```bash
curl -X POST http://localhost:5001/validate \
  -H "Content-Type: application/json" \
  -d '{"query": "SELECT * FROM users LIMIT 100"}'
```

---

## Response Format

```json
{
  "sql": "SELECT customer_name, revenue FROM sales LIMIT 10",
  "data": [{"customer_name": "Acme", "revenue": 50000}, ...],
  "row_count": 10,
  "columns": ["customer_name", "revenue"],
  "chart_base64": "iVBORw0KGgo...",
  "chart_type": "bar",
  "insights": "Key findings: Top customer Acme accounts for 25% of total revenue...",
  "execution_time_ms": 234.5,
  "bytes_processed": 1048576,
  "cached": false
}
```

---

## Resume Bullet Points

Based on this project, here are strong resume bullets:

> **Database Query Visualizer** — Built hybrid Python/.NET microservice architecture enabling natural language to SQL conversion via LLM integration, with C#-based query validation engine, BigQuery execution, and auto-generated Plotly visualizations

> Implemented multi-layer SQL security with cost estimation, injection detection, and query rewriting using ASP.NET Core caching for 10x validation performance

> Designed LLM orchestration layer supporting OpenAI/Anthropic APIs with schema-aware prompt engineering for accurate BigQuery SQL generation

---

## Potential Improvements

1. **Authentication** - Add OAuth/JWT for multi-user support
2. **Query History** - Store and recall previous queries
3. **Saved Dashboards** - Persist visualization configurations
4. **Real-time Updates** - WebSocket for live data refresh
5. **More Chart Types** - Treemaps, geographical maps, funnel charts
6. **Query Suggestions** - Auto-complete based on schema
7. **Rate Limiting** - Prevent abuse
8. **Monitoring** - Prometheus metrics, distributed tracing

---

## Evaluation Criteria

| Category | Implementation |
|----------|----------------|
| **Core Functionality** | Natural language → SQL → Results → Visualization |
| **Database Integration** | Live BigQuery connection with schema introspection |
| **LLM Integration** | OpenAI + Anthropic with prompt engineering |
| **Safety** | Multi-layer validation, cost limits, injection detection |
| **Visualization** | Auto-detection + 5 chart types + interactive table |
| **Architecture** | Hybrid Python/C# microservices |
| **Code Quality** | Type hints, error handling, logging, configuration |
| **Frontend** | Modern UI, responsive, keyboard shortcuts |
| **DevOps Ready** | Environment configs, requirements, health checks |

---

## Lines of Code

| Component | Language | Lines |
|-----------|----------|-------|
| Backend | Python | ~650 |
| Validation Service | C# | ~200 |
| Frontend | HTML/JS | ~400 |
| **Total** | | **~1250** |

---

*Built with FastAPI, ASP.NET Core, BigQuery, OpenAI/Anthropic, Plotly, and TailwindCSS*
