type RecognitionEvent = {
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
};

type RecognitionInstance = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: (() => void) | null;
  start: () => void;
  stop: () => void;
};

declare global {
  interface Window {
    webkitSpeechRecognition?: new () => RecognitionInstance;
    SpeechRecognition?: new () => RecognitionInstance;
  }
}

export interface TranscriptController {
  supported: boolean;
  start: () => void;
  stop: () => void;
  getTranscript: () => string;
}

export function createTranscriptController(onUpdate: (value: string) => void): TranscriptController {
  const RecognitionCtor = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!RecognitionCtor) {
    return {
      supported: false,
      start: () => undefined,
      stop: () => undefined,
      getTranscript: () => '',
    };
  }

  const recognition = new RecognitionCtor();
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.lang = 'ko-KR';

  let transcript = '';
  recognition.onresult = (event: RecognitionEvent) => {
    const parts: string[] = [];
    for (let index = 0; index < event.results.length; index += 1) {
      const result = event.results[index];
      if (result?.[0]?.transcript) parts.push(result[0].transcript);
    }
    transcript = parts.join(' ').trim();
    onUpdate(transcript);
  };
  recognition.onerror = () => undefined;

  return {
    supported: true,
    start() {
      recognition.start();
    },
    stop() {
      recognition.stop();
    },
    getTranscript() {
      return transcript.trim();
    },
  };
}
