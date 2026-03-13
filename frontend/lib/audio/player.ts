type SpeechStyle = Record<string, unknown>;

function pickVoice(langPrefix: string): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis.getVoices();
  return voices.find((voice) => voice.lang.toLowerCase().startsWith(langPrefix)) ?? voices[0] ?? null;
}

function resolveRate(moodValue: string, ttsStyle: SpeechStyle): number {
  if (typeof ttsStyle.rate === 'number') return ttsStyle.rate;
  const lowered = moodValue.toLowerCase();
  if (lowered.includes('calm') || lowered.includes('차분')) return 0.9;
  if (lowered.includes('bright') || lowered.includes('활기')) return 1.05;
  return 1;
}

function resolvePitch(moodValue: string, ttsStyle: SpeechStyle): number {
  if (typeof ttsStyle.pitch === 'number') return ttsStyle.pitch;
  const lowered = moodValue.toLowerCase();
  if (lowered.includes('calm') || lowered.includes('차분')) return 0.92;
  if (lowered.includes('bright') || lowered.includes('활기')) return 1.04;
  return 1;
}

export interface BrowserSpeechProfile {
  moodValue: string;
  ttsStyle: SpeechStyle;
}

export interface SpeechPlaybackResult {
  startedAt: string;
  endedAt: string;
}

async function ensureVoicesLoaded(): Promise<void> {
  if (window.speechSynthesis.getVoices().length > 0) return;
  await new Promise<void>((resolve) => {
    const handle = () => {
      window.speechSynthesis.removeEventListener('voiceschanged', handle);
      resolve();
    };
    window.speechSynthesis.addEventListener('voiceschanged', handle, { once: true });
    window.setTimeout(() => {
      window.speechSynthesis.removeEventListener('voiceschanged', handle);
      resolve();
    }, 1000);
  });
}

export async function speakQuestionText(text: string, profile: BrowserSpeechProfile): Promise<SpeechPlaybackResult> {
  await ensureVoicesLoaded();
  window.speechSynthesis.cancel();

  return new Promise<SpeechPlaybackResult>((resolve, reject) => {
    const utterance = new SpeechSynthesisUtterance(text);
    const startedAt = new Date().toISOString();
    utterance.lang = 'ko-KR';
    utterance.rate = resolveRate(profile.moodValue, profile.ttsStyle);
    utterance.pitch = resolvePitch(profile.moodValue, profile.ttsStyle);
    const voice = pickVoice('ko');
    if (voice) utterance.voice = voice;

    utterance.onend = () => {
      resolve({
        startedAt,
        endedAt: new Date().toISOString(),
      });
    };
    utterance.onerror = () => reject(new Error('브라우저 TTS 재생에 실패했습니다.'));
    window.speechSynthesis.speak(utterance);
  });
}

export function stopSpeechPlayback(): void {
  window.speechSynthesis.cancel();
}
