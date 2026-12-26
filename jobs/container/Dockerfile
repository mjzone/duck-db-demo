FROM python:3.13-slim
WORKDIR /app
COPY container/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Bake the DuckDB extensions into the image so a run never downloads code at start-up.
RUN python -c "import duckdb; c = duckdb.connect(); [c.execute(f'INSTALL {e}') for e in ('httpfs', 'aws', 'postgres')]"
COPY container/*.py ./
COPY sql ./sql
ENTRYPOINT ["python", "main.py"]
CMD ["duckdb", "--source", "aurora"]
