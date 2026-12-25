/* ============================================================================
 * RoboSkills Studio V0.2 — Multi-Robot Interactive 3D Building Instructions,
 * Robot Selector (All 9 Imported STEP Assemblies), BOM & Kit 70211 Explorer
 * ============================================================================ */

(() => {
  const $ = (id) => document.getElementById(id);

  const buildState = {
    loaded: false,
    catalog: null,
    robots: [],
    activeRobot: null,
    partsCache: {},
    kit: null,
    progressByRobot: {},
    activeSubView: "manual", // manual | bom | kit
    currentAnchor: "",
  };

  function getApi() {
    return window.RDMSApp?.api;
  }

  function showToast(msg, isErr = false) {
    if (window.RDMSApp?.showToast) window.RDMSApp.showToast(msg, isErr);
  }

  function getCompletedSet() {
    const rid = buildState.activeRobot?.id;
    if (!rid) return new Set();
    if (!buildState.progressByRobot[rid]) {
      buildState.progressByRobot[rid] = new Set(buildState.activeRobot.completed_steps || []);
    }
    return buildState.progressByRobot[rid];
  }

  async function ensureLoaded() {
    if (buildState.loaded && buildState.catalog) return;
    const api = getApi();
    if (!api) return;
    const res = await api("/api/v1/build/catalog");
    if (!res?.data?.ok) return;
    buildState.catalog = res.data;
    buildState.robots = res.data.robots || [];
    for (const r of buildState.robots) {
      buildState.progressByRobot[r.id] = new Set(r.completed_steps || []);
    }
    const activeFromSelector = window.RoboSkillsRobots?.getActiveRobot?.()?.build_guide_id;
    const targetId = activeFromSelector || res.data.default_robot_id || buildState.robots[0]?.id;
    buildState.activeRobot = buildState.robots.find((r) => r.id === targetId) || buildState.robots[0] || null;
    buildState.loaded = true;
    populateRobotSelects();
    renderAllBuildViews();
  }

  function populateRobotSelects() {
    const html = buildState.robots
      .map((r) => `<option value="${r.id}" ${r.id === buildState.activeRobot?.id ? "selected" : ""}>${r.name} (${r.total_main_steps} steps • ${r.unique_part_types} parts)</option>`)
      .join("");
    ["sc-build-robot-select", "adv-build-robot-select"].forEach((id) => {
      const sel = $(id);
      if (sel) sel.innerHTML = html;
    });
  }

  function selectRobot(robotId, anchor = "") {
    if (!buildState.loaded) {
      ensureLoaded().then(() => selectRobot(robotId, anchor));
      return;
    }
    const found = buildState.robots.find((r) => r.id === robotId);
    if (!found) return;
    buildState.activeRobot = found;
    buildState.currentAnchor = anchor;
    ["sc-build-robot-select", "adv-build-robot-select"].forEach((id) => {
      const sel = $(id);
      if (sel) sel.value = found.id;
    });
    renderAllBuildViews();
    if (anchor) setManualIframeUrl(anchor);
  }

  async function ensurePartsLoaded() {
    const rid = buildState.activeRobot?.id;
    if (!rid) return null;
    if (buildState.partsCache[rid]) return buildState.partsCache[rid];
    const res = await getApi()(`/api/v1/build/parts/${rid}`);
    if (res?.data?.ok) {
      buildState.partsCache[rid] = res.data;
      return res.data;
    }
    return null;
  }

  async function ensureKitLoaded() {
    if (buildState.kit) return;
    const res = await getApi()("/api/v1/build/kit");
    if (res?.data?.ok) buildState.kit = res.data;
  }

  async function persistProgress() {
    if (!buildState.activeRobot) return;
    const steps = Array.from(getCompletedSet()).sort((a, b) => a - b);
    await getApi()("/api/v1/build/progress", {
      method: "POST",
      body: JSON.stringify({
        robot_id: buildState.activeRobot.id,
        completed_steps: steps,
      }),
    });
    updateProgressBadges();
  }

  function updateProgressBadges() {
    const total = buildState.activeRobot?.total_main_steps || 1;
    const doneSet = getCompletedSet();
    const done = doneSet.size;
    const pct = Math.round((done / Math.max(1, total)) * 100);
    ["sc-build-progress-text", "adv-build-progress-text"].forEach((id) => {
      const el = $(id);
      if (el) el.textContent = `${done}/${total} Steps Complete (${pct}%)`;
    });
    ["sc-build-progress-fill", "adv-build-progress-fill"].forEach((id) => {
      const el = $(id);
      if (el) el.style.width = `${pct}%`;
    });
    document.querySelectorAll("[data-build-step-chip]").forEach((btn) => {
      const n = Number(btn.dataset.buildStepChip);
      btn.classList.toggle("done", doneSet.has(n));
    });
  }

  function setManualIframeUrl(anchor = "") {
    if (!buildState.activeRobot) return;
    buildState.currentAnchor = anchor;
    const base = buildState.activeRobot.manual_url;
    const full = anchor ? `${base}#${anchor}` : base;
    ["sc-build-iframe", "adv-build-iframe"].forEach((id) => {
      const frame = $(id);
      if (frame && frame.dataset.loadedSrc !== full) {
        frame.src = full;
        frame.dataset.loadedSrc = full;
      }
    });
  }

  function renderStepPills(containerId) {
    const container = $(containerId);
    if (!container || !buildState.activeRobot) return;
    const doneSet = getCompletedSet();
    const steps = [];
    for (const phase of buildState.activeRobot.phases || []) {
      for (const s of phase.steps || []) steps.push(s);
    }
    container.innerHTML = steps
      .map((s) => {
        const done = doneSet.has(s.step);
        return `<div class="sf-step-chip-wrap">
          <button type="button" class="btn btn-xs sf-step-chip ${done ? "done" : ""}" data-build-step-chip="${s.step}" data-build-anchor="${s.anchor}" title="${s.title}">
            ${done ? "✓ " : ""}Step ${s.step}
          </button>
          <button type="button" class="sf-step-check" data-toggle-step="${s.step}" title="Mark Step ${s.step} complete/incomplete">${done ? "☑" : "☐"}</button>
        </div>`;
      })
      .join("");

    container.querySelectorAll("[data-build-anchor]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const anchor = btn.dataset.buildAnchor;
        switchSubView("manual");
        setManualIframeUrl(anchor);
      });
    });
    container.querySelectorAll("[data-toggle-step]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const num = Number(btn.dataset.toggleStep);
        const set = getCompletedSet();
        if (set.has(num)) set.delete(num);
        else set.add(num);
        renderStepPills("sc-build-step-pills");
        renderStepPills("adv-build-step-pills");
        await persistProgress();
      });
    });
  }

  async function renderBomTable(prefix) {
    const partsData = await ensurePartsLoaded();
    const tbody = $(`${prefix}-bom-tbody`);
    const heading = $(`${prefix}-bom-heading`);
    const search = ($(`${prefix}-bom-search`)?.value || "").trim().toLowerCase();
    if (!tbody || !partsData) return;
    if (heading && buildState.activeRobot) {
      heading.textContent = `📦 ${buildState.activeRobot.name} — Bill of Materials (${partsData.unique_part_types} Part Types / ${partsData.total_part_instances} Pieces)`;
    }
    const rows = (partsData.parts || []).filter((p) => {
      if (!search) return true;
      return `${p.kit_part_number} ${p.part_name} ${p.build_level}`.toLowerCase().includes(search);
    });
    tbody.innerHTML = rows
      .map(
        (p) => `<tr>
          <td>${p.no}</td>
          <td><code>${p.kit_part_number}</code></td>
          <td><strong>${p.part_name}</strong></td>
          <td>${p.build_level}</td>
          <td><strong>${p.qty_in_robot}</strong></td>
          <td>${p.qty_in_kit_70211 ?? "—"}</td>
        </tr>`
      )
      .join("");
  }

  async function renderKitTable(prefix) {
    await ensureKitLoaded();
    const tbody = $(`${prefix}-kit-tbody`);
    const search = ($(`${prefix}-kit-search`)?.value || "").trim().toLowerCase();
    if (!tbody || !buildState.kit) return;
    const rows = (buildState.kit.parts || []).filter((p) => {
      if (!search) return true;
      return `${p.part_number} ${p.item} ${p.category}`.toLowerCase().includes(search);
    });
    tbody.innerHTML = rows
      .map(
        (p) => `<tr>
          <td>${p.item_no}</td>
          <td><span class="badge">${p.category}</span></td>
          <td><code>${p.part_number}</code></td>
          <td><strong>${p.item}</strong></td>
          <td>${p.total_qty}</td>
          <td>${p.cad_status || "—"}</td>
        </tr>`
      )
      .join("");
  }

  function switchSubView(view) {
    buildState.activeSubView = view;
    ["sc", "adv"].forEach((prefix) => {
      ["manual", "bom", "kit"].forEach((sub) => {
        const panel = $(`${prefix}-build-sub-${sub}`);
        if (panel) panel.hidden = sub !== view;
      });
      document.querySelectorAll(`[data-${prefix}-build-sub]`).forEach((btn) => {
        btn.classList.toggle("btn-primary", btn.dataset[`${prefix}BuildSub`] === view);
      });
    });
    if (view === "manual") setManualIframeUrl(buildState.currentAnchor);
    if (view === "bom") {
      renderBomTable("sc");
      renderBomTable("adv");
    }
    if (view === "kit") {
      renderKitTable("sc");
      renderKitTable("adv");
    }
  }

  function renderAllBuildViews() {
    if (!buildState.activeRobot) return;
    const r = buildState.activeRobot;
    const summary = `${r.name} (${r.manual_version}) • ${r.total_main_steps} Main Steps • ${r.total_sub_steps} Animated 3D Sub-Steps • ${r.unique_part_types} Unique Parts (${r.total_part_instances} pcs)`;
    ["sc-build-subtitle", "adv-build-subtitle"].forEach((id) => {
      const el = $(id);
      if (el) el.textContent = summary;
    });
    renderStepPills("sc-build-step-pills");
    renderStepPills("adv-build-step-pills");
    updateProgressBadges();
    switchSubView(buildState.activeSubView);
  }

  // Wire sub-view switchers, robot selector dropdowns, search bars, and popout buttons
  ["sc", "adv"].forEach((prefix) => {
    $(`${prefix}-build-robot-select`)?.addEventListener("change", (e) => {
      selectRobot(e.target.value, "");
    });
    document.querySelectorAll(`[data-${prefix}-build-sub]`).forEach((btn) => {
      btn.addEventListener("click", () => switchSubView(btn.dataset[`${prefix}BuildSub`]));
    });
    $(`${prefix}-bom-search`)?.addEventListener("input", () => renderBomTable(prefix));
    $(`${prefix}-kit-search`)?.addEventListener("input", () => renderKitTable(prefix));
    $(`${prefix}-build-popout`)?.addEventListener("click", () => {
      if (buildState.activeRobot) {
        const anchor = buildState.currentAnchor ? `#${buildState.currentAnchor}` : "";
        window.open(`${buildState.activeRobot.manual_url}${anchor}`, "_blank", "noopener");
      }
    });
    $(`${prefix}-build-reset-progress`)?.addEventListener("click", async () => {
      getCompletedSet().clear();
      renderStepPills("sc-build-step-pills");
      renderStepPills("adv-build-step-pills");
      await persistProgress();
      showToast(`Build checklist progress reset for ${buildState.activeRobot?.name || "robot"}.`);
    });
  });

  window.RoboSkillsBuild = {
    open(anchor = "", robotId = "") {
      ensureLoaded().then(() => {
        if (robotId) selectRobot(robotId, anchor);
        else {
          switchSubView("manual");
          if (anchor) setManualIframeUrl(anchor);
        }
      });
    },
    selectRobot,
    openBom() {
      ensureLoaded().then(() => switchSubView("bom"));
    },
    openKit() {
      ensureLoaded().then(() => switchSubView("kit"));
    },
    ensureLoaded,
  };
})();
