"use client";
import { useEffect, useState } from "react";

/** Read text aloud with the device's own Persian voice. Hidden on devices that have none. */
export function Listen({ text }: { text: string }) {
  const [voice, setVoice] = useState<SpeechSynthesisVoice | null>(null);
  const [on, setOn] = useState(false);
  useEffect(() => {
    if (!("speechSynthesis" in window)) return;
    const find = () => setVoice(speechSynthesis.getVoices().find(v => v.lang.toLowerCase().startsWith("fa")) ?? null);
    find();
    speechSynthesis.addEventListener("voiceschanged", find);
    return () => { speechSynthesis.removeEventListener("voiceschanged", find); speechSynthesis.cancel(); };
  }, []);
  if (!voice) return null;
  function toggle() {
    speechSynthesis.cancel();
    if (on) return setOn(false);
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice; u.lang = voice!.lang; u.onend = u.onerror = () => setOn(false);
    speechSynthesis.speak(u); setOn(true);
  }
  return <div><button className="btn ghost small" onClick={toggle} aria-pressed={on}>{on ? "توقف صدا" : "گوش دادن"}</button></div>;
}
