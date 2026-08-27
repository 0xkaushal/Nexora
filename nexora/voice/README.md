# Nexora Voice Module

**Phase 6.5** — Voice capabilities for Nexora agent

## Overview

The `nexora.voice` module adds voice input/output capabilities to Nexora using [Pipecat](https://github.com/pipecat-ai/pipecat).

**Key principle**: Voice is an **I/O layer** on top of the existing agent. The core LangGraph agent remains unchanged.

## Architecture

```text
Voice Input (Audio)
    ↓
Pipecat STT Service
    ↓
TextFrame
    ↓
NexoraLangGraphProcessor ──> Nexora Agent (unchanged)
    ↓
TextFrame (result)
    ↓
Pipecat TTS Service
    ↓
Voice Output (Audio)
```

## Components

### `processors.py`
- `NexoraLangGraphProcessor` - Bridges Pipecat to LangGraph agent

### `services/`
- `SarvamSTTService` - Speech-to-text (23 Indic languages)
- `SarvamTTSService` - Text-to-speech (11 Indic languages)

### `interface.py` (future)
- High-level `VoiceAgent` wrapper

## Episode Recording

Voice sessions produce identical episode traces as CLI sessions:
- Task recorded
- Actions logged
- Tool events captured
- Results evaluated

This ensures the learning engine can use voice experiences.

## Development Status

### Phase 6.5.1 (Current) - Foundation
- [x] Install Pipecat dependencies
- [x] Create module structure
- [ ] Build NexoraLangGraphProcessor
- [ ] Test with mock STT/TTS

### Phase 6.5.2 - Sarvam Integration
- [ ] Implement SarvamSTTService
- [ ] Implement SarvamTTSService
- [ ] Test with real Sarvam API

### Phase 6.5.3 - Transport & Demo
- [ ] Add WebSocket transport
- [ ] Build demo interface
- [ ] End-to-end testing

### Phase 6.5.4 - Episode Integration
- [ ] Episode recording for voice
- [ ] Voice-specific metrics
- [ ] Learning compatibility verification

## Usage (Future)

```python
from nexora.voice.interface import VoiceAgent

# Create voice-enabled agent
agent = VoiceAgent(
    stt_language="hi-IN",
    tts_language="hi-IN",
    speaker="priya"
)

# Run voice loop
await agent.run()
```

## Design Principles

1. **Separation**: Voice is completely separate from core agent
2. **Swappable**: STT/TTS providers can be replaced
3. **Traceable**: All voice sessions produce episodes
4. **Learning-ready**: Voice experiences feed the learning engine
5. **Optional**: Core agent works without voice dependencies

## Dependencies

Install with:
```bash
pip install -e ".[voice]"
```

Required packages:
- `pipecat-ai>=0.0.40`
- `websockets>=12.0`
- `aiohttp>=3.9.0`

## Testing

```bash
# Run voice module tests
pytest tests/voice/

# Run with voice mode enabled
python -m nexora.main --mode voice
```

## References

- [Pipecat Documentation](https://docs.pipecat.ai)
- [Sarvam AI](https://www.sarvam.ai)
- [AGENTS.md Section 31](../../AGENTS.md#31-voice-capabilities-planned)
