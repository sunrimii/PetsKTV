from collections.abc import Callable
import json
import logging
from pathlib import Path
from .tools import FFMPEG, TOOLS, run_tool

SEPARATION_MODEL = 'vocals_mel_band_roformer.ckpt'


def clarify_separator_log(record: logging.LogRecord) -> bool:
    if record.levelno != logging.WARNING:
        return True
    message = record.getMessage()
    if message == 'CUDAExecutionProvider not available in ONNXruntime, so acceleration will NOT be enabled':
        record.msg = 'ONNX Runtime CUDA is unavailable; Mel-Band RoFormer uses PyTorch instead.'
    elif message == 'Using soundfile for writing.':
        record.msg = 'Writing WAV with SoundFile.'
    else:
        return True
    record.args = ()
    record.levelno = logging.INFO
    record.levelname = 'INFO'
    return True


def torch_device() -> str:
    import torch

    if torch.cuda.is_available():
        return 'cuda'
    return 'mps' if torch.backends.mps.is_available() else 'cpu'


def run_torch_stage(infer: Callable[[str], None], device: str, log: Callable[[str], None]) -> None:
    if device != 'cpu':
        log(f'Using {device.upper()} acceleration')
        try:
            return infer(device)
        except (OSError, RuntimeError) as error:
            log(f'{device.upper()} inference failed; retrying on CPU: {error}')
    log('Using CPU')
    return infer('cpu')


def make_mp3(source: Path, destination: Path) -> None:
    run_tool([str(FFMPEG), '-nostdin', '-v', 'error', '-y', '-i', str(source), '-vn',
              '-c:a', 'libmp3lame', '-b:a', '192k', str(destination)], timeout=180)


def align_audio(folder: Path, source: Path, log: Callable[[str], None]) -> None:
    log('Forced alignment model: TIFA 1.0')
    from .tifa import align
    checkpoint = TOOLS / 'tifa/TIFA-1.0/model.pt'
    run_torch_stage(lambda target: align(folder, source, target, log, checkpoint), torch_device(), log)


def extract_audio(video: Path, destination: Path, log: Callable[[str], None]) -> None:
    log('Extract audio (44.1 kHz, stereo)')
    run_tool([str(FFMPEG), '-nostdin', '-v', 'error', '-y', '-i', str(video),
                    '-vn', '-ar', '44100', '-ac', '2', str(destination)], timeout=180)


def separate_audio(video: Path, folder: Path, log: Callable[[str], None], device: str = 'cpu') -> None:
    import torch
    from audio_separator.separator import Separator

    logging.getLogger(Separator.__module__).addFilter(clarify_separator_log)

    class LocalSeparator(Separator):
        def download_file_if_not_exists(self, url, output_path, verify_checksum=False):
            if not Path(output_path).is_file():
                raise FileNotFoundError(output_path)

        def check_ffmpeg_installed(self):
            run_tool([str(FFMPEG), '-version'], timeout=10)

    extract_audio(video, folder / 'mix.wav', log)
    # Keep the output paths so a pre-upgrade job can reuse completed stems.
    output = folder / 'htdemucs/mix'
    weights = TOOLS / 'separator' / SEPARATION_MODEL
    log(f'Vocal separation model: {SEPARATION_MODEL}')
    if not weights.is_file():
        raise FileNotFoundError(weights)

    def infer(target: str) -> None:
        output.mkdir(parents=True, exist_ok=True)
        for filename in ('vocals.wav', 'no_vocals.wav'):
            (output / filename).unlink(missing_ok=True)
        separator = LocalSeparator(model_file_dir=str(weights.parent), output_dir=str(output), output_format='WAV',
                              use_soundfile=True)
        separator.torch_device = torch.device(target)
        if target == 'cpu' or not separator.onnx_execution_provider:
            separator.onnx_execution_provider = ['CPUExecutionProvider']
        separator.load_model(model_filename=SEPARATION_MODEL)
        separator.separate(str(folder / 'mix.wav'),
                           custom_output_names={'Vocals': 'vocals', 'Other': 'no_vocals'})

    run_torch_stage(infer, device, log)


def make_accompaniment(video: Path, backing: Path, destination: Path) -> None:
    # Alternate MP4 uses the same picture stream and the separated backing audio.
    run_tool([str(FFMPEG), '-nostdin', '-v', 'error', '-y', '-i', str(video), '-i', str(backing),
              '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-movflags', '+faststart',
              str(destination)], timeout=1800)


def finish_media(folder: Path, log: Callable[[str], None]) -> None:
    if not (folder / 'poster.jpg').is_file():
        log('No cover was downloaded; extracting a video frame')
        run_tool([str(FFMPEG), '-nostdin', '-v', 'error', '-y', '-i', str(folder / 'input.mp4'),
                        '-frames:v', '1', '-vf', 'scale=640:-2', str(folder / 'poster.jpg')],
                       timeout=60)
    # Copy the video stream when it is browser-ready; otherwise encode just that stream.
    probe = FFMPEG.with_name(f'ffprobe{FFMPEG.suffix}')
    codec = run_tool([str(probe), '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                     'stream=codec_name,pix_fmt', '-of', 'json', str(folder / 'input.mp4')],
                                    timeout=30)
    stream = json.loads(codec)['streams'][0]
    video_args = ['-c:v', 'copy'] if stream.get('codec_name') == 'h264' and stream.get('pix_fmt') == 'yuv420p' else [
        '-vf', "scale='min(1920,iw)':-2", '-c:v', 'libx264',
        '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p']
    log('Keep the original H.264 video track' if video_args[0] == '-c:v' else 'Transcode the video to H.264')
    run_tool([str(FFMPEG), '-nostdin', '-v', 'error', '-y', '-i', str(folder / 'input.mp4'),
                    '-map', '0:v:0', '-map', '0:a:0', *video_args, '-c:a', 'aac', '-movflags', '+faststart',
                    str(folder / 'mv.mp4')], timeout=1800)
