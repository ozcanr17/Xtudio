"""Read Windows render peaks or measure HTML media PCM without a microphone."""
import sys
import time

from .errors import AutomationError

WEB_SIGNAL = """async (media, [duration, threshold]) => {
    if (!(media instanceof HTMLMediaElement) || typeof media.captureStream !== 'function')
        return {supported:false, reason:'Choose a capturable HTML audio or video element.'};
    if (media.error) return {supported:false, reason:media.error.message || 'Media error'};
    const stream = media.captureStream();
    const context = new AudioContext({sinkId:{type:'none'}});
    try {
        if (context.state !== 'running') {
            await Promise.race([context.resume(), new Promise(resolve => setTimeout(resolve, 750))]);
        }
        if (context.state !== 'running')
            return {supported:false, reason:'Start playback with a user gesture before measuring.'};
        let analyser, samples, peak = 0, hasTrack = false;
        const end = performance.now() + duration * 1000;
        do {
            if (!analyser && stream.getAudioTracks().length) {
                hasTrack = true;
                analyser = context.createAnalyser();
                analyser.fftSize = 1024;
                context.createMediaStreamSource(stream).connect(analyser);
                analyser.connect(context.destination);
                samples = new Float32Array(analyser.fftSize);
            }
            if (analyser) {
                analyser.getFloatTimeDomainData(samples);
                for (const sample of samples) peak = Math.max(peak, Math.abs(sample));
                if (peak >= threshold) break;
            }
            await new Promise(resolve => setTimeout(resolve, 30));
        } while (performance.now() < end);
        return {supported:true, peak, hasTrack, muted:media.muted, paused:media.paused, active:peak >= threshold};
    } finally {
        stream.getTracks().forEach(track => track.stop());
        await context.close();
    }
}"""


def _settings(seconds, threshold):
    seconds, threshold = float(seconds), float(threshold)
    if not 0.02 <= seconds <= 120 or not 0 < threshold <= 1:
        raise ValueError("Use a duration of 0.02–120 seconds and a threshold above 0 and at most 1.")
    return seconds, threshold


def web_signal(locator, *, seconds=2, threshold=0.01, timeout=10):
    seconds, threshold = _settings(seconds, threshold)
    result = locator.evaluate(WEB_SIGNAL, [seconds, threshold], timeout=max(1, timeout * 1000))
    if not result["supported"]:
        raise AutomationError(result["reason"])
    return result


def measure(*, process=None, seconds=2, threshold=0.01, checkpoint=lambda: None):
    """Observe the default render device or render sessions matching an executable or PID."""
    if sys.platform != "win32":
        raise AutomationError("Audio endpoint measurement requires Windows.")
    from comtypes import COMError
    from pycaw.pycaw import AudioUtilities, IAudioMeterInformation

    seconds, threshold = _settings(seconds, threshold)
    try:
        device = AudioUtilities.GetSpeakers()
        if device is None:
            raise AutomationError("Windows has no default render endpoint.")
        endpoint = device._dev.Activate(IAudioMeterInformation._iid_, 1, None).QueryInterface(IAudioMeterInformation)
    except COMError as exc:
        raise AutomationError("Windows has no accessible default render endpoint.") from exc
    deadline, refresh = time.monotonic() + seconds, 0
    peak, observed, meters = 0.0, set(), []
    while True:
        now = time.monotonic()
        checkpoint()
        if process is None:
            meters = [endpoint]
        elif now >= refresh:
            meters = []
            for session in AudioUtilities.GetAllSessions():
                try:
                    owner = session.Process
                    matches = session.ProcessId == process if isinstance(process, int) else (
                        owner is not None and owner.name().casefold() == str(process).casefold())
                    if matches:
                        meters.append(session._ctl.QueryInterface(IAudioMeterInformation))
                        observed.add(session.ProcessId)
                except (COMError, OSError):
                    continue
                except Exception as exc:
                    if type(exc).__name__ not in {"NoSuchProcess", "AccessDenied", "ZombieProcess"}:
                        raise
            refresh = now + 0.25
        for meter in meters:
            try:
                peak = max(peak, float(meter.GetPeakValue()))
            except COMError:
                continue
        if peak >= threshold or now >= deadline:
            break
        time.sleep(min(0.035, max(0, deadline - now)))
    return {"active": peak >= threshold, "peak": peak, "threshold": threshold,
            "endpoint": device.FriendlyName, "process": process, "sessions": sorted(observed)}
