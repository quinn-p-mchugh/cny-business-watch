{#
  The chart page's script, included in page.html. Values are already JSON, so they're written as they are:
    script.spec      the Vega-Lite spec
    script.labels    axis label -> link, for labels that name one business
    script.town      pattern that finds a town in parentheses at the end of a label
    script.source    the line naming the report the data comes from
    script.saved_as  the chart's file name, for saved copies
    script.image     the PNG's <img> element, shown if the chart can't be drawn
    script.fluid     whether the chart fills the window (redrawn on resize)
    script.room      pixels a window-sized chart leaves for labels and margins
    name             the chart's file name, without extension
#}
// Axis labels that name a business open its page too, like its bar or point.
const LABEL_LINKS = {{ script.labels | safe }};
// A drag that starts on a linked mark moves the chart; it should not also open the link.
let pressed = null;
const box = document.getElementById("chart");
box.addEventListener("pointerdown", e => { pressed = [e.clientX, e.clientY]; }, true);
box.addEventListener("click", e => {
  const from = pressed;
  pressed = null;
  // e.detail is 0 for a keyboard activation, which has no pointer position.
  if (e.detail !== 0 && from && Math.hypot(e.clientX - from[0], e.clientY - from[1]) > 5) {
    e.stopPropagation(); e.preventDefault(); return;
  }
  const label = e.target.closest(".role-axis-label text");  // its text includes a town split off below
  const href = label && LABEL_LINKS[label.textContent];
  if (href) window.top.location.href = href;
}, true);
// Names are drawn bold; set each town in parentheses back to normal weight, as plain_towns does for the image.
// Vega redraws labels when the chart moves, so this runs after every change.
const TOWN_IN_LABEL = new RegExp({{ script.town | safe }});
function plainTowns() {
  for (const label of box.querySelectorAll('.role-axis-label text[font-weight="bold"]')) {
    const found = label.querySelector("tspan") ? null : TOWN_IN_LABEL.exec(label.textContent);
    if (!found) continue;
    const town = document.createElementNS("http://www.w3.org/2000/svg", "tspan");
    town.setAttribute("font-weight", "normal");
    town.textContent = " " + found[2];
    label.textContent = found[1];
    label.appendChild(town);
  }
}
new MutationObserver(plainTowns).observe(box, {childList: true, subtree: true, characterData: true});
// Name the report and the day viewed under the subtitle, so a saved copy says when it was made.
const VIEWED = new Date();
function stamp(spec) {
  const day = VIEWED.toLocaleDateString("en-US", {month: "short", day: "numeric", year: "numeric"});
  const title = typeof spec.title === "object" ? spec.title : {text: spec.title || ""};
  title.subtitle = [].concat(title.subtitle || [], {{ script.source | safe }} + ". Viewed " + day + ".");
  spec.title = title;
  return spec;
}
// The file name ends with the reader's own date, as YYYY-MM-DD.
const SAVED_AS = {{ script.saved_as | safe }} + "-" + VIEWED.toLocaleDateString("en-CA");
// Subtitle lines wrap to the window, so none is cut off on a phone.
const measure = document.createElement("canvas").getContext("2d");
function wrapped(lines, font, room) {
  measure.font = font + " " + getComputedStyle(document.body).fontFamily;
  const found = [];
  for (const line of lines) {
    let now = "";
    for (const word of line.split(" ")) {
      if (now && measure.measureText(now + " " + word).width > room) { found.push(now); now = word; }
      else now = now ? now + " " + word : word;
    }
    found.push(now);
  }
  return found;
}
const PADDING = 12;  // the chart's own padding, from _theme in cbw/charts.py
const MENU_ROOM = 48;  // the save menu's button, top right
// The frame on the report or business page starts at a guessed height; set it to what the chart needs.
function fitFrame() {
  const frame = window.frameElement;  // null when the page is opened on its own
  if (frame) frame.style.height = Math.ceil(document.body.getBoundingClientRect().height) + 16 + "px";
}
function draw(spec) {
  const room = document.body.clientWidth - 2 * PADDING;
  // The title leaves room for the menu button at its right.
  const title = wrapped([].concat(spec.title.text), "600 20px", room - MENU_ROOM);
  const shown = {...spec, title: {...spec.title, text: title, subtitle: wrapped(spec.title.subtitle, "14px", room)}};
  return vegaEmbed("#chart", shown, {renderer: "svg", loader: {target: "_top"}, downloadFileName: SAVED_AS,
      actions: {export: true, source: false, compiled: false, editor: false}})
    .then(result => { fitFrame(); return result; })
    .catch(err => { document.getElementById("chart").innerHTML = {{ script.image | safe }}; console.error(err); });
}
{% if script.fluid %}
// Faceted charts can't use Vega-Lite's own "container" width, so the plot's width is set from the window before drawing.
const spec = stamp({{ script.spec | safe }});
let shown = null;
function fit() {
  const view = spec.spec || spec;
  view.width = Math.max(240, document.documentElement.clientWidth - {{ script.room }});
  if (shown) shown.finalize();  // release the previous drawing's listeners and timers
  return draw(spec).then(result => { shown = result || null; });
}
let resizing;
window.addEventListener("resize", () => { clearTimeout(resizing); resizing = setTimeout(fit, 200); });
fit(); // {{ name }} fills the window
{% else %}
draw(stamp({{ script.spec | safe }}));
{% endif %}
