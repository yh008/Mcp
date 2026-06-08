from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


ALLOWED_EXTENSIONS = {".md", ".txt", ".json"}


@dataclass(frozen=True)
class SearchHit:
    path: str
    line: int
    preview: str


def ensure_knowledge_dir(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def resolve_document_path(root: Path, relative_path: str) -> Path:
    clean_path = relative_path.strip().replace("\\", "/")
    if not clean_path:
        raise ValueError("relative_path is required")

    candidate = (root / clean_path).resolve()
    if root.resolve() not in candidate.parents and candidate != root.resolve():
        raise ValueError("relative_path must stay inside the knowledge directory")
    if candidate.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(f"unsupported file type: {candidate.suffix}")
    if not candidate.exists() or not candidate.is_file():
        raise FileNotFoundError(f"document not found: {relative_path}")
    return candidate


def iter_documents(root: Path) -> list[Path]:
    root = ensure_knowledge_dir(root)
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS
    )


def read_document(root: Path, relative_path: str, max_chars: int) -> str:
    path = resolve_document_path(root, relative_path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if len(text) > max_chars:
        return text[:max_chars] + "\n\n[TRUNCATED]"
    return text


def search_documents(root: Path, query: str, limit: int = 8) -> list[SearchHit]:
    normalized = query.strip().lower()
    if not normalized:
        raise ValueError("query is required")
    if limit < 1 or limit > 50:
        raise ValueError("limit must be between 1 and 50")

    hits: list[SearchHit] = []
    for path in iter_documents(root):
        relative = path.relative_to(root).as_posix()
        for line_no, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            if normalized in line.lower():
                hits.append(SearchHit(path=relative, line=line_no, preview=line.strip()[:300]))
                if len(hits) >= limit:
                    return hits
    return hits
