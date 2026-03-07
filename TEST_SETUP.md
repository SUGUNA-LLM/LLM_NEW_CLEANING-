# Test Suite Setup & Execution Guide

Complete instructions for setting up and running the production-grade test suite for the Tax AI Pipeline.

## Quick Start

```bash
# 1. Install test dependencies
pip install -r requirements-test.txt

# 2. Run all tests
pytest tests/ -v

# 3. Generate coverage report
pytest tests/ --cov=app --cov-report=html
```

## Detailed Setup

### Step 1: Python Environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS/Linux
python3 -m venv venv
source venv/bin/activate
```

### Step 2: Install Dependencies

Two options:

**Option A: Test dependencies only** (minimal)
```bash
pip install -r requirements-test.txt
```

**Option B: Full dependencies** (recommended)
```bash
pip install -r requiesment.txt
pip install -r requirements-test.txt
```

### Step 3: Verify Installation

```bash
# Check pytest
pytest --version

# Check moto (S3 mocking)
python -c "from moto import mock_s3; print('OK')"

# Check jsonschema
python -c "import jsonschema; print('OK')"
```

## Running Tests

### All Tests
```bash
# Verbose output
pytest tests/ -v

# With coverage
pytest tests/ -v --cov=app

# Quick mode (no capture)
pytest tests/ -v -s
```

### By Category

```bash
# Unit tests (fast, ~30 seconds)
pytest tests/unit/ -v

# Integration tests (~1 minute)
pytest tests/integration/ -v

# Concurrency tests (~30 seconds)
pytest tests/concurrency/ -v

# Crash recovery tests (~30 seconds)
pytest tests/crash_recovery/ -v

# Failure simulation tests (~1 minute)
pytest tests/failure_sim/ -v

# Load tests (slow, 2-5 minutes)
pytest tests/load/ -v
```

### By Test Pattern

```bash
# Tests with "hashing" in the name
pytest tests/ -k "hashing" -v

# Tests with "concurrent" in the name
pytest tests/ -k "concurrent" -v

# All except load tests (slow)
pytest tests/ -v -m "not load"
```

### Single Test

```bash
pytest tests/unit/test_hashing.py::TestHashingService::test_generate_hash_deterministic -v
```

## Test Results & Reports

### Generate Coverage Report

```bash
# HTML report
pytest tests/ --cov=app --cov-report=html
open htmlcov/index.html  # or start htmlcov\index.html on Windows

# Terminal report
pytest tests/ --cov=app --cov-report=term
```

### Test Summary
```bash
pytest tests/ -v --tb=short

# Or with custom summary
pytest tests/ -q  # Quiet mode (minimal output)
```

## Test Directory Structure

```
tests/
├── conftest.py                    # Shared fixtures (S3, clients, mocks)
├── unit/                          # Fast, isolated component tests
│   ├── test_hashing.py           # SHA256, file streaming, uniqueness
│   ├── test_csv_service.py       # Duplicate detection, atomic append
│   ├── test_classification.py    # LLM validation, retries, schema
│   └── test_lock_service.py      # Non-blocking lock, context manager
├── integration/                   # Full pipeline tests
│   └── test_e2e_processing.py    # Document → CSV → S3 flow
├── concurrency/                   # Concurrent execution tests
│   └── test_concurrency_control.py # Lock contention, 409 responses
├── crash_recovery/                # Crash & recovery tests
│   └── test_crash_recovery.py    # Idempotency, partial state
├── failure_sim/                   # Failure scenario tests
│   └── test_failure_scenarios.py # LLM timeout, S3 errors, OCR fallback
└── load/                         # Performance & scale tests
    └── test_load_and_performance.py # 1000 docs, memory, concurrency
```

## Test Categories Overview

| Category | Tests | Duration | Purpose |
|----------|-------|----------|---------|
| **Unit** | 70+ | <30s | Component isolation |
| **Integration** | 20+ | <1m | Full e2e pipeline |
| **Concurrency** | 15+ | <30s | Lock contention |
| **Crash Recovery** | 15+ | <30s | Idempotency |
| **Failure Sim** | 30+ | <1m | Error handling |
| **Load** | 20+ | 2-5m | Scale & memory |
| **TOTAL** | **170+** | **5-10m** | Full suite |

## Using Fixtures in Tests

The `conftest.py` provides helpful fixtures:

```python
# S3 Mocking
@pytest.fixture
def s3_service(s3_mock, s3_bucket):
    """Mocked S3 service with test bucket."""
    pass

# Processing Service
@pytest.fixture
def mock_processing_service(s3_service, temp_dir):
    """ProcessingService with mocked dependencies."""
    pass

# CSV Service
@pytest.fixture
def mock_csv_service(temp_dir):
    """CSVService with local temp CSV files."""
    pass

# Temporary Files
@pytest.fixture
def temp_dir():
    """Temporary directory for test files."""
    pass

@pytest.fixture
def temp_pdf(temp_dir):
    """Dummy PDF file for testing."""
    pass
```

Using fixtures in tests:

```python
def test_example(mock_processing_service, s3_service, temp_dir):
    # mock_processing_service is ready to use
    # s3_service has mocked S3 with test bucket
    # temp_dir is a temp directory that auto-cleans up
    pass
```

## Common Test Patterns

### Testing Duplicate Detection
```python
def test_duplicate_prevented(mock_csv_service):
    # Setup
    record = {...}
    mock_csv_service.append_documents(record)
    
    # Verify
    assert mock_csv_service.document_hash_exists(hash) == True
```

### Testing Concurrency (409 Response)
```python
def test_concurrent_blocked(client):
    response1 = client.post("/process")
    response2 = client.post("/process")  # Should be 409
    
    assert response1.status_code == 200
    assert response2.status_code == 409
```

### Testing LLM Retry
```python
def test_llm_retry(monkeypatch):
    with patch("requests.post") as mock_post:
        mock_post.side_effect = [
            Connection!Error(),  # First attempt fails
            Mock(status_code=200, json=...),  # Retry succeeds
        ]
        
        result = service._llm_classification("text")
        assert mock_post.call_count == 2
```

### Testing Error Recovery
```python
def test_error_moves_to_failed(mock_processing_service):
    mock_processing_service.extractor.extract_text = Mock(
        return_value=("", 0)  # Extraction fails
    )
    
    result = mock_processing_service._process_single_document(file_key, filename)
    assert result["status"] == "invalid_text"
```

## Debugging Tests

### Enable Debug Logging
```bash
pytest tests/unit/test_hashing.py -vv --log-cli-level=DEBUG
```

### Show Print Statements
```bash
pytest tests/ -vv -s
```

### Drop into Debugger
```bash
pytest tests/ --pdb  # Break on first failure
pytest tests/ --trace  # Break immediately
```

### Longer Tracebacks
```bash
pytest tests/ --tb=long
```

### Run Specific Test
```bash
pytest tests/unit/test_hashing.py::TestHashingService::test_generate_hash_deterministic -vv
```

### Run Tests Matching Name
```bash
pytest tests/ -k "test_duplicate" -v
```

## CI/CD Integration

### GitHub Actions Example

```yaml
name: Tests
on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: "3.9"
      
      - name: Install dependencies
        run: |
          pip install -r requiesment.txt
          pip install -r requirements-test.txt
      
      - name: Run tests
        run: |
          pytest tests/ -v --cov=app --cov-report=xml
      
      - name: Upload coverage
        uses: codecov/codecov-action@v3
        with:
          file: ./coverage.xml
```

### Local Pre-commit Hook

Create `.git/hooks/pre-commit`:

```bash
#!/bin/bash
# Run unit tests before commit
pytest tests/unit/ -q || exit 1
```

Make executable:
```bash
chmod +x .git/hooks/pre-commit
```

## Troubleshooting

### ImportError: No module named 'moto'
```bash
pip install moto==4.2.0
```

### ImportError: No module named 'pytest'
```bash
pip install pytest==7.4.0
```

### Port already in use (S3 mocking)
```bash
# S3 mock should not bind ports, but if issues:
# Restart system or kill hanging processes
```

### Tests fail with "No such bucket"
```python
# Ensure s3_bucket fixture is used:
def test_example(s3_bucket):
    # s3_bucket automatically creates test bucket
    pass
```

### Memory test failures
```bash
# If memory tests fail, check system resources:
# Run on machine with >= 4GB RAM
# Run tests serially (not parallel)
pytest tests/load/ -n 1
```

## Performance Expectations

| Test Category | Expected Duration | Can Run Parallel? |
|---|---|---|
| Unit | <30s | Yes |
| Integration | <1m | Yes (with S3 mock) |
| Concurrency | <30s | No (tests locking) |
| Crash Recovery | <30s | Yes |
| Failure Sim | <1m | Yes |
| Load | 2-5m | No (memory sensitive) |

## Advanced Usage

### Run Tests in Parallel (except concurrency/load)
```bash
pip install pytest-xdist
pytest tests/ -n auto --ignore=tests/concurrency --ignore=tests/load
```

### Run with Benchmarking
```bash
pip install pytest-benchmark
pytest tests/load/test_load_and_performance.py -v
```

### Profile Test Execution Time
```bash
pytest tests/ -v --durations=10  # Show 10 slowest tests
```

## Test Quality Checklist

- [ ] All unit tests pass (< 30s)
- [ ] All integration tests pass (< 1m)
- [ ] All concurrency tests pass (< 30s)
- [ ] Coverage > 80% for core modules
- [ ] No flaky tests (run suite 3x, all pass)
- [ ] Load tests complete without memory leak
- [ ] Failure simulation covers critical paths
- [ ] Tests are deterministic (no random failures)
- [ ] Fixtures clean up properly (no leftover files)
- [ ] CI/CD pipeline green on all commits

## Next Steps

1. ✅ Setup complete - run `pytest tests/ -v`
2. Review test coverage: `pytest --cov=app --cov-report=html`
3. Integrate into CI/CD (GitHub Actions, GitLab CI, etc.)
4. Set up pre-commit hooks for local testing
5. Add performance benchmarks for critical paths
6. Consider mutation testing (mutmut) for code quality
7. Add property-based testing (hypothesis) for edge cases
