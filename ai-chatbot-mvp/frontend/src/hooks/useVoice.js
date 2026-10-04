import { useCallback, useEffect, useRef, useState } from "react";

const SpeechRecognitionImpl =
  typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;

/**
 * Speech-to-text: press-to-talk microphone input. Browser-native (Web
 * Speech API), so it keeps working across New Chat / switching
 * conversations without any server round-trip -- it's just filling the
 * composer's text state.
 *
 * onResult(text) is called with the live transcript as the user speaks,
 * and again with the final transcript when they stop.
 */
export function useSpeechToText({ onResult } = {}) {
  const [listening, setListening] = useState(false);
  const [supported] = useState(() => Boolean(SpeechRecognitionImpl));
  const recognitionRef = useRef(null);
  const baseTextRef = useRef(""); // text already in the box before this recording started

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
    };
  }, []);

  const start = useCallback(
    (existingText = "") => {
      if (!SpeechRecognitionImpl || listening) return;

      baseTextRef.current = existingText ? `${existingText} ` : "";
      const recognition = new SpeechRecognitionImpl();
      recognition.lang = "en-US";
      recognition.interimResults = true;
      recognition.continuous = true;

      recognition.onresult = (event) => {
        let transcript = "";
        for (let i = 0; i < event.results.length; i++) {
          transcript += event.results[i][0].transcript;
        }
        onResult?.(baseTextRef.current + transcript);
      };

      recognition.onerror = () => {
        setListening(false);
      };

      recognition.onend = () => {
        setListening(false);
      };

      recognitionRef.current = recognition;
      recognition.start();
      setListening(true);
    },
    [listening, onResult]
  );

  const stop = useCallback(() => {
    recognitionRef.current?.stop();
    setListening(false);
  }, []);

  const toggle = useCallback(
    (existingText) => {
      if (listening) stop();
      else start(existingText);
    },
    [listening, start, stop]
  );

  return { supported, listening, start, stop, toggle };
}

/** Strips markdown syntax so text-to-speech doesn't read out symbols like
 * "asterisk asterisk" or "pound pound" for headers/bold/code. */
function stripMarkdownForSpeech(text) {
  return text
    .replace(/```[\s\S]*?```/g, " code block omitted. ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, "")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/(\*\*|__)(.*?)\1/g, "$2")
    .replace(/(\*|_)(.*?)\1/g, "$2")
    .replace(/^>\s?/gm, "")
    .replace(/^[-*+]\s+/gm, "")
    .replace(/^\d+\.\s+/gm, "")
    .trim();
}

/**
 * Text-to-speech for reading assistant responses aloud. Tracks which
 * message is currently speaking (by id) so a UI can show the right
 * "stop" state per-message rather than a single global flag.
 */
export function useTextToSpeech() {
  const [speakingId, setSpeakingId] = useState(null);
  const [supported] = useState(() => typeof window !== "undefined" && "speechSynthesis" in window);

  useEffect(() => {
    return () => {
      if (supported) window.speechSynthesis.cancel();
    };
  }, [supported]);

  const stop = useCallback(() => {
    if (!supported) return;
    window.speechSynthesis.cancel();
    setSpeakingId(null);
  }, [supported]);

  const speak = useCallback(
    (id, text) => {
      if (!supported || !text?.trim()) return;

      // Toggle off if this message is already speaking.
      if (speakingId === id) {
        stop();
        return;
      }

      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(stripMarkdownForSpeech(text));
      utterance.rate = 1;
      utterance.onend = () => setSpeakingId(null);
      utterance.onerror = () => setSpeakingId(null);
      window.speechSynthesis.speak(utterance);
      setSpeakingId(id);
    },
    [supported, speakingId, stop]
  );

  return { supported, speakingId, speak, stop };
}
