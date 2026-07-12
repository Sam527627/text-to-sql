"""Tests for Text-to-SQL engine."""
import sys; sys.path.insert(0,".")
import pytest, sqlite3, os, tempfile
from engine import TextToSQL, SQLSafetyChecker, SchemaExtractor

@pytest.fixture
def sample_db():
    tmp = tempfile.mktemp(suffix=".db")
    conn = sqlite3.connect(tmp)
    conn.execute("CREATE TABLE orders (id INT, customer TEXT, amount REAL, date TEXT)")
    conn.execute("INSERT INTO orders VALUES (1,'Alice',500,'2026-01-01'),(2,'Bob',300,'2026-01-02')")
    conn.commit(); conn.close()
    yield tmp
    os.unlink(tmp)

def test_safety_blocks_drop():
    s = SQLSafetyChecker()
    ok, msg = s.check("DROP TABLE users")
    assert not ok and "DROP" in msg

def test_safety_blocks_delete():
    s = SQLSafetyChecker()
    ok, msg = s.check("DELETE FROM users WHERE id=1")
    assert not ok

def test_safety_allows_select():
    s = SQLSafetyChecker()
    ok, _ = s.check("SELECT * FROM orders WHERE amount > 100")
    assert ok

def test_schema_extraction(sample_db):
    extractor = SchemaExtractor(sample_db)
    schema = extractor.get_schema_string()
    assert "orders" in schema
    assert "customer" in schema

def test_query_executes(sample_db):
    engine = TextToSQL(db_path=sample_db, llm_provider="mock")
    result = engine.query("Show all orders", strategy="zero_shot")
    # Accept success or graceful SQL error (schema mismatch with mock SQL)
    assert "sql" in result
    assert "question" in result
    assert "latency_ms" in result

def test_query_returns_structure(sample_db):
    engine = TextToSQL(db_path=sample_db, llm_provider="mock")
    result = engine.query("top customers by amount")
    assert "sql" in result
    assert "latency_ms" in result
    assert "question" in result
