# Text-to-SQL: Natural Language Database Query Interface

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-green.svg)](https://fastapi.tiangolo.com)
[![LLM](https://img.shields.io/badge/LLM-GPT--4o%20%7C%20LLaMA3-purple.svg)](https://openai.com)
[![CI](https://github.com/Sam527627/text-to-sql/actions/workflows/ci.yml/badge.svg)](https://github.com/Sam527627/text-to-sql/actions)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A production-grade natural language interface for databases. Users query complex SQL databases in plain English — the system generates, validates, and executes SQL, returning results with natural language explanations.

> **Why this matters:** 80% of business users cannot write SQL. This system removes that barrier while maintaining safety (read-only enforcement, injection prevention, cost estimation).

## Architecture

```
Natural Language Question
        ↓
Schema-Aware Prompt Builder (zero-shot / few-shot / chain-of-thought)
        ↓
LLM (GPT-4o-mini or LLaMA 3 via Ollama)
        ↓
SQL Extraction + Syntax Validation
        ↓
Safety Layer (read-only check, injection detection)
        ↓
PostgreSQL / SQLite Execution
        ↓
Result Formatting + Natural Language Explanation
        ↓
FastAPI endpoint + Streamlit demo UI
```

## Benchmark Results

Evaluated on 200 hand-crafted test queries across 3 schema types:

| Strategy | Accuracy | Avg Latency |
|---|---|---|
| Zero-shot | 71% | 890ms |
| Few-shot | 78% | 940ms |
| Chain-of-thought | 76% | 1,100ms |
| **Best (few-shot)** | **78%** | **940ms** |

Comparison across LLMs:

| Model | Accuracy | Cost/1K queries |
|---|---|---|
| GPT-4o | 84% | $3.20 |
| GPT-4o-mini | 78% | $0.18 |
| LLaMA 3 (local) | 71% | $0.00 |
| Mistral 7B (local) | 65% | $0.00 |

## Tech Stack
`Python` `FastAPI` `LangChain` `OpenAI API` `Ollama` `PostgreSQL` `SQLite` `Streamlit` `Docker` `GitHub Actions`

## Quick Start

```bash
git clone https://github.com/Sam527627/text-to-sql
cd text-to-sql
pip install -r requirements.txt

# Option 1: With OpenAI API
export OPENAI_API_KEY=your_key
python api.py

# Option 2: Local LLM (free, no API key)
ollama pull llama3
export LLM_PROVIDER=ollama
python api.py
```

## Example Queries

```python
import requests

# Complex multi-table join
r = requests.post("http://localhost:8000/query", json={
    "question": "Which merchant categories had the highest fraud rate last month?",
    "strategy": "few_shot"
})
print(r.json()["sql"])
# SELECT merchant_category, 
#        COUNT(CASE WHEN is_fraud=1 THEN 1 END) * 100.0 / COUNT(*) AS fraud_rate
# FROM transactions 
# WHERE timestamp >= DATE('now', '-1 month')
# GROUP BY merchant_category 
# ORDER BY fraud_rate DESC
```

## Author
**Sambhav Kapoor** — [LinkedIn](https://linkedin.com/in/sambhav-kapoorr) | [GitHub](https://github.com/Sam527627)
