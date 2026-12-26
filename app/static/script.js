const element = id => document.getElementById(id);
const promptElement = element("prompt");
const steps = {
    input_guardrail: element("stepInput"),
    generation: element("stepModel"),
    output_guardrail: element("stepOutput"),
    hallucination_guardrail: element("stepHallucination"),
    completed: element("stepResponse")
};

function updateCount() {
    element("characterCount").innerText = promptElement.value.length;
}
promptElement.addEventListener("input", () => {
    updateCount();
    resetPipeline();
});
const form = element("promptForm");
form.addEventListener("submit", event => {
    event.preventDefault();
    sendPrompt();
});
form.addEventListener("reset", () => {
    resetPipeline();
    element("characterCount").innerText = "0";
    promptElement.focus();
});
for (const button of form.querySelectorAll("[data-prompt]")) {
    button.addEventListener("click", () => useSample(button));
}

function updateNavigation() {
    const hash = location.hash || "#playground";
    for (const link of document.querySelectorAll("nav a[href^='#']")) {
        if (link.hash === hash) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
    }
}
window.addEventListener("hashchange", updateNavigation);
updateNavigation();

function useSample(button) {
    resetPipeline();
    promptElement.value = button.dataset.prompt;
    updateCount();
    promptElement.focus();
}

function showStatus(type, message) {
    element("statusBox").className = "status " + type;
    element("statusBox").innerText = message;
}

function resetPipeline() {
    element("statusBox").classList.add("hidden");
    element("pipelineState").innerText = "Ready";
    for (const step of Object.values(steps)) step.className = "pipeline-step";
    element("securityBox").classList.add("hidden");
    element("responseBox").classList.add("hidden");
    element("responseText").innerText = "";
}

function renderResult(data) {
    const verified = data.status === "success" && data.verification === "GROUNDED";
    const unverified = data.status === "unverified";
    const blocked = data.status === "blocked";
    element("pipelineState").innerText = verified ? "Passed" : blocked ? "Blocked" : unverified ? "Unverified" : "Error";
    if (!(data.stage in steps) || !(verified || unverified || blocked || data.status === "error")) {
        throw new Error("Unexpected response");
    }

    for (const [name, step] of Object.entries(steps)) {
        if (name === data.stage && !verified) {
            step.classList.add(blocked ? "blocked" : "warning");
            if (unverified) steps.completed.classList.add("warning");
            break;
        }
        step.classList.add("success");
    }
    showStatus(verified ? "success" : blocked ? "blocked" : "error",
        verified ? "Response passed all checks." : blocked ? "Response blocked." : data.message);
    element("securityBox").classList.remove("hidden");
    element("stageValue").innerText = data.stage.replaceAll("_", " ").toUpperCase();
    element("categoryValue").innerText = data.category;
    element("messageValue").innerText = data.message;
    const describe = (provider, model) => model ? provider + " (" + model + ")" : provider || "Skipped";
    element("providerDetails").innerText =
        "Generation — " + describe(data.provider, data.model) +
        " · Review — " + describe(data.verifier_provider, data.verifier_model) +
        " · " + data.verification.replaceAll("_", " ").toLowerCase();

    if (verified || unverified) {
        element("reviewBadge").className = verified ? "safe-badge" : "safe-badge warning";
        element("reviewBadge").innerText = verified ? "✓ Checks passed" : "Unverified";
        element("responseText").innerText = data.response;
        element("responseBox").classList.remove("hidden");
    }
}

async function sendPrompt() {
    if (element("sendButton").disabled) return;
    resetPipeline();
    const prompt = promptElement.value.trim();
    if (!prompt) {
        showStatus("blocked", "Please enter a prompt.");
        return;
    }
    const label = element("sendButton").querySelector("span");
    for (const button of form.querySelectorAll("button")) button.disabled = true;
    promptElement.readOnly = true;
    label.innerText = "Processing…";
    element("pipelineState").innerText = "Processing…";
    showStatus("pending", "Processing prompt and checking the response…");
    try {
        const response = await fetch("/generate", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({prompt})
        });
        const data = await response.json();
        if (!response.ok && data.status !== "error") throw new Error("Request failed");
        renderResult(data);
    } catch {
        element("pipelineState").innerText = "Error";
        showStatus("error", "Could not complete the request. Please try again.");
    } finally {
        for (const button of form.querySelectorAll("button")) button.disabled = false;
        promptElement.readOnly = false;
        label.innerText = "Send prompt";
    }
}
