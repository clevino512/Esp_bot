import uuid
import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Setting
from app.core.retriever import Retriever
from app.core.llm_client import LLMClient
from app.core.fallback import FallbackHandler
from app.config.constants import FeedbackType
from app.core.prompts import PromptTemplates
from app.repositories.conversation_repository import ConversationRepository
from app.models.chat import Source, ChatResponse, Message
from app.models.student import StudentVerification
from app.services.student_service import StudentService

logger = logging.getLogger(__name__)

_FOLLOWUP_STARTERS = (
    "et pour ", "mais pour ", "mais qu", "et qu", "qu'en est-il", "qu'en est",
    "comment ça ", "et ça ", "et ca ", "et lui ", "et elle ", "et eux ", "et elles ",
    "et ce ", "et cet ", "et cette ", "et ces ", "et le ", "et la ", "et les ",
)
_FOLLOWUP_PRONOUNS = ("il ", "elle ", "ils ", "elles ", "ça ", "ca ", "ce ", "cela ", "celui ", "celle ")


class ChatService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.conversation_repo = ConversationRepository(db)
        self.retriever = Retriever()
        self.llm = LLMClient()
        self.fallback = FallbackHandler()

    async def process_message(
        self,
        user_message: str,
        session_id: str | None = None,
        history: list[dict[str, str]] | None = None,
        student_verification: StudentVerification | None = None,
        mode: str = "text",
    ) -> ChatResponse:
        if self.is_transcript_request(user_message):
            if not student_verification or not await StudentService(self.db).verify(student_verification):
                raise PermissionError("Vérification étudiant requise ou informations incorrectes")

        if not session_id:
            session_id = str(uuid.uuid4())
        conversation = await self.conversation_repo.get_by_session_id(session_id)
        if not conversation:
            conversation = await self.conversation_repo.create(session_id=session_id)

        # The mode is stored in sources metadata on the user message so existing DBs need no migration.
        await self.conversation_repo.add_message(
            conversation_id=conversation.id, role="user", content=user_message,
            sources=json.dumps({"interaction_mode": mode}),
        )

        retrieval_query = self._build_contextual_query(user_message, history or [])
        logger.info(
            "Starting retrieval: user_query=%r retrieval_query=%r",
            user_message,
            retrieval_query,
        )
        setting_result = await self.db.execute(select(Setting).limit(1))
        rag_settings = setting_result.scalar_one_or_none()
        if rag_settings:
            self.retriever.top_k = rag_settings.top_k
            self.retriever.min_relevance = rag_settings.min_score
            self.fallback.threshold = rag_settings.fallback_threshold

        sources = await self.retriever.aretrieve(retrieval_query)
        fallback_reason = self.fallback.get_fallback_reason(sources)
        is_fallback = fallback_reason is not None
        logger.info(
            "Retrieval decision: query=%r retained_sources=%d scores=%s "
            "fallback=%s reason=%s",
            retrieval_query,
            len(sources),
            [round(source.get("relevance_score", 0), 4) for source in sources],
            is_fallback,
            fallback_reason or "sufficient_relevance",
        )

        if is_fallback:
            context_text = self.fallback._format_partial_context(sources[:3]) if sources else ""
            rag_prompt = f"{context_text}\n\nQuestion : {user_message}" if context_text else PromptTemplates.format_fallback_prompt(user_message)
        else:
            context_str = "\n\n".join(s.get("content", "") for s in sources[:5])
            rag_prompt = PromptTemplates.format_rag_prompt(question=user_message, context=context_str, sources=sources)

        try:
            response_text, response_time = await self.llm.generate_with_history(
                system_prompt=PromptTemplates.SYSTEM_PROMPT,
                user_prompt=rag_prompt,
                history=history or [],
            )
        except Exception:
            logger.exception(
                "LLM generation failed for query=%r (fallback_path=%s)",
                retrieval_query,
                is_fallback,
            )
            raise
        confidence = max(s.get("relevance_score", 0) for s in sources) if sources else 0.0
        assistant_message = await self.conversation_repo.add_message(
            conversation_id=conversation.id, role="assistant", content=response_text,
            sources=json.dumps([self._format_source(s) for s in sources]), confidence=confidence,
            is_fallback=is_fallback, response_time_ms=response_time,
        )
        source_models = [
            Source(
                document_id=int(s.get("metadata", {}).get("document_id", 0)),
                document_title=s.get("metadata", {}).get("title", "Document"),
                chunk_index=s.get("metadata", {}).get("chunk_index", 0),
                content=s.get("content", "")[:500], relevance_score=s.get("relevance_score", 0.0),
            ) for s in sources[:5]
        ]
        return ChatResponse(
            id=str(assistant_message.id), response=response_text, sources=source_models,
            session_id=session_id, confidence=confidence, is_fallback=is_fallback,
            created_at=assistant_message.created_at,
        )

    @staticmethod
    def is_transcript_request(user_message: str) -> bool:
        normalized = user_message.casefold()
        terms = ("relevé de notes", "releve de notes", "relevé des notes", "releve des notes", "bulletin de notes", "mes notes", "mes résultats", "mes resultats", "notes personnelles", "notes du semestre")
        return any(term in normalized for term in terms)

    async def get_history(self, session_id: str) -> list[Message]:
        conversation = await self.conversation_repo.get_by_session_id(session_id)
        if not conversation:
            return []
        messages = await self.conversation_repo.get_messages(conversation.id)
        history = []
        current_mode = "text"
        for message in messages:
            message_sources = None
            if message.role == "user":
                stored_metadata = json.loads(message.sources) if message.sources else {}
                current_mode = (
                    stored_metadata.get("interaction_mode", "text")
                    if isinstance(stored_metadata, dict)
                    else "text"
                )
            elif message.sources:
                message_sources = json.loads(message.sources)
                if isinstance(message_sources, list):
                    for source in message_sources:
                        if isinstance(source, dict) and "document_title" not in source:
                            source["document_title"] = source.pop("title", "Document")
            history.append(
                Message(
                    id=str(message.id),
                    role=message.role,
                    content=message.content,
                    mode=current_mode,
                    sources=message_sources,
                    feedback=message.feedback,
                    created_at=message.created_at,
                )
            )
        return history

    async def submit_feedback(self, message_id: str, feedback_type: str) -> bool:
        try:
            feedback_enum = FeedbackType(feedback_type.upper())
            result = await self.conversation_repo.set_feedback(int(message_id), feedback_enum)
            return result is not None
        except (ValueError, KeyError) as e:
            logger.error("Invalid feedback type %r: %s", feedback_type, e)
            return False

    async def clear_conversation(self, session_id: str) -> bool:
        conversation = await self.conversation_repo.get_by_session_id(session_id)
        if not conversation:
            return False
        await self.conversation_repo.end_conversation(conversation.id)
        return True

    def _build_contextual_query(self, current_message: str, history: list[dict[str, str]]) -> str:
        if not history:
            return current_message
        msg_lower = current_message.lower().strip()
        word_count = len(current_message.split())
        explicit_followup = any(msg_lower.startswith(s) for s in _FOLLOWUP_STARTERS)
        pronoun_followup = word_count <= 4 and any(msg_lower.startswith(p) for p in _FOLLOWUP_PRONOUNS)
        if explicit_followup or pronoun_followup:
            last_user = next((m["content"] for m in reversed(history) if m.get("role") == "user"), None)
            if last_user and last_user != current_message:
                return f"{last_user} {current_message}"
        return current_message

    def _format_source(self, source: dict[str, Any]) -> dict[str, Any]:
        return {
            "document_id": source.get("metadata", {}).get("document_id", 0),
            "title": source.get("metadata", {}).get("title", ""),
            "chunk_index": source.get("metadata", {}).get("chunk_index", 0),
            "content": source.get("content", "")[:500],
            "relevance_score": source.get("relevance_score", 0.0),
        }