FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
# Cache the tokenizer at build time so the job needs no extra download at run time.
RUN pip install --no-cache-dir -r requirements.txt \
    && python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"
COPY cleaner.py scraper.py vector_store.py main.py ./

ENTRYPOINT ["python", "main.py"]
