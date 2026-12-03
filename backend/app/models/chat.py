
from typing import Any
import logging
import os

from sentence_transformers import SentenceTransformer
from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class Embedder:
    def __init__(
        self,
        model_name: str | None = None,
        device: str | None = None,
    ):
        self.model_name = (
            model_name
            or os.getenv("EMBEDDING_MODEL")
            or settings.EMBEDDING_MODEL
        )

        self.device = device or settings.EMBEDDING_DEVICE
        self._model: SentenceTransformer | None = None

        self.cache_folder = os.getenv(
            "HF_HOME",
            settings.HUGGINGFACE_CACHE_DIR,
        )

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            logger.info(
                "Loading embedding model: %s on %s",
                self.model_name,
                self.device,
            )

            self._model = SentenceTransformer(
                self.model_name,
                cache_folder=self.cache_folder,
                device=self.device,
            )

        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        embeddings = self.model.encode(
            texts,
            convert_to_numpy=True,
            show_progress_bar=False,
            normalize_embeddings=True,
        )

        return embeddings.tolist()

    def embed_single(self, text: str) -> list[float]:
        return self.embed([text])[0]

    def embed_documents(
        self,
        documents: list[dict[str, Any]],
    ) -> list[list[float]]:
        texts = [doc.get("content", "") for doc in documents]
        return self.embed(texts)

    @property
    def dimension(self) -> int:
        return self.model.get_sentence_embedding_dimension()

    async def aembed(self, texts: list[str]) -> list[list[float]]:
        import asyncio

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            self.embed,
            texts,
        )

    async def aembed_single(self, text: str) -> list[float]:
        result = await self.aembed([text])
        return result[0]
