export interface SilenceDetectionOptions {
  noResponseMs: number;
  silenceMs: number;
  minSpeechMs: number;
  maxDurationMs: number;
  threshold?: number;
  onLevel?: (level: number) => void;
  onSpeechStart?: () => void;
  onNoResponse?: () => void;
  onSilenceTimeout?: () => void;
  onMaxDuration?: () => void;
}

export interface SilenceDetectorController {
  start: () => void;
  stop: () => void;
}

export function createSilenceDetector(
  stream: MediaStream,
  options: SilenceDetectionOptions,
): SilenceDetectorController {
  const AudioContextRef = window.AudioContext || (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioContextRef) {
    throw new Error('이 브라우저는 오디오 분석 API를 지원하지 않습니다.');
  }
  const audioContext = new AudioContextRef();
  const source = audioContext.createMediaStreamSource(stream);
  const analyser = audioContext.createAnalyser();
  analyser.fftSize = 2048;
  source.connect(analyser);
  const buffer = new Uint8Array(analyser.fftSize);
  const threshold = options.threshold ?? 0.018;
  const startAt = performance.now();
  let speechStarted = false;
  let speechStartAt = 0;
  let lastLoudAt = 0;
  let rafId = 0;
  let stopped = false;

  const tick = () => {
    if (stopped) return;
    analyser.getByteTimeDomainData(buffer);
    let sum = 0;
    for (let index = 0; index < buffer.length; index += 1) {
      const normalized = (buffer[index] - 128) / 128;
      sum += normalized * normalized;
    }
    const level = Math.sqrt(sum / buffer.length);
    options.onLevel?.(level);

    const now = performance.now();
    if (level >= threshold) {
      lastLoudAt = now;
      if (!speechStarted) {
        speechStarted = true;
        speechStartAt = now;
        options.onSpeechStart?.();
      }
    }

    if (!speechStarted && now - startAt >= options.noResponseMs) {
      options.onNoResponse?.();
      return;
    }

    if (speechStarted) {
      if (now - speechStartAt >= options.maxDurationMs) {
        options.onMaxDuration?.();
        return;
      }
      if (now - speechStartAt >= options.minSpeechMs && now - lastLoudAt >= options.silenceMs) {
        options.onSilenceTimeout?.();
        return;
      }
    }

    rafId = window.requestAnimationFrame(tick);
  };

  return {
    start() {
      rafId = window.requestAnimationFrame(tick);
    },
    stop() {
      stopped = true;
      if (rafId) window.cancelAnimationFrame(rafId);
      source.disconnect();
      analyser.disconnect();
      void audioContext.close();
    },
  };
}
