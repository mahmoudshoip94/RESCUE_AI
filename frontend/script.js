const statusText = document.querySelector("#connection-status");
const indicator = document.querySelector("#indicator");

async function checkBackend() {
  statusText.textContent = "Checking local backend…";
  indicator.className = "indicator pending";

  try {
    const response = await fetch("http://127.0.0.1:8000/api/health", {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    statusText.textContent = `Connected — ${data.service}`;
    indicator.className = "indicator online";
  } catch (error) {
    statusText.textContent = "Backend unavailable. Start both services with run.bat.";
    indicator.className = "indicator offline";
  }
}

document.querySelector("#retry").addEventListener("click", checkBackend);
checkBackend();
