from __future__ import annotations

from fastembed import TextEmbedding

from .config import settings


class Embedder:
    _instance = None
    _model = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(Embedder, cls).__new__(cls)
            # Lazy load the model
            cls._model = TextEmbedding(model_name=settings.openai_embedding_model)
        return cls._instance

    @property
    def dimension(self) -> int:
        return settings.embedding_dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        # fastembed returns a generator of numpy arrays
        embeddings = list(self._model.embed(texts))
        return [list(e) for e in embeddings]
