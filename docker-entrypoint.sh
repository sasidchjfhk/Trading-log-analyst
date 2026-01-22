#!/bin/bash

set -e

echo "=== Trading Log Hybrid RAG Container Starting ==="

# Wait for Qdrant to be ready
echo "Waiting for Qdrant to be ready..."
sleep 10

echo "🚀 Starting API server..."

# Initialize database if it doesn't exist
if [ ! -f "./data/trading_logs.db" ]; then
    echo "📁 Initializing database..."
    python -c "from src.db import engine; from src.models import Base; Base.metadata.create_all(engine); print('Database initialized')"
fi

# Start API
exec uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --workers 1 --log-level info
