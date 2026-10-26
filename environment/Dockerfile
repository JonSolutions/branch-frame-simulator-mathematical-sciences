FROM python:3.13-slim-bookworm
WORKDIR /app
COPY src/engine.py /app/engine.py
COPY src/runner.py /app/runner.py
COPY data/ /app/data/
RUN chmod -R a+rX /app
