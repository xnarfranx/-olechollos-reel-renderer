# Olechollos: audio editorial
Original instrumental music generated specifically for Olechollos on 2026-12-26:
pop, electronica, lounge, dinamica. 40 seconds per track, 48 kHz stereo MP3.
The older audio files remain untouched. No voice or music API is called during
rendering. The workflow loads one local Piper model per Reel, downloading
the model weights when necessary.

Voice credits:
- Davefx (existing): https://huggingface.co/rhasspy/piper-voices/tree/main/es/es_ES/davefx/medium
- Sharvard, female speaker 1: https://huggingface.co/rhasspy/piper-voices/blob/main/es/es_ES/sharvard/medium/MODEL_CARD
  Dataset Sharvard, University of Edinburgh, CC BY 3.0
  https://datashare.ed.ac.uk/handle/10283/574
  https://creativecommons.org/licenses/by/3.0/
- Alba and Sabina, synthetic Spanish voices by Daniel Centeno, Apache 2.0:
  https://huggingface.co/Dancenteno/voz-alba-piper
  https://huggingface.co/Dancenteno/voz-sabina-piper
  https://www.apache.org/licenses/LICENSE-2.0

Rotation is saved only alongside successful render output in
audio/editorial-rotation.json (16 combinations, no consecutive repeated voice
or track in normal operation); workflow_dispatch preview_only=true does not
advance it. Older Social releases do not send preview_only; their test renders
count as renders, never as publications. Emergency fallback to the proven
male voice or voice-only output is logged in the workflow.
