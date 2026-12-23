"""Offline LlamaIndex retrieval backed by project-specific Chroma collections."""

import hashlib
import re
from collections.abc import Iterable
from pathlib import Path

import chromadb
from chromadb.config import Settings
from llama_index.core import VectorStoreIndex
from llama_index.core.base.embeddings.base import BaseEmbedding
from llama_index.core.schema import TextNode
from llama_index.vector_stores.chroma import ChromaVectorStore

from packages.core.config import Config, DevGuardError, resolve


class LocalEmbedding(BaseEmbedding):
    """Deterministic bag of words for offline retrieval, without network downloads."""

    dimensions: int = 1024

    def _get_text_embedding(self, text: str) -> list[float]:
        """Hash terms into stable dimensions."""
        vec = [0.0] * self.dimensions
        for word in re.findall(r"[\w-]+", text.casefold()):
            idx = int.from_bytes(hashlib.blake2s(word.encode(), digest_size=4).digest(), "big")
            vec[idx % self.dimensions] += 1
        norm = sum(v * v for v in vec) ** 0.5 or 1
        return [v / norm for v in vec]

    def _get_query_embedding(self, query: str) -> list[float]:
        """Use identical query and document features."""
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        """Support LlamaIndex asynchronous retrieval."""
        return self._get_query_embedding(query)


def local_docs(root: Path, cfg: Config) -> dict[str, str]:
    """Load local text and Markdown sources relative to the policy."""
    docs = {}
    for source in cfg.knowledge_base.sources:
        if not source.path:
            raise DevGuardError("A remote source requires the knowledge connector")
        base = root / source.path
        if not base.exists():
            raise DevGuardError(f"Missing docs: {base}")
        for file in sorted(base.rglob("*")) if base.is_dir() else [base]:
            if (
                file.suffix.lower() in (".md", ".txt", ".rst")
                and file.is_file()
                and not file.is_symlink()
            ):
                docs[str(file.relative_to(root)) if file.is_relative_to(root) else file.name] = (
                    file.read_text(encoding="utf-8")
                )
    return docs


class Index:
    """Bind retrieval to one validated company and project."""

    def __init__(self, root: Path, cfg: Config) -> None:
        """Open persistent, local Chroma storage."""
        if cfg.vector_db.provider != "chroma":
            raise DevGuardError("Install a vector adapter or select chroma")
        connection = (
            resolve(cfg.vector_db.connection) if cfg.vector_db.connection else ".devguard/chroma"
        )
        if "://" in connection:
            raise DevGuardError("Set a local Chroma directory for vector_db.connection")
        identity = f"{cfg.company.name}\0{cfg.project.name}".encode()
        name = "dg-" + hashlib.sha256(identity).hexdigest()[:40]
        client = chromadb.PersistentClient(
            path=str((root / connection).resolve()), settings=Settings(anonymized_telemetry=False)
        )
        self.collection = client.get_or_create_collection(name, embedding_function=None)
        self.model = LocalEmbedding()
        self.store = ChromaVectorStore(chroma_collection=self.collection)
        self.index = VectorStoreIndex.from_vector_store(self.store, embed_model=self.model)
        self.k = cfg.knowledge_base.top_k

    def replace(self, docs: dict[str, str]) -> int:
        """Index new sections before retiring obsolete chunks."""
        nodes = [
            TextNode(text=section, metadata={"source": name})
            for name, body in docs.items()
            for section in sections(body)
        ]
        if not nodes:
            raise DevGuardError("No documents to index. Configure knowledge_base.sources.")
        old = self.collection.get(include=[])["ids"]
        self.index.insert_nodes(nodes)
        if old:
            self.collection.delete(ids=old)
        return len(nodes)

    def query(self, question: str) -> str:
        """Return ranked excerpts with their source names."""
        if not self.collection.count():
            return ""
        hits = self.index.as_retriever(
            similarity_top_k=min(self.k, self.collection.count())
        ).retrieve(question)
        return "\n\n".join(
            f"[{hit.metadata['source']}] {hit.node.get_content()}"
            for hit in hits
            if (hit.score or 0) > 0.14
        )


def sections(text: str) -> Iterable[str]:
    """Split Markdown at headings with bounded chunk sizes."""
    for block in re.split(r"(?m)(?=^#{1,6} )", text.strip()):
        for i in range(0, len(block), 1800):
            if block[i : i + 1800].strip():
                yield block[i : i + 1800].strip()
