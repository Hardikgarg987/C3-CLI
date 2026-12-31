"""
AgentEngine — the orchestrator of C3.

This is the most critical file in the entire codebase.

The engine is a deterministic state machine wrapping a non-deterministic
LLM kernel. It implements the agentic loop:

    User input → LLM → Tool calls → Execute tools → Feed results back → Repeat

Key design decisions:
1. State machine with validated transitions (not a while True loop)
2. Event-driven (emits events, never calls UI directly)
3. Turn budgets (circuit breakers against infinite loops)
4. Retry with exponential backoff for transient errors
5. Interrupt handling (Ctrl+C is graceful, not a crash)
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from c3.core.errors import (
    EngineStateError,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderInvalidRequestError,
    ProviderRateLimitError,
)
from c3.core.events import EngineEvent, EventBus
from c3.core.pipeline import ToolExecutionPipeline
from c3.core.state import EngineState, TurnState
from c3.tools.result import ToolResult

if TYPE_CHECKING:
    from c3.config.settings import C3Settings
    from c3.context.manager import ContextManager
    from c3.core.conversation import Conversation
    from c3.permissions.manager import PermissionManager
    from c3.providers.base import BaseProvider, ProviderResponse
    from c3.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


class AgentEngine:
    """
    The orchestrator — a deterministic state machine wrapping
    a non-deterministic LLM kernel.

    98% of this code is deterministic infrastructure.
    The LLM decides WHAT to do. This engine decides HOW and WHEN.

    Usage:
        engine = AgentEngine(provider, tools, permissions, context, events, settings)
        await engine.run_turn("read the README.md and summarize it")
    """

    def __init__(
        self,
        provider: BaseProvider,
        tool_registry: ToolRegistry,
        permission_manager: PermissionManager,
        context_manager: ContextManager,
        event_bus: EventBus,
        settings: C3Settings,
    ) -> None:
        self._provider = provider
        self._tool_registry = tool_registry
        self._context = context_manager
        self._events = event_bus
        self._settings = settings

        # Build the tool execution pipeline
        self._pipeline = ToolExecutionPipeline(
            tool_registry=tool_registry,
            permission_manager=permission_manager,
            event_bus=event_bus,
            max_output_chars=settings.tool_output_max_chars,
            timeout_seconds=settings.tool_timeout_seconds,
        )

        # State machine
        self._state = EngineState.IDLE
        self._turn: TurnState | None = None
        self._pending: asyncio.Task[str | None] | None = None

        # Conversation (initialized externally or lazily)
        self._conversation: Conversation | None = None

    # ── Public API ───────────────────────────────────────────

    @property
    def conversation(self) -> Conversation:
        """Access the conversation. Raises if not initialized."""
        if self._conversation is None:
            raise EngineStateError("Conversation not initialized. Call set_conversation() first.")
        return self._conversation

    def set_conversation(self, conversation: Conversation) -> None:
        """Set the conversation for this engine session."""
        self._conversation = conversation

    @property
    def state(self) -> EngineState:
        """Current engine state (read-only)."""
        return self._state

    @property
    def current_turn(self) -> TurnState | None:
        """Current turn state, if a turn is in progress."""
        return self._turn

    async def run_turn(self, user_input: str) -> str | None:
        """
        Process one user message through the full agentic cycle.

        This is the ONLY public entry point for running the engine.
        Everything else is internal machinery.

        Args:
            user_input: The user's message.

        Returns:
            The assistant's final text response, or None if interrupted.

        Raises:
            EngineStateError: If the engine is not in IDLE state.
            ProviderAuthError: If authentication fails (non-retryable).
        """
        if self._state != EngineState.IDLE:
            raise EngineStateError(
                f"Cannot start a turn: engine is in state '{self._state.value}', expected 'idle'"
            )

        # Initialize the turn
        self._turn = TurnState(
            max_tool_calls=self._settings.max_tool_calls_per_turn,
            max_llm_rounds=self._settings.max_llm_rounds_per_turn,
        )

        self._transition(EngineState.PROCESSING)
        self._events.emit(EngineEvent.TURN_START, {"turn_id": self._turn.turn_id})

        final_response: str | None = None

        try:
            # Add user message to conversation
            self.conversation.add_user(user_input)

            # Run the agentic loop
            self._pending = asyncio.create_task(self._agentic_loop())
            try:
                final_response = await self._pending
            except asyncio.CancelledError:
                if not self._turn.interrupted:
                    raise
                raise InterruptedError from None
            finally:
                self._pending = None

        except InterruptedError:
            self._events.emit(EngineEvent.INTERRUPT)
            self.conversation.add_assistant("[Interrupted by user]")
            logger.info("Turn interrupted by user")

        except ProviderError:
            # Surface provider failures to the CLI without saving diagnostics in model context.
            self._transition(EngineState.ERROR)
            raise

        except Exception as e:
            self._transition(EngineState.ERROR)
            self._events.emit(EngineEvent.TURN_ERROR, {"error": str(e), "retryable": False})
            logger.exception("Unhandled error in agentic loop")
            self.conversation.add_assistant("[Turn stopped unexpectedly.]")

        finally:
            # Always emit turn complete and return to IDLE
            if self._turn:
                self._events.emit(EngineEvent.TURN_COMPLETE, self._turn.summary())
            self._safe_transition(EngineState.IDLE)
            self._turn = None

        return final_response

    def interrupt(self) -> None:
        """
        Request a graceful interrupt of the current turn.

        Called by the UI on Ctrl+C. Sets the interrupt flag —
        the agentic loop checks this flag at every iteration.
        """
        if self._turn:
            self._turn.interrupted = True
            # Do not abandon a thread waiting for permission input.
            if self._pending and self._state in {EngineState.AWAITING_LLM, EngineState.COMPACTING}:
                self._pending.cancel()
            logger.info("Interrupt requested for turn %s", self._turn.turn_id)

    # ── The Agentic Loop ─────────────────────────────────────

    async def _agentic_loop(self) -> str | None:
        """
        The core agentic loop. Runs until:
        1. LLM returns a text response (no tool calls) → done
        2. Turn budget exhausted → forced stop
        3. User interrupts → raise InterruptedError
        4. Unrecoverable error → raise

        Returns:
            The final text response from the assistant.
        """
        assert self._turn is not None

        while True:
            # ── Guard: Interrupt check ───────────────────────
            if self._turn.interrupted:
                raise InterruptedError("Turn interrupted by user")

            # ── Guard: Budget check ──────────────────────────
            if self._turn.budget_exhausted:
                self._events.emit(EngineEvent.TURN_BUDGET_WARNING, {
                    "tool_calls": self._turn.tool_calls_made,
                    "llm_rounds": self._turn.llm_rounds_made,
                    "remaining_tools": self._turn.tool_calls_remaining,
                    "remaining_rounds": self._turn.llm_rounds_remaining,
                })
                budget_msg = (
                    "[Turn budget exhausted. "
                    f"Made {self._turn.tool_calls_made} tool calls and "
                    f"{self._turn.llm_rounds_made} LLM rounds. "
                    "Stopping to prevent runaway execution.]"
                )
                self.conversation.add_assistant(budget_msg)
                self._transition(EngineState.RESPONDING)
                return budget_msg

            # ── Guard: Context window check ──────────────────
            if self._context.should_compact(self.conversation):
                await self._do_compaction()

            if self._turn.interrupted:
                raise InterruptedError
            # ── Call LLM ─────────────────────────────────────
            self._transition(EngineState.AWAITING_LLM)
            self._turn.record_llm_round()

            response = await self._call_provider_with_retry()
            if self._turn.interrupted:
                raise InterruptedError

            # ── Branch: Tool calls or text response? ─────────
            if response.has_tool_calls:
                self._events.emit(EngineEvent.LLM_STREAM_END, {"text": response.text or ""})
                # LLM wants to call tools
                self._events.emit(EngineEvent.LLM_TOOL_CALLS, {
                    "tool_calls": [
                        {"name": tc.name, "arguments": tc.arguments}
                        for tc in response.tool_calls
                    ]
                })
                await self._handle_tool_calls(response)
                if any(r.denied and r.tool_name in {"file_write", "file_edit"}
                       for r in self._turn.tool_results):
                    self._transition(EngineState.RESPONDING)
                    notice = "Write declined. That change was not applied. Turn stopped."
                    self.conversation.add_assistant(notice)
                    return notice
                # Loop continues — send tool results back to LLM

            else:
                # Final text response — turn is complete
                self._transition(EngineState.RESPONDING)
                text = response.text or ""
                self.conversation.add_assistant(text)
                self._events.emit(EngineEvent.LLM_STREAM_END, {"text": text})

                # Update context usage
                self._events.emit(
                    EngineEvent.CONTEXT_USAGE,
                    {
                        "used_tokens": self._context.get_usage(self.conversation).used_tokens,
                        "max_tokens": self._context.get_usage(self.conversation).max_tokens,
                        "percentage": self._context.get_usage(self.conversation).percentage,
                    },
                )

                return text

    # ── Tool Call Handling ────────────────────────────────────

    async def _handle_tool_calls(self, response: ProviderResponse) -> None:
        """
        Process all tool calls from a single LLM response.

        Steps:
        1. Add the assistant's tool-call message to conversation
        2. Execute each tool call through the pipeline
        3. Add all tool results to conversation
        """
        assert self._turn is not None

        self._transition(EngineState.TOOL_DISPATCHING)

        # Add the assistant's tool-call message (with optional text)
        self.conversation.add_assistant_tool_calls(
            response.tool_calls,
            content=response.text,
        )

        stopped = False
        # Execute each tool call
        for tool_call in response.tool_calls:
            # Complete pending call IDs without performing work after a stop.
            if stopped or self._turn.interrupted:
                self.conversation.add_tool_result(ToolResult.permission_denied(
                    tool_call_id=tool_call.id, tool_name=tool_call.name))
                continue

            # Check tool budget
            if self._turn.tool_calls_made >= self._turn.max_tool_calls:
                logger.warning("Tool call budget exhausted, skipping remaining calls")

                result = ToolResult.fail(
                    error="Tool call budget exhausted for this turn.",
                    tool_call_id=tool_call.id,
                    tool_name=tool_call.name,
                )
                self.conversation.add_tool_result(result)
                continue

            # Execute through pipeline
            if self._state == EngineState.EXECUTING_TOOL:
                self._transition(EngineState.TOOL_DISPATCHING)
            self._transition(EngineState.EXECUTING_TOOL)
            result = await self._pipeline.execute(tool_call, turn=self._turn)
            self._turn.record_tool_call()
            self._turn.tool_results.append(result)
            stopped = result.denied and tool_call.name in {"file_edit", "file_write"}

            # Add result to conversation
            self.conversation.add_tool_result(result)

        # Back to PROCESSING for the next LLM call
        if self._turn.interrupted:
            raise InterruptedError
        self._transition(EngineState.PROCESSING)

    # ── LLM Communication ────────────────────────────────────

    async def _call_provider_with_retry(self) -> ProviderResponse:
        """
        Call the LLM with exponential backoff retry.

        Retries on: connection errors, rate limits.
        Does NOT retry on: auth errors, invalid requests.
        """
        assert self._turn is not None

        messages = self.conversation.get_messages()
        tools = self._tool_registry.get_schemas()

        self._events.emit(EngineEvent.LLM_STREAM_START)

        max_retries = self._settings.provider_max_retries
        base_delay = self._settings.provider_base_delay

        streamed = False

        def forward(token: str) -> None:
            nonlocal streamed
            streamed = True
            self._on_stream_token(token)

        for attempt in range(max_retries + 1):
            try:
                response = await self._provider.chat(
                    messages=messages,
                    tools=tools if tools else None,
                    stream_callback=forward,
                )
                return response

            except ProviderConnectionError as e:
                if streamed or attempt == max_retries:
                    raise
                delay = base_delay * (2 ** attempt)
                self._events.emit(EngineEvent.TURN_ERROR, {
                    "error": f"Connection failed (attempt {attempt + 1}/{max_retries + 1}): {e}",
                    "retryable": True,
                })
                logger.warning(
                    "Provider connection failed (attempt %d/%d), retrying in %.1fs",
                    attempt + 1,
                    max_retries + 1,
                    delay,
                )
                await asyncio.sleep(delay)

            except ProviderRateLimitError as e:
                if streamed or attempt == max_retries:
                    raise
                if e.retry_after and e.retry_after > 30:
                    raise
                delay = e.retry_after or (base_delay * (2 ** attempt))
                self._events.emit(EngineEvent.TURN_ERROR, {
                    "error": f"Rate limited, retrying in {delay:.1f}s",
                    "retryable": True,
                })
                logger.warning("Rate limited, waiting %.1fs", delay)
                await asyncio.sleep(delay)

            except (ProviderAuthError, ProviderInvalidRequestError):
                # Non-retryable errors
                raise

        # Should not reach here, but just in case
        raise ProviderConnectionError(
            provider=self._provider.model_name,
            host="unknown",
            cause="All retries exhausted",
        )

    def _on_stream_token(self, token: str) -> None:
        """Callback for streaming tokens from the LLM."""
        self._events.emit(EngineEvent.LLM_STREAM_TOKEN, {"token": token})

    # ── Context Compaction ───────────────────────────────────

    async def _do_compaction(self) -> None:
        """Compact conversation history to free context window space."""
        self._transition(EngineState.COMPACTING)
        self._events.emit(EngineEvent.COMPACTION_START)

        result = await self._context.compact(
            conversation=self.conversation,
            provider=self._provider,
        )

        self._events.emit(EngineEvent.COMPACTION_COMPLETE, {
            "messages_removed": result.messages_removed,
            "old_tokens": result.old_tokens,
            "new_tokens": result.new_tokens,
            "savings_pct": result.savings_percentage,
        })

        # Return to PROCESSING to continue the turn
        self._transition(EngineState.PROCESSING)

    # ── State Machine ────────────────────────────────────────

    def _transition(self, new_state: EngineState) -> None:
        """
        Transition to a new state with validation.

        Validates the transition is legal, updates state, emits event.
        Illegal transitions raise EngineStateError.
        """
        old_state = self._state

        # Validate the transition
        EngineState.validate_transition(old_state, new_state)

        # Update state
        self._state = new_state

        # Emit event
        self._events.emit(EngineEvent.STATE_CHANGED, {
            "from": old_state.value,
            "to": new_state.value,
            "turn_id": self._turn.turn_id if self._turn else None,
        })

        logger.debug("State: %s → %s", old_state.value, new_state.value)

    def _safe_transition(self, new_state: EngineState) -> None:
        """
        Transition without validation — used in finally blocks
        where we need to guarantee reaching IDLE regardless of
        what state we're in.
        """
        old_state = self._state
        self._state = new_state
        self._events.emit(EngineEvent.STATE_CHANGED, {
            "from": old_state.value,
            "to": new_state.value,
            "turn_id": self._turn.turn_id if self._turn else None,
        })
