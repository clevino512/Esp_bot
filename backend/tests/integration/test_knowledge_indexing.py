from uuid import uuid4

import pytest

from app.knowledge.indexer import KnowledgeIndexer


@pytest.mark.asyncio
async def test_indexed_document_is_retrievable():
    collection_name = f"test-{uuid4().hex}"
    indexer = KnowledgeIndexer(collection_name=collection_name)
    retriever = indexer.retriever
    retriever.min_relevance = 0.0
    content = (
        "Le règlement intérieur de l'ESPA précise les règles de vie, "
        "les obligations des étudiants et les procédures disciplinaires. "
    ) * 12

    try:
        chunk_count = await indexer.index_document(
            document_id=1,
            title="Règlement intérieur",
            content=content,
            category="reglement",
        )

        assert chunk_count > 0
        assert retriever.count() > 0

        sources = await retriever.aretrieve(
            "Quelles sont les règles du règlement intérieur de l'ESPA ?"
        )

        assert sources
        assert any(source["metadata"]["document_id"] == 1 for source in sources)
        assert all("filename" not in source["metadata"] for source in sources)
        assert all(
            type(value) in (str, int, float, bool)
            for source in sources
            for value in source["metadata"].values()
        )
    finally:
        retriever.client.delete_collection(collection_name)
