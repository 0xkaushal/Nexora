"""
nexora.voice.processors
-----------------------
Custom Pipecat processors for Nexora.

The key processor is NexoraLangGraphProcessor, which bridges
Pipecat's frame-based pipeline to Nexora's LangGraph agent runtime.

Flow:
    TextFrame (from STT)
        ↓
    NexoraLangGraphProcessor
        ↓
    LangGraph agent execution
        ↓
    TextFrame (result)
        ↓
    TTS
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from pipecat.frames.frames import Frame, TextFrame, ErrorFrame
from pipecat.processors.frame_processor import FrameProcessor

from nexora.agent.state import AgentState, AgentStatus

if TYPE_CHECKING:
    from langgraph.graph import CompiledStateGraph

logger = logging.getLogger(__name__)


class NexoraLangGraphProcessor(FrameProcessor):
    """
    Bridge between Pipecat pipeline and Nexora LangGraph agent.
    
    This processor:
    1. Receives TextFrame from STT (user's spoken task)
    2. Invokes the Nexora LangGraph agent
    3. Returns TextFrame with the agent's result
    4. Handles errors gracefully
    
    The core agent graph remains completely unchanged.
    This is purely an I/O adapter.
    
    Usage:
        from nexora.agent.runtime import build_graph
        from nexora.agent.llm import get_llm
        
        llm = get_llm()
        graph = build_graph(llm)
        
        processor = NexoraLangGraphProcessor(graph)
        
        # In Pipecat pipeline
        pipeline = Pipeline([
            stt_service,
            processor,  # ← Bridge to Nexora
            tts_service
        ])
    """
    
    def __init__(self, graph: CompiledStateGraph, **kwargs):
        """
        Initialize the processor.
        
        Args:
            graph: Compiled LangGraph agent (from build_graph())
            **kwargs: Additional arguments for FrameProcessor
        """
        super().__init__(**kwargs)
        self.graph = graph
        self._task_count = 0
        
        logger.info("NexoraLangGraphProcessor initialized")
    
    async def process_frame(self, frame: Frame, direction):
        """
        Process frames flowing through the pipeline.
        
        We only care about TextFrame (user input).
        All other frames pass through unchanged.
        """
        # Always call parent first
        await super().process_frame(frame, direction)
        
        # Only process TextFrame (user's spoken input)
        if isinstance(frame, TextFrame):
            await self._handle_text_frame(frame)
        else:
            # Pass through other frame types unchanged
            await self.push_frame(frame, direction)
    
    async def _handle_text_frame(self, frame: TextFrame):
        """
        Handle text input from STT - invoke Nexora agent.
        
        Args:
            frame: TextFrame containing user's spoken task
        """
        user_input = frame.text.strip()
        
        if not user_input:
            logger.warning("Received empty text frame, ignoring")
            return
        
        self._task_count += 1
        task_id = self._task_count
        
        logger.info(f"Task {task_id}: Received text from STT: {user_input[:100]}...")
        
        try:
            # Invoke Nexora agent (unchanged core)
            logger.info(f"Task {task_id}: Invoking Nexora agent")
            
            result = await self.graph.ainvoke({
                "task": user_input,
                "status": AgentStatus.PENDING,
            })
            
            # Extract result
            if isinstance(result, dict):
                output_text = result.get("result", "")
                status = result.get("status", AgentStatus.FAILED)
                errors = result.get("errors", [])
                
                if status == AgentStatus.COMPLETED and output_text:
                    logger.info(f"Task {task_id}: Agent completed successfully")
                    # Return result to TTS
                    await self.push_frame(TextFrame(text=output_text))
                else:
                    # Agent failed or returned no result
                    error_msg = "; ".join(errors) if errors else "No result produced"
                    logger.error(f"Task {task_id}: Agent failed - {error_msg}")
                    await self.push_frame(
                        TextFrame(text=f"I encountered an error: {error_msg}")
                    )
            else:
                logger.error(f"Task {task_id}: Unexpected result type: {type(result)}")
                await self.push_frame(
                    TextFrame(text="I encountered an unexpected error.")
                )
        
        except Exception as e:
            logger.exception(f"Task {task_id}: Exception in agent execution")
            await self.push_frame(
                ErrorFrame(error=str(e))
            )
            await self.push_frame(
                TextFrame(text=f"I encountered an error: {str(e)}")
            )
