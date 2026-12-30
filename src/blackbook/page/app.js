{
  const data = JSON.parse(document.getElementById("data").textContent);
  const people = data.people;
  const START = people.length; // the drawing position of whoever is asking
  const $ = (id) => document.getElementById(id);
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Build page elements without ever treating a name as HTML.
  function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else if (key in node && !key.includes("-")) node[key] = value;
      else node.setAttribute(key, value);
    }
    node.append(...children.flat().filter((child) => child !== null && child !== undefined));
    return node;
  }

  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const job = (p) => [p.role, p.company].filter(Boolean).join(", ");
  const does = (p) => [p.profession, ...p.also].filter(Boolean);
  const alsoText = (p) => (p.also.length ? `On the side: ${p.also.join(", ")}` : "");

  const first = (name) => name.split(" ")[0];
  // The team lists you first, under the name "You", which needs its own grammar.
  const isYou = (name) => name === data.team[0];
  const you = (name) => (isYou(name) ? "you" : name);
  const verb = (name, plain) => (isYou(name) ? plain : `${plain}s`);

  function chance(score) {
    const [, count, words] = data.chances.find(([lowest]) => score >= lowest);
    return { count, words: words[0].toUpperCase() + words.slice(1) };
  }
  function stars(score) {
    const { count, words } = chance(score);
    return el("span", { className: "stars", role: "img", "aria-label": `${count} of 5 stars, ${words}` },
      "★".repeat(count), el("span", {}, "★".repeat(5 - count)));
  }
  const between = (steps) => (steps === 1 ? "Already met" : `${plural(steps - 1, "introduction")} away`);
  const percent = (value) => `${Math.round(value * 100)}%`;

  // ---------- State ----------

  const state = {
    tab: "routes",
    arrange: "steps",
    from: { member: 0 },
    to: null,
    shortest: false,
    crafts: [],
    allCrafts: false,
    member: 0,
    risk: "High",
    account: null,
    lead: null,
    teamBy: "person",
    group: null,
    example: null,
    about: "",
    drafting: false,
  };
  let net, best, shortest;

  function setFrom(from) {
    state.from = from;
    net = Routes.network(data, from);
    best = Routes.best(net);
    shortest = Routes.shortest(net);
  }
  const startIndex = () => state.from.person ?? START;
  const nameOf = (i) => (i === START ? data.team[state.from.member] : people[i].name);
  const askerProfile = () => (state.from.member === undefined ? people[state.from.person] : data.profiles[state.from.member]);
  const memberNets = data.team.map((_, member) => Routes.network(data, { member }));
  const memberRoutes = memberNets.map((network) => Routes.best(network));

  // ---------- Where everyone goes on the map ----------

  const GAP = 15;
  const spot = Array.from({ length: START + 1 }, () => ({ x: 0, y: 0, fromX: 0, fromY: 0, toX: 0, toY: 0 }));
  let labels = []; // group names, with the place they point to
  let rings = [];
  let moveStart = 0;
  let camera = { x: 0, y: 0, k: 1 };
  let cameraFrom = null;
  let cameraTo = null;
  let fitted = true;

  const canvas = $("canvas");
  const pen = canvas.getContext("2d");
  let width = 1;
  let height = 1;

  const groupers = {
    industry: (p) => p.industry || "No industry",
    profession: (p) => p.profession || "No profession",
    city: (p) => p.city || "No city",
    company: (p) => p.company || "No company",
    knownBy: (p) => {
      const who = data.team.filter((_, m) => p.knownBy[m]);
      return who.length === 0 ? "Nobody yet" : who.length === 1 ? `Only ${you(who[0])}` : "Two or more of us";
    },
  };

  function arrange(animate = true) {
    labels = [];
    rings = [];
    $("caption").textContent =
      state.arrange === "steps"
        ? `Every dot is a person. The farther out they are, the more introductions it'd take ${you(nameOf(startIndex()))} to meet them.`
        : "Every dot is a person, and a line means two people know each other.";
    if (state.arrange === "steps") placeRings();
    else placeGroups(groupers[state.arrange]);
    const now = performance.now();
    for (const s of spot) {
      s.fromX = s.x;
      s.fromY = s.y;
    }
    moveStart = animate && !calm ? now : -1e9;
    fit(animate);
  }

  // The map is always this much wider than it is tall. Resizing the window only scales it.
  const SHAPE = 1.2;
  const sx = Math.sqrt(SHAPE);
  const sy = 1 / sx;

  // One ring per step. People sit near whoever leads to them, which keeps lines short.
  function placeRings() {
    const start = startIndex();
    const byStep = new Map();
    const parent = new Map();
    const outside = [];
    people.forEach((_, i) => {
      if (i === start) return;
      const route = shortest(i);
      if (!route) return outside.push(i);
      parent.set(i, route.people[route.people.length - 2]);
      if (!byStep.has(route.steps)) byStep.set(route.steps, []);
      byStep.get(route.steps).push(i);
    });
    const angle = new Map([[start, 0]]);
    put(start, 0, 0);
    if (start !== START) put(START, 0, 0);
    let radius = 58;
    const place = (list, label) => {
      const rows = Math.max(1, Math.ceil((list.length * GAP) / (2 * Math.PI * (radius + GAP))));
      list.forEach((i, position) => {
        const a = (2 * Math.PI * position) / list.length - Math.PI / 2;
        const r = radius + (position % rows) * GAP;
        angle.set(i, a);
        put(i, Math.cos(a) * r * sx, Math.sin(a) * r * sy);
      });
      const outer = radius + (rows - 1) * GAP + 15;
      rings.push({ rx: outer * sx, ry: outer * sy });
      labels.push({ text: label, x: 0, y: -outer * sy, ring: true });
      radius = outer + 24;
    };
    for (const step of [...byStep.keys()].sort((a, b) => a - b)) {
      const list = byStep.get(step);
      list.sort((a, b) =>
        step === 1
          ? people[a].industry.localeCompare(people[b].industry) || a - b
          : angle.get(parent.get(a)) - angle.get(parent.get(b)) || a - b,
      );
      place(list, `${between(step)} (${list.length})`);
    }
    if (outside.length) place(outside, `No connection yet (${outside.length})`);
  }

  // One cluster per group, biggest in the middle, packed without overlapping.
  function placeGroups(groupOf) {
    const groups = new Map();
    people.forEach((p, i) => {
      const key = groupOf(p);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(i);
    });
    const discs = [{ text: "", members: [], r: 22, x: 0, y: 0 }];
    const ordered = [...groups].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
    for (const [text, members] of ordered) {
      const r = GAP * 0.62 * Math.sqrt(members.length) + 20;
      const disc = { text, members, r, x: 0, y: 0 };
      let bestSpot = null;
      for (const other of discs) {
        for (let turn = 0; turn < 48; turn++) {
          const a = (turn / 48) * 2 * Math.PI;
          const x = other.x + Math.cos(a) * (other.r + r + 1);
          const y = other.y + Math.sin(a) * (other.r + r + 1);
          const far = Math.hypot(x / sx, y / sy);
          if (bestSpot && far >= bestSpot.far) continue;
          if (discs.every((d) => Math.hypot(d.x - x, d.y - y) >= d.r + r)) bestSpot = { x, y, far };
        }
      }
      disc.x = bestSpot.x;
      disc.y = bestSpot.y;
      discs.push(disc);
    }
    put(START, 0, 0);
    for (const disc of discs) {
      // People the asker knows best sit in the middle of each cluster.
      const closeness = (i) => (state.from.member === undefined ? 0 : people[i].knownBy[state.from.member]);
      disc.members.sort((a, b) => closeness(b) - closeness(a) || a - b);
      disc.members.forEach((i, position) => {
        const r = GAP * 0.58 * Math.sqrt(position + 0.4);
        const a = position * 2.399963; // the golden angle spreads points evenly
        put(i, disc.x + Math.cos(a) * r, disc.y + Math.sin(a) * r + 5);
      });
      if (disc.text) {
        const text = `${disc.text} (${disc.members.length})`;
        labels.push({ text, x: disc.x, y: disc.y - disc.r + 14, members: disc.members });
      }
    }
  }

  function put(i, x, y) {
    spot[i].toX = x;
    spot[i].toY = y;
  }

  // ---------- Camera ----------

  function fit(animate = true, only = null) {
    const shown = only ?? spot.map((_, i) => i).filter((i) => i !== START || state.from.person === undefined);
    const xs = shown.map((i) => spot[i].toX);
    const ys = shown.map((i) => spot[i].toY);
    const small = width < 600;
    const clusters = state.arrange !== "steps";
    const pad = { top: small ? 70 : 80, bottom: small ? 60 : clusters ? 76 : 30, side: small ? 14 : 44 };
    const x0 = Math.min(...xs) - 8;
    const x1 = Math.max(...xs) + 8;
    const y0 = Math.min(...ys, ...(only ? [] : labels.map((label) => label.y))) - 8;
    const y1 = Math.max(...ys) + 8;
    const k = Math.min((width - 2 * pad.side) / (x1 - x0), (height - pad.top - pad.bottom) / (y1 - y0), 2.2);
    const target = {
      k: Math.max(k, 0.2),
      x: (x0 + x1) / 2,
      y: (y0 + y1) / 2 - (pad.top - pad.bottom) / 2 / Math.max(k, 0.2),
    };
    fitted = only === null;
    cameraFrom = { ...camera };
    cameraTo = target;
    if (!animate || calm) {
      camera = target;
      cameraTo = null;
    }
    cameraStart = performance.now();
    wake();
  }
  let cameraStart = 0;

  const toScreen = (x, y) => [(x - camera.x) * camera.k + width / 2, (y - camera.y) * camera.k + height / 2];
  const toWorld = (sx, sy) => [(sx - width / 2) / camera.k + camera.x, (sy - height / 2) / camera.k + camera.y];

  function zoomAt(sx, sy, factor) {
    const [wx, wy] = toWorld(sx, sy);
    camera.k = Math.min(6, Math.max(0.15, camera.k * factor));
    camera.x = wx - (sx - width / 2) / camera.k;
    camera.y = wy - (sy - height / 2) / camera.k;
    cameraTo = null;
    fitted = false;
    wake();
  }

  // ---------- What to highlight ----------

  // Each view decides who is filled, ringed or plain, and which route to draw.
  let mark = { filled: new Set(), ring: new Set(), light: new Set(), route: null, dim: false };
  let routeStart = 0;

  function setMark(next) {
    const old = mark.route ? mark.route.join() : "";
    mark = { filled: new Set(), ring: new Set(), light: new Set(), route: null, dim: false, ...next };
    if ((mark.route ? mark.route.join() : "") !== old) routeStart = performance.now() + (calm ? -1e9 : 250);
    wake();
  }

  function legend(...items) {
    $("legend").replaceChildren(...items.map(([kind, text]) => el("span", {}, el("i", { className: kind }), text)));
  }

  // ---------- Drawing ----------

  let frame = 0;
  function wake() {
    if (!frame) frame = requestAnimationFrame(draw);
  }

  const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

  function draw(now) {
    frame = 0;
    let busy = false;
    const moved = Math.min(1, Math.max(0, (now - moveStart) / 800));
    if (moved < 1) busy = true;
    for (const s of spot) {
      s.x = s.fromX + (s.toX - s.fromX) * ease(moved);
      s.y = s.fromY + (s.toY - s.fromY) * ease(moved);
    }
    if (cameraTo) {
      const t = Math.min(1, Math.max(0, (now - cameraStart) / 800));
      for (const key of ["x", "y", "k"]) camera[key] = cameraFrom[key] + (cameraTo[key] - cameraFrom[key]) * ease(t);
      if (t < 1) busy = true;
      else cameraTo = null;
    }

    const ratio = Math.min(window.devicePixelRatio || 1, 2.5);
    pen.setTransform(ratio, 0, 0, ratio, 0, 0);
    pen.clearRect(0, 0, width, height);
    const at = spot.map((s) => toScreen(s.x, s.y));
    const size = Math.max(0.55, Math.min(1.5, camera.k));

    // Rings behind everything, once people have arrived.
    pen.globalAlpha = moved;
    pen.strokeStyle = "#2c2c33";
    pen.lineWidth = 1;
    const [cx, cy] = toScreen(0, 0);
    for (const ring of rings) {
      pen.beginPath();
      pen.ellipse(cx, cy, ring.rx * camera.k, ring.ry * camera.k, 0, 0, 2 * Math.PI);
      pen.stroke();
    }

    // Every relationship, faint.
    pen.globalAlpha = mark.dim ? 0.07 : 0.13;
    pen.strokeStyle = "#ffffff";
    pen.lineWidth = 0.8;
    pen.beginPath();
    for (const [a, b] of data.links) {
      pen.moveTo(...at[a]);
      pen.lineTo(...at[b]);
    }
    if (state.from.member !== undefined) {
      people.forEach((p, i) => {
        if (!p.knownBy[state.from.member]) return;
        pen.moveTo(...at[START]);
        pen.lineTo(...at[i]);
      });
    }
    pen.stroke();

    // The route draws itself from the person asking to the person they want.
    const onRoute = new Set(mark.route ?? []);
    if (mark.route) {
      const legs = mark.route.length - 1;
      const reached = Math.min(legs, Math.max(0, ((now - routeStart) / 380)));
      if (reached < legs) busy = true;
      pen.globalAlpha = 1;
      pen.strokeStyle = "#a476ff";
      pen.lineWidth = 3.5;
      pen.lineCap = "round";
      pen.lineJoin = "round";
      pen.beginPath();
      pen.moveTo(...at[mark.route[0]]);
      for (let leg = 0; leg < legs && leg < reached; leg++) {
        const [x0, y0] = at[mark.route[leg]];
        const [x1, y1] = at[mark.route[leg + 1]];
        const part = Math.min(1, reached - leg);
        pen.lineTo(x0 + (x1 - x0) * part, y0 + (y1 - y0) * part);
      }
      pen.stroke();
    }

    // People.
    const dot = (i, r) => {
      pen.beginPath();
      pen.arc(at[i][0], at[i][1], r, 0, 2 * Math.PI);
    };
    const active = (i) => onRoute.has(i) || mark.filled.has(i) || mark.ring.has(i);
    for (let i = 0; i < START; i++) {
      if (active(i)) continue;
      const light = mark.light.has(i);
      pen.globalAlpha = mark.dim ? (light ? 0.5 : 0.35) : 1;
      pen.fillStyle = light ? "#dcdce4" : "#62626d";
      dot(i, (light ? 4.4 : 3.8) * size);
      pen.fill();
    }
    pen.globalAlpha = 1;
    for (let i = 0; i < START; i++) {
      if (!active(i)) continue;
      const main = onRoute.has(i) || mark.filled.has(i);
      const r = (onRoute.has(i) ? 7.5 : 5.6) * Math.max(size, 0.8);
      dot(i, r);
      pen.fillStyle = main ? "#a476ff" : "#101010";
      pen.fill();
      if (!main) {
        pen.strokeStyle = "#a476ff";
        pen.lineWidth = 2.2;
        pen.stroke();
      } else if (onRoute.has(i)) {
        pen.strokeStyle = "#101010";
        pen.lineWidth = 2;
        pen.stroke();
      }
    }
    if (state.from.person === undefined) {
      dot(START, 9 * Math.max(size, 0.8));
      pen.fillStyle = "#ffffff";
      pen.fill();
      pen.strokeStyle = "#a476ff";
      pen.lineWidth = 3;
      pen.stroke();
    }
    if (hovered !== null && spot[hovered]) {
      dot(hovered, 9 * Math.max(size, 0.8));
      pen.strokeStyle = "#ffffff";
      pen.lineWidth = 2;
      pen.stroke();
    }

    drawLabels(at, onRoute, moved);
    if (busy) wake();
  }

  // Names go on in order of importance. One that would cover another is left out.
  function drawLabels(at, onRoute, moved) {
    const taken = [];
    const free = (box) => taken.every((t) => box.x1 < t.x0 || box.x0 > t.x1 || box.y1 < t.y0 || box.y0 > t.y1);
    const write = (text, x, y, align, color) => {
      pen.textAlign = align;
      pen.textBaseline = "middle";
      pen.lineJoin = "round";
      pen.strokeStyle = "#101010";
      pen.lineWidth = 5;
      pen.strokeText(text, x, y);
      pen.fillStyle = color;
      pen.fillText(text, x, y);
    };
    const family = getComputedStyle(document.body).fontFamily;
    const name = (i, must) => {
      const text = nameOf(i);
      const w = pen.measureText(text).width;
      const [x, y] = at[i];
      const gap = i === START ? 19 : 13;
      const spots = [
        ["left", x + gap, y, x + gap], ["right", x - gap, y, x - gap - w],
        ["center", x, y - 19, x - w / 2], ["center", x, y + 19, x - w / 2],
        ["left", x + 11, y - 15, x + 11], ["right", x - 11, y + 15, x - 11 - w],
      ].map(([align, tx, ty, x0]) => ({ align, tx, ty, box: { x0: x0 - 3, x1: x0 + w + 3, y0: ty - 9, y1: ty + 9 } }));
      const inside = (s) => s.box.x0 > 2 && s.box.x1 < width - 2;
      const choice = spots.find((s) => inside(s) && free(s.box)) ?? (must ? spots.find(inside) ?? spots[2] : null);
      if (!choice) return;
      taken.push(choice.box);
      write(text, choice.tx, choice.ty, choice.align, "#ffffff");
    };

    pen.globalAlpha = 1;
    pen.font = `600 14px ${family}`;
    for (const i of onRoute) taken.push({ x0: at[i][0] - 8, x1: at[i][0] + 8, y0: at[i][1] - 8, y1: at[i][1] + 8 });
    for (const i of mark.route ?? []) name(i, true);
    if (state.from.person === undefined && !onRoute.has(START)) name(START, true);
    if (hovered !== null && !onRoute.has(hovered) && hovered !== START) name(hovered, true);

    pen.globalAlpha = moved;
    pen.font = `500 13px ${family}`;
    const lit = (label) => Number(label.members?.some((i) => mark.filled.has(i) || mark.ring.has(i)) ?? false);
    for (const label of mark.dim ? [...labels].sort((a, b) => lit(b) - lit(a)) : labels) {
      const [x, y] = toScreen(label.x, label.y);
      const w = pen.measureText(label.text).width;
      const box = { x0: x - w / 2 - 4, x1: x + w / 2 + 4, y0: y - 9, y1: y + 9 };
      if (box.x0 < 0 || box.x1 > width || !free(box)) continue;
      taken.push(box);
      write(label.text, x, y, "center", "#c9c9d3");
    }

    // With room to spare, name the highlighted people too.
    const highlighted = new Set([...mark.filled, ...mark.ring]);
    if (camera.k > (highlighted.size > 20 ? 2.4 : 1.2) && moved === 1) {
      pen.globalAlpha = 1;
      pen.font = `500 13px ${family}`;
      for (const i of highlighted) {
        const [x, y] = at[i];
        if (!onRoute.has(i) && x > 0 && x < width && y > 0 && y < height) name(i, false);
      }
    }
  }

  // ---------- Touch and mouse ----------

  let hovered = null;
  const pointers = new Map();
  let travelled = 0;
  let pinch = 0;

  function nearest(sx, sy, reach) {
    let found = null;
    let limit = reach;
    for (let i = 0; i < START; i++) {
      const [x, y] = toScreen(spot[i].x, spot[i].y);
      const far = Math.hypot(x - sx, y - sy);
      if (far < limit) {
        limit = far;
        found = i;
      }
    }
    return found;
  }

  const where = (event) => {
    const box = canvas.getBoundingClientRect();
    return [event.clientX - box.left, event.clientY - box.top];
  };

  canvas.addEventListener("pointerdown", (event) => {
    canvas.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, where(event));
    if (pointers.size === 1) travelled = 0;
    pinch = 0;
  });
  canvas.addEventListener("pointermove", (event) => {
    const [x, y] = where(event);
    if (!pointers.has(event.pointerId)) {
      const over = nearest(x, y, 14);
      if (over !== hovered) {
        hovered = over;
        canvas.classList.toggle("over", over !== null);
        wake();
      }
      return;
    }
    const [oldX, oldY] = pointers.get(event.pointerId);
    pointers.set(event.pointerId, [x, y]);
    travelled += Math.hypot(x - oldX, y - oldY);
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      const apart = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (pinch) zoomAt((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, apart / pinch);
      pinch = apart;
    } else if (travelled > 6) {
      canvas.classList.add("dragging");
      camera.x -= (x - oldX) / camera.k;
      camera.y -= (y - oldY) / camera.k;
      cameraTo = null;
      fitted = false;
      wake();
    }
  });
  const release = (event) => {
    const wasTap = event.type === "pointerup" && pointers.size === 1 && travelled <= 6;
    pointers.delete(event.pointerId);
    canvas.classList.remove("dragging");
    pinch = 0;
    if (wasTap) tap(nearest(...where(event), 24));
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("pointerleave", () => {
    if (hovered !== null && $("card").hidden) {
      hovered = null;
      wake();
    }
  });
  canvas.addEventListener(
    "wheel",
    (event) => {
      // Inside another page, plain scrolling should move that page and not get stuck here.
      if (window.top !== window && !event.ctrlKey && !event.metaKey) return;
      event.preventDefault();
      zoomAt(...where(event), Math.exp(-event.deltaY * 0.0016));
    },
    { passive: false },
  );
  $("zoom-in").addEventListener("click", () => zoomAt(width / 2, height / 2, 1.35));
  $("zoom-out").addEventListener("click", () => zoomAt(width / 2, height / 2, 1 / 1.35));
  $("zoom-fit").addEventListener("click", () => fit());

  function tap(i) {
    hovered = i;
    if (i === null) $("card").hidden = true;
    else if (state.tab === "routes" && i !== startIndex()) showRouteTo(i);
    else showCard(i);
    wake();
  }

  function showCard(i) {
    const p = people[i];
    const known = data.team.filter((_, m) => p.knownBy[m]).map(you);
    $("card").replaceChildren(
      el("h3", {}, p.name),
      el("p", {}, job(p)),
      el("p", {}, alsoText(p)),
      el("p", {}, known.length ? `Known by ${known.join(", ")}` : "Nobody on the team has met them yet"),
      el(
        "div",
        { className: "row" },
        el("button", { type: "button", className: "solid", onclick: () => showRouteTo(i) }, "How to meet them"),
        el("button", { type: "button", className: "plain", onclick: closeCard }, "Close"),
      ),
    );
    $("card").hidden = false;
  }
  function closeCard() {
    $("card").hidden = true;
    hovered = null;
    wake();
  }

  function showRouteTo(i) {
    state.to = i;
    state.example = null;
    state.shortest = false;
    hovered = null;
    if (startIndex() === i) setFrom({ member: 0 });
    openTab("routes", state.tab === "routes" ? state.arrange : "steps");
  }

  // ---------- Search box ----------

  // A text box that suggests people as you type. With team set, it also lists teammates.
  function picker(id, label, value, team, onPick) {
    const list = el("ul", { id: `${id}-list`, role: "listbox", hidden: true });
    const input = el("input", {
      id, type: "text", value, autocomplete: "off", spellcheck: false, role: "combobox",
      "aria-expanded": "false", "aria-controls": `${id}-list`, "aria-autocomplete": "list",
    });
    let options = [];
    let active = 0;

    const close = () => {
      list.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    };
    const choose = (option) => {
      close();
      input.blur();
      onPick(option.pick);
    };
    const paint = () => {
      list.replaceChildren(
        ...options.map((option, n) =>
          el(
            "li",
            {
              id: `${id}-${n}`, role: "option", "aria-selected": String(n === active),
              onpointerdown: (event) => event.preventDefault(),
              onclick: () => choose(option),
            },
            option.name,
            el("small", {}, option.detail),
          ),
        ),
      );
      if (!options.length) list.append(el("li", {}, "No one matches"));
      else input.setAttribute("aria-activedescendant", `${id}-${active}`);
      list.children[active]?.scrollIntoView({ block: "nearest" });
    };
    const suggest = (text) => {
      const words = text.toLowerCase().split(/\s+/).filter(Boolean);
      const mates = team ? data.team.map((name, m) => ({ name, detail: m ? "On your team" : "Start from yourself", pick: { member: m } })) : [];
      const contacts = people.map((p, i) => ({
        name: p.name, detail: [job(p), ...p.also].join(", "), more: p.profession, pick: { person: i },
      }));
      options = [...mates, ...contacts]
        .filter((o) => words.every((w) => `${o.name} ${o.detail} ${o.more ?? ""}`.toLowerCase().includes(w)))
        .sort((a, b) => (words.length ? startsWith(b.name, words[0]) - startsWith(a.name, words[0]) : 0))
        .slice(0, 30);
      active = 0;
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      paint();
    };
    const startsWith = (name, word) => Number(name.toLowerCase().split(" ").some((part) => part.startsWith(word)));

    input.addEventListener("focus", () => {
      input.select();
      suggest("");
    });
    input.addEventListener("input", () => suggest(input.value));
    input.addEventListener("blur", () => {
      close();
      input.value = value;
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        if (list.hidden) suggest("");
        else if (options.length) {
          active = (active + (event.key === "ArrowDown" ? 1 : options.length - 1)) % options.length;
          paint();
        }
      } else if (event.key === "Enter" && !list.hidden && options[active]) {
        event.preventDefault();
        choose(options[active]);
      } else if (event.key === "Escape") close();
    });
    return el("div", { className: "pick" }, el("label", { htmlFor: id }, label), input, list);
  }

  // ---------- Views ----------

  const intro = (question, answer) => [el("h2", {}, question), el("p", { className: "lead" }, answer)];

  // Something to bring up when asking for the introduction.
  function reasonToMention(a, b) {
    const second = people[b];
    if (a === START) {
      if (!second.lastContact) return "";
      const [year, month] = second.lastContact.split("-").map(Number);
      const when = new Date(year, month - 1).toLocaleDateString("en-US", { month: "long", year: "numeric" });
      return `Last talked in ${when}.`;
    }
    const project = people[a].projects.find((name) => second.projects.includes(name));
    if (project) return `Worked together on ${project}.`;
    const both = does(people[a]).filter((name) => does(second).includes(name));
    return both.length ? `In common: ${both.join(", ")}.` : "";
  }

  const bond = (strength) => {
    const words = data.closeness[strength - 1];
    return words[0].toUpperCase() + words.slice(1);
  };

  // Ready-made searches, picked from whatever contacts are loaded.
  const VENDORS = ["Electrician", "Contractor", "Designer", "Photographer", "Caterer", "Accountant"];
  const examples = [];
  function findExamples() {
    const mine = people.map((_, i) => best(i));
    const pickBest = (id, label, rate, tell) => {
      const top = people.map((_, i) => ({ i, value: mine[i] ? rate(i) : 0 })).sort((a, b) => b.value - a.value)[0];
      if (top?.value > 0) examples.push({ id, label, to: top.i, from: 0, ...tell(top.i) });
    };
    const oneAway = (i) => memberRoutes.map((routes, m) => ({ m, route: routes(i) })).slice(1)
      .filter(({ route }) => route?.steps === 2).sort((a, b) => b.route.score - a.route.score)[0];

    pickBest("meet", "A new client", (i) => {
      if (people[i].knownBy.some(Boolean) || mine[i].steps < 3 || mine[i].score < data.worthAsking) return 0;
      const { m, route } = oneAway(i) ?? {};
      if (!(route?.score >= 0.45)) return 0;
      // The bigger the difference a teammate makes, the better, then the more there is to talk about.
      const topics = Talk.points(memberNets[m], route, data.profiles[m]).flatMap((talk) => talk.points);
      return mine[i].steps + topics.length / 10;
    }, (i) => {
      const { m } = oneAway(i);
      const mate = data.team[m];
      return {
        from: m, about: "working together",
        story: `You want to meet ${people[i].name}, and nobody on the team has. Your best route takes ${plural(mine[i].steps - 1, "introduction")}. ${mate} only needs one, so ${mate} should ask.`,
      };
    });
    const trade = VENDORS.find((name) => people.some((p, i) => p.profession === name && !p.knownBy[0] && mine[i]?.steps === 2));
    pickBest("vendor", "A vendor", (i) => (people[i].profession === trade && !people[i].knownBy[0] && mine[i].steps === 2 ? mine[i].score : 0), (i) => ({
      about: "a job",
      story: `You need ${Talk.article(trade)}, and you'd rather hire one that somebody can vouch for. ${people[mine[i].people[1]].name} knows ${people[i].name}, so you can ask ${first(people[mine[i].people[1]].name)} about ${first(people[i].name)}'s work first.`,
    }));
    pickBest("reconnect", "An old contact", (i) => {
      const direct = people[i].knownBy[0];
      return direct && mine[i].steps === 2 ? mine[i].score - data.odds[direct - 1] : 0;
    }, (i) => ({
      about: "a project",
      story: `You've met ${people[i].name}, but you barely know each other. You'd have a better shot going through ${people[mine[i].people[1]].name} than asking on your own.`,
    }));
  }
  function showExample(example) {
    setFrom({ member: example.from });
    showRouteTo(example.to);
    state.example = example;
    state.about = example.about;
    groupBy("steps");
    render();
  }

  // Everyone on the team, best chance first, so it's clear who should do the asking.
  function askersView() {
    const ranked = data.team
      .map((name, m) => ({ name, m, route: memberRoutes[m](state.to) }))
      .sort((a, b) => (b.route?.score ?? 0) - (a.route?.score ?? 0));
    return el("div", { className: "askers", role: "group", "aria-label": "Who should ask" },
      el("h3", {}, "Who should ask?"),
      el("div", { className: "choice" }, ranked.map(({ name, m, route }) =>
        el("button", {
          type: "button", className: "chip", "aria-pressed": String(state.from.member === m), disabled: !route,
          "aria-label": route ? `${name}, ${chance(route.score).count} of 5 stars` : `${name}, no way in yet`,
          onclick: () => { setFrom({ member: m }); state.shortest = false; if (state.arrange === "steps") arrange(); render(); },
        }, `${name} `, el("b", {}, route ? `${chance(route.score).count}★` : "none")))));
  }

  function talkView(route) {
    const asker = nameOf(startIndex());
    return el("div", { className: "talk" },
      el("h3", {}, "What to bring up"),
      Talk.points(net, route, askerProfile()).flatMap(({ person, asking, points }) => [
        el("h4", {}, `When ${you(asker)} ${asking ? verb(asker, "ask") : verb(asker, "meet")} ${first(person)}`),
        el("ul", {}, (points.length ? points : ["Nothing in the notes yet. Add what they like to talk about, and it'll show up here."]).map((point) => el("li", {}, point))),
      ]));
  }

  // One draft per step. They stay on the page, and nothing is sent.
  function emailsView(route) {
    const list = el("div", {});
    const write = () => list.replaceChildren(...Talk.emails(net, route, askerProfile(), state.about).map(({ to, subject, body }, n) => {
      const text = el("textarea", { value: body, "aria-label": `Email to ${to}` });
      const copy = el("button", { type: "button", className: "plain", onclick: () => copyText(text, copy) }, "Copy");
      const open = el("a", { className: "plain", target: "_blank", rel: "noopener", onclick: () => { open.href = mail(subject, text.value); }, href: mail(subject, body) }, "Open in email");
      return el("section", {}, el("h3", {}, `${n + 1}. To ${to}`), el("p", {}, `Subject: ${subject}`), text, el("div", { className: "row" }, copy, open));
    }));
    // Tall enough to read each email without scrolling inside it.
    const size = () => list.querySelectorAll("textarea").forEach((text) => {
      text.style.height = "auto";
      text.style.height = `${text.scrollHeight + 2}px`;
    });
    write();
    if (state.drafting) requestAnimationFrame(size);
    const box = el("details", { className: "emails", open: state.drafting, ontoggle: () => { state.drafting = box.open; size(); } },
      el("summary", {}, route.steps > 1 ? `Draft the ${route.steps} emails` : "Draft the email"),
      el("label", { htmlFor: "about" }, "What's it about?"),
      el("input", { id: "about", type: "text", value: state.about, placeholder: "a job, a project, a new record", autocomplete: "off", oninput: (event) => { state.about = event.target.value; write(); size(); } }),
      list);
    return box;
  }
  const mail = (subject, body) => `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  async function copyText(field, button) {
    try {
      await navigator.clipboard.writeText(field.value);
    } catch {
      field.select(); // older browsers, and pages opened straight from a folder
      document.execCommand("copy");
    }
    button.textContent = "Copied";
    setTimeout(() => { button.textContent = "Copy"; }, 1600);
  }

  function routesView() {
    const asker = nameOf(startIndex());
    const view = [
      ...(state.example
        ? [el("h2", {}, "Who can introduce you?"), el("p", { className: "story" }, state.example.story)]
        : intro("Who can introduce you?", "Search for someone, or tap any dot, to see the best way to meet them.")),
      el(
        "div",
        { className: "pair" },
        picker("pick-from", "Who's asking", asker, true, (pick) => {
          setFrom(pick);
          state.example = null;
          if (startIndex() === state.to) state.to = null;
          state.shortest = false;
          if (state.arrange === "steps") arrange();
          render();
        }),
        picker("pick-to", "Who to meet", state.to === null ? "" : nameOf(state.to), false, (pick) => showRouteTo(pick.person)),
      ),
    ];
    if (examples.length) {
      view.push(
        el("div", { className: "tries", role: "group", "aria-label": "Examples to try" }, examples.map((example) =>
          el("button", {
            type: "button", className: "chip", "aria-pressed": String(state.example === example),
            onclick: () => showExample(example),
          }, example.label))),
      );
    }
    const known = new Set();
    if (state.from.member !== undefined) {
      people.forEach((p, i) => p.knownBy[state.from.member] && known.add(i));
      legend(["filled", "The way in"], ["light", `${asker} ${verb(asker, "know")} them`], ["faint", "Not met yet"]);
    } else legend(["filled", "The way in"]);
    if (state.to === null) {
      setMark({ light: known });
      return view;
    }

    const strong = best(state.to);
    const short = shortest(state.to);
    const p = people[state.to];
    const who = el("div", {}, el("h3", {}, p.name), el("p", {}, [job(p), alsoText(p)].filter(Boolean).join(". ")));
    if (!short) {
      setMark({ light: known, ring: new Set([state.to]), dim: true });
      view.push(who, el("p", {}, `Nobody ${you(asker)} ${verb(asker, "know")} leads to ${first(p.name)} yet.`));
      return view;
    }
    const route = state.shortest || !strong ? short : strong;
    setMark({ light: known, route: route.people });
    const needed = route.steps - 1;
    const met = state.from.member !== undefined && p.knownBy[state.from.member];
    const direct = met && data.odds[met - 1];
    if (data.team.length > 1) view.push(askersView());
    view.push(
      el("div", { className: "verdict" }, who, stars(route.score), el("strong", {}, chance(route.score).words),
        el("p", {}, needed ? `${isYou(asker) ? "You'd" : `${asker} would`} need ${plural(needed, "introduction")}.` : `${isYou(asker) ? "You've" : `${asker} has`} already met ${first(p.name)}, so just ask.`),
        needed && met ? el("p", {}, `If ${you(asker)} asked directly: `, stars(direct), ` ${chance(direct).words}`) : null),
    );
    if (strong && strong.people.join() !== short.people.join()) {
      const option = (text, on) =>
        el("button", { type: "button", className: "chip", "aria-pressed": String(state.shortest === on), onclick: () => { state.shortest = on; render(); } }, text);
      view.push(el("div", { className: "choice" }, option("Best chance", false), option("Fewest people", true)));
    }
    view.push(
      el(
        "ol",
        { className: "steps" },
        el("li", {}, el("h3", {}, asker)),
        route.people.slice(1).map((person, n) => {
          const before = route.people[n];
          const pair = `${bond(route.strengths[n])} with ${you(before === START ? asker : first(people[before].name))}`;
          const off = people[person].doNotAsk && person !== state.to;
          return el("li", {}, el("h3", {}, people[person].name), el("p", {}, job(people[person])),
            el("p", {}, el("span", { className: "bond" }, `${phrase(pair)}. `), reasonToMention(before, person),
              off ? " Would rather not make introductions." : ""));
        }),
      ),
      talkView(route),
      emailsView(route),
      workings(route, asker),
    );
    return view;
  }

  // "Barely know each other with Ana" is not English, and neither is "Acquaintances with".
  const phrase = (text) =>
    text.replace(/^Barely know each other with (.+)$/, (_, who) => `Barely ${who === "you" ? "know" : "knows"} ${who}`)
      .replace(/^Acquaintances with /, "Acquaintance of ");

  // Why the chance is what it is, for anyone who wants to check.
  function workings(route, asker) {
    const label = (i) => (i === START ? asker : first(people[i].name));
    const row = (text, value) => el("tr", {}, el("td", {}, text), el("td", {}, value));
    const favors = route.steps - 1;
    return el("details", {},
      el("summary", {}, "How the stars are worked out"),
      el("table", {}, el("tbody", {},
        route.strengths.map((strength, n) =>
          row(`${label(route.people[n])} and ${label(route.people[n + 1])}: ${data.closeness[strength - 1]}`, percent(data.odds[strength - 1]))),
        favors ? row(`${plural(favors, "favor")} asked for, minus ${percent(1 - data.favorCost)}${favors > 1 ? " each" : ""}`, percent(data.favorCost ** favors)) : null,
        row("Multiplied together", percent(route.score)))),
      el("p", { className: "muted" }, "Everybody in the chain has to say yes, so the odds get multiplied. The percentages are starting guesses, and they adjust as you log how introductions went."));
  }

  function personRow(i) {
    const p = people[i];
    const route = best(i);
    return el("button", { type: "button", onclick: () => showRouteTo(i) },
      el("strong", {}, p.name), route ? stars(route.score) : el("em", {}, "No way in yet"),
      el("span", {}, [job(p), alsoText(p)].filter(Boolean).join(". ")));
  }

  const craftCounts = new Map();
  for (const p of people) {
    does(p).forEach((name) => {
      const entry = craftCounts.get(name) ?? { work: 0, also: 0 };
      entry[name === p.profession ? "work" : "also"]++;
      craftCounts.set(name, entry);
    });
  }
  const crafts = [...craftCounts].sort((a, b) => b[1].work + b[1].also - a[1].work - a[1].also);

  function craftsView() {
    const picked = state.crafts;
    const matching = people.map((_, i) => i).filter((i) => picked.length && picked.every((name) => does(people[i]).includes(name)));
    const byScore = (a, b) => (best(b)?.score ?? 0) - (best(a)?.score ?? 0);
    const sections = [];
    for (const name of picked) {
      const others = picked.filter((other) => other !== name).map((other) => `, ${other} on the side`).join("");
      sections.push([`${name} by job${others}`, matching.filter((i) => people[i].profession === name)]);
    }
    if (picked.length) {
      const title = picked.length > 1 ? "Both on the side" : `${picked[0]} on the side, different job`;
      sections.push([title, matching.filter((i) => !picked.includes(people[i].profession))]);
    }
    const working = matching.filter((i) => picked.includes(people[i].profession));
    setMark({ filled: new Set(working), ring: new Set(matching), dim: picked.length > 0 });
    legend(["filled", "It's their job"], ["ring", "On the side"]);
    // Keep the results near the top of the panel until someone asks for every category.
    const listed = state.allCrafts ? crafts : crafts.filter(([name], n) => n < 8 || picked.includes(name));
    return [
      ...intro("Who does what?", "Hiring, or putting a crew together? Pick a skill, or two to see who has both. Whoever you'd have the easiest time meeting is on top."),
      el("div", { className: "choice" }, listed.map(([name, n]) =>
        el("button", {
          type: "button", className: "chip", "aria-pressed": String(picked.includes(name)),
          onclick: () => {
            state.crafts = picked.includes(name) ? picked.filter((other) => other !== name) : [...picked, name].slice(-2);
            render();
          },
        }, `${name} `, el("small", {}, String(n.work + n.also)))),
        crafts.length > listed.length
          ? el("button", { type: "button", className: "chip", onclick: () => { state.allCrafts = true; render(); } }, `Show all ${crafts.length}`)
          : null),
      ...sections.filter(([, list]) => list.length || !matching.length).flatMap(([title, list]) => [
        el("h3", {}, `${title} (${list.length})`),
        list.length ? el("div", { className: "rows" }, list.sort(byScore).map(personRow)) : el("p", { className: "muted" }, "Nobody yet."),
      ]),
    ];
  }

  function leadsView() {
    const targets = data.leads.filter((lead) => lead.target !== null);
    const chosen = data.leads[state.lead];
    const routeOf = (lead) => (lead?.target == null ? null : memberRoutes[lead.member](lead.target));
    setMark({ filled: new Set(targets.map((lead) => lead.target)), dim: true, route: routeOf(chosen)?.people ?? null });
    legend(["filled", "A lead, or someone who works there"]);
    const how = (lead, route) => {
      const asker = data.team[lead.member];
      const target = people[lead.target];
      const through = route.people.slice(1, -1).map((i) => people[i].name).join(", then ");
      const start = lead.found ? "" : `Start with ${target.name}, who works there. `;
      const name = lead.found ? target.name : first(target.name);
      return `${start}${asker} ${through ? `can ask ${through}.` : `already ${verb(asker, "know")} ${name}.`}`;
    };
    return [
      ...intro("Which leads can you get introduced to?", `Here's a list of ${data.leads.length} leads, checked against everybody the team knows. The easiest ones to reach are on top, with who should ask.`),
      el("div", { className: "rows" }, data.leads.flatMap((lead, n) => {
        const route = routeOf(lead);
        return [
          el("button", {
            type: "button", "aria-pressed": String(n === state.lead), disabled: !route,
            onclick: () => { state.lead = n === state.lead ? null : n; if (state.lead !== null) setFrom({ member: lead.member }); render(); },
          },
            el("strong", {}, lead.name || lead.company), route ? stars(route.score) : el("em", {}, "No way in yet"),
            el("span", {}, route ? `${lead.name ? `${lead.company}. ` : ""}${how(lead, route)}` : `${lead.name ? `${lead.company}. ` : ""}Nobody knows anyone there yet.`)),
          n === state.lead ? el("button", { type: "button", className: "go", onclick: () => { state.about = ""; showRouteTo(lead.target); } }, "See what to say") : null,
        ].filter(Boolean);
      })),
    ];
  }

  // Where the team knows plenty of people, and where it barely knows anyone.
  function placesView(by, chips) {
    const known = (i) => people[i].knownBy.some(Boolean);
    const groups = new Map();
    people.forEach((p, i) => p[by] && groups.set(p[by], [...(groups.get(p[by]) ?? []), i]));
    const rows = [...groups].map(([name, members]) => {
      const next = members.filter((i) => !known(i))
        .flatMap((i) => memberRoutes.map((routes, m) => ({ m, route: routes(i) })))
        .filter(({ route }) => route).sort((a, b) => b.route.score - a.route.score)[0];
      return { name, members, met: members.filter(known), next };
    }).sort((a, b) => a.met.length / a.members.length - b.met.length / b.members.length || b.members.length - a.members.length);
    const chosen = rows.find((row) => row.name === state.group);
    const shown = chosen ? [chosen] : rows;
    setMark({ filled: new Set(shown.flatMap((row) => row.met)), ring: new Set(chosen ? chosen.members : []), dim: Boolean(chosen), route: chosen?.next?.route.people ?? null });
    legend(["filled", "Someone on the team knows them"], chosen ? ["ring", "Nobody does yet"] : ["faint", "Nobody does yet"]);
    return [
      ...intro("Where is the team thin?", `Growing into a new ${by}? The ones where you know the fewest people are on top, along with who could get you started.`),
      chips,
      el("div", { className: "rows" }, rows.map((row) =>
        el("button", {
          type: "button", "aria-pressed": String(row === chosen),
          onclick: () => { state.group = row === chosen ? null : row.name; if (state.group && row.next) setFrom({ member: row.next.m }); render(); },
        },
          el("strong", {}, row.name), el("em", {}, `Knows ${row.met.length} of ${row.members.length}`),
          row.next ? el("span", {}, el("span", { className: "bond" }, "Next step: "),
            `${data.team[row.next.m]} could meet ${people[row.next.route.people.at(-1)].name} through ${row.next.route.people.slice(1, -1).map((i) => people[i].name).join(", then ")}.`) : null))),
    ];
  }

  function teamView() {
    const choices = { person: "By person", city: "By city", industry: "By industry" };
    const chips = el("div", { className: "choice", role: "group", "aria-label": "Compare" }, Object.entries(choices).map(([by, label]) =>
      el("button", { type: "button", className: "chip", "aria-pressed": String(state.teamBy === by), onclick: () => compareBy(by) }, label)));
    if (state.teamBy !== "person") return placesView(state.teamBy, chips);
    const rows = data.team.map((name, m) => {
      const knows = people.map((_, i) => i).filter((i) => people[i].knownBy[m]);
      return {
        name, m, knows,
        reaches: people.filter((_, i) => (memberRoutes[m](i)?.score ?? 0) >= data.worthAsking).length,
        alone: knows.filter((i) => people[i].knownBy.filter(Boolean).length === 1).length,
      };
    });
    const chosen = rows[state.member];
    const others = new Set(people.map((_, i) => i).filter((i) => people[i].knownBy.some(Boolean)));
    setMark({ filled: new Set(chosen.knows), light: others });
    legend(["filled", `${chosen.name} ${verb(chosen.name, "know")} them`], ["light", "A teammate does"], ["faint", "Nobody does"]);
    const strongest = chosen.knows.slice().sort((a, b) => people[b].knownBy[chosen.m] - people[a].knownBy[chosen.m] || a - b).slice(0, 8);
    return [
      ...intro("Who does everyone know?", "The whole team shares one contact list. Pick a name to see who they know (and who you'd lose touch with if they left)."),
      chips,
      el("div", { className: "rows" }, rows.map((row) =>
        el("button", { type: "button", "aria-pressed": String(state.member === row.m), onclick: () => { state.member = row.m; setFrom({ member: row.m }); render(); } },
          el("strong", {}, row.name), el("em", {}, `${verb(row.name, "Know")} ${plural(row.knows.length, "person").replace("persons", "people")}`),
          el("span", {}, `Nobody else on the team has met ${row.alone} of them. With introductions, ${you(row.name)} could reach ${row.reaches} of all ${people.length}.`)))),
      el("h3", {}, `${isYou(chosen.name) ? "Your" : `${chosen.name}'s`} closest contacts`),
      el("div", { className: "rows" }, strongest.map(personRow)),
    ];
  }

  function compareBy(by) {
    state.teamBy = by;
    state.group = null;
    setFrom({ member: state.member });
    groupBy(by === "person" ? "knownBy" : by);
    render();
  }

  function whyAtRisk(a) {
    const why = [];
    const holder = a.holders.length === 1 ? data.team[a.holders[0]] : null;
    if (!a.good.length) why.push("Nobody on the team knows anyone there well yet.");
    else if (a.good.length === 1) {
      why.push(`${holder ? `${holder} ${verb(holder, "know")}` : "The team knows"} only one person there well: ${people[a.good[0]].name}.`);
    } else if (holder) why.push(`Only ${you(holder)} ${verb(holder, "know")} anyone there well.`);
    if (a.quiet) why.push(a.quietDays === null ? "Nobody has logged a conversation." : `Nobody's been in touch for ${plural(Math.round(a.quietDays / 30), "month")}.`);
    return why.join(" ") || `You're in good shape. The team knows ${a.good.length} people there well (through more than one of you), and somebody's been in touch lately.`;
  }

  function accountsView() {
    const levels = ["High", "Medium", "Low"];
    const shown = data.accounts.filter((a) => a.level === state.risk);
    const chosen = shown.find((a) => a.company === state.account);
    const staff = (a) => people.map((_, i) => i).filter((i) => people[i].company === a.company);
    if (chosen) {
      const route = chosen.backup && memberRoutes[chosen.backup.member](chosen.backup.target);
      setMark({ filled: new Set(chosen.good), ring: new Set(staff(chosen)), dim: true, route: route?.people ?? null });
      legend(["filled", "Someone you know well, or the way in"], ["ring", "Others who work there"]);
    } else {
      const good = new Set(shown.flatMap((a) => a.good));
      setMark({ filled: good, ring: new Set(shown.flatMap(staff)), dim: true });
      legend(["filled", "Someone the team knows well"], ["ring", "Others who work there"]);
    }
    return [
      ...intro("Which companies could you lose?", "If you only know one person at a company and they quit, you're starting over. Here's where that could happen, and who to meet next."),
      el("div", { className: "choice" }, levels.map((level) =>
        el("button", { type: "button", className: "chip", "aria-pressed": String(state.risk === level), onclick: () => { state.risk = level; state.account = null; fit(); render(); } },
          `${level} risk `, el("small", {}, String(data.accounts.filter((a) => a.level === level).length))))),
      el("div", { className: "rows" }, shown.map((a) => {
        const route = a.backup && memberRoutes[a.backup.member](a.backup.target);
        const asker = data.team[a.backup?.member ?? 0];
        const target = route && people[route.people.at(-1)].name;
        const through = route?.people.slice(1, -1).map((i) => people[i].name).join(", then ");
        return el("button", {
          type: "button", "aria-pressed": String(a === chosen),
          onclick: () => {
            state.account = a === chosen ? null : a.company;
            if (a !== chosen && a.backup) setFrom({ member: a.backup.member });
            render();
          },
        },
          el("strong", {}, a.company), el("i", { className: `risk ${a.level}` }, a.level),
          el("span", {}, whyAtRisk(a)),
          route ? el("span", {}, el("span", { className: "bond" }, "Next step: "),
            through ? `${asker} could meet ${target} through ${through}.` : `${asker} could get to know ${target} better.`) : null);
      })),
    ];
  }

  // ---------- Putting it together ----------

  const views = { routes: routesView, leads: leadsView, crafts: craftsView, accounts: accountsView, team: teamView };
  if (!data.leads.length) {
    delete views.leads;
    $("tab-leads").hidden = true;
  }
  const homes = { routes: "steps", leads: "industry", crafts: "industry", accounts: "company", team: "knownBy" };

  function render() {
    const view = $("view");
    const scroll = view.scrollTop;
    const focused = document.activeElement?.closest?.("#view") ? [...view.querySelectorAll("button,input,summary")].indexOf(document.activeElement) : -1;
    view.replaceChildren(...views[state.tab]());
    view.scrollTop = scroll;
    // Redrawing the panel should not lose a keyboard user's place.
    if (focused >= 0) view.querySelectorAll("button,input,summary")[focused]?.focus({ preventScroll: true });
    canvas.setAttribute("aria-label", mark.route ? `Route: ${mark.route.map(nameOf).join(", ")}` : `Map of ${people.length} people`);
  }

  function groupBy(choice) {
    state.arrange = choice;
    $("arrange").value = choice;
    arrange();
  }

  function openTab(tab, arrangeBy = tab === "team" && state.teamBy !== "person" ? state.teamBy : homes[tab]) {
    const changed = state.tab !== tab;
    state.tab = tab;
    for (const name of Object.keys(views)) $(`tab-${name}`).setAttribute("aria-selected", String(name === tab));
    $("view").setAttribute("aria-labelledby", `tab-${tab}`);
    $("card").hidden = true;
    if (changed && tab !== "routes" && state.from.member === undefined) setFrom({ member: 0 });
    if (changed && tab === "leads") setFrom({ member: data.leads[state.lead]?.member ?? 0 });
    if (changed && tab === "team") setFrom({ member: state.member });
    if (changed || state.arrange !== arrangeBy) groupBy(arrangeBy);
    if (changed) $("view").scrollTop = 0;
    render();
  }

  for (const name of Object.keys(views)) $(`tab-${name}`).addEventListener("click", () => openTab(name));
  document.querySelector(".tabs").addEventListener("keydown", (event) => {
    const names = Object.keys(views);
    const move = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!move) return;
    const next = names[(names.indexOf(state.tab) + move + names.length) % names.length];
    openTab(next);
    $(`tab-${next}`).focus();
  });
  $("arrange").addEventListener("change", (event) => groupBy(event.target.value));

  function resize() {
    const box = canvas.getBoundingClientRect();
    if (!box.width || !box.height) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 2.5);
    width = box.width;
    height = box.height;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    if (!labels.length) arrange(false);
    else if (fitted) fit(false);
    draw(performance.now()); // right away, so dragging the window never shows a blank or stretched map
  }

  // A link can open the page on one use, such as network.html#leads.
  function openLink() {
    const id = location.hash.slice(1);
    const example = examples.find((e) => e.id === id);
    if (example) return showExample(example);
    if (id === "leads" && views.leads) openTab("leads");
    else if (id === "skills") openTab("crafts");
    else if (id === "companies") openTab("accounts");
    else if (id === "team" || id === "cities") {
      openTab("team");
      compareBy(id === "team" ? "person" : "city");
    } else return false;
    return true;
  }

  // The way back to the site that links here. Inside another page it isn't needed. Someone
  // who came from that site goes back to where they were on it.
  const back = $("back");
  if (back && window.top !== window) back.hidden = true;
  back?.addEventListener("click", (event) => {
    const cameFrom = document.referrer && new URL(document.referrer).origin === location.origin;
    if (!cameFrom || history.length < 2 || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    history.back();
  });

  setFrom({ member: 0 });
  findExamples();
  state.crafts = crafts.some(([name]) => name === "Guitarist") ? ["Guitarist"] : crafts.slice(0, 1).map(([name]) => name);
  new ResizeObserver(resize).observe(canvas);
  resize();
  openTab("routes");
  if (openLink() === false && examples.length) showExample(examples[0]);
  addEventListener("hashchange", openLink);
}
