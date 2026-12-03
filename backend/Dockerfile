
# ============================================================
# STAGE 1 : BUILDER - Installation des dépendances
# ============================================================
FROM python:3.11-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libsndfile1-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY requirements.txt ./

# Création de l'environnement virtuel
RUN python -m venv /opt/venv

ENV PATH="/opt/venv/bin:$PATH" \
    HF_HOME=/opt/models/hf \
    HUGGINGFACE_HUB_CACHE=/opt/models/hf/hub

# Installation des dépendances Python
RUN pip install --upgrade pip && \
    pip install --no-cache-dir "numpy>=1.24.0,<2.0.0" && \
    pip install --no-cache-dir -r requirements.txt

# ============================================================
# STAGE 2 : TÉLÉCHARGEMENT DU MODÈLE D'EMBEDDINGS
# ============================================================

RUN python -c "from sentence_transformers import SentenceTransformer; \
model = SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2', cache_folder='/opt/models/hf'); \
print('Embedding model downloaded successfully. Dimension:', model.get_sentence_embedding_dimension())"

# ============================================================
# STAGE 3 : BASE RUNTIME
# ============================================================
FROM python:3.11-slim AS base

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    ffmpeg \
    libsndfile1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Variables d'environnement
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/opt/models/hf \
    HUGGINGFACE_HUB_CACHE=/opt/models/hf/hub \
    HUGGINGFACE_CACHE_DIR=/opt/models/hf \
    EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 \
    EMBEDDING_DEVICE=cpu

# Copier l'environnement Python
COPY --from=builder /opt/venv /opt/venv

# Copier le cache Hugging Face
COPY --from=builder /opt/models/hf /opt/models/hf

WORKDIR /app

# ============================================================
# STAGE 4 : DEVELOPMENT
# Utilisation locale avec --target development
# ============================================================
FROM base AS development

COPY . .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--log-level", "info"]

# ============================================================
# STAGE 5 : PRODUCTION
# Render utilise cette dernière étape par défaut
# ============================================================
FROM base AS production

# Création utilisateur non-root
RUN useradd --create-home --uid 1001 appuser

# Copie du code source
COPY --chown=appuser:appuser . .

# Permissions du modèle et de l'environnement
RUN chown -R appuser:appuser /opt/models/hf /opt/venv

USER appuser

ENV WEB_CONCURRENCY=1

EXPOSE 10000

# Démarrage Gunicorn + Uvicorn
CMD ["sh", "-c", "gunicorn main:app \
    --workers ${WEB_CONCURRENCY} \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:${PORT:-10000} \
    --timeout 120 \
    --access-logfile - \
    --error-logfile -"]
