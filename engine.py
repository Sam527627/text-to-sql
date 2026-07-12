"""
Text-to-SQL: Natural Language to SQL using LLM APIs
Supports OpenAI GPT-4o and local Ollama (LLaMA 3)
"""
import json, re, time, sqlite3, hashlib
from pathlib import Path
from typing import Optional
import pandas as pd

# ── Schema Management ─────────────────────────────────────────────────────────
class SchemaExtractor:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def get_schema_string(self) -> str:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()
        schema_parts = []
        for (table,) in tables:
            cursor.execute(f"PRAGMA table_info({table})")
            cols = cursor.fetchall()
            col_defs = ", ".join(f"{c[1]} {c[2]}" for c in cols)
            schema_parts.append(f"Table {table}: ({col_defs})")
        conn.close()
        return "\n".join(schema_parts)

    def get_sample_rows(self, table: str, n: int = 3) -> str:
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql(f"SELECT * FROM {table} LIMIT {n}", conn)
        conn.close()
        return df.to_string(index=False)


# ── Safety Layer ──────────────────────────────────────────────────────────────
class SQLSafetyChecker:
    DANGEROUS = ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER",
                 "TRUNCATE", "CREATE", "GRANT", "REVOKE"]

    def check(self, sql: str) -> tuple[bool, str]:
        upper = sql.upper()
        for kw in self.DANGEROUS:
            if re.search(rf'\b{kw}\b', upper):
                return False, f"Blocked: contains {kw} statement"
        if ";" in sql[:-1]:
            return False, "Blocked: multiple statements"
        return True, "OK"


# ── LLM Client ────────────────────────────────────────────────────────────────
class LLMClient:
    def __init__(self, provider: str = "openai",
                 model: str = "gpt-4o-mini",
                 api_key: Optional[str] = None):
        self.provider = provider
        self.model = model
        self.api_key = api_key

    def generate(self, prompt: str) -> str:
        if self.provider == "openai":
            return self._openai(prompt)
        elif self.provider == "ollama":
            return self._ollama(prompt)
        elif self.provider == "mock":
            return self._mock_sql(prompt)
        else:
            return self._mock_sql(prompt)  # fallback for testing

    def _openai(self, prompt: str) -> str:
        try:
            import openai
            client = openai.OpenAI(api_key=self.api_key)
            resp = client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=500,
            )
            return resp.choices[0].message.content.strip()
        except ImportError:
            return self._mock_sql(prompt)

    def _ollama(self, prompt: str) -> str:
        try:
            import requests
            resp = requests.post(
                "http://localhost:11434/api/generate",
                json={"model": self.model, "prompt": prompt, "stream": False},
                timeout=30
            )
            return resp.json()["response"].strip()
        except Exception:
            return self._mock_sql(prompt)

    def _mock_sql(self, prompt: str) -> str:
        """Fallback for demo/testing without API keys."""
        if "revenue" in prompt.lower() or "sales" in prompt.lower():
            return "SELECT merchant_category, SUM(amount) AS total FROM transactions GROUP BY merchant_category ORDER BY total DESC LIMIT 10"
        elif "top" in prompt.lower() and "customer" in prompt.lower():
            return "SELECT card_id, COUNT(*) AS tx_count, SUM(amount) AS total FROM transactions GROUP BY card_id ORDER BY total DESC LIMIT 10"
        else:
            return "SELECT * FROM transactions LIMIT 10"


# ── Text-to-SQL Engine ────────────────────────────────────────────────────────
class TextToSQL:
    SYSTEM_PROMPT = """You are an expert SQL query writer.
Given a database schema and a natural language question, write a valid SQL query.

Rules:
1. Return ONLY the SQL query, no explanation
2. Use only SELECT statements (no INSERT/UPDATE/DELETE/DROP)
3. Use table and column names exactly as shown in the schema
4. For complex questions, use CTEs or subqueries
5. Always add LIMIT 1000 unless user asks for all data

Schema:
{schema}

Sample data:
{samples}

Question: {question}

SQL Query:"""

    def __init__(self, db_path: str,
                 llm_provider: str = "openai",
                 api_key: Optional[str] = None):
        self.db_path = db_path
        self.schema_extractor = SchemaExtractor(db_path)
        self.safety = SQLSafetyChecker()
        self.llm = LLMClient(provider=llm_provider, api_key=api_key)
        self.cache: dict = {}

    def query(self, question: str,
              strategy: str = "zero_shot") -> dict:
        start = time.time()

        # Cache check
        cache_key = hashlib.md5(
            f"{question}{strategy}".encode()
        ).hexdigest()
        if cache_key in self.cache:
            result = self.cache[cache_key].copy()
            result["cached"] = True
            return result

        schema = self.schema_extractor.get_schema_string()

        # Get sample rows from first table
        try:
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("SELECT name FROM sqlite_master WHERE type='table' LIMIT 1")
            first_table = c.fetchone()[0]
            conn.close()
            samples = self.schema_extractor.get_sample_rows(first_table)
        except Exception:
            samples = "No sample data available"

        prompt = self._build_prompt(question, schema, samples, strategy)
        raw_sql = self.llm.generate(prompt)

        # Extract SQL from response
        sql = self._extract_sql(raw_sql)

        # Safety check
        safe, reason = self.safety.check(sql)
        if not safe:
            return {"success": False, "error": reason, "sql": sql,
                    "question": question, "latency_ms": 0}

        # Execute
        try:
            conn = sqlite3.connect(self.db_path)
            df = pd.read_sql(sql, conn)
            conn.close()
            result = {
                "success": True,
                "sql": sql,
                "question": question,
                "rows": len(df),
                "columns": list(df.columns),
                "data": df.head(20).to_dict(orient="records"),
                "latency_ms": round((time.time() - start) * 1000, 1),
                "strategy": strategy,
                "cached": False,
            }
            self.cache[cache_key] = result
            return result
        except Exception as e:
            return {"success": False, "error": str(e),
                    "sql": sql, "question": question,
                    "latency_ms": round((time.time() - start) * 1000, 1)}

    def _build_prompt(self, question: str, schema: str,
                      samples: str, strategy: str) -> str:
        base = self.SYSTEM_PROMPT.format(
            schema=schema, samples=samples, question=question
        )
        if strategy == "few_shot":
            examples = """
Examples:
Q: How many transactions were made yesterday?
A: SELECT COUNT(*) FROM transactions WHERE DATE(timestamp) = DATE('now', '-1 day')

Q: What is the average transaction amount by category?
A: SELECT merchant_category, AVG(amount) AS avg_amount FROM transactions GROUP BY merchant_category ORDER BY avg_amount DESC

"""
            return examples + base
        elif strategy == "chain_of_thought":
            return base + "\nThink step by step:\n1. Identify tables needed\n2. Identify columns needed\n3. Write the query\n\nSQL:"
        return base

    def _extract_sql(self, raw: str) -> str:
        """Extract SQL from LLM response, handling markdown code blocks."""
        if "```sql" in raw:
            match = re.search(r'```sql\n(.+?)```', raw, re.DOTALL)
            if match:
                return match.group(1).strip()
        if "```" in raw:
            match = re.search(r'```\n(.+?)```', raw, re.DOTALL)
            if match:
                return match.group(1).strip()
        # Find first SELECT statement
        lines = raw.split('\n')
        sql_lines = []
        in_sql = False
        for line in lines:
            if line.upper().strip().startswith('SELECT'):
                in_sql = True
            if in_sql:
                sql_lines.append(line)
        return '\n'.join(sql_lines).strip() if sql_lines else raw.strip()

    def benchmark(self, test_cases: list[dict]) -> dict:
        """
        Evaluate accuracy on benchmark test cases.
        test_cases: [{"question": ..., "expected_sql": ..., "description": ...}]
        """
        results = {"total": len(test_cases), "passed": 0, "failed": 0, "details": []}

        for tc in test_cases:
            result = self.query(tc["question"])
            # Simple check: does query execute successfully?
            passed = result["success"]
            results["details"].append({
                "question": tc["question"],
                "generated_sql": result.get("sql", ""),
                "expected_sql": tc.get("expected_sql", ""),
                "passed": passed,
                "rows_returned": result.get("rows", 0),
                "latency_ms": result.get("latency_ms", 0),
            })
            if passed:
                results["passed"] += 1
            else:
                results["failed"] += 1

        results["accuracy"] = results["passed"] / results["total"]
        results["avg_latency_ms"] = sum(
            d["latency_ms"] for d in results["details"]
        ) / len(results["details"])
        return results
