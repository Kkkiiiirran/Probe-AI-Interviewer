"use client";

import { useEffect, useRef, useState } from "react";

// Empty string = same-origin (HTTPS proxy / Cloudflare Tunnel). Do not use || "" fallback.
const API =
  process.env.NEXT_PUBLIC_API_URL !== undefined
    ? process.env.NEXT_PUBLIC_API_URL
    : "http://localhost:8000";

type ScoreItem = {
  question_id: string;
  answer_text: string;
  decision: string;
  missing_fact_id: string | null;
  follow_up_text: string | null;
  facts_hit: string[];
  facts_missed: string[];
};

type SessionStart = {
  session_id: string;
  agent_text: string;
  agent_audio_url: string | null;
  questions: { id: string; prompt: string }[];
};

export default function HomePage() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [agentText, setAgentText] = useState("");
  const [transcript, setTranscript] = useState("");
  const [status, setStatus] = useState("Press Start, allow the mic, then answer out loud.");
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [scorecard, setScorecard] = useState<ScoreItem[]>([]);
  const [textFallback, setTextFallback] = useState("");

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const silenceTimerRef = useRef<number | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      stopListening();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function playAgent(url: string | null) {
    if (!url) return;
    const full = url.startsWith("http") ? url : `${API}${url}`;
    if (!audioRef.current) audioRef.current = new Audio();
    audioRef.current.src = full;
    void audioRef.current.play().catch(() => {
      setStatus("Agent audio ready — browser blocked autoplay; click the page and retry Start.");
    });
  }

  async function startSession() {
    setBusy(true);
    setDone(false);
    setScorecard([]);
    setTranscript("");
    try {
      const res = await fetch(`${API}/api/session`, { method: "POST" });
      if (!res.ok) throw new Error(await res.text());
      const data = (await res.json()) as SessionStart;
      setSessionId(data.session_id);
      setAgentText(data.agent_text);
      setStatus("Listen to the question, then speak. Probe waits for a silence gap.");
      playAgent(data.agent_audio_url);
      await beginMic(data.session_id);
    } catch (e) {
      setStatus(`Could not start: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function beginMic(sid: string) {
    stopListening();
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    streamRef.current = stream;

    const ctx = new AudioContext();
    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 2048;
    source.connect(analyser);
    analyserRef.current = analyser;

    const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";
    const recorder = new MediaRecorder(stream, { mimeType: mime });
    chunksRef.current = [];
    recorder.ondataavailable = (ev) => {
      if (ev.data.size > 0) chunksRef.current.push(ev.data);
    };
    recorder.onstop = async () => {
      const blob = new Blob(chunksRef.current, { type: mime });
      await sendAudio(sid, blob);
    };
    mediaRecorderRef.current = recorder;
    recorder.start(250);
    setRecording(true);
    watchSilence(sid, recorder);
  }

  function watchSilence(sid: string, recorder: MediaRecorder) {
    const analyser = analyserRef.current;
    if (!analyser) return;
    const data = new Uint8Array(analyser.fftSize);
    const silenceMs = 900;
    let silentFor = 0;
    let last = performance.now();
    let heardSpeech = false;

    const tick = (now: number) => {
      if (!mediaRecorderRef.current || mediaRecorderRef.current.state === "inactive") return;
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i++) {
        const v = (data[i] - 128) / 128;
        sum += v * v;
      }
      const rms = Math.sqrt(sum / data.length);
      const dt = now - last;
      last = now;
      if (rms > 0.04) {
        heardSpeech = true;
        silentFor = 0;
        setStatus("Listening…");
      } else if (heardSpeech) {
        silentFor += dt;
        setStatus(`Silence ${Math.round(silentFor)} ms…`);
        if (silentFor >= silenceMs && recorder.state === "recording") {
          recorder.stop();
          setRecording(false);
          setStatus("Processing your answer…");
          return;
        }
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
  }

  function stopListening() {
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    if (silenceTimerRef.current) window.clearTimeout(silenceTimerRef.current);
    mediaRecorderRef.current?.stop();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    mediaRecorderRef.current = null;
    streamRef.current = null;
    setRecording(false);
  }

  async function sendAudio(sid: string, blob: Blob) {
    setBusy(true);
    stopListening();
    try {
      const form = new FormData();
      form.append("session_id", sid);
      form.append("audio", blob, "turn.webm");
      const res = await fetch(`${API}/api/turn/audio`, { method: "POST", body: form });
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      setTranscript(data.transcript || "");
      setAgentText(data.agent_text || "");
      playAgent(data.agent_audio_url);
      if (data.done) {
        setDone(true);
        setScorecard(data.scorecard || []);
        setStatus("Interview complete.");
      } else {
        setStatus(
          data.decision === "follow_up"
            ? `Follow-up ${data.follow_up_count || ""} — still missing a required fact; Probe will rephrase up to 5 times.`
            : "Next question — speak when ready."
        );
        await beginMic(sid);
      }
    } catch (e) {
      setStatus(`Turn failed: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function sendText() {
    if (!sessionId || !textFallback.trim()) return;
    setBusy(true);
    stopListening();
    try {
      const res = await fetch(`${API}/api/turn/text`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, text: textFallback.trim() }),
      });
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      setTranscript(data.transcript || "");
      setAgentText(data.agent_text || "");
      setTextFallback("");
      playAgent(data.agent_audio_url);
      if (data.done) {
        setDone(true);
        setScorecard(data.scorecard || []);
        setStatus("Interview complete.");
      } else {
        setStatus(
          data.decision === "follow_up"
            ? `Follow-up ${data.follow_up_count || ""} — missing fact; will rephrase (max 5).`
            : "Next question."
        );
        await beginMic(sessionId);
      }
    } catch (e) {
      setStatus(`Text turn failed: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="shell">
      <h1 className="brand">Probe</h1>
      <p className="lede">
        A spoken practice interview for one role. Answer out loud. If a required fact is missing,
        Probe asks once — then shows what you hit and what you skipped.
      </p>

      <div className="controls">
        <button className="btn accent" onClick={startSession} disabled={busy || recording}>
          Start
        </button>
        <button className="btn secondary" onClick={stopListening} disabled={!recording}>
          Stop mic
        </button>
      </div>

      <section className="stage">
        <p className="kicker">Agent</p>
        <p className="agent-line">{agentText || "Waiting to start."}</p>
        <p className="kicker" style={{ marginTop: "1.4rem" }}>
          Your transcript
        </p>
        <div className="transcript">{transcript || "—"}</div>
        <p className="status">{status}</p>

        <div className="controls" style={{ marginTop: "1.25rem" }}>
          <input
            value={textFallback}
            onChange={(e) => setTextFallback(e.target.value)}
            placeholder="Text fallback if mic fails"
            style={{
              flex: 1,
              minWidth: "220px",
              padding: "0.8rem 1rem",
              border: "1px solid var(--line)",
              background: "rgba(255,255,255,0.5)",
              color: "var(--ink)",
            }}
          />
          <button className="btn" onClick={sendText} disabled={!sessionId || busy}>
            Send text
          </button>
        </div>
      </section>

      {done && (
        <section className="scorecard">
          <h2>Scorecard</h2>
          {scorecard.map((row, i) => (
            <div className="row" key={`${row.question_id}-${i}`}>
              <h3>{row.question_id}</h3>
              <p className="meta">You: {row.answer_text}</p>
              {row.follow_up_text && <p className="meta">Follow-up: {row.follow_up_text}</p>}
              <div className="tags">
                {row.facts_hit?.map((f) => (
                  <span className="tag hit" key={f}>
                    hit {f}
                  </span>
                ))}
                {row.facts_missed?.map((f) => (
                  <span className="tag miss" key={f}>
                    missed {f}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </section>
      )}
    </main>
  );
}
