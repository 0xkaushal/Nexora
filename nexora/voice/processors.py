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

# Will implement NexoraLangGraphProcessor in next step
