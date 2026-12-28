import os
import sys
import time

from app.language import tr
from .app_sound import BROWSER, Family, shown_app
from .errors import ComputerError

DIP = .3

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
        raise ComputerError(result["reason"])
    return result


def loudest(utilities, meter):
    best, name = 0.0, ""
    for session in utilities.GetAllSessions():
        try:
            if session.ProcessId == os.getpid():
                continue
            peak = float(session._ctl.QueryInterface(meter).GetPeakValue())
            if peak > best:
                best, name = peak, session.Process.name() if session.Process else "Windows"
        except Exception:
            continue
    return name


def sounding():
    names = set()
    try:
        from pycaw.pycaw import AudioUtilities
        sessions = AudioUtilities.GetAllSessions()
    except Exception:
        return []
    for session in sessions:
        try:
            if session.Process and session.ProcessId != os.getpid():
                names.add(session.Process.name())
        except Exception:
            continue
    return sorted(names, key=str.casefold)


def measure(*, process=None, seconds=2, threshold=0.01, lasting=0, owners=tuple, checkpoint=lambda: None):
    if sys.platform != "win32":
        raise ComputerError("Audio endpoint measurement requires Windows.")
    import psutil
    from comtypes import COMError
    from pycaw.pycaw import AudioUtilities, IAudioMeterInformation

    seconds, threshold = _settings(seconds, threshold)
    lasting = float(lasting or 0)
    if not 0 <= lasting <= seconds:
        raise ValueError(tr("“En az kaç saniye sürsün?” dinleme süresinden uzun olamaz."))
    family = Family(process, owners) if process else None
    named = isinstance(process, str) and process != BROWSER
    try:
        device = AudioUtilities.GetSpeakers()
        if device is None:
            raise ComputerError("Windows has no default render endpoint.")
        endpoint = device._dev.Activate(IAudioMeterInformation._iid_, 1, None).QueryInterface(IAudioMeterInformation)
    except COMError as exc:
        raise ComputerError("Windows has no accessible default render endpoint.") from exc
    deadline, refresh = time.monotonic() + seconds, 0
    peak, observed, meters, began = 0.0, set(), [], time.monotonic()
    source, rising, latest, held = "", None, 0, False
    while True:
        now = time.monotonic()
        checkpoint()
        if family is None:
            meters = [endpoint]
        elif now >= refresh:
            members, meters = set() if named else family.members(), []
            for session in AudioUtilities.GetAllSessions():
                try:
                    owner = session.Process if named else None
                    if owner.name().casefold() == process.casefold() if owner else session.ProcessId in members:
                        meters.append(session._ctl.QueryInterface(IAudioMeterInformation))
                        observed.add(session.ProcessId)
                except (COMError, OSError, psutil.Error):
                    continue
            refresh = now + 0.25
        level = 0.0
        for meter in meters:
            try:
                level = max(level, float(meter.GetPeakValue()))
            except COMError:
                continue
        peak = max(peak, level)
        if level >= threshold:
            if rising is None or now - latest > DIP:
                rising, source = now, source or (shown_app(process) if process else loudest(AudioUtilities, IAudioMeterInformation))
            latest, held = now, now - rising >= lasting
        if held or now >= deadline:
            break
        time.sleep(min(0.035, max(0, deadline - now)))
    return {"active": held, "peak": peak, "threshold": threshold, "source": source, "after": round(rising - began, 2) if rising is not None else None,
            "endpoint": device.FriendlyName, "process": process, "sessions": sorted(observed)}
