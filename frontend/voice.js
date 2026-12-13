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
    recorder.ondataavailable = event => chunks.push(event.data);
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
    stream.getTracks().forEach(track => track.stop());
  }
}

async function executeCommand(command) {
  if (!["start", "stop", "reset", "status"].includes(command)) {
    feedback.textContent = "Command rejected. No action taken.";
    return;
  }
  if (command === "stop" && agentRunning) await toggleAgentRun();
  if (command === "reset" || (command === "start" && (!activeMission || activeMission.done))) {
    if (missionBusy) throw new Error("Wait for the current step to finish.");
    await resetMission();
  }
  if (command === "start" && !agentRunning && !missionBusy) void toggleAgentRun();
  const state = activeMission?.done ? (activeMission.success ? "Complete" : "Timed out") :
    (agentRunning ? "Running" : "Stopped");
  const text = activeMission ?
    `${state}. ${activeMission.rescued_count} of ${activeMission.victims.length} rescued. ${activeMission.remaining_steps} steps left.` :
    "No active mission.";
  feedback.textContent = text;
  const synth = window.speechSynthesis;
  const voice = synth?.getVoices().find(v => v.localService && v.lang.startsWith("en"));
  if (voice) {
    const reply = new SpeechSynthesisUtterance(text);
    reply.voice = voice;
    synth.cancel();
    synth.speak(reply);
  } else {
    const reply = await fetch(API_BASE + "/api/voice/status", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ running: agentRunning })
    });
    if (!reply.ok) { feedback.textContent += " No local speech engine available."; return; }
    const url = URL.createObjectURL(await reply.blob());
    const audio = new Audio(url);
    audio.onended = () => URL.revokeObjectURL(url);
    try { await audio.play(); } catch { URL.revokeObjectURL(url); feedback.textContent += " Playback blocked."; }
  }
}

for (const button of document.querySelectorAll("#listen, #record")) {
  button.addEventListener("click", async () => {
    const buttons = document.querySelectorAll("#listen, #record");
    buttons.forEach(b => { b.disabled = true; });
    try {
      const audio = await capture();
      if (button.id === "record") {
        const link = document.createElement("a");
        link.href = URL.createObjectURL(audio);
        link.download = `command-${Date.now()}.wav`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 5000);
        feedback.textContent = "WAV downloaded. Sort by speaker, split and command before training.";
      } else {
        const response = await fetch(API_BASE + "/api/voice", { method: "POST", body: audio });
        const result = await response.json();
        if (!response.ok) throw new Error(result.message);
        await executeCommand(result.command);
      }
    } catch (error) {
      feedback.textContent = error.message;
    } finally {
      buttons.forEach(b => { b.disabled = false; });
    }
  });
}
