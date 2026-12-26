"""Portable, recording-first desktop library. Legacy imports remain readable."""
from pathlib import Path
import hashlib
import os
import shutil
import tempfile

marker = 'recordingLibrary.json'
names = dict(landmarks_path='landmarks.parquet', features_path='features.parquet',
             processed_video_path='skeleton.mp4', metadata_path='metadata.json',
             manifest_path='featureManifest.json', quality_path='quality.json',
             performance_path='performance.json', suggestions_path='predictions.json')

def managed(directory):
    return (Path(directory) / marker).is_file()

def recordingFolder(path):
    p = Path(path)
    d = p if p.is_dir() else p.parent
    if (d / 'recording.json').is_file() or (d / 'features.parquet').is_file() and (d / 'metadata.json').is_file():
        return d
    return None

def companions(path):
    d = recordingFolder(path)
    if d is None:
        return None
    original = next(d.glob('original.*'), None)
    video = d / 'skeleton.mp4'
    if not video.is_file():
        video = original
    if video is None or not (d / 'features.parquet').is_file():
        raise ValueError(f'Process the original in Mode 0 first: {d}')
    if not (d / 'metadata.json').is_file():
        raise ValueError(f'Missing metadata.json in {d}. Finish processing this recording in Mode 0.')
    return video, d / 'features.parquet', d / 'metadata.json', d / 'annotations.json'

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def archiveVersion(path):
    path = Path(path)
    if not path.is_file() or path.name not in {'annotations.json','features.parquet','alignment.json','predictions.json','sharedAnnotations.json','movement_encoding_manifest.json'}:
        return
    folder = path.parent / 'history'
    folder.mkdir(exist_ok=True)
    for i in range(1,1000000):
        target = folder / f'{path.stem}{i:04d}{path.suffix}'
        try:
            os.link(path, target)
            return
        except FileExistsError:
            continue
        except OSError:
            if not target.exists():
                with path.open('rb') as src, target.open('xb') as dst:
                    shutil.copyfileobj(src, dst)
                return
    raise RuntimeError('History limit reached')

def prepareOriginal(source, folder, ids):
    from .storage import save_json_atomic
    source, folder = Path(source), Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    target = folder / ('original' + source.suffix.lower())
    info = folder / 'recording.json'
    if any(p != target for p in folder.glob('original.*')):
        raise FileExistsError('A different recording already uses this video ID.')
    if target.exists():
        if not source.samefile(target) and digest(source) != digest(target):
            raise FileExistsError('Choose another video ID. The saved original is different.')
    else:
        if (folder / "annotations.json").exists():
            raise FileExistsError(
                "This recording has annotations but its original is missing. "
                "Restore the original or choose another video ID."
            )
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            staged = Path(tmp) / target.name
            shutil.copy2(source, staged)
            if digest(staged) != digest(source):
                raise IOError('Original video failed verification')
            # Windows rename is atomic and refuses to replace an existing file.
            if os.name == "nt":
                os.rename(staged, target)
            else:
                os.link(staged, target)
    if not info.exists():
        save_json_atomic(dict(schema=1,original=target.name,originalName=source.name,
                              participant=ids.get('participant_id'),session=ids['session_id'],
                              video=ids['video_id']),info)
    return target
