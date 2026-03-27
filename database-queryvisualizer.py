"""
Database Query Visualizer
=========================
A FastAPI application that connects to BigQuery, generates SQL from natural language
using an LLM, and provides data visualization.

Architecture:
- FastAPI (Python) - Main orchestration layer
- BigQuery - Data warehouse
- OpenAI/Anthropic - LLM for SQL generation
- Matplotlib/Plotly - Visualization
- C# Microservice - SQL validation & caching (optional)
"""

import os
import json
import re
import time
import sqlite3
import hashlib
import logging
from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from enum import Enum
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import plotly.express as px
import plotly.graph_objects as go
from io import BytesIO
import base64

try:
    from google.cloud import bigquery
    from google.oauth2 import service_account
    BIGQUERY_AVAILABLE = True
except ImportError:
    BIGQUERY_AVAILABLE = False
    logging.getLogger(__name__).warning(
        "google-cloud-bigquery not installed — running in SQLite-only mode. "
        "Install with: pip install google-cloud-bigquery google-auth"
    )

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ============================================================================
# Configuration
# ============================================================================

class Config:
    # Database backend: "sqlite" (free, offline) or "bigquery"
    DB_TYPE = os.getenv("DB_TYPE", "sqlite")
    DB_PATH = os.getenv("DB_PATH", "data/chinook.db")  # Default SQLite path

    # BigQuery settings (only needed when DB_TYPE=bigquery)
    BIGQUERY_PROJECT_ID = os.getenv("BIGQUERY_PROJECT_ID", "your-project-id")
    BIGQUERY_DATASET = os.getenv("BIGQUERY_DATASET", "your_dataset")
    BIGQUERY_CREDENTIALS_PATH = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "credentials.json")

    # LLM settings: "ollama" (free, offline), "openai", or "anthropic"
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4-turbo-preview")
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

    # C# Validation service (optional)
    SQL_VALIDATOR_URL = os.getenv("SQL_VALIDATOR_URL", "http://localhost:5001")
    USE_CSHARP_VALIDATOR = os.getenv("USE_CSHARP_VALIDATOR", "false").lower() == "true"

    # Query settings
    MAX_ROWS_RETURN = int(os.getenv("MAX_ROWS_RETURN", "10000"))
    QUERY_TIMEOUT_SECONDS = int(os.getenv("QUERY_TIMEOUT_SECONDS", "60"))
    MAX_BYTES_BILLED = int(os.getenv("MAX_BYTES_BILLED", "1073741824"))  # 1GB default


# Predefined SQLite educational datasets (all optional except the default Chinook demo)
SQLITE_DATASETS = {
    "chinook": {
        "label": "Music Store (Chinook demo)",
        "subject": "music",
        "path": Config.DB_PATH,
        "description": "Classic music store schema for teaching SQL joins, aggregates, and time series.",
    },
    "nba": {
        "label": "NBA Stats (educational)",
        "subject": "sports / NBA",
        "path": os.getenv("NBA_DB_PATH", "data/nba_educational.db"),
        "description": "Synthetic NBA teams, players, games, and box scores for exploring sports analytics.",
    },
    "nasa": {
        "label": "NASA Missions (educational)",
        "subject": "space / NASA",
        "path": os.getenv("NASA_DB_PATH", "data/nasa_educational.db"),
        "description": "Synthetic NASA missions, instruments, and observations for space science queries.",
    },
    "life_sciences": {
        "label": "Biology & Chemistry (educational)",
        "subject": "biology / chemistry",
        "path": os.getenv("LIFE_SCI_DB_PATH", "data/life_sciences_educational.db"),
        "description": "Genes, proteins, compounds, and experiments for biology/chemistry style analytics.",
    },
}


# ============================================================================
# Models
# ============================================================================

# ============================================================================
# Conversation Memory
# ============================================================================

@dataclass
class ConversationTurn:
    question: str
    sql: str
    columns: List[str]
    row_count: int


@dataclass
class ConversationSession:
    session_id: str
    turns: List[ConversationTurn] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    last_active: datetime = field(default_factory=datetime.now)


session_store: Dict[str, ConversationSession] = {}


def get_or_create_session(session_id: Optional[str]) -> ConversationSession:
    sid = session_id or str(uuid4())
    if sid not in session_store:
        session_store[sid] = ConversationSession(session_id=sid)
    session = session_store[sid]
    session.last_active = datetime.now()
    return session


class ChartType(str, Enum):
    BAR = "bar"
    LINE = "line"
    PIE = "pie"
    SCATTER = "scatter"
    HISTOGRAM = "histogram"
    HEATMAP = "heatmap"
    TABLE = "table"
    AUTO = "auto"


class QueryRequest(BaseModel):
    question: str = Field(..., description="Natural language question about the data")
    chart_type: ChartType = Field(default=ChartType.AUTO, description="Type of visualization")
    dataset: Optional[str] = Field(default=None, description="Specific dataset to query")
    session_id: Optional[str] = Field(default=None, description="Session ID for conversation memory")


class SQLRequest(BaseModel):
    sql: str = Field(..., description="Raw SQL query to execute")
    chart_type: ChartType = Field(default=ChartType.AUTO)
    dataset: Optional[str] = Field(default=None, description="Dataset / database to use")


class QueryResponse(BaseModel):
    sql: str
    data: List[Dict[str, Any]]
    row_count: int
    columns: List[str]
    chart_base64: Optional[str] = None
    chart_type: str
    insights: Optional[str] = None
    execution_time_ms: float
    bytes_processed: int
    cached: bool = False
    session_id: Optional[str] = None


class SchemaInfo(BaseModel):
    tables: List[Dict[str, Any]]


class DatasetInfo(BaseModel):
    id: str
    label: str
    engine: str
    subject: str
    description: Optional[str] = None
    available: bool = True


class ValidationResult(BaseModel):
    valid: bool
    message: str
    risk_score: float = 0.0
    estimated_cost_usd: float = 0.0


# ============================================================================
# BigQuery Client
# ============================================================================

class BigQueryClient:
    def __init__(self):
        self._client = None

    @property
    def client(self) -> bigquery.Client:
        if self._client is None:
            if os.path.exists(Config.BIGQUERY_CREDENTIALS_PATH):
                credentials = service_account.Credentials.from_service_account_file(
                    Config.BIGQUERY_CREDENTIALS_PATH
                )
                self._client = bigquery.Client(
                    credentials=credentials,
                    project=Config.BIGQUERY_PROJECT_ID
                )
            else:
                # Use default credentials (for local dev with gcloud auth)
                self._client = bigquery.Client(project=Config.BIGQUERY_PROJECT_ID)
        return self._client

    def get_schema(self, dataset: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get schema information for all tables in the dataset."""
        dataset_id = dataset or Config.BIGQUERY_DATASET
        tables = []

        try:
            dataset_ref = self.client.dataset(dataset_id)
            for table in self.client.list_tables(dataset_ref):
                table_ref = dataset_ref.table(table.table_id)
                table_obj = self.client.get_table(table_ref)

                columns = [
                    {
                        "name": field.name,
                        "type": field.field_type,
                        "mode": field.mode,
                        "description": field.description or ""
                    }
                    for field in table_obj.schema
                ]

                tables.append({
                    "table_name": table.table_id,
                    "full_name": f"{dataset_id}.{table.table_id}",
                    "columns": columns,
                    "row_count": table_obj.num_rows,
                    "size_bytes": table_obj.num_bytes
                })
        except Exception as e:
            logger.error(f"Error fetching schema: {e}")

        return tables

    def execute_query(self, sql: str, dataset: Optional[str] = None) -> tuple[pd.DataFrame, Dict[str, Any]]:
        """Execute a SQL query and return results as DataFrame with metadata."""
        job_config = bigquery.QueryJobConfig(
            maximum_bytes_billed=Config.MAX_BYTES_BILLED,
            use_query_cache=True
        )

        start_time = datetime.now()
        query_job = self.client.query(sql, job_config=job_config)
        results = query_job.result(timeout=Config.QUERY_TIMEOUT_SECONDS)

        df = results.to_dataframe()

        # Limit rows returned
        if len(df) > Config.MAX_ROWS_RETURN:
            df = df.head(Config.MAX_ROWS_RETURN)

        execution_time = (datetime.now() - start_time).total_seconds() * 1000

        metadata = {
            "execution_time_ms": execution_time,
            "bytes_processed": query_job.total_bytes_processed or 0,
            "bytes_billed": query_job.total_bytes_billed or 0,
            "cache_hit": query_job.cache_hit or False,
            "slot_millis": query_job.slot_millis or 0
        }

        return df, metadata

    def estimate_query_cost(self, sql: str) -> Dict[str, Any]:
        """Estimate query cost using dry run."""
        job_config = bigquery.QueryJobConfig(dry_run=True, use_query_cache=False)

        try:
            query_job = self.client.query(sql, job_config=job_config)
            bytes_processed = query_job.total_bytes_processed

            # BigQuery pricing: $5 per TB processed
            cost_usd = (bytes_processed / (1024**4)) * 5.0

            return {
                "bytes_processed": bytes_processed,
                "estimated_cost_usd": cost_usd,
                "valid": True
            }
        except Exception as e:
            return {
                "bytes_processed": 0,
                "estimated_cost_usd": 0,
                "valid": False,
                "error": str(e)
            }


class SQLiteClient:
    """SQLite backend — free, offline, zero config."""

    def __init__(self, db_path: str, dataset_paths: Optional[Dict[str, str]] = None):
        """
        db_path: default SQLite database (Chinook demo).
        dataset_paths: optional mapping from dataset id -> SQLite file path
                       used when the client is called with a specific dataset.
        """
        self.default_db_path = db_path
        self.dataset_paths = dataset_paths or {}

        if not os.path.exists(db_path):
            raise FileNotFoundError(
                f"SQLite database not found at '{db_path}'. "
                f"Run: python create_sample_db.py"
            )

    def _resolve_path(self, dataset: Optional[str]) -> str:
        """Resolve which SQLite file to use for a given dataset id."""
        if dataset:
            path = self.dataset_paths.get(dataset)
            if not path:
                raise FileNotFoundError(
                    f"Unknown SQLite dataset '{dataset}'. "
                    f"Known datasets: {', '.join(sorted(self.dataset_paths.keys()) or ['chinook'])}"
                )
            if not os.path.exists(path):
                raise FileNotFoundError(
                    f"SQLite dataset '{dataset}' not found at '{path}'. "
                    f"Run: python create_public_dbs.py to generate educational databases."
                )
            return path
        return self.default_db_path

    def get_schema(self, dataset: Optional[str] = None) -> List[Dict[str, Any]]:
        db_path = self._resolve_path(dataset)
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = []
        for (table_name,) in c.fetchall():
            c.execute(f"PRAGMA table_info({table_name})")
            columns = [
                {"name": row[1], "type": row[2], "mode": "NULLABLE", "description": ""}
                for row in c.fetchall()
            ]
            try:
                c.execute(f"SELECT COUNT(*) FROM {table_name}")
                row_count = c.fetchone()[0]
            except Exception:
                row_count = 0
            tables.append({
                "table_name": table_name,
                "full_name": table_name,
                "columns": columns,
                "row_count": row_count,
                "size_bytes": 0,
            })
        conn.close()
        return tables

    def execute_query(self, sql: str, dataset: Optional[str] = None) -> tuple:
        t0 = time.time()
        db_path = self._resolve_path(dataset)
        conn = sqlite3.connect(db_path)
        try:
            df = pd.read_sql_query(sql, conn)
        finally:
            conn.close()
        elapsed_ms = (time.time() - t0) * 1000
        if len(df) > Config.MAX_ROWS_RETURN:
            df = df.head(Config.MAX_ROWS_RETURN)
        metadata = {
            "execution_time_ms": elapsed_ms,
            "bytes_processed": 0,
            "bytes_billed": 0,
            "cache_hit": False,
            "slot_millis": 0,
        }
        return df, metadata

    def estimate_query_cost(self, sql: str) -> Dict[str, Any]:
        return {"bytes_processed": 0, "estimated_cost_usd": 0.0, "valid": True}


# Initialise the correct DB client based on config
if Config.DB_TYPE == "sqlite":
    db_client = SQLiteClient(
        Config.DB_PATH,
        dataset_paths={k: v["path"] for k, v in SQLITE_DATASETS.items()},
    )
elif BIGQUERY_AVAILABLE:
    db_client = BigQueryClient()
else:
    raise RuntimeError(
        "DB_TYPE=bigquery but google-cloud-bigquery is not installed. "
        "Run: pip install google-cloud-bigquery  OR set DB_TYPE=sqlite"
    )

# Keep bq_client as an alias so existing internal references still work
bq_client = db_client


# ============================================================================
# SQL Validator (Local + Optional C# Service)
# ============================================================================

class SQLValidator:
    FORBIDDEN_KEYWORDS = ["DELETE", "UPDATE", "INSERT", "DROP", "TRUNCATE", "ALTER", "CREATE", "GRANT", "REVOKE"]

    @staticmethod
    def validate_local(sql: str) -> ValidationResult:
        """Local SQL validation for safety.

        Uses sqlglot AST parsing when available (preferred), falls back to regex.
        For BigQuery mode, additionally checks for LIMIT clauses and estimates cost.
        """
        # AST-based safety check (catches forbidden statements via parse tree)
        ast_result = SQLValidator.validate_with_ast(sql)
        if not ast_result.valid:
            return ast_result

        if Config.DB_TYPE == "sqlite":
            return ast_result

        # BigQuery: require LIMIT or aggregation, then cost check
        sql_upper = sql.upper().strip()
        has_limit = "LIMIT" in sql_upper
        has_aggregation = any(agg in sql_upper for agg in ["COUNT(", "SUM(", "AVG(", "MAX(", "MIN(", "GROUP BY"])

        if not has_limit and not has_aggregation:
            return ValidationResult(
                valid=False,
                message="Query must include LIMIT clause or aggregation function",
                risk_score=0.7
            )

        cost_info = db_client.estimate_query_cost(sql)
        if not cost_info["valid"]:
            return ValidationResult(
                valid=False,
                message=f"Invalid SQL: {cost_info.get('error', 'Unknown error')}",
                risk_score=0.5
            )

        estimated_cost = cost_info["estimated_cost_usd"]
        if estimated_cost > 1.0:
            return ValidationResult(
                valid=False,
                message=f"Query cost too high: ${estimated_cost:.4f}. Please add more filters.",
                risk_score=0.8,
                estimated_cost_usd=estimated_cost
            )

        return ValidationResult(
            valid=True,
            message="Query validated successfully",
            risk_score=0.0,
            estimated_cost_usd=estimated_cost
        )

    @staticmethod
    def validate_with_ast(sql: str) -> ValidationResult:
        """AST-based SQL validation using sqlglot (preferred over regex).

        sqlglot parses the SQL into a proper abstract syntax tree and walks
        statement types/nodes, making it immune to obfuscation tricks like
        comment injection or case variations that defeat regex approaches.

        Reference: https://github.com/tobymao/sqlglot

        Falls back to regex validation if sqlglot is not installed.
        """
        try:
            import sqlglot
            import sqlglot.expressions as exp

            try:
                parsed = sqlglot.parse_one(sql)
            except Exception as parse_err:
                return ValidationResult(
                    valid=False,
                    message=f"SQL parse error: {parse_err}",
                    risk_score=0.8,
                )

            # Only SELECT statements are permitted
            if not isinstance(parsed, exp.Select):
                stmt_type = type(parsed).__name__
                return ValidationResult(
                    valid=False,
                    message=f"Only SELECT statements are allowed (got {stmt_type}).",
                    risk_score=0.95,
                )

            # Walk the AST and reject any mutating or DDL subexpressions
            _FORBIDDEN_NODE_TYPES = (
                exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create,
                exp.Truncate, exp.AlterTable, exp.Grant, exp.Revoke,
            )
            for node in parsed.walk():
                if isinstance(node, _FORBIDDEN_NODE_TYPES):
                    return ValidationResult(
                        valid=False,
                        message=f"Forbidden SQL operation detected: {type(node).__name__}.",
                        risk_score=1.0,
                    )

            return ValidationResult(valid=True, message="Query validated (AST)", risk_score=0.0)

        except ImportError:
            # sqlglot not installed — fall back to regex
            logger.debug("sqlglot not available; using regex SQL validation")
            return SQLValidator._validate_regex(sql)

    @staticmethod
    def _validate_regex(sql: str) -> ValidationResult:
        """Regex-based SQL validation fallback (used when sqlglot is unavailable)."""
        sql_upper = sql.upper().strip()
        for keyword in SQLValidator.FORBIDDEN_KEYWORDS:
            if re.search(r'\b' + keyword + r'\b', sql_upper):
                return ValidationResult(
                    valid=False,
                    message=f"Forbidden SQL operation: {keyword}",
                    risk_score=1.0,
                )
        if not sql_upper.startswith("SELECT"):
            return ValidationResult(
                valid=False,
                message="Only SELECT queries are allowed.",
                risk_score=0.9,
            )
        return ValidationResult(valid=True, message="Query validated", risk_score=0.0)

    @staticmethod
    async def validate_with_csharp(sql: str) -> ValidationResult:
        """Validate SQL using C# microservice."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{Config.SQL_VALIDATOR_URL}/validate",
                    json={"query": sql},
                    timeout=5.0
                )

                if response.status_code == 200:
                    data = response.json()
                    return ValidationResult(
                        valid=data.get("valid", False),
                        message=data.get("message", "Validated by C# service"),
                        risk_score=data.get("riskScore", 0.0),
                        estimated_cost_usd=data.get("estimatedCost", 0.0)
                    )
                else:
                    error_data = response.json()
                    return ValidationResult(
                        valid=False,
                        message=error_data.get("message", "Validation failed"),
                        risk_score=0.5
                    )
        except Exception as e:
            logger.warning(f"C# validator unavailable, falling back to local: {e}")
            return SQLValidator.validate_local(sql)

    @staticmethod
    async def validate(sql: str) -> ValidationResult:
        """Validate SQL using configured validator."""
        if Config.USE_CSHARP_VALIDATOR:
            return await SQLValidator.validate_with_csharp(sql)
        return SQLValidator.validate_local(sql)


# ============================================================================
# LLM SQL Generator
# ============================================================================

class LLMSQLGenerator:
    def __init__(self):
        # Cache schema per dataset id to support dataset switching
        self.schema_cache: Dict[Optional[str], List[Dict[str, Any]]] = {}

    def _get_schema_context(self, dataset: Optional[str] = None) -> str:
        """Get schema information formatted for LLM context."""
        cache_key = dataset or "__default__"
        if cache_key not in self.schema_cache:
            self.schema_cache[cache_key] = bq_client.get_schema(dataset)

        tables = self.schema_cache[cache_key]

        schema_text = "Database Schema:\n\n"
        for table in tables:
            schema_text += f"Table: {table['full_name']}\n"
            schema_text += f"  Rows: {table.get('row_count', 'Unknown')}\n"
            schema_text += "  Columns:\n"
            for col in table['columns']:
                schema_text += f"    - {col['name']} ({col['type']})"
                if col['description']:
                    schema_text += f" - {col['description']}"
                schema_text += "\n"
            schema_text += "\n"

        return schema_text

    def _build_prompt(self, question: str, history: List[ConversationTurn] = None, dataset: Optional[str] = None) -> str:
        """Build the prompt for SQL generation."""
        schema_context = self._get_schema_context(dataset)

        history_section = ""
        if history:
            history_section = "\n## Conversation History\nUse this to understand follow-up questions (e.g. 'now only 2023', 'same but Q2', 'add a filter'):\n\n"
            for i, turn in enumerate(history[-4:], 1):
                history_section += f"Turn {i}:\n"
                history_section += f"  User: {turn.question}\n"
                history_section += f"  SQL: {turn.sql}\n"
                if turn.columns:
                    history_section += f"  Columns: {', '.join(turn.columns)}\n"
                history_section += "\n"

        if Config.DB_TYPE == "sqlite":
            db_label = "SQLite"
            table_rule = "Use plain table names (no dataset prefix). Use SQLite syntax (strftime, etc.)."
        else:
            db_label = "BigQuery"
            table_rule = "Use fully qualified table names (dataset.table). Use BigQuery SQL syntax."

        prompt = f"""You are a SQL expert. Generate a {db_label} SQL query based on the user's question.

{schema_context}{history_section}Rules:
1. {table_rule}
2. Always include a LIMIT clause (max 10000) unless the query uses GROUP BY aggregation
3. Only use SELECT statements — no INSERT, UPDATE, DELETE, or DROP
4. If the question is a follow-up, build on the most recent SQL in the history
5. Use meaningful column aliases
6. Return ONLY the SQL query, no explanations or markdown

User Question: {question}"""

        return prompt

    async def generate_sql_openai(self, question: str, history: List[ConversationTurn] = None, dataset: Optional[str] = None) -> str:
        """Generate SQL using OpenAI API."""
        prompt = self._build_prompt(question, history, dataset)

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{Config.OPENAI_BASE_URL}/chat/completions",
                headers={
                    "Authorization": f"Bearer {Config.OPENAI_API_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": Config.OPENAI_MODEL,
                    "messages": [
                        {"role": "system", "content": "You are a SQL expert. Return only SQL queries, no explanations."},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.1,
                    "max_tokens": 1000
                },
                timeout=30.0
            )

            if response.status_code != 200:
                raise HTTPException(status_code=500, detail=f"OpenAI API error: {response.text}")

            data = response.json()
            sql = data["choices"][0]["message"]["content"].strip()

            # Clean up markdown formatting if present
            if sql.startswith("```sql"):
                sql = sql[6:]
            if sql.startswith("```"):
                sql = sql[3:]
            if sql.endswith("```"):
                sql = sql[:-3]

            return sql.strip()

    async def generate_sql_anthropic(self, question: str, history: List[ConversationTurn] = None, dataset: Optional[str] = None) -> str:
        """Generate SQL using Anthropic API."""
        prompt = self._build_prompt(question, history, dataset)

        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": Config.ANTHROPIC_API_KEY,
                    "Content-Type": "application/json",
                    "anthropic-version": "2023-06-01"
                },
                json={
                    "model": "claude-3-5-sonnet-20241022",
                    "max_tokens": 1000,
                    "messages": [
                        {"role": "user", "content": prompt}
                    ]
                },
                timeout=30.0
            )

            if response.status_code != 200:
                raise HTTPException(status_code=500, detail=f"Anthropic API error: {response.text}")

            data = response.json()
            sql = data["content"][0]["text"].strip()

            # Clean up markdown formatting if present
            if sql.startswith("```sql"):
                sql = sql[6:]
            if sql.startswith("```"):
                sql = sql[3:]
            if sql.endswith("```"):
                sql = sql[:-3]

            return sql.strip()

    async def generate_sql_ollama(self, question: str, history: List[ConversationTurn] = None, dataset: Optional[str] = None) -> str:
        """Generate SQL using a local Ollama model (free, offline)."""
        prompt = self._build_prompt(question, history, dataset)

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{Config.OLLAMA_URL}/v1/chat/completions",
                json={
                    "model": Config.OLLAMA_MODEL,
                    "messages": [
                        {"role": "system", "content": "You are a SQL expert. Return only the SQL query, no explanations, no markdown."},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.1,
                    "stream": False,
                },
                timeout=60.0,
            )

        if response.status_code != 200:
            raise HTTPException(status_code=500, detail=f"Ollama error: {response.text}")

        sql = response.json()["choices"][0]["message"]["content"].strip()
        # Strip markdown fences if model adds them
        sql = re.sub(r'^```(?:sql)?\s*', '', sql, flags=re.IGNORECASE)
        sql = re.sub(r'\s*```$', '', sql)
        return sql.strip()

    async def generate_sql(self, question: str, history: List[ConversationTurn] = None, dataset: Optional[str] = None) -> str:
        """Generate SQL using configured LLM provider."""
        if Config.LLM_PROVIDER == "anthropic":
            return await self.generate_sql_anthropic(question, history, dataset)
        if Config.LLM_PROVIDER == "ollama":
            return await self.generate_sql_ollama(question, history, dataset)
        return await self.generate_sql_openai(question, history, dataset)

    async def generate_insights(self, df: pd.DataFrame, question: str, sql: str) -> str:
        """Generate insights about the query results."""
        # Create a summary of the data
        summary = f"""
Query: {sql}
Question: {question}
Rows returned: {len(df)}
Columns: {', '.join(df.columns.tolist())}

Data Summary:
"""
        for col in df.columns:
            if pd.api.types.is_numeric_dtype(df[col]):
                summary += f"  {col}: min={df[col].min()}, max={df[col].max()}, mean={df[col].mean():.2f}\n"
            else:
                unique_count = df[col].nunique()
                summary += f"  {col}: {unique_count} unique values\n"

        prompt = f"""Analyze this query result and provide 2-3 brief insights:

{summary}

Sample data (first 5 rows):
{df.head().to_string()}

Provide concise, actionable insights about the data."""

        try:
            if Config.LLM_PROVIDER == "anthropic":
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        "https://api.anthropic.com/v1/messages",
                        headers={
                            "x-api-key": Config.ANTHROPIC_API_KEY,
                            "Content-Type": "application/json",
                            "anthropic-version": "2023-06-01"
                        },
                        json={
                            "model": "claude-3-5-sonnet-20241022",
                            "max_tokens": 500,
                            "messages": [{"role": "user", "content": prompt}]
                        },
                        timeout=30.0
                    )
                    if response.status_code == 200:
                        return response.json()["content"][0]["text"]
            elif Config.LLM_PROVIDER == "ollama":
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        f"{Config.OLLAMA_URL}/v1/chat/completions",
                        json={
                            "model": Config.OLLAMA_MODEL,
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 0.3,
                            "stream": False,
                        },
                        timeout=60.0,
                    )
                    if response.status_code == 200:
                        return response.json()["choices"][0]["message"]["content"]
            else:
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        f"{Config.OPENAI_BASE_URL}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {Config.OPENAI_API_KEY}",
                            "Content-Type": "application/json"
                        },
                        json={
                            "model": Config.OPENAI_MODEL,
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 0.3,
                            "max_tokens": 500
                        },
                        timeout=30.0
                    )
                    if response.status_code == 200:
                        return response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            logger.error(f"Error generating insights: {e}")

        return None


sql_generator = LLMSQLGenerator()


# ============================================================================
# Visualization Engine
# ============================================================================

class VisualizationEngine:
    @staticmethod
    def detect_chart_type(df: pd.DataFrame) -> ChartType:
        """Auto-detect the best chart type based on data characteristics."""
        if len(df) == 0:
            return ChartType.TABLE

        num_cols = df.select_dtypes(include=['number']).columns.tolist()
        cat_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
        date_cols = df.select_dtypes(include=['datetime64']).columns.tolist()

        # Time series data
        if date_cols and num_cols:
            return ChartType.LINE

        # Single numeric column with categories
        if len(cat_cols) == 1 and len(num_cols) == 1:
            if df[cat_cols[0]].nunique() <= 10:
                return ChartType.BAR
            else:
                return ChartType.TABLE

        # Two numeric columns
        if len(num_cols) >= 2 and len(cat_cols) == 0:
            return ChartType.SCATTER

        # Proportional data
        if len(num_cols) == 1 and len(cat_cols) == 1:
            if df[cat_cols[0]].nunique() <= 8:
                return ChartType.PIE

        # Default to bar chart for categorical + numeric
        if cat_cols and num_cols:
            return ChartType.BAR

        return ChartType.TABLE

    @staticmethod
    def create_chart(df: pd.DataFrame, chart_type: ChartType) -> tuple[str, str]:
        """Create a chart and return as base64 encoded image."""
        if len(df) == 0:
            return None, "table"

        if chart_type == ChartType.AUTO:
            chart_type = VisualizationEngine.detect_chart_type(df)

        if chart_type == ChartType.TABLE:
            return None, "table"

        num_cols = df.select_dtypes(include=['number']).columns.tolist()
        cat_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
        date_cols = df.select_dtypes(include=['datetime64']).columns.tolist()

        fig = None

        try:
            if chart_type == ChartType.BAR:
                x_col = cat_cols[0] if cat_cols else df.columns[0]
                y_col = num_cols[0] if num_cols else df.columns[1]
                fig = px.bar(df.head(20), x=x_col, y=y_col, title=f"{y_col} by {x_col}")

            elif chart_type == ChartType.LINE:
                x_col = date_cols[0] if date_cols else (cat_cols[0] if cat_cols else df.columns[0])
                y_col = num_cols[0] if num_cols else df.columns[1]
                fig = px.line(df, x=x_col, y=y_col, title=f"{y_col} over {x_col}")

            elif chart_type == ChartType.PIE:
                names_col = cat_cols[0] if cat_cols else df.columns[0]
                values_col = num_cols[0] if num_cols else df.columns[1]
                fig = px.pie(df.head(10), names=names_col, values=values_col, title=f"Distribution of {values_col}")

            elif chart_type == ChartType.SCATTER:
                x_col = num_cols[0]
                y_col = num_cols[1] if len(num_cols) > 1 else num_cols[0]
                color_col = cat_cols[0] if cat_cols else None
                fig = px.scatter(df, x=x_col, y=y_col, color=color_col, title=f"{y_col} vs {x_col}")

            elif chart_type == ChartType.HISTOGRAM:
                col = num_cols[0] if num_cols else df.columns[0]
                fig = px.histogram(df, x=col, title=f"Distribution of {col}")

            elif chart_type == ChartType.HEATMAP:
                numeric_df = df.select_dtypes(include=['number'])
                if len(numeric_df.columns) >= 2:
                    corr = numeric_df.corr()
                    fig = px.imshow(corr, title="Correlation Heatmap", text_auto=True)

            if fig:
                # Style the chart
                fig.update_layout(
                    template="plotly_white",
                    font=dict(family="Inter, sans-serif"),
                    margin=dict(l=50, r=50, t=50, b=50)
                )

                # Convert to base64
                img_bytes = fig.to_image(format="png", width=800, height=500)
                img_base64 = base64.b64encode(img_bytes).decode('utf-8')

                return img_base64, chart_type.value

        except Exception as e:
            logger.error(f"Error creating chart: {e}")

        return None, "table"


# ============================================================================
# FastAPI Application
# ============================================================================

app = FastAPI(
    title="Database Query Visualizer",
    description="Natural language to SQL with BigQuery and visualization",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


@app.get("/datasets", response_model=List[DatasetInfo])
async def list_datasets():
    """
    List available datasets / databases the user can toggle between.

    For SQLite, this exposes the educational demo databases like NBA, NASA,
    and Biology/Chemistry. For BigQuery, this currently returns the single
    configured dataset.
    """
    datasets: List[DatasetInfo] = []

    if Config.DB_TYPE == "sqlite":
        for ds_id, info in SQLITE_DATASETS.items():
            path = info["path"]
            available = os.path.exists(path)
            datasets.append(
                DatasetInfo(
                    id=ds_id,
                    label=info["label"],
                    engine="sqlite",
                    subject=info["subject"],
                    description=info.get("description", ""),
                    available=available,
                )
            )
    else:
        # BigQuery mode: expose the configured dataset as a single option
        label = f"{Config.BIGQUERY_PROJECT_ID}.{Config.BIGQUERY_DATASET}"
        datasets.append(
            DatasetInfo(
                id=Config.BIGQUERY_DATASET,
                label=f"BigQuery: {label}",
                engine="bigquery",
                subject="analytics",
                description="Configured BigQuery dataset (update env vars to change).",
                available=True,
            )
        )

    return datasets


@app.get("/schema", response_model=SchemaInfo)
async def get_schema(dataset: Optional[str] = None):
    """Get database schema information."""
    try:
        tables = bq_client.get_schema(dataset)
        return SchemaInfo(tables=tables)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/query/natural", response_model=QueryResponse)
async def query_natural_language(request: QueryRequest):
    """
    Query the database using natural language.

    The LLM will generate SQL from your question, validate it,
    execute it, and return results with visualization.
    """
    # Get or create session for memory
    session = get_or_create_session(request.session_id)

    try:
        # Generate SQL from natural language, passing conversation history
        sql = await sql_generator.generate_sql(request.question, session.turns, request.dataset)
        logger.info(f"Generated SQL: {sql}")

        # Validate SQL
        validation = await SQLValidator.validate(sql)
        if not validation.valid:
            raise HTTPException(status_code=400, detail=validation.message)

        # Execute query (respect dataset choice where supported)
        df, metadata = bq_client.execute_query(sql, request.dataset)

        # Generate visualization
        chart_base64, actual_chart_type = VisualizationEngine.create_chart(df, request.chart_type)

        # Generate insights (async, non-blocking)
        insights = await sql_generator.generate_insights(df, request.question, sql)

        # Save turn to session memory
        session.turns.append(ConversationTurn(
            question=request.question,
            sql=sql,
            columns=df.columns.tolist(),
            row_count=len(df),
        ))

        # Convert DataFrame to dict
        data = df.to_dict(orient='records')

        # Handle datetime serialization
        for row in data:
            for key, value in row.items():
                if isinstance(value, (pd.Timestamp, datetime)):
                    row[key] = value.isoformat()

        return QueryResponse(
            sql=sql,
            data=data,
            row_count=len(df),
            columns=df.columns.tolist(),
            chart_base64=chart_base64,
            chart_type=actual_chart_type,
            insights=insights,
            execution_time_ms=metadata["execution_time_ms"],
            bytes_processed=metadata["bytes_processed"],
            cached=metadata["cache_hit"],
            session_id=session.session_id,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Query error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/query/sql", response_model=QueryResponse)
async def query_raw_sql(request: SQLRequest):
    """
    Execute a raw SQL query.

    The SQL will be validated for safety before execution.
    """
    try:
        # Validate SQL
        validation = await SQLValidator.validate(request.sql)
        if not validation.valid:
            raise HTTPException(status_code=400, detail=validation.message)

        # Execute query (respect dataset choice where supported)
        df, metadata = bq_client.execute_query(request.sql, request.dataset)

        # Generate visualization
        chart_base64, actual_chart_type = VisualizationEngine.create_chart(df, request.chart_type)

        # Convert DataFrame to dict
        data = df.to_dict(orient='records')

        # Handle datetime serialization
        for row in data:
            for key, value in row.items():
                if isinstance(value, (pd.Timestamp, datetime)):
                    row[key] = value.isoformat()

        return QueryResponse(
            sql=request.sql,
            data=data,
            row_count=len(df),
            columns=df.columns.tolist(),
            chart_base64=chart_base64,
            chart_type=actual_chart_type,
            insights=None,
            execution_time_ms=metadata["execution_time_ms"],
            bytes_processed=metadata["bytes_processed"],
            cached=metadata["cache_hit"]
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Query error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/sessions")
async def list_sessions():
    """List all active conversation sessions."""
    return {
        "sessions": [
            {
                "session_id": s.session_id,
                "turn_count": len(s.turns),
                "first_question": s.turns[0].question if s.turns else None,
                "created_at": s.created_at.isoformat(),
                "last_active": s.last_active.isoformat(),
            }
            for s in sorted(session_store.values(), key=lambda x: x.last_active, reverse=True)
        ]
    }


@app.get("/session/{session_id}")
async def get_session(session_id: str):
    """Get a specific session's conversation history."""
    if session_id not in session_store:
        raise HTTPException(status_code=404, detail="Session not found")
    s = session_store[session_id]
    return {
        "session_id": s.session_id,
        "turns": [{"question": t.question, "sql": t.sql, "row_count": t.row_count} for t in s.turns],
        "created_at": s.created_at.isoformat(),
        "last_active": s.last_active.isoformat(),
    }


@app.delete("/session/{session_id}")
async def delete_session(session_id: str):
    """Delete a session and its conversation history."""
    session_store.pop(session_id, None)
    return {"deleted": True}


@app.post("/validate")
async def validate_sql(request: SQLRequest):
    """Validate SQL query for safety and cost."""
    result = await SQLValidator.validate(request.sql)
    return result


@app.get("/estimate-cost")
async def estimate_cost(sql: str):
    """Estimate the cost of a query before execution."""
    result = bq_client.estimate_query_cost(sql)
    return result


# ============================================================================
# Main Entry Point
# ============================================================================

if __name__ == "__main__":
    import uvicorn

    print("""
    ╔══════════════════════════════════════════════════════════════╗
    ║          Database Query Visualizer - Backend API             ║
    ╠══════════════════════════════════════════════════════════════╣
    ║  Endpoints:                                                  ║
    ║    POST /query/natural  - Natural language queries           ║
    ║    POST /query/sql      - Raw SQL queries                    ║
    ║    GET  /schema         - Database schema                    ║
    ║    POST /validate       - Validate SQL                       ║
    ║    GET  /estimate-cost  - Query cost estimation              ║
    ║    GET  /health         - Health check                       ║
    ║                                                              ║
    ║  Documentation: http://localhost:8000/docs                   ║
    ╚══════════════════════════════════════════════════════════════╝
    """)

    uvicorn.run(app, host="0.0.0.0", port=8000)
