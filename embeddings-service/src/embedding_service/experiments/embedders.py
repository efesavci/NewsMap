"""Candidate embedding models for NM-013, loaded the same way on CPU, CUDA and Apple GPUs.

Every model returns L2-normalised float32 vectors for "title\n\nexcerpt" text, like the
NM-011 benchmark. Batches halve automatically on out-of-memory errors, so a 6 GB laptop
GPU can start with a generous batch size.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger(__name__)

# Qwen3-Embedding is instruction-aware. Clustering is symmetric, so every text gets the
# same instruction (as the model card recommends for clustering tasks).
QWEN_INSTRUCTION = "Instruct: Identify the specific news event this article reports on\nQuery: "


@dataclass(frozen=True)
class ModelSpec:
    key: str
    hf_name: str
    revision: str | None
    pooling: str
    dimensions: int
    note: str


MODELS = {
    "jina-v3": ModelSpec("jina-v3", "jinaai/jina-embeddings-v3", None, "jina-encode", 512,
                         "Production model: task=separation, Matryoshka truncation to 512, remote code."),
    "qwen3-0.6b": ModelSpec("qwen3-0.6b", "Qwen/Qwen3-Embedding-0.6B", None, "last-token", 1024,
                            "Decoder embedding model, last-token pooling, left padding, event instruction."),
    "bge-m3": ModelSpec("bge-m3", "BAAI/bge-m3", None, "cls", 1024,
                        "XLM-RoBERTa large, dense CLS vector only (no sparse or ColBERT heads)."),
}


def resolve_device(requested: str) -> str:
    from embedding_service.embedding.jina_embedder import select_device
    return select_device(requested)


class HFEncoder:
    """Plain transformers encoder for Qwen3-Embedding and BGE-M3."""

    def __init__(self, spec: ModelSpec, device: str, fp16: bool, max_length: int) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.spec, self.device, self.max_length = spec, device, max_length
        dtype = torch.float16 if fp16 and device in {"cuda", "mps"} else torch.float32
        padding_side = "left" if spec.pooling == "last-token" else "right"
        self.tokenizer = AutoTokenizer.from_pretrained(spec.hf_name, revision=spec.revision, padding_side=padding_side)
        self.model = AutoModel.from_pretrained(spec.hf_name, revision=spec.revision, dtype=dtype).to(device).eval()
        self.commit = getattr(self.model.config, "_commit_hash", None)

    def encode(self, texts: list[str]) -> np.ndarray:
        import torch

        if self.spec.pooling == "last-token":
            texts = [QWEN_INSTRUCTION + text for text in texts]
        batch = self.tokenizer(texts, padding=True, truncation=True, max_length=self.max_length,
                               return_tensors="pt").to(self.device)
        with torch.inference_mode():
            hidden = self.model(**batch).last_hidden_state
            if self.spec.pooling == "cls":
                pooled = hidden[:, 0]
            else:  # left padding puts every sequence's final token in the last position
                pooled = hidden[:, -1]
            pooled = torch.nn.functional.normalize(pooled.float(), p=2, dim=1)
        return pooled.cpu().numpy()


class JinaEncoder:
    def __init__(self, device: str, fp16: bool, max_length: int) -> None:
        from embedding_service.embedding.jina_embedder import JinaEmbedder
        # JinaEmbedder already uses fp16 on CUDA, as production does.
        self.embedder = JinaEmbedder("jinaai/jina-embeddings-v3", max_length=max_length, device=device)
        self.commit = getattr(self.embedder.model.config, "_commit_hash", None)

    def encode(self, texts: list[str]) -> np.ndarray:
        return self.embedder.embed(texts, batch_size=len(texts))


def load_encoder(model: str, device: str, fp16: bool, max_length: int):
    spec = MODELS[model]
    if spec.pooling == "jina-encode":
        return JinaEncoder(device, fp16, max_length)
    return HFEncoder(spec, device, fp16, max_length)


def encode_all(encoder, texts: list[str], batch_size: int, device: str) -> tuple[np.ndarray, int]:
    """Encodes in batches, halving the batch on out-of-memory. Returns vectors and the final batch size."""
    import torch

    vectors, position = [], 0
    while position < len(texts):
        chunk = texts[position:position + batch_size]
        try:
            array = np.asarray(encoder.encode(chunk), dtype=np.float32)
        except (RuntimeError, torch.OutOfMemoryError) as error:
            if "out of memory" not in str(error).lower() or batch_size == 1:
                raise
            batch_size = max(1, batch_size // 2)
            logger.warning("Out of memory, retrying with batch size %s", batch_size)
            if device == "cuda":
                torch.cuda.empty_cache()
            continue
        if not np.isfinite(array).all():
            raise ValueError("Model returned non-finite vectors")
        vectors.append(array / np.linalg.norm(array, axis=1, keepdims=True))
        position += len(chunk)
    return np.vstack(vectors), batch_size
