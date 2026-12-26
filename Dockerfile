FROM python:3.13-slim
RUN pip install --no-cache-dir "psycopg[binary]" pglast
RUN pip install --no-cache-dir pytest
