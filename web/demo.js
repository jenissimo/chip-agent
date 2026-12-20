const selector = document.querySelector("#score");
const effect = document.querySelector("#effect");

export async function start(button) {
  button.disabled = selector.disabled = true;
  const scoreUrl = "./" + selector.value + ".pmb";
  let context, node;
  function stop() {
    node?.disconnect();
    void context?.close();
    effect.disabled = true;
    effect.onclick = null;
    button.disabled = selector.disabled = false;
    button.textContent = "Start";
    button.onclick = () => start(button);
  }
  try {
    context = new AudioContext();
    await context.resume();
    const wasm = await WebAssembly.compile(await (await fetch("./pm.wasm")).arrayBuffer());
    await context.audioWorklet.addModule("./pm-worklet.js");
    const score = await (await fetch(scoreUrl)).arrayBuffer();
    node = new AudioWorkletNode(context, "proc-music", { processorOptions: { wasm, score, seed: 1 }, outputChannelCount: [2] });
    node.connect(context.destination);
    const loaded = new Promise((resolve, reject) => {
      node.onprocessorerror = () => reject(new Error("Worklet failed"));
      node.port.onmessage = ({ data }) => data.ok ? resolve() : reject(new Error("PM01 loading failed"));
    });
    await loaded;
    button.textContent = "Stop";
    button.disabled = false;
    button.onclick = stop;
    effect.disabled = false;
    const name = selector.selectedOptions[0].dataset.effect;
    effect.onclick = () => node.port.postMessage({type: "sfx", name});
  } catch (error) {
    stop();
    button.textContent = `Audio unavailable: ${error.message}`;
  }
}
