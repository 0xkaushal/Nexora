#!/usr/bin/env python3
"""
Demo: Voice Pipeline with Mock STT/TTS

This demonstrates the complete voice pipeline flow:
    Mock STT → NexoraLangGraphProcessor → Mock TTS

This proves the integration works without requiring:
- Real audio input/output
- API keys for STT/TTS services
- Network calls

Run:
    python -m nexora.voice.demo_mock
"""

import asyncio
import logging
import sys
from pathlib import Path

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S"
)

# Reduce Pipecat noise
logging.getLogger("pipecat").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


async def run_demo():
    """Run the mock voice pipeline demo."""
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.runner import PipelineRunner
    from pipecat.pipeline.task import PipelineTask
    
    from nexora.agent.runtime import build_graph
    from nexora.agent.llm import build_llm
    from nexora.voice.processors import NexoraLangGraphProcessor
    from nexora.voice.mock_services import MockSTTService, MockTTSService
    
    logger.info("=" * 70)
    logger.info("Voice Pipeline Demo - Mock STT/TTS")
    logger.info("=" * 70)
    
    # 1. Build Nexora agent (core - unchanged)
    logger.info("\n[1/5] Building Nexora agent...")
    try:
        llm = build_llm()
        graph = build_graph(llm)
        logger.info("✓ Nexora agent built successfully")
    except Exception as e:
        logger.error(f"✗ Failed to build agent: {e}")
        return
    
    # 2. Create mock STT (simulates user speaking)
    logger.info("\n[2/5] Creating mock STT service...")
    user_input = "List the files in the current directory"
    mock_stt = MockSTTService(text=user_input)
    logger.info(f"✓ Mock STT will transcribe: '{user_input}'")
    
    # 3. Create Nexora processor (bridge)
    logger.info("\n[3/5] Creating Nexora voice processor...")
    processor = NexoraLangGraphProcessor(graph)
    logger.info("✓ Voice processor created")
    
    # 4. Create mock TTS (simulates speech output)
    logger.info("\n[4/5] Creating mock TTS service...")
    mock_tts = MockTTSService()
    logger.info("✓ Mock TTS created")
    
    # 5. Build and run pipeline
    logger.info("\n[5/5] Building voice pipeline...")
    logger.info("\nPipeline flow:")
    logger.info("  Mock STT → Nexora Processor → Nexora Agent → Mock TTS")
    logger.info("")
    
    try:
        # Build pipeline
        pipeline = Pipeline([
            mock_stt,      # Simulated audio → text
            processor,     # Text → Nexora agent → result text
            mock_tts,      # Result text → simulated audio
        ])
        
        # Create task
        task = PipelineTask(pipeline)
        
        # Run
        logger.info("Starting pipeline...\n")
        logger.info("-" * 70)
        
        runner = PipelineRunner()
        
        # Run with timeout (since we're not waiting for real audio)
        await asyncio.wait_for(runner.run(task), timeout=30.0)
        
    except asyncio.TimeoutError:
        logger.info("\n" + "-" * 70)
        logger.info("Pipeline timeout (expected for mock)")
    except Exception as e:
        logger.error(f"\nPipeline error: {e}", exc_info=True)
        return
    
    # Show results
    logger.info("\n" + "=" * 70)
    logger.info("Results")
    logger.info("=" * 70)
    
    logger.info(f"\n[Input] User said:")
    logger.info(f"  {user_input}")
    
    logger.info(f"\n[Output] Agent responded:")
    if mock_tts.synthesized_text:
        for i, text in enumerate(mock_tts.synthesized_text, 1):
            logger.info(f"  {i}. {text[:200]}...")
    else:
        logger.info("  (no response captured)")
    
    logger.info("\n" + "=" * 70)
    logger.info("Demo complete!")
    logger.info("=" * 70)


async def run_simple_test():
    """Simplified test without full pipeline - just processor."""
    from nexora.agent.runtime import build_graph
    from nexora.agent.llm import build_llm
    from nexora.voice.processors import NexoraLangGraphProcessor
    from pipecat.frames.frames import TextFrame
    
    logger.info("=" * 70)
    logger.info("Simple Voice Test - Direct Processor")
    logger.info("=" * 70)
    
    # Build agent
    logger.info("\n[1/3] Building Nexora agent...")
    llm = build_llm()
    graph = build_graph(llm)
    logger.info("✓ Agent built")
    
    # Create processor
    logger.info("\n[2/3] Creating voice processor...")
    processor = NexoraLangGraphProcessor(graph)
    
    # Capture output
    output_frames = []
    async def capture(frame, direction=None):
        output_frames.append(frame)
    processor.push_frame = capture
    
    logger.info("✓ Processor created")
    
    # Test with simple input
    logger.info("\n[3/3] Testing with input...")
    user_input = "List the files in the current directory"
    logger.info(f"Input: {user_input}")
    
    input_frame = TextFrame(text=user_input)
    await processor._handle_text_frame(input_frame)
    
    # Show result
    logger.info("\n" + "=" * 70)
    logger.info("Result")
    logger.info("=" * 70)
    
    text_frames = [f for f in output_frames if isinstance(f, TextFrame)]
    if text_frames:
        logger.info(f"\n{text_frames[0].text}")
    else:
        logger.info("\n(no text output)")
    
    logger.info("\n" + "=" * 70)


def main():
    """Main entry point."""
    if len(sys.argv) > 1 and sys.argv[1] == "--simple":
        # Simple test mode (faster)
        asyncio.run(run_simple_test())
    else:
        # Full pipeline demo
        asyncio.run(run_demo())


if __name__ == "__main__":
    main()
