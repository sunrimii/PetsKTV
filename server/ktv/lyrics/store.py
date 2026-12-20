"""Read and atomically update validated Lyricsfile documents."""

from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
import yaml


class TimedWord(BaseModel):
    model_config = ConfigDict(extra="allow")
    text: str
    start_ms: int = Field(ge=0, strict=True)
    end_ms: int = Field(ge=0, strict=True)

    @model_validator(mode="after")
    def validate_interval(self) -> "TimedWord":
        if self.end_ms < self.start_ms:
            raise ValueError("Word end must not precede its start.")
        return self


class TimedLine(BaseModel):
    model_config = ConfigDict(extra="allow")
    text: str = ""
    start_ms: int | None = None
    end_ms: int | None = None
    words: list[TimedWord] | None = None


class Metadata(BaseModel):
    model_config = ConfigDict(extra="allow")
    duration_ms: int | None = None


class LyricsDocument(BaseModel):
    model_config = ConfigDict(extra="allow")
    version: Literal["1.0"]
    metadata: Metadata | None = None
    lines: list[TimedLine]


class LyricsView(BaseModel):
    revision: str
    duration_ms: int | None
    lines: list[TimedLine]


class Revision(BaseModel):
    revision: str


class WordTiming(BaseModel):
    line: int = Field(ge=0, strict=True)
    word: int = Field(ge=0, strict=True)
    start_ms: int = Field(ge=0, strict=True)
    end_ms: int = Field(ge=1, strict=True)
    text: str | None = Field(default=None, min_length=1, max_length=120)


class TimingEdit(BaseModel):
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    changes: list[WordTiming] = Field(min_length=1, max_length=30_000)


def read_lyrics(path: Path) -> tuple[LyricsDocument, str]:
    try:
        content = path.read_bytes()
        document = LyricsDocument.model_validate(yaml.safe_load(content))
    except FileNotFoundError as error:
        raise HTTPException(404, "Editable subtitles not found.") from error
    except (yaml.YAMLError, UnicodeError, ValidationError) as error:
        raise HTTPException(422, "Unsupported subtitle format.") from error
    return document, sha256(content).hexdigest()


def lyrics_editor_data(path: Path) -> LyricsView:
    document, revision = read_lyrics(path)
    return LyricsView(
        revision=revision, lines=document.lines,
        duration_ms=document.metadata.duration_ms if document.metadata else None,
    )


def save_timings(path: Path, edit: TimingEdit) -> Revision:
    document, revision = read_lyrics(path)
    if revision != edit.revision:
        raise HTTPException(409, "Subtitles have changed elsewhere. Reload them before saving.")

    entries = [
        (line_index, word_index, word)
        for line_index, line in enumerate(document.lines)
        for word_index, word in enumerate(line.words or [])
    ]
    indices = {(line, word): index for index, (line, word, _) in enumerate(entries)}
    previous = [(word.start_ms, word.end_ms) for _, _, word in entries]
    timings = previous.copy()
    duration = document.metadata.duration_ms if document.metadata else None
    limit = max(duration or 0, max((end for _, end in previous), default=0))
    edited: dict[int, WordTiming] = {}
    for change in edit.changes:
        index = indices.get((change.line, change.word))
        if index is None or index in edited or not change.start_ms < change.end_ms <= limit:
            raise HTTPException(422, "Word timing or index is invalid.")
        if change.text is not None and (not change.text.strip() or "\n" in change.text or "\r" in change.text):
            raise HTTPException(422, "Word text cannot be blank or contain line breaks.")
        edited[index] = change
        timings[index] = (change.start_ms, change.end_ms)

    for index, ((_, end), (next_start, _)) in enumerate(zip(timings, timings[1:])):
        if end - next_start > max(0, previous[index][1] - previous[index + 1][0]):
            raise HTTPException(422, "Word timings cannot add overlap with neighboring words.")

    affected_lines: set[int] = set()
    text_lines: set[int] = set()
    for index, change in edited.items():
        line_index, _, word = entries[index]
        word.start_ms, word.end_ms = timings[index]
        affected_lines.add(line_index)
        if change.text is not None and change.text != word.text:
            word.text = change.text
            text_lines.add(line_index)
    for index in affected_lines:
        line = document.lines[index]
        if not line.words:
            continue
        line.start_ms = min(word.start_ms for word in line.words)
        line.end_ms = max(word.end_ms for word in line.words)
        if index in text_lines:
            line.text = "".join(word.text for word in line.words)

    data = yaml.safe_dump(document.model_dump(exclude_none=True), allow_unicode=True, sort_keys=False).encode()
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".lyrics-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return Revision(revision=sha256(data).hexdigest())
