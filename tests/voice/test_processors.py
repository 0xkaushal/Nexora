"""
Tests for NexoraLangGraphProcessor.

Phase 6.5.1 - Foundation testing with mock LangGraph.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from pipecat.frames.frames import TextFrame
from nexora.voice.processors import NexoraLangGraphProcessor
from nexora.agent.state import AgentStatus


@pytest.mark.asyncio
async def test_processor_initialization():
    """Processor should initialize with a graph."""
    mock_graph = MagicMock()
    
    processor = NexoraLangGraphProcessor(mock_graph)
    
    assert processor.graph == mock_graph
    assert processor._task_count == 0


@pytest.mark.asyncio
async def test_processor_handles_text_frame():
    """Processor should invoke agent when receiving TextFrame."""
    # Setup mock graph
    mock_graph = AsyncMock()
    mock_graph.ainvoke = AsyncMock(return_value={
        "task": "Test task",
        "result": "Test completed successfully",
        "status": AgentStatus.COMPLETED,
        "errors": []
    })
    
    processor = NexoraLangGraphProcessor(mock_graph)
    
    # Mock push_frame to capture output
    output_frames = []
    async def capture_push(frame, direction=None):
        output_frames.append(frame)
    processor.push_frame = capture_push
    
    # Process text input
    input_frame = TextFrame(text="Run the tests")
    await processor._handle_text_frame(input_frame)
    
    # Verify graph was called
    assert mock_graph.ainvoke.called
    call_args = mock_graph.ainvoke.call_args[0][0]
    assert call_args["task"] == "Run the tests"
    assert call_args["status"] == AgentStatus.PENDING
    
    # Verify output frame
    assert len(output_frames) == 1
    assert isinstance(output_frames[0], TextFrame)
    assert output_frames[0].text == "Test completed successfully"


@pytest.mark.asyncio
async def test_processor_handles_agent_failure():
    """Processor should handle agent failures gracefully."""
    # Setup mock graph that fails
    mock_graph = AsyncMock()
    mock_graph.ainvoke = AsyncMock(return_value={
        "task": "Test task",
        "result": "",
        "status": AgentStatus.FAILED,
        "errors": ["Test execution failed", "No tests found"]
    })
    
    processor = NexoraLangGraphProcessor(mock_graph)
    
    # Mock push_frame to capture output
    output_frames = []
    async def capture_push(frame, direction=None):
        output_frames.append(frame)
    processor.push_frame = capture_push
    
    # Process text input
    input_frame = TextFrame(text="Run the tests")
    await processor._handle_text_frame(input_frame)
    
    # Verify error message returned
    assert len(output_frames) == 1
    assert isinstance(output_frames[0], TextFrame)
    assert "error" in output_frames[0].text.lower()
    assert "Test execution failed" in output_frames[0].text


@pytest.mark.asyncio
async def test_processor_handles_exception():
    """Processor should handle exceptions during agent execution."""
    # Setup mock graph that raises exception
    mock_graph = AsyncMock()
    mock_graph.ainvoke = AsyncMock(side_effect=Exception("Connection timeout"))
    
    processor = NexoraLangGraphProcessor(mock_graph)
    
    # Mock push_frame to capture output
    output_frames = []
    async def capture_push(frame, direction=None):
        output_frames.append(frame)
    processor.push_frame = capture_push
    
    # Process text input
    input_frame = TextFrame(text="Run the tests")
    await processor._handle_text_frame(input_frame)
    
    # Verify error frames returned
    assert len(output_frames) >= 1
    # Should have TextFrame with error message
    text_frames = [f for f in output_frames if isinstance(f, TextFrame)]
    assert len(text_frames) >= 1
    assert "error" in text_frames[0].text.lower()


@pytest.mark.asyncio
async def test_processor_ignores_empty_text():
    """Processor should ignore empty text frames."""
    mock_graph = AsyncMock()
    
    processor = NexoraLangGraphProcessor(mock_graph)
    
    # Mock push_frame to capture output
    output_frames = []
    async def capture_push(frame, direction=None):
        output_frames.append(frame)
    processor.push_frame = capture_push
    
    # Process empty text
    input_frame = TextFrame(text="   ")
    await processor._handle_text_frame(input_frame)
    
    # Verify graph was NOT called
    assert not mock_graph.ainvoke.called
    
    # Verify no output frames
    assert len(output_frames) == 0


@pytest.mark.asyncio
async def test_processor_increments_task_count():
    """Processor should track task count."""
    mock_graph = AsyncMock()
    mock_graph.ainvoke = AsyncMock(return_value={
        "result": "Done",
        "status": AgentStatus.COMPLETED,
        "errors": []
    })
    
    processor = NexoraLangGraphProcessor(mock_graph)
    processor.push_frame = AsyncMock()
    
    assert processor._task_count == 0
    
    # Process first task
    await processor._handle_text_frame(TextFrame(text="Task 1"))
    assert processor._task_count == 1
    
    # Process second task
    await processor._handle_text_frame(TextFrame(text="Task 2"))
    assert processor._task_count == 2
