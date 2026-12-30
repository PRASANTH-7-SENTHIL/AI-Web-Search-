"""ChromaDB persistent vector store wrapper."""

from app.core.config import settings


class ChromaClientManager:
    """Manages lazy initialization of the local ChromaDB persistent client."""

    def __init__(self, persist_dir: str = settings.chroma_persist_dir) -> None:
        self.persist_dir = persist_dir
        self._client = None

    def get_client(self):
        raise NotImplementedError("ChromaDB client connection will be wired in Phase 2.")
