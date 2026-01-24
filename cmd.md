python -m uvicorn src.api.main:app --reload --port 8000



# 1. Initialize the new persistent database
docker exec -it trading-log-hybrid-rag python -m src.cli init-db

# 2. Ingest the log file (this is the critical step!)
docker exec -it trading-log-hybrid-rag python -m src.cli ingest --log-file data/Journal.log

# 3. Rebuild for mxbai-embed-large-v1 (1024 dimensions)
# Update .env with: OPENAI_EMBEDDING_MODEL=mixedbread-ai/mxbai-embed-large-v1
docker exec -it trading-log-hybrid-rag python -m src.cli init-db
docker exec -it trading-log-hybrid-rag python -m src.cli ingest --log-file data/Journal.log

cd ~/Trading-log-analyst
du -sh data qdrant_storage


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






# Fixed command I ran for you:
python -m src.cli init-db

python -m src.cli ingest --log-file Journal.log