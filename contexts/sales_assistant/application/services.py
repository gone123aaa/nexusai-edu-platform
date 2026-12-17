"""Application services for the sales assistant context."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace

from contexts.sales_assistant.domain.models import (
    ChatFacts,
    ContactCandidate,
    ConversationState,
    CourseCard,
    DirectionStep,
    FallbackReason,
    FaqHit,
    Intent,
    IntentDecision,
    LeadDraft,
    SubjectOption,
    SubjectSelection,
    SubjectTree,
)
from contexts.sales_assistant.domain.ports import (
    ConversationLogRepository,
    ConversationStatePort,
    CourseCatalogPort,
    FaqRetrieverPort,
    IntentClassifierPort,
    LeadRepository,
    ReplyGeneratorPort,
    SubjectTreePort,
    VipReportPort,
)
from contexts.sales_assistant.domain.rules import (
    apply_hints,
    build_options,
    direction_prompt,
    extract_valid_contacts,
    fallback_text,
    has_invalid_phone_attempt,
    intent_direction_for,
    next_step,
    remember_assistant_message,
    remember_courses,
    remember_user_message,
    selection_for,
)
from shared.common.exception.base import BadRequestError, LLMUnavailableError


@dataclass(frozen=True)
class ChatDelta:
    text: str


@dataclass(frozen=True)
class ChatDone:
    message_id: str
    intent: Intent
    subject: SubjectSelection | None
    options: tuple[SubjectOption, ...]
    courses: tuple[CourseCard, ...]
    sources: tuple[FaqHit, ...]
    lead_captured: bool


@dataclass
class _Plan:
    intent: Intent
    fixed_text: str | None = None
    reply_stream: Iterator[str] | None = None
    sources: tuple[FaqHit, ...] = ()
    lead_captured: bool = False
    courses: tuple[CourseCard, ...] = ()


class SubjectTreeService:
    """Read-only use case: return the single classification tree (D-20)."""

    def __init__(self, tree_port: SubjectTreePort) -> None:
        self._tree_port = tree_port

    def get_tree(self) -> SubjectTree:
        return self._tree_port.load()


class SalesChatService:
    """One marketing chat turn: classify -> route -> stream reply -> log turn.

    `prepare()` performs every fallible step that happens before streaming
    (classification, catalog / FAQ lookups, lead capture), so the interface can
    still answer with a plain JSON error. `PreparedChat.events()` streams the
    answer and only then writes the user + assistant pair to the conversation
    log (D-29).
    """

    def __init__(
        self,
        *,
        tree_port: SubjectTreePort,
        classifier: IntentClassifierPort,
        catalog: CourseCatalogPort,
        faq_retriever: FaqRetrieverPort,
        reply_generator: ReplyGeneratorPort,
        lead_repository: LeadRepository,
        vip_reporter: VipReportPort,
        conversation_log: ConversationLogRepository,
        state_store: ConversationStatePort,
        faq_score_threshold: float = 0.5,
        faq_top_k: int = 3,
    ) -> None:
        self._tree_port = tree_port
        self._classifier = classifier
        self._catalog = catalog
        self._faq = faq_retriever
        self._replier = reply_generator
        self._leads = lead_repository
        self._vip = vip_reporter
        self._log = conversation_log
        self._state = state_store
        self._faq_score_threshold = faq_score_threshold
        self._faq_top_k = faq_top_k

    def prepare(self, conversation_id: str, message: str) -> PreparedChat:
        normalized = (message or "").strip()
        if not normalized:
            raise BadRequestError("消息不能为空")

        state = self._state.load(conversation_id)
        decision: IntentDecision = self._classifier.classify(normalized, state)
        state = remember_user_message(state, normalized)
        tree = self._tree_port.load()

        # The classifier may return slot hints with any intent (e.g. course_intro
        # for "人工智能有哪些课"); fold them in so we ask for the missing level
        # instead of repeating the parent question.
        state = apply_hints(tree, state, decision.parent_hint, decision.child_hint)

        routed_intent = decision.intent
        if routed_intent is Intent.DIRECTION_GUIDE and next_step(state) is DirectionStep.READY:
            routed_intent = Intent.COURSE_INTRO

        # Persist any valid phone / WeChat included alongside a regular question
        # so leads are never dropped when the classifier routes to FAQ or course intro.
        side_lead_captured = False
        if routed_intent is not Intent.LEAD_CAPTURE:
            valid_contacts = extract_valid_contacts(normalized)
            if valid_contacts:
                self._capture_contact(conversation_id, tree, state, valid_contacts[0], normalized)
                state = replace(state, lead_captured=True)
                side_lead_captured = True

        plan = self._route(
            conversation_id,
            tree,
            state,
            normalized,
            routed_intent,
            faq_query=decision.rewritten_query or None,
        )
        if side_lead_captured:
            plan.lead_captured = True
        state = replace(
            state,
            last_intent=plan.intent,
            lead_captured=state.lead_captured or plan.lead_captured,
        )
        self._state.save(state)

        subject = selection_for(tree, state)
        options = build_options(tree, state) if plan.intent is Intent.DIRECTION_GUIDE else ()
        return PreparedChat(
            service=self,
            conversation_id=conversation_id,
            message=normalized,
            intent=plan.intent,
            subject=subject,
            options=options,
            courses=plan.courses,
            sources=plan.sources,
            lead_captured=plan.lead_captured,
            fixed_text=plan.fixed_text,
            reply_stream=plan.reply_stream,
        )

    def _route(
        self,
        conversation_id: str,
        tree: SubjectTree,
        state: ConversationState,
        message: str,
        intent: Intent,
        *,
        faq_query: str | None = None,
    ) -> _Plan:
        if intent is Intent.DIRECTION_GUIDE:
            return _Plan(intent=intent, fixed_text=direction_prompt(tree, state))

        if intent is Intent.COURSE_INTRO:
            selection = selection_for(tree, state)
            if selection is None:
                return _Plan(
                    intent=Intent.DIRECTION_GUIDE, fixed_text=direction_prompt(tree, state)
                )
            courses = tuple(self._catalog.list_courses(selection))
            if not courses:
                return _Plan(
                    intent=Intent.COURSE_INTRO,
                    fixed_text=fallback_text(FallbackReason.NO_MATCH_COURSES),
                )
            facts = ChatFacts(
                intent=Intent.COURSE_INTRO,
                message=message,
                state=state,
                selection=selection,
                courses=courses,
            )
            return _Plan(
                intent=Intent.COURSE_INTRO,
                reply_stream=self._replier.stream_reply(facts),
                courses=courses,
            )

        if intent in (Intent.ENROLLMENT_FAQ, Intent.STUDY_FAQ):
            query = faq_query or message
            hits = tuple(
                hit
                for hit in self._faq.search(query, top_k=self._faq_top_k)
                if hit.score >= self._faq_score_threshold
            )
            if not hits:
                return _Plan(
                    intent=intent,
                    fixed_text=fallback_text(FallbackReason.FAQ_NO_CONFIDENCE),
                )
            facts = ChatFacts(
                intent=intent,
                message=message,
                state=state,
                selection=selection_for(tree, state),
                faq_hits=hits,
            )
            return _Plan(
                intent=intent,
                reply_stream=self._replier.stream_reply(facts),
                sources=hits,
            )

        if intent is Intent.LEAD_CAPTURE:
            contacts = extract_valid_contacts(message)
            if not contacts:
                if has_invalid_phone_attempt(message):
                    return _Plan(
                        intent=Intent.LEAD_CAPTURE,
                        fixed_text=(
                            "这个手机号格式好像不太对（应为 11 位中国大陆手机号），"
                            "请检查后再发一次，或者留下微信号也可以。"
                        ),
                    )
                return _Plan(
                    intent=Intent.LEAD_CAPTURE,
                    fixed_text=fallback_text(FallbackReason.NEED_CONTACT),
                )
            self._capture_contact(conversation_id, tree, state, contacts[0], message)
            return _Plan(
                intent=Intent.LEAD_CAPTURE,
                fixed_text="已经记下你的联系方式，老师会尽快联系你。",
                lead_captured=True,
            )

        raise BadRequestError(f"不支持的意图: {intent}")

    def _capture_contact(
        self,
        conversation_id: str,
        tree: SubjectTree,
        state: ConversationState,
        contact: ContactCandidate,
        remark: str,
    ) -> None:
        lead = self._leads.upsert(
            LeadDraft(
                contact_type=contact.contact_type,
                contact_value=contact.contact_value,
                intent_direction=intent_direction_for(tree, state),
                remark=remark,
            ),
            conversation_id=conversation_id,
        )
        self._vip.report(lead)

    def _finish_turn(
        self,
        *,
        conversation_id: str,
        user_message: str,
        assistant_message: str,
        intent: Intent,
        subject: SubjectSelection | None,
        sources: tuple[FaqHit, ...],
        courses: tuple[CourseCard, ...],
    ) -> str:
        source_payload = [
            {
                "faqId": hit.faq_id,
                "title": hit.title,
                "snippet": hit.snippet,
                "score": hit.score,
            }
            for hit in sources
        ]
        meta = {"intent": intent.value, "subject": _subject_meta(subject)}
        message_id = self._log.append_turn(
            conversation_id=conversation_id,
            user_message=user_message,
            assistant_message=assistant_message,
            sources=source_payload,
            meta=meta,
        )
        state = self._state.load(conversation_id)
        state = remember_assistant_message(state, assistant_message)
        if courses:
            state = remember_courses(state, courses)
        self._state.save(state)
        return message_id


class PreparedChat:
    """A prepared turn: stream deltas, then log and emit the done event."""

    def __init__(
        self,
        *,
        service: SalesChatService,
        conversation_id: str,
        message: str,
        intent: Intent,
        subject: SubjectSelection | None,
        options: tuple[SubjectOption, ...],
        courses: tuple[CourseCard, ...],
        sources: tuple[FaqHit, ...],
        lead_captured: bool,
        fixed_text: str | None,
        reply_stream: Iterator[str] | None,
    ) -> None:
        self._service = service
        self._conversation_id = conversation_id
        self._message = message
        self._intent = intent
        self._subject = subject
        self._options = options
        self._courses = courses
        self._sources = sources
        self._lead_captured = lead_captured
        self._fixed_text = fixed_text
        self._reply_stream = reply_stream

    def events(self) -> Iterator[ChatDelta | ChatDone]:
        parts: list[str] = []
        if self._fixed_text is not None:
            parts.append(self._fixed_text)
            yield ChatDelta(text=self._fixed_text)
        else:
            if self._reply_stream is None:
                raise LLMUnavailableError("缺少回复生成器")
            for chunk in self._reply_stream:
                if not chunk:
                    continue
                parts.append(chunk)
                yield ChatDelta(text=chunk)

        assistant_message = "".join(parts).strip()
        if not assistant_message:
            raise LLMUnavailableError("大模型未返回内容")

        message_id = self._service._finish_turn(
            conversation_id=self._conversation_id,
            user_message=self._message,
            assistant_message=assistant_message,
            intent=self._intent,
            subject=self._subject,
            sources=self._sources,
            courses=self._courses,
        )
        yield ChatDone(
            message_id=message_id,
            intent=self._intent,
            subject=self._subject,
            options=self._options,
            courses=self._courses,
            sources=self._sources,
            lead_captured=self._lead_captured,
        )


def _subject_meta(subject: SubjectSelection | None) -> dict[str, str] | None:
    if subject is None:
        return None
    return {
        "parentId": subject.parent_id,
        "parentTitle": subject.parent_title,
        "childId": subject.child_id,
        "childTitle": subject.child_title,
    }
