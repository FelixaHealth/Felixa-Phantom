"""Turns one recording into text: `python voice_cli.py recording.mp3` prints a JSON list of phrases (text, start and end in seconds, speaker number or null).
Felixa runs this with the Python that has faster-whisper (the voice environment next to the app), so the app itself needs no speech libraries."""
import json
import os
import sys

from faster_whisper import WhisperModel

model = WhisperModel(os.getenv('FELIXA_WHISPER_MODEL', 'base'), device='cpu', compute_type='int8')
segments, _info = model.transcribe(sys.argv[1], word_timestamps=True)
import voice          # the app's own module, next to this file: it times each phrase and tells the voices apart
phrases = voice.label([part for s in segments if s.text and s.text.strip() for part in voice.sentences(s)], sys.argv[1])
print(json.dumps([{'text': str(p), 'start': round(p.start, 1), 'end': round(p.end, 1), 'speaker': p.speaker} for p in phrases]))
