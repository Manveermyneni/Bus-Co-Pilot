import { Mic, MicOff, Volume2 } from 'lucide-react';
import { useState } from 'react';
import { useLanguage } from '../context/LanguageContext';

interface SpeechRecognitionInstance {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionInstance;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') return null;
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

export function ReadAloudButton({ text, label = 'Read aloud' }: { text: string; label?: string }) {
  const { lang } = useLanguage();
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
    return null;
  }

  const handleSpeak = () => {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = lang === 'te' ? 'te-IN' : 'en-IN';
    utter.rate = 0.95;
    window.speechSynthesis.speak(utter);
  };

  return (
    <button
      type="button"
      onClick={handleSpeak}
      className="inline-flex items-center gap-1.5 min-h-[44px] px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-sm font-semibold hover:bg-primary-tint dark:hover:bg-slate-800"
      aria-label={label}
    >
      <Volume2 className="w-4 h-4 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </button>
  );
}

export function DictateButton({
  onTranscript,
}: {
  onTranscript: (text: string) => void;
}) {
  const { lang } = useLanguage();
  const [listening, setListening] = useState(false);
  const Ctor = getSpeechRecognitionCtor();

  if (!Ctor) return null;

  const handleToggle = () => {
    if (listening) {
      setListening(false);
      return;
    }
    const rec = new Ctor();
    rec.lang = lang === 'te' ? 'te-IN' : 'en-IN';
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      const phrase = event.results[0]?.[0]?.transcript ?? '';
      if (phrase) onTranscript(phrase);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    setListening(true);
    rec.start();
  };

  return (
    <button
      type="button"
      onClick={handleToggle}
      aria-pressed={listening}
      className={`inline-flex items-center gap-1.5 min-h-[48px] px-3.5 py-2 rounded-xl border-2 text-sm font-semibold ${
        listening
          ? 'bg-risk-high text-white border-risk-high'
          : 'border-slate-300 dark:border-slate-700 hover:bg-primary-tint dark:hover:bg-slate-800'
      }`}
    >
      {listening ? (
        <>
          <MicOff className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>Listening...</span>
        </>
      ) : (
        <>
          <Mic className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>Speak note</span>
        </>
      )}
    </button>
  );
}
