// A single explicit recording per click. No browser speech recognition or remote TTS.
const feedback = document.querySelector("#voice-feedback");

function wav(samples) {
  const data = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const put = (offset, text) => [...text].forEach((c, i) => data.setUint8(offset + i, c.charCodeAt(0)));
  put(0, "RIFF");
  data.setUint32(4, data.byteLength - 8, true);
  put(8, "WAVEfmt ");
  data.setUint32(16, 16, true);
  data.setUint16(20, 1, true);
  data.setUint16(22, 1, true);
  data.setUint32(24, 16000, true);
  data.setUint32(28, 32000, true);
  data.setUint16(32, 2, true);
  data.setUint16(34, 16, true);
  put(36, "data");
  data.setUint32(40, data.byteLength - 44, true);
  samples.forEach((v, i) => data.setInt16(44 + 2 * i, Math.max(-1, Math.min(1, v)) * 32767, true));
  return new Blob([data.buffer], { type: "audio/wav" });
}

async function capture() {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  try {
    const recorder = new MediaRecorder(stream);
    const chunks = [];
    recorder.ondataavailable = (event) => chunks.push(event.data);
    const recorded = new Promise((resolve, reject) => {
      recorder.onstop = resolve;
      recorder.onerror = reject;
    });
    recorder.start();
    feedback.textContent = "Listening for two seconds…";
    await wait(2000);
    recorder.stop();
    await recorded;
    const ctx = new OfflineAudioContext(1, 32000, 16000);
    const source = ctx.createBufferSource();
    source.buffer = await ctx.decodeAudioData(await new Blob(chunks).arrayBuffer());
    source.connect(ctx.destination);
    source.start();
    return wav((await ctx.startRendering()).getChannelData(0));
  } finally {
    stream.getTracks().forEach((track) => track.stop());
  }
}

async function executeCommand(command) {
  if (!["start", "stop", "reset", "status"].includes(command)) {
    feedback.textContent = "Command rejected. No action taken.";
    return;
  }
  if (command === "stop") pause();
  if (command === "reset") await resetMission();
  if (command === "start") {
    if (mission?.done) await resetMission();
    start();
  }
  const text = mission
    ? `${$("#state").textContent}. ${mission.rescued_count} of ${mission.victims.length} rescued. ${mission.remaining_steps} steps left.`
    : "No active mission.";
  feedback.textContent = text;
  const synth = window.speechSynthesis;
  const voice = synth?.getVoices().find((v) => v.localService && v.lang.startsWith("en"));
  if (voice) {
    const reply = new SpeechSynthesisUtterance(text);
    reply.voice = voice;
    synth.cancel();
    synth.speak(reply);
  } else {
    const reply = await fetch(API_BASE + "/api/voice/status", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ running }),
    });
    if (!reply.ok) {
      feedback.textContent += " No local speech engine available.";
      return;
    }
    const url = URL.createObjectURL(await reply.blob());
    const audio = new Audio(url);
    audio.onended = () => URL.revokeObjectURL(url);
    try {
      await audio.play();
    } catch {
      URL.revokeObjectURL(url);
      feedback.textContent += " Playback blocked.";
    }
  }
}

let calibration,
  recording = false;
const commands = ["start", "stop", "reset", "status"];
function voiceControls() {
  const ready = calibration?.ready;
  $("#listen").disabled = recording || !ready;
  for (const el of $$("#record,#split,#word,.close")) el.disabled = recording;
  $("#calibration").textContent = ready
    ? "Human model validated locally"
    : "Calibration required · live commands unavailable";
  const counts = calibration?.counts;
  $("#calibrate").disabled =
    recording ||
    !counts ||
    Object.values(counts.train).some((n) => n < 3) ||
    Object.values(counts.test).some((n) => n < 1);
  if (!counts) return;
  $("#counts").innerHTML = table(
    [...commands, "unknown"].map((w) => ({ word: title(w), train: counts.train[w], test: counts.test[w] })),
    [
      ["Word", "word"],
      ["Training", "train"],
      ["Test", "test"],
    ],
  );
  const report = calibration.report;
  $("#report").textContent = report
    ? `${report.correct} of ${report.total} test clips correct. ` +
      report.rows
        .filter((r) => r.command !== (r.label === "unknown" ? null : r.label))
        .map((r) => r.label + " → " + (r.command || "rejected"))
        .join(", ")
    : "All test commands must match and unknown speech must be rejected.";
}
$("#split").onchange = () =>
  options($("#word"), $("#split").value === "train" ? commands : [...commands, "unknown"]);
$("#split").onchange();
$("#mic").onclick = () =>
  attempt(async () => {
    calibration = await api("voice");
    feedback.textContent = "";
    voiceControls();
    $("#voice").showModal();
  });
$("#voice").oncancel = (e) => {
  if (recording) e.preventDefault();
};
for (const id of ["listen", "record", "calibrate"])
  $("#" + id).onclick = async () => {
    recording = true;
    voiceControls();
    try {
      if (id === "calibrate") {
        feedback.textContent = "Training and testing locally…";
        calibration = await api("voice/calibrate", { human: true });
        feedback.textContent = calibration.ready
          ? "Validation passed."
          : "Validation failed. Live commands disabled.";
      } else {
        if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
          throw Error("Microphone unavailable. Use localhost or HTTPS and allow microphone access.");
        feedback.textContent = "Waiting for microphone…";
        const audio = await capture();
        if (id === "record") {
          calibration = await api(
            "voice/record?split=" + $("#split").value + "&word=" + $("#word").value,
            audio,
          );
          feedback.textContent = "Sample saved.";
        } else await executeCommand((await api("voice", audio)).command);
      }
    } catch (e) {
      calibration = null;
      feedback.textContent =
        e.name === "NotAllowedError"
          ? "Microphone permission denied. Allow access in browser settings."
          : e.message;
      try {
        calibration = await api("voice");
      } catch {}
    } finally {
      recording = false;
      voiceControls();
    }
  };
