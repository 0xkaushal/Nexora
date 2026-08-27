"""
nexora.voice.mock_services
---------------------------
Mock STT and TTS services for testing the voice pipeline.

These are simple Pipecat processors that simulate speech services
without requiring real API calls. Useful for:
- Testing the pipeline integration
- Development without API keys
- Unit testing
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from pipecat.frames.frames import Frame, TextFrame, AudioRawFrame
from pipecat.processors.frame_processor import FrameProcessor

logger = logging.getLogger(__name__)


class MockSTTService(FrameProcessor):
    """
    Mock Speech-to-Text service for testing.
    
    Instead of real audio processing, this takes predefined text
    and outputs it as if it came from STT.
    
    Usage in tests:
        mock_stt = MockSTTService(text="Run the tests")
        await mock_stt.start()
        # Will output TextFrame("Run the tests")
    """
    
    def __init__(self, text: str, delay_ms: float = 100, **kwargs):
        """
        Initialize mock STT.
        
        Args:
            text: Text to output (simulating transcription)
            delay_ms: Artificial delay to simulate processing time
            **kwargs: Additional FrameProcessor arguments
        """
        super().__init__(**kwargs)
        self.text = text
        self.delay_ms = delay_ms
        self._started = False
        
        logger.info(f"MockSTTService initialized with text: '{text[:50]}...'")
    
    async def process_frame(self, frame: Frame, direction):
        """Process frames - emit text on start."""
        await super().process_frame(frame, direction)
        
        # When pipeline starts, emit our mock transcription
        if not self._started and hasattr(frame, '__class__'):
            if frame.__class__.__name__ == 'StartFrame':
                self._started = True
                
                # Simulate processing delay
                await asyncio.sleep(self.delay_ms / 1000.0)
                
                logger.info(f"MockSTT: Emitting transcription: '{self.text[:50]}...'")
                await self.push_frame(TextFrame(text=self.text))
        
        # Pass through other frames
        await self.push_frame(frame, direction)


class MockTTSService(FrameProcessor):
    """
    Mock Text-to-Speech service for testing.
    
    Instead of real speech synthesis, this captures text
    and stores it for verification.
    
    Usage in tests:
        mock_tts = MockTTSService()
        
        # After pipeline runs
        print(mock_tts.synthesized_text)  # What would be spoken
    """
    
    def __init__(self, delay_ms: float = 50, **kwargs):
        """
        Initialize mock TTS.
        
        Args:
            delay_ms: Artificial delay to simulate synthesis time
            **kwargs: Additional FrameProcessor arguments
        """
        super().__init__(**kwargs)
        self.delay_ms = delay_ms
        self.synthesized_text: list[str] = []
        
        logger.info("MockTTSService initialized")
    
    async def process_frame(self, frame: Frame, direction):
        """Process frames - capture text and simulate synthesis."""
        await super().process_frame(frame, direction)
        
        if isinstance(frame, TextFrame):
            text = frame.text
            
            # Simulate synthesis delay
            await asyncio.sleep(self.delay_ms / 1000.0)
            
            logger.info(f"MockTTS: Would synthesize: '{text[:50]}...'")
            self.synthesized_text.append(text)
            
            # In a real TTS, we'd emit AudioRawFrame here
            # For mock, we just log it
            logger.info(f"MockTTS: Synthesis complete ({len(text)} chars)")
        
        # Pass through other frames
        await self.push_frame(frame, direction)
    
    def get_all_text(self) -> str:
        """Get all synthesized text concatenated."""
        return " ".join(self.synthesized_text)
    
    def clear(self):
        """Clear captured text."""
        self.synthesized_text.clear()
