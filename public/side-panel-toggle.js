// UI only: a header button to hide and show the side panel ("What DeepEven can see").
// Chainlit's own close arrow removes the panel for good, so it's hidden and this
// button just hides or shows the panel instead.
const PANEL = "[data-panel] ~ [data-panel]"; // the side panel is the second panel

const style = document.createElement("style");
style.textContent = `
  ${PANEL} #side-view-title button { display: none; }
  body.de-panel-hidden ${PANEL},
  body.de-panel-hidden [data-panel-resize-handle-id] { display: none !important; }
`;
document.head.appendChild(style);

let hidden = false;

function addButton() {
  const panel = document.querySelector(PANEL);
  const readme = [...document.querySelectorAll("#header button")].find((b) => b.textContent === "Readme");
  let button = document.getElementById("de-panel-toggle");

  if (!panel || !readme) {
    button?.remove();
    return;
  }
  if (!button) {
    button = document.createElement("button");
    button.id = "de-panel-toggle";
    button.type = "button";
    button.className = readme.className; // look like the Readme button
    button.addEventListener("click", () => {
      hidden = !hidden;
      update();
    });
    readme.before(button);
  }
  update();

  function update() {
    document.body.classList.toggle("de-panel-hidden", hidden);
    const label = hidden ? "Show what it sees" : "Hide what it sees";
    if (button.textContent !== label) button.textContent = label; // avoid re-triggering the observer
  }
}

// Chainlit re-renders the header and opens the panel after loading, so keep checking
new MutationObserver(addButton).observe(document.body, { childList: true, subtree: true });
