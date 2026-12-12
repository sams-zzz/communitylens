# Image du traitement quotidien : dépendances de calcul, séparées de l'API.
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir ".[job]"
RUN useradd --create-home app
USER app
CMD ["communitylens-job"]
