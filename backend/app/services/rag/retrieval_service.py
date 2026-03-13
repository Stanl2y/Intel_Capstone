class RetrievalService:
    def retrieve_evidence(self, exam_id: int, query: str) -> list[str]:
        # TODO: pgvector 기반 RAG 검색 연결
        raise NotImplementedError("RAG integration is planned for phase 2")
