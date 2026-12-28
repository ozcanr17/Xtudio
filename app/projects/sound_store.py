from pathlib import Path

from app.language import tr
from app.projects.project import ProjectError, new_id
from automation.hearing import bounds, read_sound, write_sound

SOUNDS = "sounds"


def sound_of(samples):
    edges = bounds(samples)
    if edges is None:
        raise ProjectError(tr("Kayıtta ses yok. Kaydı başlattıktan sonra sesi bilgisayarda çal ve hoparlörün kapalı olmadığına bak."))
    return {"start": round(edges[0], 2), "end": round(edges[1], 2)}


def stored_wave(project, key, samples):
    file = project.allocate(SOUNDS, key, ".wav")
    project.path(file).parent.mkdir(parents=True, exist_ok=True)
    write_sound(project.path(file), samples)
    return file


def save_sound(project, name, samples):
    edges, relative = sound_of(samples), project.allocate(SOUNDS, name)
    key = Path(relative).stem
    project.save(relative, {"id": new_id(), "key": key, "name": name, "file": stored_wave(project, key, samples), **edges})
    return relative


def replace_sound(project, relative, record, samples):
    edges, former = sound_of(samples), record.get("file")
    project.save(relative, {**record, "file": stored_wave(project, record["key"], samples), **edges})
    drop_wave(project, former)


def drop_wave(project, file):
    if file and Path(file).parts[:1] == (SOUNDS,) and not any(item.get("file") == file for _, item in project.catalog(SOUNDS)):
        project.path(file).unlink(missing_ok=True)


def delete_sound(project, relative, record):
    project.delete(relative, used=True)
    drop_wave(project, record.get("file"))


def samples_of(project, record):
    try:
        return read_sound(project.path(record["file"]))
    except (KeyError, OSError, ValueError, RuntimeError):
        return None
