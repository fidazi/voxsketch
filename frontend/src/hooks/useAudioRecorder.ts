import { useEffect, useRef, useState } from "react";
import fixWebmDuration from "fix-webm-duration";

export function useAudioRecorder() {
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const alive = useRef(true);
  const startedAt = useRef<number | null>(null);

  const [status, setStatus] = useState<
    "idle" | "requesting" | "recording" | "stopping" | "ready"
  >("idle");

  const [blob, setBlob] = useState<Blob | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    alive.current = true;

    return () => {
      alive.current = false;

      if (recorder.current?.state === "recording") {
        recorder.current.stop();
      }

      stream.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    if (!blob) {
      setUrl(null);
      return;
    }

    const objectUrl = URL.createObjectURL(blob);

    setUrl(objectUrl);

    return () => {
      URL.revokeObjectURL(objectUrl);
    };
  }, [blob]);

  useEffect(() => {
    if (status !== "recording") return;

    const start = Date.now();

    const timer = window.setInterval(() => {
      setSeconds(
        Math.floor((Date.now() - start) / 1000)
      );
    }, 250);

    return () => clearInterval(timer);
  }, [status]);

  async function start() {
    setError(null);

    if (
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setError(
        "This browser does not support recording. Use a current browser on localhost or HTTPS."
      );
      return;
    }

    setStatus("requesting");

    try {
      const mic = await navigator.mediaDevices.getUserMedia({
        audio: true,
      });

      if (!alive.current) {
        mic.getTracks().forEach((track) => track.stop());
        return;
      }

      stream.current = mic;

      const mime = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
        "audio/mp4",
      ].find((type) =>
        MediaRecorder.isTypeSupported(type)
      );

      if (!mime) {
        throw new Error(
          "No supported audio recording format is available in this browser."
        );
      }

      const current = new MediaRecorder(mic, {
        mimeType: mime,
      });
      // Keep the recorder-selected MIME type. `fixWebmDuration` may return a Blob
      // without one, but the upload filename and multipart MIME must still match.
      const recordingMime = current.mimeType || mime;

      const chunks: Blob[] = [];
      let size = 0;
      let failed = false;

      console.log(
        "MediaRecorder MIME:",
        current.mimeType
      );

      current.ondataavailable = (event) => {
        console.log(
          "Audio chunk:",
          event.data.size,
          "bytes"
        );

        if (event.data.size > 0) {
          chunks.push(event.data);
          size += event.data.size;
        }

        if (
          size > 24 * 1024 * 1024 &&
          current.state === "recording"
        ) {
          current.stop();
        }
      };

      current.onerror = () => {
        failed = true;

        mic.getTracks().forEach(
          (track) => track.stop()
        );

        if (alive.current) {
          setError(
            "Recording failed. Check your microphone and try again."
          );

          setStatus("idle");
        }
      };

      current.onstop = async () => {
        mic.getTracks().forEach(
          (track) => track.stop()
        );

        stream.current = null;
        recorder.current = null;

        if (!alive.current || failed) return;

        const rawRecording = new Blob(chunks, {
          type: recordingMime,
        });

        if (!rawRecording.size) {
          setError(
            "Recording is empty. Please record again."
          );

          setStatus("idle");
          return;
        }

        const durationMs =
          startedAt.current !== null
            ? performance.now() -
              startedAt.current
            : seconds * 1000;

        let finalRecording = rawRecording;

        if (
          recordingMime.includes("webm")
        ) {
          try {
           finalRecording =
  await fixWebmDuration(
    rawRecording,
    durationMs
  );
          } catch (err) {
            console.warn(
              "Unable to repair WebM duration:",
              err
            );
          }
        }

        // Preserve the container MIME type after optional WebM duration repair.
        if (finalRecording.type !== recordingMime) {
          finalRecording = new Blob([finalRecording], { type: recordingMime });
        }

        console.log(
          "Final Blob size:",
          finalRecording.size
        );

        console.log(
          "Final Blob type:",
          finalRecording.type
        );

        console.log(
          "Recorded duration:",
          durationMs
        );

        if (!alive.current) return;

        setBlob(finalRecording);
        setStatus("ready");

        startedAt.current = null;
      };

      recorder.current = current;

      setBlob(null);
      setSeconds(0);

      startedAt.current =
        performance.now();

      current.start(1000);

      setStatus("recording");

    } catch (err) {
      stream.current
        ?.getTracks()
        .forEach((track) => track.stop());

      stream.current = null;

      if (!alive.current) return;

      const name =
        err instanceof DOMException
          ? err.name
          : "";

      setError(
        name === "NotAllowedError"
          ? "Microphone permission denied. Allow microphone access in browser settings and retry."
          : name === "NotFoundError"
            ? "No microphone found. Connect a microphone and retry."
            : name === "NotReadableError"
              ? "The microphone is unavailable or in use by another application."
              : err instanceof Error
                ? err.message
                : "Unable to start recording."
      );

      setStatus("idle");
    }
  }

  function stop() {
    const current = recorder.current;

    if (
      !current ||
      current.state !== "recording"
    ) {
      return;
    }

    setStatus("stopping");

    try {
      current.requestData();
    } catch {
      // Safe to ignore.
    }

    current.stop();
  }

  function reset() {
    setBlob(null);
    setStatus("idle");
    setSeconds(0);
    setError(null);
    startedAt.current = null;
  }

  return {
    status,
    blob,
    url,
    seconds,
    error,
    start,
    stop,
    reset,
  };
}
