"""FastAPI app for Text-to-SQL service"""
import os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from engine import TextToSQL

app = FastAPI(title="Text-to-SQL API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

DB_PATH = os.getenv("DB_PATH", "data/sample.db")
engine = TextToSQL(
    db_path=DB_PATH,
    llm_provider=os.getenv("LLM_PROVIDER", "openai"),
    api_key=os.getenv("OPENAI_API_KEY")
)

class QueryRequest(BaseModel):
    question: str
    strategy: str = "zero_shot"

class BenchmarkRequest(BaseModel):
    test_cases: list[dict]

@app.get("/health")
def health():
    return {"status": "healthy", "db": DB_PATH}

@app.post("/query")
def query(req: QueryRequest):
    result = engine.query(req.question, strategy=req.strategy)
    if not result["success"]:
        raise HTTPException(400, detail=result["error"])
    return result

@app.post("/benchmark")
def benchmark(req: BenchmarkRequest):
    return engine.benchmark(req.test_cases)

@app.get("/schema")
def schema():
    return {"schema": engine.schema_extractor.get_schema_string()}
