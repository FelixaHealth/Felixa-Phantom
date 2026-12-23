"""The language data of the text reader that runs in the person's browser (screenshots of a chat, static/device-read.js).

As with the speech models (whisper_models.py), the page asks this server and not another site, so the page rules stay as strict as they were, and a
file is downloaded from the internet once per server. Only the listed languages are served; nothing about the person or the pictures is sent."""
import os
import re
import tempfile
import urllib.request
from pathlib import Path

import config

SOURCE = 'https://cdn.jsdelivr.net/npm/@tesseract.js-data/{}@1.0.0/4.0.0_best_int/{}.traineddata.gz'
LANGUAGES = ('eng', 'spa', 'fra', 'deu', 'por', 'ita', 'nld', 'pol', 'tur', 'rus')
WANTED = re.compile(r'(' + '|'.join(LANGUAGES) + r')\.traineddata\.gz')


def folder() -> Path:
    given = os.getenv('FELIXA_TEXT_DATA_DIR')
    return Path(given) if given else config.data_dir().parent / 'text-data'


def wanted(name: str) -> bool:
    return bool(WANTED.fullmatch(name))


def get(name: str):
    """The local copy of one language file, downloaded on first use; None when it is not one we serve or the download fails."""
    if not wanted(name):
        return None
    target = folder() / name
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    language = name.split('.')[0]
    part = None
    try:
        with urllib.request.urlopen(urllib.request.Request(SOURCE.format(language, language), headers={'User-Agent': 'phantom-model-cache'}), timeout=60) as response, \
                tempfile.NamedTemporaryFile(dir=target.parent, prefix='.part-', delete=False) as part:
            while block := response.read(1 << 20):
                part.write(block)
        os.replace(part.name, target)
    except Exception:
        if part is not None:
            Path(part.name).unlink(missing_ok=True)
        return None
    return target
