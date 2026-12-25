/* ============================================================================
 * RDMS Beginner Student Cockpit (Default UI Mode for Grade 10 & 11 Students)
 * + Seamless 1-Click Switcher to Advanced 9-Tab WorldSkills Pro Console
 * ============================================================================ */

(() => {
  const $ = (id) => document.getElementById(id);
  const App = () => window.RDMSApp;

  const SPEED_PRESETS = {
    turtle: { label: "Turtle (0.18 m/s)", lin: 0.18, ang: 0.55 },
    normal: { label: "Normal (0.35 m/s)", lin: 0.35, ang: 0.90 },
    fast: { label: "Fast (0.55 m/s)", lin: 0.55, ang: 1.25 },
  };

  const sc = {
    uiMode: document.documentElement.dataset.uiMode === "advanced" ? "advanced" : "simple",
    activeView: "robots",
    selectedPart: "lidar",
    speedKey: "turtle",
    coachUnlocked: false,
    latestHealth: null,
    latestTelemetry: null,
    latestGamepad: null,
    mapGoal: { x: 1.0, y: 0.0, yaw_deg: 0 },
    driveDir: null,
    driveTimer: null,
    keysDown: new Set(),
    missionsLoaded: false,
  };

  // --- 1. Simple (Beginner) <-> Advanced (9-Tab Pro) Mode Switcher ---
  function applyModeUI(mode, persist = true) {
    sc.uiMode = mode === "advanced" ? "advanced" : "simple";
    document.documentElement.dataset.uiMode = sc.uiMode;
    const btnS = $("btn-mode-simple");
    const btnA = $("btn-mode-advanced");
    if (btnS) btnS.classList.toggle("active", sc.uiMode === "simple");
    if (btnA) btnA.classList.toggle("active", sc.uiMode === "advanced");
    if (persist) {
      try { localStorage.setItem("rdms-ui-mode", sc.uiMode); } catch (_) {}
      if (App()) {
        App().api("/api/v1/preferences/ui-mode", {
          method: "POST",
          body: JSON.stringify({ ui_mode: sc.uiMode }),
        }).catch(() => {});
      }
    }
    if (sc.uiMode === "simple") {
      syncDriveCameraStream();
      if (sc.activeView === "missions" && !sc.missionsLoaded) loadMissions();
      if (sc.activeView === "map") loadMapOverview();
    } else {
      stopDriveLoop(false);
    }
  }

  $("btn-mode-simple")?.addEventListener("click", () => applyModeUI("simple", true));
  $("btn-mode-advanced")?.addEventListener("click", () => applyModeUI("advanced", true));
  applyModeUI(sc.uiMode, false);

  // --- 2. Beginner 6-Space Rail Navigation + Coach Lock ---
  function switchSimpleView(view) {
    sc.activeView = view;
    ["robots", "build", "home", "drive", "map", "missions", "coach"].forEach((v) => {
      const panel = $(`sc-view-${v}`);
      if (panel) panel.hidden = v !== view;
    });
    document.querySelectorAll(".sc-nav-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.scView === view);
    });
    if (view !== "drive") stopDriveLoop(false);
    syncDriveCameraStream();
    if (view === "robots" && window.RoboSkillsRobots) window.RoboSkillsRobots.ensureLoaded();
    if (view === "build" && window.RoboSkillsBuild) window.RoboSkillsBuild.ensureLoaded();
    if (view === "missions") loadMissions();
    if (view === "map") loadMapOverview();
  }

  document.querySelectorAll(".sc-nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchSimpleView(btn.dataset.scView));
  });

  // --- 3. One-Click Quick Connect & Wake Up All Systems ---
  async function runQuickConnect() {
    const host = ($("inp-robot-ip")?.value || "172.22.11.2").trim();
    const username = ($("inp-robot-user")?.value || "vmx").trim();
    App().showToast(`Connecting to robot ${username}@${host}...`);
    const { data } = await App().api("/api/v1/setup/connect", {
      method: "POST",
      body: JSON.stringify({ host, username }),
    });
    if (data?.connected) {
      App().showToast(`Connected to robot (${host})!`);
      App().refreshHealth();
    } else {
      App().showToast(`Robot offline or unreachable (${host}): ${data?.error || "check power/cable"}`, true);
    }
  }

  async function runWakeAll() {
    App().showToast("Waking up Robot Core, LiDAR, and 3D Camera (motors remain safe)...");
    const { data } = await App().api("/api/v1/robot/wake-all", { method: "POST" });
    if (data?.ok) {
      App().showToast("Robot systems are awake! LiDAR, Camera, and Titan are starting.");
      App().refreshHealth();
    } else {
      App().showToast(data?.error || data?.message || "Could not wake robot (is the robot powered on?)", true);
    }
  }

  $("sc-btn-connect-quick")?.addEventListener("click", runQuickConnect);
  $("sc-btn-wake-all-top")?.addEventListener("click", runWakeAll);
  $("sc-btn-wake-all")?.addEventListener("click", runWakeAll);

  // --- 4. Interactive Digital Twin Hotspots & Part Inspector ---
  function renderPartInspector(partKey) {
    sc.selectedPart = partKey;
    document.querySelectorAll(".sc-hotspot").forEach((g) => {
      g.classList.toggle("selected", g.dataset.scPart === partKey);
    });

    const h = sc.latestHealth || {};
    const tel = sc.latestTelemetry || {};
    const lid = tel.lidar || {};
    const rgb = tel.camera_rgb || {};
    const dep = tel.camera_depth || {};
    const imu = tel.imu || {};
    const dio = tel.dio || {};
    const enc = (tel.titan || {}).encoders || {};

    const setBadge = (text, cls) => {
      const el = $("sc-pi-badge");
      if (!el) return;
      el.textContent = text;
      el.className = `badge ${cls}`;
    };

    const actions = $("sc-pi-actions");
    actions.innerHTML = "";
    const addBtn = (label, cls, onClick) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = `btn btn-xs ${cls}`;
      b.textContent = label;
      b.addEventListener("click", onClick);
      actions.appendChild(b);
    };

    if (partKey === "lidar") {
      $("sc-pi-icon").textContent = "📡";
      $("sc-pi-title").textContent = "LiDAR 360° Laser Scanner";
      $("sc-pi-sub").textContent = "YDLidar X2 • Top Mount";
      if (lid.available) {
        const minD = lid.min_range_m != null ? `${Number(lid.min_range_m).toFixed(2)} m` : "—";
        setBadge(`Live ${Number(lid.hz || 0).toFixed(1)} Hz`, "ok");
        $("sc-pi-desc").innerHTML = `Your robot's laser eyes are spinning cleanly! Detecting <strong>${lid.point_count || 0} points</strong> per scan. Nearest object right now: <strong>${minD}</strong>.`;
      } else {
        setBadge("Standby", "warn");
        $("sc-pi-desc").innerHTML = "Measures 360° distances to walls and obstacles for mapping & obstacle avoidance. Click <strong>Start LiDAR</strong> when the robot is powered on.";
      }
      addBtn("Open Map & Go →", "btn-primary", () => switchSimpleView("map"));
      addBtn("Start LiDAR", "btn-ok", async () => {
        const { data } = await App().api("/api/v1/robot/control", { method: "POST", body: JSON.stringify({ action: "start-lidar" }) });
        App().showToast(data?.ok ? "YDLidar X2 started!" : (data?.error || "Robot offline"), !data?.ok);
      });
    } else if (partKey === "camera") {
      $("sc-pi-icon").textContent = "📷";
      $("sc-pi-title").textContent = "3D Depth Camera";
      $("sc-pi-sub").textContent = "Orbbec Gemini E • Front Mount";
      if (rgb.available || dep.available) {
        setBadge(`Live ${Number(rgb.hz || 0).toFixed(1)} FPS`, "ok");
        $("sc-pi-desc").innerHTML = `Streaming live color video (<strong>${rgb.width || 640}×${rgb.height || 360}</strong>) and 3D depth distances for driving and Visual SLAM.`;
      } else {
        setBadge("Standby", "warn");
        $("sc-pi-desc").innerHTML = "Captures both RGB color video and 3D depth point clouds. Click <strong>Start Camera</strong> when the robot is on.";
      }
      addBtn("Open Driver View →", "btn-primary", () => switchSimpleView("drive"));
      addBtn("Start Camera", "btn-ok", async () => {
        const { data } = await App().api("/api/v1/robot/control", { method: "POST", body: JSON.stringify({ action: "start-camera" }) });
        App().showToast(data?.ok ? "Orbbec 3D Camera started!" : (data?.error || "Robot offline"), !data?.ok);
      });
    } else if (partKey === "left_wheel" || partKey === "right_wheel") {
      const isLeft = partKey === "left_wheel";
      const ch = isLeft ? 0 : 1;
      const dist = enc[String(ch)] != null ? `${Number(enc[String(ch)]).toFixed(3)} m` : "—";
      $("sc-pi-icon").textContent = "⚙️";
      $("sc-pi-title").textContent = isLeft ? "Left Drive Wheel (Port M0)" : "Right Drive Wheel (Port M1)";
      $("sc-pi-sub").textContent = "Studica 100mm Wheel • Maverick 60:1 Motor";
      setBadge(h.titan_connected ? `Encoder: ${dist}` : "Titan Offline", h.titan_connected ? "ok" : "warn");
      $("sc-pi-desc").innerHTML = `Connected to Studica Titan Quad port <strong>M${ch}</strong>. Always elevate the robot wheels off the table before running a wheel spin test!`;
      addBtn(`▶ Gentle 1s Test Spin (M${ch})`, "btn-primary", async () => {
        const ok = await App().confirmModal(
          `Test ${isLeft ? "Left" : "Right"} Wheel (M${ch})?`,
          "<strong>Safety Check:</strong> Make sure the robot wheels are lifted off the ground before spinning!",
          `Channel: Titan M${ch}\nSpeed: 25% (safe gentle pulse)\nDuration: 1.0 second`,
          "Wheels Elevated — Spin 1s",
          false
        );
        if (!ok) return;
        const { data } = await App().api("/api/v1/motors/test", {
          method: "POST",
          body: JSON.stringify({ channel: ch, speed: 0.25, duration_sec: 1.0, confirm_wheels_elevated: true }),
        });
        App().showToast(data?.ok ? `Pulsed M${ch} for 1.0s!` : (data?.error || "Motor test blocked"), !data?.ok);
      });
      addBtn("Reset Encoders", "", async () => {
        const { data } = await App().api("/api/v1/motors/reset-encoders", { method: "POST" });
        App().showToast(data?.message || data?.error || "Reset sent", !data?.ok);
      });
    } else if (partKey === "brain") {
      $("sc-pi-icon").textContent = "🧠";
      $("sc-pi-title").textContent = "VMX-pi Robot Brain & IMU";
      $("sc-pi-sub").textContent = "Raspberry Pi 4 + Built-in NavX Gyro/Compass";
      const yaw = imu.yaw_deg != null ? `${Number(imu.yaw_deg).toFixed(1)}°` : "—";
      setBadge(h.ros2_running ? `ROS 2 Live • Yaw ${yaw}` : "Offline", h.ros2_running ? "ok" : "warn");
      $("sc-pi-desc").innerHTML = `Runs ROS 2 Humble, reads the built-in 9-axis NavX IMU (Heading: <strong>${yaw}</strong>), and communicates with Titan motors over CAN.`;
      addBtn("⚡ Wake Robot Core", "btn-ok", async () => {
        const { data } = await App().api("/api/v1/robot/control", { method: "POST", body: JSON.stringify({ action: "start-core" }) });
        App().showToast(data?.ok ? "Robot Core started!" : (data?.error || "Robot offline"), !data?.ok);
      });
      addBtn("Reboot / Power (Coach)", "", () => switchSimpleView("coach"));
    } else if (partKey === "gpio") {
      $("sc-pi-icon").textContent = "💡";
      $("sc-pi-title").textContent = "Lights & Buttons (VMX GPIO Panel)";
      $("sc-pi-sub").textContent = "Green LED (Ch 20) • Red LED (Ch 21) • Button (Ch 11)";
      const gOn = Boolean(dio.green_led);
      const rOn = Boolean(dio.red_led);
      setBadge(h.titan_connected ? "DIO Live (10 Hz)" : "Standby", h.titan_connected ? "ok" : "warn");
      $("sc-pi-desc").innerHTML = `Green LED: <strong>${gOn ? "ON" : "OFF"}</strong> • Red LED: <strong>${rOn ? "ON" : "OFF"}</strong> • Push Button: <strong>${dio.push_button_pressed ? "PRESSED" : "Released"}</strong>.`;
      addBtn("Toggle Green LED", "btn-ok", async () => {
        const { data } = await App().api("/api/v1/gpio/output", { method: "POST", body: JSON.stringify({ name: "green_led", value: !gOn, action: "set" }) });
        App().showToast(data?.ok ? `Green LED set ${!gOn ? "ON" : "OFF"}` : (data?.error || "GPIO offline"), !data?.ok);
      });
      addBtn("Toggle Red LED", "btn-danger", async () => {
        const { data } = await App().api("/api/v1/gpio/output", { method: "POST", body: JSON.stringify({ name: "red_led", value: !rOn, action: "set" }) });
        App().showToast(data?.ok ? `Red LED set ${!rOn ? "ON" : "OFF"}` : (data?.error || "GPIO offline"), !data?.ok);
      });
      addBtn("Full GPIO Test Suite", "btn-primary", () => {
        const b = $("btn-open-gpio-tester");
        if (b) b.click();
      });
    }
  }

  document.querySelectorAll(".sc-hotspot").forEach((g) => {
    g.addEventListener("click", () => renderPartInspector(g.dataset.scPart));
  });

  // --- 5. Live Telemetry Sync for Digital Twin, Checklist, Drive & Map ---
  function computeSectors(lidar) {
    const pts = lidar?.sample_points_xy || [];
    if (!pts.length) return { front: null, left: null, right: null };
    let front = Infinity, left = Infinity, right = Infinity;
    for (const [x, y] of pts) {
      const r = Math.hypot(x, y);
      if (r < 0.08 || r > 8.0) continue;
      const deg = (Math.atan2(y, x) * 180) / Math.PI;
      if (deg >= -30 && deg <= 30) front = Math.min(front, r);
      else if (deg > 30 && deg <= 110) left = Math.min(left, r);
      else if (deg < -30 && deg >= -110) right = Math.min(right, r);
    }
    return {
      front: isFinite(front) ? front : null,
      left: isFinite(left) ? left : null,
      right: isFinite(right) ? right : null,
    };
  }

  function updateSectorEl(id, meters) {
    const el = $(id);
    if (!el) return;
    if (meters == null) {
      el.textContent = "—";
      el.style.color = "var(--text-muted)";
      return;
    }
    el.textContent = `${meters.toFixed(2)} m`;
    el.style.color = meters < 0.35 ? "var(--danger)" : (meters < 0.75 ? "var(--warn)" : "var(--ok)");
  }

  function syncDriveCameraStream() {
    const img = $("sc-drive-cam-img");
    const ph = $("sc-drive-cam-placeholder");
    const badge = $("sc-cam-live-badge");
    if (!img || !ph) return;
    const rgbLive = Boolean(sc.latestTelemetry?.camera_rgb?.available);
    const shouldStream = sc.uiMode === "simple" && sc.activeView === "drive" && rgbLive;
    if (shouldStream) {
      if (!img.src || !img.src.includes("/api/v1/sensors/stream/rgb.mjpeg")) {
        img.src = `/api/v1/sensors/stream/rgb.mjpeg?t=${Date.now()}`;
      }
      img.style.display = "block";
      ph.style.display = "none";
      if (badge) { badge.textContent = `Camera: Live (${Number(sc.latestTelemetry.camera_rgb.hz || 0).toFixed(1)} FPS)`; badge.className = "badge ok"; }
    } else {
      img.removeAttribute("src");
      img.style.display = "none";
      ph.style.display = "block";
      if (badge) { badge.textContent = rgbLive ? "Camera: Ready" : "Camera: Standby"; badge.className = rgbLive ? "badge ok" : "badge warn"; }
    }
  }

  function onHeartbeat(msg) {
    sc.latestHealth = msg.health || sc.latestHealth;
    sc.latestTelemetry = msg.telemetry || sc.latestTelemetry;
    sc.latestGamepad = msg.gamepad || sc.latestGamepad;

    const h = sc.latestHealth || {};
    const tel = sc.latestTelemetry || {};
    const lid = tel.lidar || {};
    const rgb = tel.camera_rgb || {};
    const dio = tel.dio || {};
    const imu = tel.imu || {};
    const enc = (tel.titan || {}).encoders || {};

    // Plain-English top status sentence
    const plain = $("sc-plain-status");
    if (plain) {
      if (!h.robot_connected && !h.titan_connected && !lid.available) {
        plain.textContent = "Robot is powered off or disconnected — you can still explore Missions or click Connect Robot when powered on.";
      } else if (h.estop_latched) {
        plain.textContent = "Safety E-Stop is active (motors locked). Click 'Reset E-Stop' in the top bar when the area is clear.";
      } else if (h.titan_connected && lid.available) {
        plain.textContent = "Robot is awake, sensors live, and ready to drive!";
      } else {
        plain.textContent = "Robot is reachable — click 'Wake Up All Systems' to start motors, LiDAR, and 3D camera.";
      }
    }

    // 3-Step Ready Checklist
    const online = Boolean(h.robot_connected || h.titan_connected || lid.available);
    if ($("sc-chk-1-ico")) {
      $("sc-chk-1-ico").textContent = online ? "✅" : "⚪";
      $("sc-chk-1-txt").textContent = online ? `Online (${h.robot_host || "172.22.11.2"})` : "Robot Off / Disconnected";
      $("sc-chk-2-ico").textContent = !h.estop_latched ? "✅" : "🛑";
      $("sc-chk-2-txt").textContent = !h.estop_latched ? "Ready to roll" : "Paused (Reset E-Stop)";
      const sensorsLive = Boolean(lid.available || rgb.available);
      $("sc-chk-3-ico").textContent = sensorsLive ? "✅" : "⏳";
      $("sc-chk-3-txt").textContent = sensorsLive ? `LiDAR ${lid.available ? "ON" : "OFF"} • Cam ${rgb.available ? "ON" : "OFF"}` : "Standby";
    }

    // Digital Twin SVG labels & LEDs
    if ($("sc-twin-lidar")) {
      $("sc-twin-lidar").textContent = lid.available ? `${Number(lid.hz || 0).toFixed(1)} Hz • Live` : "Standby";
      $("sc-twin-lidar-ring").setAttribute("opacity", lid.available ? "0.85" : "0.15");
    }
    if ($("sc-twin-cam")) $("sc-twin-cam").textContent = rgb.available ? `Live ${Number(rgb.hz || 0).toFixed(1)} FPS` : "Standby";
    if ($("sc-twin-m0")) $("sc-twin-m0").textContent = enc["0"] != null ? `M0: ${Number(enc["0"]).toFixed(2)}m` : "Port M0";
    if ($("sc-twin-m1")) $("sc-twin-m1").textContent = enc["1"] != null ? `M1: ${Number(enc["1"]).toFixed(2)}m` : "Port M1";
    if ($("sc-twin-brain")) $("sc-twin-brain").textContent = imu.yaw_deg != null ? `Yaw ${Number(imu.yaw_deg).toFixed(0)}°` : (online ? "ROS 2 Ready" : "Standby");
    if ($("sc-twin-green-led")) $("sc-twin-green-led").setAttribute("opacity", dio.green_led ? "1" : "0.28");
    if ($("sc-twin-red-led")) $("sc-twin-red-led").setAttribute("opacity", dio.red_led ? "1" : "0.28");

    if (sc.uiMode === "simple" && sc.activeView === "home") {
      renderPartInspector(sc.selectedPart);
    }

    // Drive view obstacle shield + gamepad badge
    const gp = sc.latestGamepad;
    if ($("sc-gamepad-badge") && gp) {
      $("sc-gamepad-badge").textContent = gp.connected ? `🎮 ${gp.device_name || "Gamepad Connected"}` : "🎮 No Gamepad";
      $("sc-gamepad-badge").className = gp.connected ? "badge ok" : "badge";
    }
    if (sc.uiMode === "simple" && sc.activeView === "drive") {
      const sec = computeSectors(lid);
      updateSectorEl("sc-dist-front", sec.front);
      updateSectorEl("sc-dist-left", sec.left);
      updateSectorEl("sc-dist-right", sec.right);
      syncDriveCameraStream();
    }

    // Map & Go live canvas
    if (sc.uiMode === "simple" && sc.activeView === "map" && window.RDMSViz) {
      window.RDMSViz.drawSlamMapCanvas($("sc-canvas-map"), { odom: tel.odom, lidar: tel.lidar, map: tel.map }, sc.mapGoal);
    }
  }

  window.addEventListener("rdms:heartbeat", (ev) => onHeartbeat(ev.detail || {}));

  // --- 6. Beginner Drive Cockpit (Speed Pills, Hold-to-Drive D-Pad & WASD) ---
  function getTargetCmd() {
    const p = SPEED_PRESETS[sc.speedKey] || SPEED_PRESETS.turtle;
    let vx = 0, wz = 0;
    if (sc.driveDir === "fwd" || sc.keysDown.has("KeyW") || sc.keysDown.has("ArrowUp")) vx += p.lin;
    if (sc.driveDir === "rev" || sc.keysDown.has("KeyS") || sc.keysDown.has("ArrowDown")) vx -= p.lin;
    if (sc.driveDir === "left" || sc.keysDown.has("KeyA") || sc.keysDown.has("ArrowLeft")) wz += p.ang;
    if (sc.driveDir === "right" || sc.keysDown.has("KeyD") || sc.keysDown.has("ArrowRight")) wz -= p.ang;
    return { vx, wz };
  }

  async function sendDriveCmd(vx, wz) {
    const p = SPEED_PRESETS[sc.speedKey] || SPEED_PRESETS.turtle;
    const readout = $("sc-drive-readout");
    if (readout) {
      readout.textContent = (vx === 0 && wz === 0)
        ? `Standing still • Speed cap: ${p.label}`
        : `Driving: linear=${vx.toFixed(2)} m/s, turn=${wz.toFixed(2)} rad/s • ${p.label}`;
    }
    await App().api("/api/v1/drive/cmd_vel", {
      method: "POST",
      body: JSON.stringify({ vx, vy: 0.0, wz }),
    }).catch(() => {});
  }

  function startDriveLoop() {
    if (sc.driveTimer) return;
    const tick = () => {
      const { vx, wz } = getTargetCmd();
      sendDriveCmd(vx, wz);
      if (vx === 0 && wz === 0) {
        clearInterval(sc.driveTimer);
        sc.driveTimer = null;
      }
    };
    tick();
    sc.driveTimer = setInterval(tick, 120);
  }

  function stopDriveLoop(sendZero = true) {
    sc.driveDir = null;
    sc.keysDown.clear();
    if (sc.driveTimer) { clearInterval(sc.driveTimer); sc.driveTimer = null; }
    document.querySelectorAll(".sc-dpad-btn").forEach((b) => b.classList.remove("active"));
    if (sendZero) sendDriveCmd(0, 0);
  }

  document.querySelectorAll("[data-sc-speed]").forEach((btn) => {
    btn.addEventListener("click", () => {
      sc.speedKey = btn.dataset.scSpeed;
      document.querySelectorAll("[data-sc-speed]").forEach((b) => b.classList.toggle("active", b === btn));
      const p = SPEED_PRESETS[sc.speedKey];
      if ($("sc-drive-readout")) $("sc-drive-readout").textContent = `Standing still • Speed cap: ${p.label}`;
    });
  });

  document.querySelectorAll("[data-sc-dir]").forEach((btn) => {
    const dir = btn.dataset.scDir;
    if (dir === "stop") {
      btn.addEventListener("click", () => {
        stopDriveLoop(true);
        App().api("/api/v1/motors/stop", { method: "POST" }).catch(() => {});
        App().showToast("Motors stopped.");
      });
      return;
    }
    const down = (e) => { e.preventDefault(); sc.driveDir = dir; btn.classList.add("active"); startDriveLoop(); };
    const up = () => { if (sc.driveDir === dir) { sc.driveDir = null; btn.classList.remove("active"); sendDriveCmd(0, 0); } };
    btn.addEventListener("pointerdown", down);
    btn.addEventListener("pointerup", up);
    btn.addEventListener("pointerleave", up);
    btn.addEventListener("pointercancel", up);
  });

  window.addEventListener("keydown", (e) => {
    if (sc.uiMode !== "simple" || sc.activeView !== "drive") return;
    if (!$("sc-chk-kbd-enable")?.checked) return;
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
    if (e.code === "Space") {
      e.preventDefault();
      stopDriveLoop(true);
      App().api("/api/v1/motors/stop", { method: "POST" }).catch(() => {});
      return;
    }
    if (["KeyW", "KeyA", "KeyS", "KeyD", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.code)) {
      e.preventDefault();
      sc.keysDown.add(e.code);
      startDriveLoop();
    }
  });
  window.addEventListener("keyup", (e) => {
    if (sc.keysDown.delete(e.code) && sc.keysDown.size === 0 && !sc.driveDir) {
      sendDriveCmd(0, 0);
    }
  });
  window.addEventListener("blur", () => { if (sc.driveTimer) stopDriveLoop(true); });

  let gpEnabled = false;
  $("sc-btn-gamepad-toggle")?.addEventListener("click", async () => {
    gpEnabled = !gpEnabled;
    const { data } = await App().api("/api/v1/controller/teleop", {
      method: "POST",
      body: JSON.stringify({ enabled: gpEnabled }),
    });
    if (data?.ok) {
      $("sc-btn-gamepad-toggle").textContent = gpEnabled ? "Disable Gamepad" : "Enable Gamepad";
      App().showToast(gpEnabled ? "USB Gamepad driving enabled!" : "USB Gamepad driving disabled.");
    } else {
      gpEnabled = false;
      App().showToast(data?.error || "Connect a USB Gamepad first.", true);
    }
  });

  // --- 7. Map & Go Studio (Unified SLAM + Nav2 + 3D VSLAM) ---
  async function loadMapOverview() {
    const { data } = await App().api("/api/v1/slam/overview");
    if (data && $("sc-saved-maps-line")) {
      const names = (data.saved_maps || []).map((m) => m.name);
      $("sc-saved-maps-line").textContent = names.length ? `Saved maps: ${names.join(", ")}` : "Saved maps: none saved yet";
    }
    if (window.RDMSViz) {
      window.RDMSViz.drawSlamMapCanvas($("sc-canvas-map"), data || {}, sc.mapGoal);
    }
  }

  document.querySelectorAll("[data-sc-mapmode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-sc-mapmode]").forEach((b) => b.classList.toggle("btn-primary", b === btn));
      const m = btn.dataset.scMapmode;
      const box = $("sc-map-step-box");
      if (m === "scan") {
        box.innerHTML = "<strong>Step 1 — Draw Map:</strong> Click <em>Start Mapping (SLAM)</em>, drive slowly around your room, then click <em>Save Map</em>.";
      } else if (m === "go") {
        box.innerHTML = "<strong>Step 2 — Tap to Go:</strong> Click anywhere on the map to drop the Goal Pin, start Nav2, then click <em>Send Robot to Pin</em>.";
      } else {
        box.innerHTML = "<strong>Step 3 — 3D Vision (VSLAM):</strong> Uses Orbbec 3D Camera + RTAB-Map on the student laptop. Stop 2D SLAM before starting 3D Vision.";
      }
    });
  });

  $("sc-canvas-map")?.addEventListener("click", (e) => {
    const c = $("sc-canvas-map");
    const rect = c.getBoundingClientRect();
    const px = (e.clientX - rect.left) * (c.width / rect.width);
    const py = (e.clientY - rect.top) * (c.height / rect.height);
    const x = ((px - c.width / 2) / 48).toFixed(2);
    const y = (-(py - c.height / 2) / 48).toFixed(2);
    sc.mapGoal = { x: Number(x), y: Number(y), yaw_deg: 0 };
    if ($("sc-map-hint")) $("sc-map-hint").textContent = `Goal Pin placed at X=${x} m, Y=${y} m — click 'Send Robot to Pin' when ready.`;
    if (window.RDMSViz) {
      const tel = sc.latestTelemetry || {};
      window.RDMSViz.drawSlamMapCanvas(c, { odom: tel.odom, lidar: tel.lidar, map: tel.map }, sc.mapGoal);
    }
  });

  $("sc-btn-save-map")?.addEventListener("click", async () => {
    const name = ($("sc-inp-map-name")?.value || "classroom_map").trim();
    const { data } = await App().api("/api/v1/slam/maps/save", { method: "POST", body: JSON.stringify({ name }) });
    App().showToast(data?.ok ? `Saved map '${name}'!` : (data?.error || "Could not save map"), !data?.ok);
    loadMapOverview();
  });

  $("sc-btn-send-goal")?.addEventListener("click", async () => {
    const ok = await App().confirmModal(
      "Send Robot Autonomously to Goal Pin?",
      `Make sure the floor path to <strong>X=${sc.mapGoal.x} m, Y=${sc.mapGoal.y} m</strong> is clear and keep your hand near E-Stop.`,
      null,
      "Start Autonomous Drive"
    );
    if (!ok) return;
    const { data } = await App().api("/api/v1/slam/nav/goal", {
      method: "POST",
      body: JSON.stringify({ ...sc.mapGoal, confirmed: true }),
    });
    App().showToast(data?.ok ? "Navigation goal sent!" : (data?.error || "Goal rejected"), !data?.ok);
  });

  $("sc-btn-vslam-start")?.addEventListener("click", async () => {
    const { data } = await App().api("/api/v1/vslam/start", { method: "POST" });
    App().showToast(data?.ok ? "3D Vision (VSLAM) started on laptop!" : (data?.error || "Could not start VSLAM"), !data?.ok);
  });
  $("sc-btn-vslam-stop")?.addEventListener("click", async () => {
    const { data } = await App().api("/api/v1/vslam/stop", { method: "POST" });
    App().showToast(data?.ok ? "3D Vision (VSLAM) stopped." : (data?.error || "Stop failed"), !data?.ok);
  });

  // --- 8. Student Missions & Guided Labs ---
  async function loadMissions() {
    const { data } = await App().api("/api/v1/missions");
    if (!data?.ok) return;
    sc.missionsLoaded = true;
    if ($("sc-vscode-badge")) {
      $("sc-vscode-badge").textContent = data.vscode_installed ? "VS Code Detected (v1.7)" : "Standalone Mode (v1.1)";
      $("sc-vscode-badge").className = data.vscode_installed ? "badge ok" : "badge";
    }
    const grid = $("sc-missions-grid");
    if (!grid) return;
    grid.innerHTML = "";
    for (const m of data.missions || []) {
      const card = document.createElement("div");
      card.className = "sc-mission-card";
      card.innerHTML = `
        <div>
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:6px;">
            <strong style="font-size:14px;">${m.icon} ${m.title}</strong>
            <span class="badge ${m.difficulty === "Beginner" ? "ok" : "warn"}">${m.difficulty}</span>
          </div>
          <div class="sc-muted" style="line-height:1.45;">${m.summary}</div>
        </div>
        <div class="btn-row"></div>`;
      const row = card.querySelector(".btn-row");
      if (m.builtin_action === "open_gpio_tester") {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "btn btn-ok btn-xs";
        b.textContent = "Open Full GPIO Test Suite";
        b.addEventListener("click", () => $("btn-open-gpio-tester")?.click());
        row.appendChild(b);
      } else if (m.builtin_action === "open_map_go") {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "btn btn-ok btn-xs";
        b.textContent = "Open Map & Go";
        b.addEventListener("click", () => switchSimpleView("map"));
        row.appendChild(b);
      }
      const openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "btn btn-primary btn-xs";
      openBtn.textContent = data.vscode_installed ? "Open in VS Code / View Code" : "View Code & Run Guide";
      openBtn.addEventListener("click", async () => {
        const res = await App().api("/api/v1/missions/open", {
          method: "POST",
          body: JSON.stringify({ mission_id: m.id }),
        });
        if (!res.data?.ok) {
          App().showToast(res.data?.error || "Could not open mission", true);
          return;
        }
        $("mission-code-title").textContent = `${m.icon} ${m.title}`;
        $("mission-code-status").innerHTML = res.data.opened_in_vscode
          ? `<strong>Opened in VS Code!</strong> File: <code>${res.data.abs_path}</code>`
          : `<strong>Script File:</strong> <code>${res.data.abs_path}</code>`;
        $("mission-code-cmd").value = m.run_cmd;
        $("mission-code-pre").textContent = res.data.code_preview || "";
        $("mission-code-dialog").showModal();
      });
      row.appendChild(openBtn);
      grid.appendChild(card);
    }
  }

  // --- 9. Coach Setup (Protected by Supervisor Password) ---
  function setCoachUnlocked(unlocked) {
    sc.coachUnlocked = unlocked;
    if ($("sc-coach-locked")) $("sc-coach-locked").hidden = unlocked;
    if ($("sc-coach-unlocked")) $("sc-coach-unlocked").hidden = !unlocked;
    if ($("sc-coach-ico")) $("sc-coach-ico").textContent = unlocked ? "🔓" : "🔒";
    if ($("sc-mode-pill")) {
      $("sc-mode-pill").textContent = unlocked ? "🔓 Coach Mode Unlocked" : "🎓 Student Mode (Simple)";
      $("sc-mode-pill").className = unlocked ? "badge warn" : "badge ok";
    }
  }

  $("sc-btn-coach-unlock")?.addEventListener("click", async () => {
    const pw = await App().promptAdminPassword("Unlock Coach Setup & Hardware Configuration Tools");
    if (pw) {
      setCoachUnlocked(true);
      App().showToast("Coach Setup unlocked.");
    }
  });
  $("sc-btn-coach-lock")?.addEventListener("click", () => {
    setCoachUnlocked(false);
    App().showToast("Locked back to Student Mode.");
  });
  $("sc-btn-go-advanced")?.addEventListener("click", () => applyModeUI("advanced", true));
  $("sc-coach-gpio-test")?.addEventListener("click", () => $("btn-open-gpio-tester")?.click());
  $("sc-coach-fresh-wiz")?.addEventListener("click", () => $("btn-open-robot-wizard")?.click());
  document.querySelectorAll("[data-coach-jump]").forEach((btn) => {
    btn.addEventListener("click", () => App().openAdvancedTab(btn.dataset.coachJump));
  });

  // Initial part inspector render
  renderPartInspector("lidar");

  window.RDMSSimpleCockpit = {
    setMode: applyModeUI,
    switchView: switchSimpleView,
  };
})();
