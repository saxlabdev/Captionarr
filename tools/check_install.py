"""Says whether this installation can work, and why not when it cannot.

Run it after an install, and as the health of a container. It looks at the things that fail silently otherwise:
the two programs speech and the episode suite need, a model folder the library will accept, what hears, and a state
folder that can be written.

    python3 -B tools/check_install.py --model models/small --state state

Every check prints one line. ``ok`` or ``missing`` first, so a person and a health check can both read it. The
exit status is 0 when everything is there and 1 when anything is not. Nothing is downloaded and no model is
loaded: this answers "is it there", not "is it any good", and hashing three gigabytes is not a health check.
"""

from __future__ import annotations

import argparse
import importlib
import os
import pathlib
import shutil
import sys
from importlib.util import find_spec

from provision_model import LETTERS, MODELS, Refused, needed, recorded

PROGRAMS = ("ffmpeg", "ffprobe")


def programs() -> list[str]:
    """Which of the two programs are missing, by name."""
    return [one for one in PROGRAMS if shutil.which(one) is None]


def model(folder: pathlib.Path | None) -> tuple[bool, str]:
    """Whether every file of the model is there, by its record or else by the catalogue. Nothing is hashed.

    A model that nobody recorded and whose name is not in the catalogue can only be asked for the three files that
    every model has, and the line says so."""
    if folder is None:
        return True, "no model asked for"
    if not folder.is_dir():
        return False, f"there is no model folder at {folder.name}"
    folder = folder.absolute()  # so that "." has a name too
    record = folder.with_name(f"{folder.name}.json")
    try:
        if record.exists():
            sizes = recorded(record)[1]
        else:
            sizes = dict.fromkeys(MODELS.get(folder.name, {}).get("files", ()))
        total = 0
        for name in sorted({*needed(folder.name), *sizes}):
            one = folder / name
            if not one.is_file():
                return False, f"the model has no {name}"
            size = one.stat().st_size
            if size == 0:
                return False, f"the model's {name} is empty"
            if sizes.get(name) not in (None, size):
                return False, f"the model's {name} has {size} bytes where its record says {sizes[name]}"
            total += size
    except Refused as error:
        return False, str(error)
    except OSError:
        return False, "the model folder cannot be read"
    looked = f"all {len(sizes)} files there" if sizes else "no record, so only three files were looked at"
    return True, f"a model of {total / 2**20:.0f} MiB, {looked}"


def letters(folder: pathlib.Path | None) -> tuple[bool, str]:
    """Whether the model that finds where each word begins stands beside the speech model."""
    if folder is None:
        return True, "no words are heard here, so nothing finds where they begin"
    fine, line = model(folder.absolute().parent / LETTERS)
    if fine:
        return True, "the model for the start of each word is there"
    return False, f"{line}; fetch it with provision_model.py {LETTERS}"


def elsewhere(key: str) -> tuple[bool, str]:
    """Whether the key for the speech service on another computer is there. The service is not asked: that it is
    switched off is no fault of this installation."""
    try:
        there = bool(key) and bool(pathlib.Path(key).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        there = False
    if not there:
        return False, "CAPTIONARR_SPEECH_KEY does not name a file with the key of the speech service"
    return True, "another computer hears, so no model is needed, and its key is there"


def runtime(asked: bool) -> tuple[bool, str]:
    """Whether the speech library is installed, which only matters when a model is. Nothing is imported."""
    if not asked:
        return True, "no model is loaded here, so no speech library is needed"
    absent = []
    for one in ("faster_whisper", "ctranslate2", "tokenizers", "onnxruntime"):
        try:
            if find_spec(one) is None:
                absent.append(one)
        except (ImportError, ValueError):
            absent.append(one)
    if absent:
        return False, ", ".join(absent) + " is not installed (pip install -r requirements-speech.txt)"
    return True, "faster-whisper, ctranslate2, tokenizers and onnxruntime are installed"


def card(asked: bool) -> tuple[bool, str]:
    """Whether what was chosen to hear with is there. Only this imports a library, because nothing else can say
    whether it finds the card."""
    if not asked:
        return True, "nothing is heard here, so no graphics card is needed"
    chosen = os.environ.get("CAPTIONARR_DEVICE", "").strip().lower() or "cuda"
    if chosen == "cpu":
        return True, "the processor hears, as chosen; a graphics card is much faster"
    if chosen != "cuda":
        return False, "CAPTIONARR_DEVICE has to be cuda or cpu"
    try:
        found = importlib.import_module("ctranslate2").get_cuda_device_count()
    except Exception:  # noqa: BLE001 - whatever is wrong with it, it cannot hear
        found = 0
    if not found:
        return False, ("no NVIDIA graphics card can be used here; let another computer hear (CAPTIONARR_SPEECH) or"
                       " choose the slow processor (CAPTIONARR_DEVICE=cpu)")  # fmt: skip
    return True, "a graphics card is there"


def writable(state: pathlib.Path | None) -> tuple[bool, str]:
    """Whether the state folder can be created and written, which a run needs before it needs anything else."""
    if state is None:
        return True, "no state asked for"
    try:
        state.mkdir(parents=True, exist_ok=True)
        probe = state / ".check_install"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError:
        return False, "the state folder cannot be written"
    return True, "the state folder can be written"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Say whether this installation can work.")
    parser.add_argument("--model", type=pathlib.Path, help="a folder of a faster-whisper model")
    parser.add_argument("--state", type=pathlib.Path, help="where the database and the cache live")
    said = parser.parse_args(argv)

    remote = bool(os.environ.get("CAPTIONARR_SPEECH", "").strip())
    missing = programs()
    checks = [
        (not missing, "ffprobe and ffmpeg are on the path" if not missing else "missing: " + ", ".join(missing)),
        elsewhere(os.environ.get("CAPTIONARR_SPEECH_KEY", "")) if remote else model(said.model),
        letters(None if remote else said.model),
        runtime(said.model is not None and not remote),
        card(said.model is not None and not remote),
        writable(said.state),
    ]
    for fine, line in checks:
        print(f"{'ok' if fine else 'missing'}  {line}")
    return 0 if all(fine for fine, _ in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
