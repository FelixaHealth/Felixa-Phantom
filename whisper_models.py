"""The speech models that run in the person's browser (Whisper through transformers.js).

The page asks this server for the model files, not Hugging Face, so the browser rules stay as strict as they were (the page talks to its own address
only) and a model is downloaded from the internet once per server, not once per device. Only the files of the two listed models are served; the
server sends nothing about the person or the recording, and the recording itself never reaches the server in this mode."""
import os
import re
import tempfile
import urllib.request
from pathlib import Path

import config

SOURCE = 'https://huggingface.co/'
MODELS = ('Xenova/whisper-tiny', 'Xenova/whisper-base')
FILES = ('config.json', 'generation_config.json', 'preprocessor_config.json', 'tokenizer.json', 'tokenizer_config.json', 'normalizer.json',
         'added_tokens.json', 'special_tokens_map.json', 'vocab.json', 'merges.txt',
         'onnx/encoder_model_quantized.onnx', 'onnx/decoder_model_merged_quantized.onnx')
# The voice model that tells the speakers of a recording apart (WeSpeaker ResNet34, CC BY 4.0; 6.7 MB). Used by static/whisper/voices.js.
SPEAKER_MODEL = 'onnx-community/wespeaker-voxceleb-resnet34-LM'
SPEAKER_FILES = ('config.json', 'preprocessor_config.json', 'onnx/model_quantized.onnx')
# Hears two people talking at once (pyannote segmentation 3.0, MIT; 1.5 MB). Used by static/whisper/live.js.
OVERLAP_MODEL = 'onnx-community/pyannote-segmentation-3.0'


def _files_of(models, files):
    return r'(?:' + '|'.join(re.escape(m) for m in models) + r')/resolve/main/(?:' + '|'.join(re.escape(f) for f in files) + r')'


WANTED = re.compile(_files_of(MODELS, FILES) + '|' + _files_of((SPEAKER_MODEL, OVERLAP_MODEL), SPEAKER_FILES))


def folder() -> Path:
    given = os.getenv('FELIXA_WHISPER_DIR')
    return Path(given) if given else config.data_dir().parent / 'whisper-models'


def wanted(path: str) -> bool:
    """True for a file of one of the two models and nothing else (no other repository, no other file, no path trick)."""
    return bool(WANTED.fullmatch(path))


def get(path: str):
    """The local copy of a model file, downloaded on first use; None when the path is not one we serve or the download fails."""
    if not wanted(path):
        return None
    target = folder() / path
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(SOURCE + path, headers={'User-Agent': 'phantom-model-cache'}), timeout=60) as response, \
                tempfile.NamedTemporaryFile(dir=target.parent, prefix='.part-', delete=False) as part:
            while True:
                block = response.read(1 << 20)
                if not block:
                    break
                part.write(block)
        os.replace(part.name, target)
    except Exception:
        try:
            Path(part.name).unlink(missing_ok=True)       # noqa: F821  (part exists once the file was opened)
        except Exception:
            pass
        return None
    return target
