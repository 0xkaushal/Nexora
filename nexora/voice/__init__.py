"""
nexora.voice
------------
Voice capabilities for Nexora agent.

Phase 6.5 — Voice as an optional I/O layer on top of the core agent runtime.

The voice module provides:
- Speech-to-Text (STT) integration via Pipecat
- Text-to-Speech (TTS) integration via Pipecat
- Bridge between Pipecat pipeline and LangGraph agent
- Support for Indic languages via Sarvam AI

Architecture principle:
    Voice is an I/O layer. The core agent graph remains unchanged.
    All voice sessions produce standard Episode traces for learning.

Usage:
    # Core agent (unchanged)
    from nexora.agent.runtime import build_graph
    graph = build_graph(llm)
    
    # Voice wrapper (optional)
    from nexora.voice.interface import VoiceAgent
    agent = VoiceAgent(graph)
    await agent.run()
"""

from nexora.voice.processors import NexoraLangGraphProcessor

__version__ = "0.1.0"
__all__ = ["NexoraLangGraphProcessor"]
