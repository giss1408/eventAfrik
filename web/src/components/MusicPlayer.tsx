"use client";

import { useEffect, useRef, useState } from "react";
import { trackOf } from "@/lib/music";
import type { Tone } from "@/lib/types";

/**
 * The music of the card. Browsers only allow sound after a tap, so it starts when the guest opens the card (CardIntro announces it). It never
 * loads before that, fades in, stops when the tab is hidden, and always shows a button to cut it. Silence is the default of every event.
 */
export function MusicPlayer({ track, tone }: { track: string; tone: Tone }) {
  const t = trackOf(track, tone);
  const audio = useRef<HTMLAudioElement>(null);
  const [on, setOn] = useState(false);
  const wanted = useRef(false); // she asked for music (so we resume it when the tab comes back)

  async function play() {
    const a = audio.current;
    if (!a || !t) return;
    a.volume = 0;
    try {
      await a.play();
    } catch {
      return; // the browser refused: the button stays, she can tap it
    }
    wanted.current = true;
    setOn(true);
    let v = 0; // fade in over about 1.5 seconds
    const id = setInterval(() => {
      v = Math.min(t.volume, v + t.volume / 15);
      a.volume = v;
      if (v >= t.volume) clearInterval(id);
    }, 100);
  }

  function stop() {
    wanted.current = false;
    audio.current?.pause();
    setOn(false);
  }

  useEffect(() => {
    const open = () => void play();
    window.addEventListener("card:open", open);
    const vis = () => {
      const a = audio.current;
      if (!a) return;
      if (document.hidden) a.pause();
      else if (wanted.current) void a.play().catch(() => {});
    };
    document.addEventListener("visibilitychange", vis);
    return () => {
      window.removeEventListener("card:open", open);
      document.removeEventListener("visibilitychange", vis);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [track]);

  if (!t) return null;
  return (
    <>
      <audio ref={audio} src={`/music/${t.key}.mp3`} loop preload="none" />
      <button type="button" className="music-btn" aria-pressed={on} onClick={() => (on ? stop() : void play())}>
        <span aria-hidden="true">♪</span> {on ? "Couper la musique" : "Écouter la musique"}
      </button>
    </>
  );
}
