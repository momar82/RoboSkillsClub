/* ============================================================================
 * RoboSkills Studio V0.2 — Robot-First Selector & Kit 70211 Customizer
 * Step 1 before setup/control: pick any of the 9 imported Studica robots (or
 * Custom Robot) to auto-preset all parameters, then customize any Kit 70211
 * component or enter manual custom part parameters for EVERY hardware category.
 * ============================================================================ */

(() => {
  const $ = (id) => document.getElementById(id);
  const api = (...args) => window.RDMSApp?.api(...args);
  const toast = (msg, err = false) => window.RDMSApp?.showToast?.(msg, err);

  const rs = {
    loaded: false,
    profiles: [],
    catalog: null,
    activeRobot: null,
    selectedProfileId: "ws_base_robot_mecanum",
    draft: null,
  };

  function driveBadge(dt) {
    const map = {
      "4wd_mecanum": "4WD Mecanum",
      "4wd_diff": "4WD Diff/Skid",
      "4wd_xdrive": "4WD X-Drive Omni",
      "3wd_omni": "3WD Kiwi Omni",
      "2wd_diff": "2WD Diff",
    };
    return map[dt] || dt;
  }

  async function ensureLoaded() {
    if (rs.loaded && rs.profiles.length) return;
    const res = await api("/api/v1/robots/profiles");
    if (!res?.data?.ok) return;
    rs.profiles = res.data.profiles || [];
    rs.catalog = res.data.kit_70211_catalog || {};
    rs.activeRobot = res.data.active_robot || null;
    rs.selectedProfileId = rs.activeRobot?.robot_id || rs.profiles[0]?.id || "ws_base_robot_mecanum";
    rs.loaded = true;
    hydrateDraftFromProfile(rs.selectedProfileId, rs.activeRobot);
    renderAll();
  }

  function hydrateDraftFromProfile(profileId, existingActive = null) {
    const prof = rs.profiles.find((p) => p.id === profileId) || rs.profiles[0];
    if (!prof) return;
    const useExisting = existingActive && existingActive.robot_id === profileId;
    rs.selectedProfileId = profileId;
    rs.draft = {
      robot_id: prof.id,
      custom_name: (useExisting ? existingActive.name : prof.name) || prof.name,
      drive_type: (useExisting ? existingActive.drive_type : prof.drive_type) || prof.drive_type,
      chassis_mm: { ...prof.chassis_mm },
      track_width_mm: prof.track_width_mm,
      wheelbase_mm: prof.wheelbase_mm,
      omni_radius_mm: prof.omni_radius_mm || 170,
      kit_selection: JSON.parse(JSON.stringify(useExisting && existingActive.kit_selection ? existingActive.kit_selection : prof.kit_selection)),
      custom_params: JSON.parse(JSON.stringify(useExisting && existingActive.custom_params ? existingActive.custom_params : {})),
    };
  }

  function renderRobotCards(containerId) {
    const el = $(containerId);
    if (!el || !rs.profiles.length) return;

    // Group by category
    const groups = new Map();
    for (const p of rs.profiles) {
      const cat = p.category || "Robots";
      if (!groups.has(cat)) groups.set(cat, []);
      groups.get(cat).push(p);
    }

    let html = "";
    for (const [cat, items] of groups.entries()) {
      html += `<div class="sf-cat-heading">${cat}</div><div class="sf-robot-grid">`;
      for (const p of items) {
        const isActive = rs.activeRobot?.robot_id === p.id;
        const isDraft = rs.selectedProfileId === p.id;
        html += `
          <div class="sf-robot-card ${isActive ? "is-active" : ""} ${isDraft ? "is-selected" : ""}" data-rs-pick="${p.id}">
            <div class="sf-robot-thumb">
              <img src="${p.hero_image}" alt="${p.name}" loading="lazy" onerror="this.src='/static/assets/roboskills_icon.svg'">
              <span class="sf-drive-tag">${driveBadge(p.drive_type)}</span>
              ${isActive ? '<span class="sf-active-tag">✓ Active Robot</span>' : ""}
            </div>
            <div class="sf-robot-body">
              <div class="sf-robot-name">${p.name}</div>
              <div class="sf-robot-tagline">${p.tagline}</div>
              <div class="sf-robot-dims">${p.chassis_mm.length}×${p.chassis_mm.width}×${p.chassis_mm.height} mm • Track ${p.track_width_mm} mm</div>
              <div class="btn-row" style="margin-top:8px;">
                <button type="button" class="btn btn-xs ${isDraft ? "btn-primary" : ""}" data-rs-select="${p.id}">
                  ${isActive ? "Customize Parts" : "Select & Pre-Set"}
                </button>
                ${p.build_guide_id ? `<button type="button" class="btn btn-xs" data-rs-build="${p.build_guide_id}">🛠️ 3D Build</button>` : ""}
              </div>
            </div>
          </div>`;
      }
      html += `</div>`;
    }
    el.innerHTML = html;

    el.querySelectorAll("[data-rs-select]").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        const rid = btn.dataset.rsSelect;
        await selectRobotAndPreset(rid, false);
      });
    });
    el.querySelectorAll("[data-rs-pick]").forEach((card) => {
      card.addEventListener("click", async () => {
        const rid = card.dataset.rsPick;
        hydrateDraftFromProfile(rid, rs.activeRobot);
        renderAll();
      });
    });
    el.querySelectorAll("[data-rs-build]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const gid = btn.dataset.rsBuild;
        if (window.RoboSkillsBuild?.selectRobot) {
          window.RoboSkillsBuild.selectRobot(gid);
        }
        // Navigate to Build view in active mode
        if (document.documentElement.dataset.uiMode === "advanced") {
          $("tab-btn-build")?.click();
        } else {
          $("sc-nav-build")?.click();
        }
      });
    });
  }

  function optsHtml(list, selectedVal) {
    return (list || [])
      .map((item) => {
        const sku = item.sku && item.sku !== "CUSTOM" && item.sku !== "NONE" ? ` [#${item.sku}]` : "";
        return `<option value="${item.id}" ${item.id === selectedVal ? "selected" : ""}>${item.name}${sku}</option>`;
      })
      .join("");
  }

  function renderCustomizer(containerId) {
    const el = $(containerId);
    if (!el || !rs.catalog || !rs.draft) return;
    const d = rs.draft;
    const s = d.kit_selection;
    const cp = d.custom_params || {};

    const auxChecks = (rs.catalog.auxiliary_sensors || [])
      .filter((x) => x.id !== "custom")
      .map((item) => {
        const checked = (s.auxiliary_sensors || []).includes(item.id);
        return `<label class="sf-check-pill"><input type="checkbox" data-rs-aux="${item.id}" ${checked ? "checked" : ""}> <strong>#${item.sku}</strong> ${item.name}</label>`;
      })
      .join("");

    const servoChecks = (rs.catalog.servos_encoders || [])
      .filter((x) => x.id !== "custom")
      .map((item) => {
        const checked = (s.servos_encoders || []).includes(item.id);
        return `<label class="sf-check-pill"><input type="checkbox" data-rs-servo="${item.id}" ${checked ? "checked" : ""}> <strong>#${item.sku}</strong> ${item.name}</label>`;
      })
      .join("");

    // Calculate live drivetrain kinematics preview
    const motorObj = (rs.catalog.dc_motors || []).find((m) => m.id === s.dc_motor) || {};
    const wheelObj = (rs.catalog.wheels || []).find((w) => w.id === s.wheel) || {};
    const transObj = (rs.catalog.transmissions || []).find((t) => t.id === s.transmission) || {};
    const ratio = Number(cp.dc_motor?.gear_ratio ?? motorObj.gear_ratio ?? 50.9);
    const ticks = Number(cp.dc_motor?.ticks_per_motor_rev ?? motorObj.ticks_per_motor_rev ?? 1425.1);
    const wDia = Number(cp.wheel?.diameter_mm ?? wheelObj.diameter_mm ?? 100);
    const mT = Math.max(1, Number(cp.transmission?.motor_teeth ?? transObj.motor_teeth ?? 1));
    const wT = Math.max(1, Number(cp.transmission?.wheel_teeth ?? transObj.wheel_teeth ?? 1));
    const extR = wT / mT;
    const effTicks = ticks * extR;
    const distTick = (Math.PI * (wDia / 1000)) / Math.max(1, effTicks);

    el.innerHTML = `
      <div class="sf-customizer-head">
        <div>
          <h3 style="margin:0;">⚙️ Kit 70211 &amp; Custom Parts Configuration — <span style="color:var(--accent);">${d.custom_name}</span></h3>
          <div class="sc-muted">All parameters are pre-filled from the selected robot. Change any Kit 70211 part OR pick <strong>Custom</strong> on any dropdown to enter manual specs.</div>
        </div>
        <div class="btn-row">
          <button type="button" class="btn btn-primary" data-rs-apply="1">💾 Save &amp; Activate Robot Config</button>
          <button type="button" class="btn btn-xs" data-rs-reset="1">↺ Reset to Robot Defaults</button>
        </div>
      </div>

      <div class="sf-preset-kpi-bar">
        <span><strong>Drive:</strong> ${driveBadge(d.drive_type)}</span>
        <span><strong>Total Ratio:</strong> ${(ratio * extR).toFixed(1)}:1</span>
        <span><strong>Wheel:</strong> ${wDia} mm</span>
        <span><strong>Ticks/Wheel Rev:</strong> ${Math.round(effTicks)}</span>
        <span><strong>Dist/Tick:</strong> ${distTick.toFixed(7)} m</span>
      </div>

      <div class="form-grid" style="margin-top:10px;">
        <div class="field">
          <label>Robot Name</label>
          <input type="text" data-rs-field="custom_name" value="${d.custom_name}">
        </div>
        <div class="field">
          <label>Drive Kinematics</label>
          <select data-rs-field="drive_type">
            <option value="4wd_mecanum" ${d.drive_type === "4wd_mecanum" ? "selected" : ""}>4WD Mecanum (Holonomic X-Pattern)</option>
            <option value="4wd_diff" ${d.drive_type === "4wd_diff" ? "selected" : ""}>4WD Differential / Skid Drive</option>
            <option value="4wd_xdrive" ${d.drive_type === "4wd_xdrive" ? "selected" : ""}>4WD X-Drive (45° Omni Holonomic)</option>
            <option value="3wd_omni" ${d.drive_type === "3wd_omni" ? "selected" : ""}>3WD Omnidirectional (60°/120° Kiwi)</option>
            <option value="2wd_diff" ${d.drive_type === "2wd_diff" ? "selected" : ""}>2WD Differential Drive</option>
          </select>
        </div>
        <div class="field">
          <label>Chassis L × W × H (mm)</label>
          <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:4px;">
            <input type="number" step="1" data-rs-chassis="length" value="${d.chassis_mm.length}" title="Length mm">
            <input type="number" step="1" data-rs-chassis="width" value="${d.chassis_mm.width}" title="Width mm">
            <input type="number" step="1" data-rs-chassis="height" value="${d.chassis_mm.height}" title="Height mm">
          </div>
        </div>
        <div class="field">
          <label>Track Width / Wheelbase (mm)</label>
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:4px;">
            <input type="number" step="1" data-rs-num="track_width_mm" value="${d.track_width_mm}" title="Track Width mm">
            <input type="number" step="1" data-rs-num="wheelbase_mm" value="${d.wheelbase_mm}" title="Wheelbase mm">
          </div>
        </div>

        <!-- 1. DC MOTORS (ALL KIT 70211 MODELS + CUSTOM) -->
        <div class="field">
          <label>1. DC Motor (Kit 70211: 5 Maverick Ratios + Custom)</label>
          <select data-rs-kit="dc_motor">${optsHtml(rs.catalog.dc_motors, s.dc_motor)}</select>
          ${s.dc_motor === "custom" ? `
            <div class="sf-custom-box">
              <input type="text" placeholder="Motor Label / SKU" data-rs-cp="dc_motor.name" value="${cp.dc_motor?.name || "Custom DC Motor"}">
              <input type="number" step="0.1" placeholder="Gear Ratio (:1)" data-rs-cp-num="dc_motor.gear_ratio" value="${cp.dc_motor?.gear_ratio ?? 50.9}">
              <input type="number" step="0.1" placeholder="Encoder Ticks/Rev" data-rs-cp-num="dc_motor.ticks_per_motor_rev" value="${cp.dc_motor?.ticks_per_motor_rev ?? 1425.1}">
              <input type="number" step="1" placeholder="No-Load RPM" data-rs-cp-num="dc_motor.no_load_rpm" value="${cp.dc_motor?.no_load_rpm ?? 120}">
              <input type="number" step="0.1" placeholder="Stall Torque (Nm)" data-rs-cp-num="dc_motor.stall_torque_nm" value="${cp.dc_motor?.stall_torque_nm ?? 4.0}">
            </div>` : ""}
        </div>

        <!-- 2. WHEELS (ALL KIT 70211 WHEELS + CUSTOM) -->
        <div class="field">
          <label>2. Wheels (Kit 70211: 5 Wheel Types + Custom)</label>
          <select data-rs-kit="wheel">${optsHtml(rs.catalog.wheels, s.wheel)}</select>
          ${s.wheel === "custom" ? `
            <div class="sf-custom-box">
              <input type="text" placeholder="Wheel Name" data-rs-cp="wheel.name" value="${cp.wheel?.name || "Custom Wheel"}">
              <input type="number" step="0.5" placeholder="Diameter (mm)" data-rs-cp-num="wheel.diameter_mm" value="${cp.wheel?.diameter_mm ?? 100}">
              <input type="number" step="0.5" placeholder="Width (mm)" data-rs-cp-num="wheel.width_mm" value="${cp.wheel?.width_mm ?? 30}">
            </div>` : ""}
        </div>

        <!-- 3. EXTERNAL TRANSMISSION / GEARS / PULLEYS / CHAINS -->
        <div class="field">
          <label>3. External Gears / Bevel / Belt / Chain</label>
          <select data-rs-kit="transmission">${optsHtml(rs.catalog.transmissions, s.transmission)}</select>
          ${s.transmission === "custom" ? `
            <div class="sf-custom-box">
              <input type="number" step="1" min="1" placeholder="Motor Teeth" data-rs-cp-num="transmission.motor_teeth" value="${cp.transmission?.motor_teeth ?? 1}">
              <input type="number" step="1" min="1" placeholder="Wheel Teeth" data-rs-cp-num="transmission.wheel_teeth" value="${cp.transmission?.wheel_teeth ?? 1}">
              <input type="number" step="1" min="0" placeholder="Chain/Belt Length (mm)" data-rs-cp-num="transmission.chain_length_mm" value="${cp.transmission?.chain_length_mm ?? 0}">
            </div>` : ""}
        </div>

        <!-- 4. MOTOR CONTROLLERS -->
        <div class="field">
          <label>4. Motor Controller (Titan Quad #70152 + Custom)</label>
          <select data-rs-kit="motor_controller">${optsHtml(rs.catalog.motor_controllers, s.motor_controller)}</select>
          ${s.motor_controller === "custom" ? `
            <div class="sf-custom-box">
              <input type="number" step="1" placeholder="CAN ID" data-rs-cp-num="motor_controller.can_ids" value="${Array.isArray(cp.motor_controller?.can_ids) ? cp.motor_controller.can_ids[0] : (cp.motor_controller?.can_ids ?? 42)}">
              <input type="number" step="100" placeholder="PWM Freq (Hz)" data-rs-cp-num="motor_controller.motor_freq_hz" value="${cp.motor_controller?.motor_freq_hz ?? 15600}">
              <input type="number" step="1" placeholder="Unit Count (1-2)" data-rs-cp-num="motor_controller.count" value="${cp.motor_controller?.count ?? 1}">
            </div>` : ""}
        </div>

        <!-- 5. MAIN CONTROLLER -->
        <div class="field">
          <label>5. Main Controller (VMX2 #70174 + Custom)</label>
          <select data-rs-kit="main_controller">${optsHtml(rs.catalog.main_controllers, s.main_controller)}</select>
          ${s.main_controller === "custom" ? `
            <div class="sf-custom-box">
              <input type="text" placeholder="Controller Name" data-rs-cp="main_controller.name" value="${cp.main_controller?.name || "Custom Controller"}">
              <input type="text" placeholder="Default IP" data-rs-cp="main_controller.default_ip" value="${cp.main_controller?.default_ip || "172.22.11.2"}">
            </div>` : ""}
        </div>

        <!-- 6. POWER & SAFETY STACK -->
        <div class="field">
          <label>6. Battery, HCPDB, Control Panel &amp; LED Tower</label>
          <select data-rs-kit="power_system">${optsHtml(rs.catalog.power_systems, s.power_system)}</select>
          ${s.power_system === "custom" ? `
            <div class="sf-custom-box">
              <input type="number" step="1" placeholder="Battery Count" data-rs-cp-num="power_system.battery_count" value="${cp.power_system?.battery_count ?? 1}">
              <input type="number" step="0.1" placeholder="Nominal V" data-rs-cp-num="power_system.nominal_voltage_v" value="${cp.power_system?.nominal_voltage_v ?? 12.0}">
              <input type="number" step="0.1" placeholder="Low Warn V" data-rs-cp-num="power_system.low_warn_v" value="${cp.power_system?.low_warn_v ?? 11.4}">
            </div>` : ""}
        </div>

        <!-- 7. LIDAR SCANNER -->
        <div class="field">
          <label>7. LiDAR Scanner (T-Mini #70499 Dual/Single + Custom)</label>
          <select data-rs-kit="lidar">${optsHtml(rs.catalog.lidars, s.lidar)}</select>
          ${s.lidar === "custom" ? `
            <div class="sf-custom-box">
              <input type="text" placeholder="Serial Port" data-rs-cp="lidar.port" value="${cp.lidar?.port || "/dev/ydlidar"}">
              <input type="number" step="1" placeholder="Baudrate" data-rs-cp-num="lidar.baudrate" value="${cp.lidar?.baudrate ?? 230400}">
              <input type="number" step="0.5" placeholder="Max Range (m)" data-rs-cp-num="lidar.range_max_m" value="${cp.lidar?.range_max_m ?? 12.0}">
            </div>` : ""}
        </div>

        <!-- 8. 3D DEPTH CAMERA -->
        <div class="field">
          <label>8. 3D Depth Camera (#71044 + Custom)</label>
          <select data-rs-kit="camera">${optsHtml(rs.catalog.cameras, s.camera)}</select>
          ${s.camera === "custom" ? `
            <div class="sf-custom-box">
              <input type="text" placeholder="Camera Model" data-rs-cp="camera.name" value="${cp.camera?.name || "Custom Depth Camera"}">
              <input type="text" placeholder="Resolution" data-rs-cp="camera.resolution" value="${cp.camera?.resolution || "640x480"}">
              <input type="number" step="1" placeholder="FOV (deg)" data-rs-cp-num="camera.fov_h_deg" value="${cp.camera?.fov_h_deg ?? 70}">
            </div>` : ""}
        </div>

        <!-- 9. CHASSIS PLATES / STRUCTURE -->
        <div class="field">
          <label>9. Chassis Plates &amp; Structural Kit (#73998/#73999 + Custom)</label>
          <select data-rs-kit="chassis_plate">${optsHtml(rs.catalog.chassis_plates, s.chassis_plate)}</select>
        </div>
      </div>

      <div style="margin-top:12px;">
        <div style="font-size:12px; font-weight:700; margin-bottom:6px;">10. Kit 70211 Auxiliary Sensors (Select Installed Modules)</div>
        <div class="sf-check-pills">${auxChecks}</div>
      </div>

      <div style="margin-top:10px;">
        <div style="font-size:12px; font-weight:700; margin-bottom:6px;">11. Kit 70211 Smart Servos &amp; Cypher MAX Encoders</div>
        <div class="sf-check-pills">${servoChecks}</div>
      </div>

      <div class="field" style="margin-top:10px;">
        <label>12. Custom Auxiliary Parts / Notes (Custom Sensors, Servos, Gripper, Pinouts)</label>
        <input type="text" data-rs-cp="notes.custom_parts" placeholder="e.g. Custom TOF array on I2C 0x29, 250mm Linear Slide on M2..." value="${cp.notes?.custom_parts || ""}">
      </div>
    `;

    // Wire events
    el.querySelectorAll("[data-rs-field]").forEach((inp) => {
      inp.addEventListener("change", () => {
        rs.draft[inp.dataset.rsField] = inp.value;
        renderCustomizer(containerId);
      });
    });
    el.querySelectorAll("[data-rs-num]").forEach((inp) => {
      inp.addEventListener("change", () => {
        rs.draft[inp.dataset.rsNum] = Number(inp.value) || 0;
      });
    });
    el.querySelectorAll("[data-rs-chassis]").forEach((inp) => {
      inp.addEventListener("change", () => {
        rs.draft.chassis_mm[inp.dataset.rsChassis] = Number(inp.value) || 0;
      });
    });
    el.querySelectorAll("[data-rs-kit]").forEach((sel) => {
      sel.addEventListener("change", () => {
        const key = sel.dataset.rsKit;
        rs.draft.kit_selection[key] = sel.value;
        renderAllCustomizers();
      });
    });
    el.querySelectorAll("[data-rs-cp]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const [grp, fld] = inp.dataset.rsCp.split(".");
        rs.draft.custom_params[grp] = rs.draft.custom_params[grp] || {};
        rs.draft.custom_params[grp][fld] = inp.value;
      });
    });
    el.querySelectorAll("[data-rs-cp-num]").forEach((inp) => {
      inp.addEventListener("change", () => {
        const [grp, fld] = inp.dataset.rsCpNum.split(".");
        rs.draft.custom_params[grp] = rs.draft.custom_params[grp] || {};
        rs.draft.custom_params[grp][fld] = Number(inp.value);
        renderAllCustomizers();
      });
    });
    el.querySelectorAll("[data-rs-aux]").forEach((chk) => {
      chk.addEventListener("change", () => {
        const set = new Set(rs.draft.kit_selection.auxiliary_sensors || []);
        if (chk.checked) set.add(chk.dataset.rsAux);
        else set.delete(chk.dataset.rsAux);
        rs.draft.kit_selection.auxiliary_sensors = Array.from(set);
      });
    });
    el.querySelectorAll("[data-rs-servo]").forEach((chk) => {
      chk.addEventListener("change", () => {
        const set = new Set(rs.draft.kit_selection.servos_encoders || []);
        if (chk.checked) set.add(chk.dataset.rsServo);
        else set.delete(chk.dataset.rsServo);
        rs.draft.kit_selection.servos_encoders = Array.from(set);
      });
    });
    el.querySelector("[data-rs-apply]")?.addEventListener("click", saveActiveDraft);
    el.querySelector("[data-rs-reset]")?.addEventListener("click", () => {
      hydrateDraftFromProfile(rs.selectedProfileId, null);
      renderAll();
      toast("Reset configuration to selected robot's Kit 70211 defaults.");
    });
  }

  function renderAllCustomizers() {
    ["sc-robot-customizer", "adv-robot-customizer"].forEach(renderCustomizer);
  }

  function updateActiveBadges() {
    const ar = rs.activeRobot;
    if (!ar) return;
    const badgeText = `${ar.name} (${driveBadge(ar.drive_type)})`;
    ["sc-drive-badge", "pill-active-robot", "adv-active-robot-label"].forEach((id) => {
      const el = $(id);
      if (el) el.textContent = badgeText;
    });
  }

  function renderAll() {
    ["sc-robot-gallery", "adv-robot-gallery"].forEach(renderRobotCards);
    renderAllCustomizers();
    updateActiveBadges();
  }

  async function selectRobotAndPreset(profileId, silent = false) {
    hydrateDraftFromProfile(profileId, null);
    await saveActiveDraft(silent);
  }

  async function saveActiveDraft(silent = false) {
    if (!rs.draft) return;
    const res = await api("/api/v1/robots/select", {
      method: "POST",
      body: JSON.stringify({ ...rs.draft, save_configs: true }),
    });
    if (res?.data?.ok) {
      rs.activeRobot = res.data.active_robot;
      renderAll();
      // Sync 3D Building Instructions to matching robot if available
      if (rs.activeRobot.build_guide_id && window.RoboSkillsBuild?.selectRobot) {
        window.RoboSkillsBuild.selectRobot(rs.activeRobot.build_guide_id);
      }
      // Refresh mechanical/sensor forms if RDMSApp loaded
      if (window.RDMSApp?.refreshHealth) window.RDMSApp.refreshHealth();
      if (!silent) {
        toast(`Active robot set to ${rs.activeRobot.name} — mechanical, sensors & Kit 70211 parameters pre-set!`);
      }
    } else {
      toast(res?.data?.error || "Failed to save robot profile", true);
    }
  }

  window.RoboSkillsRobots = {
    ensureLoaded,
    selectRobotAndPreset,
    getActiveRobot: () => rs.activeRobot,
  };

  window.addEventListener("DOMContentLoaded", () => {
    setTimeout(() => ensureLoaded(), 250);
  });
})();
