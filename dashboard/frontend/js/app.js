/* ============================================================================
 * RDMS Dashboard Client Application — Full 9-Tab Controller + WebSocket Stream
 * ============================================================================ */

(() => {
  const $ = (id) => document.getElementById(id);

  const state = {
    activeTab: "robots",
    mechanical: null,
    sensors: null,
    hardwareIo: null,
    controller: null,
    slam: null,
    goal: { x: 1.0, y: 0.0, yaw_deg: 0 },
    sensor3d: null,
    ws: null,
  };

  // --- Toast helper ---
  let toastTimer = null;
  function showToast(msg, isError = false) {
    const el = $("toast");
    el.textContent = msg;
    el.style.borderColor = isError ? "var(--danger)" : "var(--accent)";
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 4200);
  }

  // --- Native <dialog> confirmation helper (Modern Web Guidance) ---
  function confirmModal(title, bodyHtml, codePreview = null, okText = "Confirm", danger = false) {
    return new Promise((resolve) => {
      const dlg = $("confirm-dialog");
      $("confirm-dialog-title").textContent = title;
      $("confirm-dialog-body").innerHTML = bodyHtml;
      const pre = $("confirm-dialog-pre");
      if (codePreview) {
        pre.textContent = codePreview;
        pre.hidden = false;
      } else {
        pre.hidden = true;
      }
      const okBtn = $("confirm-dialog-ok");
      okBtn.textContent = okText;
      okBtn.className = danger ? "btn btn-danger" : "btn btn-primary";

      dlg.returnValue = "";
      const onClose = () => {
        const res = dlg.returnValue === "confirm";
        dlg.returnValue = "";
        dlg.removeEventListener("close", onClose);
        resolve(res);
      };
      dlg.addEventListener("close", onClose);
      dlg.showModal();
    });
  }

  // --- Supervisor Password Guard (Robot Setup & Any Configuration Overwrite) ---
  const ADMIN_PROTECTED_ENDPOINTS = {
    "POST /api/v1/setup/install": "Robot / Workspace Setup & Installation (Tab 1)",
    "POST /api/v1/setup/sync-clock": "Synchronize Robot System Clock (Tab 1)",
    "POST /api/v1/setup/network-profiles/apply": "Overwrite & Apply Network Profile (Tab 1)",
    "POST /api/v1/setup/git-sync/pull": "Pull & Overwrite Workspace from Git (Tab 1)",
    "PUT /api/v1/mechanical": "Overwrite Mechanical Configuration (Tab 3)",
    "POST /api/v1/mechanical/apply": "Overwrite Mechanical Configuration & Apply to Robot (Tab 3)",
    "POST /api/v1/config/generate-ros": "Generate & Overwrite ROS 2 Configuration Files",
    "PUT /api/v1/controller/profile": "Overwrite RC Controller Profile Configuration (Tab 4)",
    "PUT /api/v1/gpio/config": "Overwrite VMX GPIO Pinout Configuration (Tab 5)",
    "POST /api/v1/gpio/apply": "Overwrite VMX GPIO Configuration & Apply to Robot (Tab 5)",
    "PUT /api/v1/sensors": "Overwrite Sensor Extrinsics Configuration (Tab 6)",
  };

  function promptAdminPassword(actionLabel) {
    return new Promise((resolve) => {
      const dlg = $("admin-password-dialog");
      const form = $("admin-pw-form");
      const inp = $("inp-admin-password");
      const errBox = $("admin-pw-error");
      const btnCancel = $("btn-admin-pw-cancel");
      const btnSubmit = $("btn-admin-pw-submit");

      $("admin-pw-action").innerHTML = `<strong>Protected Action:</strong> ${actionLabel}`;
      inp.value = "";
      errBox.textContent = "";
      errBox.hidden = true;
      btnSubmit.disabled = false;

      let settled = false;
      const cleanup = () => {
        form.removeEventListener("submit", onSubmit);
        btnCancel.removeEventListener("click", onCancel);
        dlg.removeEventListener("cancel", onCancel);
        inp.value = "";
      };
      const finish = (pw) => {
        if (settled) return;
        settled = true;
        cleanup();
        if (dlg.open) dlg.close();
        resolve(pw);
      };
      const onCancel = (e) => {
        if (e && e.type === "cancel") e.preventDefault();
        finish(null);
      };
      const onSubmit = async (e) => {
        e.preventDefault();
        const candidate = inp.value;
        if (!candidate) {
          errBox.textContent = "Please enter the supervisor password.";
          errBox.hidden = false;
          inp.focus();
          return;
        }
        btnSubmit.disabled = true;
        try {
          const vRes = await fetch("/api/v1/security/verify-admin", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-RDMS-Admin-Password": candidate },
          });
          const vData = await vRes.json().catch(() => ({ ok: false, valid: false }));
          if (vRes.ok && vData.valid) {
            finish(candidate);
            return;
          }
          errBox.textContent = "Incorrect password. Setup / configuration overwrite blocked.";
          errBox.hidden = false;
          inp.value = "";
          inp.focus();
        } catch (_err) {
          errBox.textContent = "Could not verify password with dashboard backend.";
          errBox.hidden = false;
        } finally {
          btnSubmit.disabled = false;
        }
      };

      form.addEventListener("submit", onSubmit);
      btnCancel.addEventListener("click", onCancel);
      dlg.addEventListener("cancel", onCancel);
      dlg.showModal();
      setTimeout(() => inp.focus(), 30);
    });
  }

  // --- Fetch JSON wrapper ---
  async function api(url, opts = {}) {
    const method = String(opts.method || "GET").toUpperCase();
    const cleanPath = String(url).split("?")[0];
    const routeKey = `${method} ${cleanPath}`;
    const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };

    // Proactively request supervisor password for robot setup & configuration overwrites
    if (ADMIN_PROTECTED_ENDPOINTS[routeKey] && !headers["X-RDMS-Admin-Password"]) {
      const pw = await promptAdminPassword(opts.adminActionLabel || ADMIN_PROTECTED_ENDPOINTS[routeKey]);
      if (!pw) {
        return { ok: false, status: 403, cancelled: true, data: { ok: false, error: "Action cancelled (supervisor password required)." } };
      }
      headers["X-RDMS-Admin-Password"] = pw;
    }

    let res = await fetch(url, { ...opts, headers });
    let data = await res.json().catch(() => ({ ok: false, error: `HTTP ${res.status}` }));

    // Fallback: handle dynamic server-side 403 password challenges (e.g., overwriting an existing map)
    if (
      res.status === 403 &&
      (data?.detail?.code === "ADMIN_PASSWORD_REQUIRED" || data?.detail?.code === "ADMIN_PASSWORD_INVALID")
    ) {
      const pw = await promptAdminPassword(opts.adminActionLabel || `Overwrite / Protected Action (${cleanPath})`);
      if (!pw) {
        return { ok: false, status: 403, cancelled: true, data: { ok: false, error: "Action cancelled (supervisor password required)." } };
      }
      headers["X-RDMS-Admin-Password"] = pw;
      res = await fetch(url, { ...opts, headers });
      data = await res.json().catch(() => ({ ok: false, error: `HTTP ${res.status}` }));
    }

    if (!res.ok && !data.error) {
      data.error = (data.detail && data.detail.error) ? data.detail.error : (data.detail ? JSON.stringify(data.detail) : `HTTP ${res.status}`);
    }
    return { ok: res.ok, status: res.status, data };
  }

  // --- Theme Toggle (Dark Industrial / Light Professional) ---
  function applyTheme(theme) {
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.content = theme;
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("rdms-theme", theme); } catch (_) {}
    $("btn-theme-toggle").textContent = theme === "light" ? "Theme: Light" : "Theme: Dark";
    api("/api/v1/preferences/theme", { method: "POST", body: JSON.stringify({ theme }) }).catch(() => {});
  }

  $("btn-theme-toggle").addEventListener("click", () => {
    const cur = document.documentElement.dataset.theme === "light" ? "light" : "dark";
    applyTheme(cur === "light" ? "dark" : "light");
  });
  applyTheme(document.documentElement.dataset.theme || "dark");

  // --- Tab Navigation ---
  const tabButtons = Array.from(document.querySelectorAll('[role="tab"]'));
  function selectTab(tabName) {
    state.activeTab = tabName;
    for (const btn of tabButtons) {
      const active = btn.dataset.tab === tabName;
      btn.setAttribute("aria-selected", String(active));
      const panel = $(`panel-${btn.dataset.tab}`);
      if (panel) panel.hidden = !active;
    }
    if (tabName !== "sensors") attachSensorStreams(false);
    // Refresh tab-specific data on open
    if (tabName === "robots" && window.RoboSkillsRobots) window.RoboSkillsRobots.ensureLoaded();
    if (tabName === "build" && window.RoboSkillsBuild) window.RoboSkillsBuild.ensureLoaded();
    if (tabName === "setup") loadSetupTab();
    if (tabName === "status") loadRobotStatus();
    if (tabName === "motor") loadMechanicalConfig();
    if (tabName === "controller") loadControllerState();
    if (tabName === "gpio") loadGpioConfig();
    if (tabName === "sensors") loadSensorsTab();
    if (tabName === "slam") loadSlamTab();
    if (tabName === "vslam") loadVslamTab();
    if (tabName === "diagnostics") loadDiagnosticsTab();
  }
  tabButtons.forEach((btn) => btn.addEventListener("click", () => selectTab(btn.dataset.tab)));

  // --- Persistent Safety Bar Update ---
  function updateSafetyBar(health) {
    if (!health) return;
    $("hdr-version").textContent = `v${health.version || "0.2.0"} • 9 Modular AMR Robots • Kit 70211 • Build • Setup • Configure • Control`;
    if ($("pill-active-robot") && health.active_robot_name) {
      $("pill-active-robot").innerHTML = `<span class="dot"></span>${health.active_robot_name}`;
    }

    const pRob = $("pill-robot");
    pRob.className = `pill ${health.robot_connected ? "ok" : "warn"}`;
    pRob.innerHTML = `<span class="dot"></span>Robot: ${health.robot_connected ? health.robot_host : "Disconnected"}`;

    const pProf = $("pill-profile");
    pProf.innerHTML = `<span class="dot"></span>Profile: ${health.active_network_profile}`;
    if ($("badge-active-profile")) $("badge-active-profile").textContent = health.active_network_profile;

    const pMot = $("pill-motion");
    pMot.className = `pill ${health.motion_state === "LOCKED_ESTOP" ? "danger" : (health.motion_state === "MOVING" ? "warn" : "ok")}`;
    pMot.innerHTML = `<span class="dot"></span>Motion: ${health.motion_state}`;

    const pEs = $("pill-estop");
    const estopActive = Boolean(health.estop_latched);
    pEs.className = `pill ${estopActive ? "danger" : "ok"}`;
    pEs.innerHTML = `<span class="dot"></span>E-Stop (Ch 8 Signal): ${estopActive ? "ENGAGED" : "CLEAR"}`;
    $("btn-estop-reset").hidden = !estopActive;

    const pRos = $("pill-ros2");
    pRos.className = `pill ${health.ros2_running ? "ok" : "warn"}`;
    pRos.innerHTML = `<span class="dot"></span>ROS 2: ${health.ros2_running ? "Active" : "Standby/Offline"}`;

    const errCnt = health.active_errors_count || 0;
    const pErr = $("pill-errors");
    pErr.className = `pill ${errCnt > 0 ? "danger" : "ok"}`;
    pErr.innerHTML = `<span class="dot"></span>Errors: ${errCnt}`;

    const banner = $("status-error-banner");
    if (banner) {
      if (errCnt > 0 && health.active_errors?.length) {
        const last = health.active_errors[health.active_errors.length - 1];
        banner.textContent = `[${last.timestamp}] Component '${last.component}': ${last.message}`;
        banner.hidden = false;
      } else {
        banner.hidden = true;
      }
    }
  }

  $("btn-estop-engage").addEventListener("click", async () => {
    const { data } = await api("/api/v1/estop/engage", { method: "POST" });
    showToast(data.safety_notice || "Software-Interlocked E-Stop Engaged!", true);
    refreshHealth();
  });

  $("btn-estop-reset").addEventListener("click", async () => {
    const ok = await confirmModal(
      "Reset Software-Interlocked E-Stop?",
      "Confirm the robot surroundings are clear and physical Ch 8 E-Stop button is released before clearing the interlock latch.",
      null,
      "Reset Latch",
      false
    );
    if (!ok) return;
    const { data } = await api("/api/v1/estop/reset", { method: "POST" });
    if (data.ok) showToast("E-Stop latch cleared.");
    else showToast(data.error || "Failed to clear E-Stop", true);
    refreshHealth();
  });

  async function refreshHealth() {
    const { data } = await api("/api/v1/health");
    if (data?.ok) updateSafetyBar(data);
  }

  // ==================== TAB 1: SETUP ====================
  async function loadSetupTab() {
    const { data } = await api("/api/v1/setup/laptop");
    if (!data) return;
    $("lap-os").textContent = `${data.os || "?"} (${data.architecture || "?"})`;
    $("lap-ros").textContent = `${(data.ros2_distros || []).join(", ") || "None"} • ${data.rmw_implementation}`;
    $("lap-net").textContent = `Wi-Fi: ${data.wifi_status} | Eth: ${data.ethernet_status}`;
    $("lap-disk").textContent = `${data.disk_free_gb} / ${data.disk_total_gb} GB free • input grp: ${data.in_input_group ? "YES" : "NO (warn)"}`;
    $("keyring-hint").textContent = `OS Keyring: ${data.os_keyring_available ? "Active" : "Memory-only"} | SSH Keys: ${(data.ssh_keys_found || []).length}`;

    const tbody = $("lap-ifaces-body");
    tbody.innerHTML = (data.interfaces || [])
      .map((i) => `<tr><td><code>${i.name}</code></td><td>${i.state}</td><td>${(i.ipv4 || []).join(", ") || "—"}</td></tr>`)
      .join("");

    const netRes = await api("/api/v1/setup/network-profiles");
    if (netRes.ok && netRes.data?.active_profile) {
      $("sel-net-profile").value = netRes.data.active_profile;
    }
    const instRes = await api("/api/v1/setup/install-status");
    if (instRes.ok && instRes.data?.current_job) renderInstallJob(instRes.data.current_job);
  }

  $("btn-refresh-laptop").addEventListener("click", loadSetupTab);

  $("btn-test-ssh").addEventListener("click", async () => {
    const payload = {
      host: $("inp-robot-ip").value.trim(),
      username: $("inp-robot-user").value.trim() || "vmx",
      password: $("inp-robot-pass").value || null,
      save_in_keyring: $("chk-save-keyring").checked,
    };
    $("badge-ssh-state").textContent = "Testing...";
    const { data } = await api("/api/v1/setup/connect", { method: "POST", body: JSON.stringify(payload) });
    $("inp-robot-pass").value = ""; // Never keep password sitting in DOM
    if (data.connected) {
      $("badge-ssh-state").className = "badge ok";
      $("badge-ssh-state").textContent = `Connected (${data.hostname || payload.host})`;
      showToast(`SSH connected to ${data.hostname} (${data.architecture})${data.clock_drift_warning ? " — Clock drift detected!" : ""}`);
      loadRobotInspection();
    } else {
      $("badge-ssh-state").className = "badge danger";
      $("badge-ssh-state").textContent = "Failed";
      showToast(data.error || "SSH connection failed", true);
    }
    refreshHealth();
  });

  $("btn-forget-creds").addEventListener("click", async () => {
    await api("/api/v1/setup/forget-credentials", { method: "POST" });
    showToast("Saved SSH credentials cleared from OS keyring and memory.");
  });

  $("btn-auto-discover").addEventListener("click", async () => {
    $("discover-results").textContent = "Discovering robots via mDNS, ARP, and configured subnets (no motors started)...";
    const { data } = await api("/api/v1/setup/discover", { method: "POST", body: JSON.stringify({ scan_subnet: false, verify_identity: true }) });
    const list = data.candidates || [];
    if (!list.length) {
      $("discover-results").textContent = "No Studica robot discovered on configured subnets.";
      return;
    }
    $("discover-results").innerHTML = list
      .map((c) => `<div style="margin-top:4px;">Found <strong>${c.ip}</strong> (${c.source}) — ${c.hostname || "unknown"} ${c.verified_studica_robot ? '<span class="badge ok">Verified Studica VMX</span>' : '<span class="badge warn">SSH Open</span>'} <button type="button" class="btn" style="padding:2px 8px" data-use-ip="${c.ip}">Use IP</button></div>`)
      .join("");
    $("discover-results").querySelectorAll("[data-use-ip]").forEach((b) => {
      b.addEventListener("click", () => {
        $("inp-robot-ip").value = b.dataset.useIp;
        showToast(`Selected robot IP ${b.dataset.useIp}`);
      });
    });
  });

  async function loadRobotInspection() {
    const { data } = await api("/api/v1/setup/inspect-robot");
    if (!data?.ok) {
      showToast(data?.error || "Robot inspection failed (connect SSH first).", true);
      return;
    }
    $("rob-model").textContent = data.hardware_model || data.hostname || "Unknown";
    $("rob-os").textContent = `${data.os} • ${data.architecture} • Py ${data.python_version}`;
    $("rob-hal").textContent = `VMX HAL: ${data.vmx_hal_present ? "OK" : "MISSING"} | Studica WS: ${data.studica_ws_present ? "OK" : "MISSING"}`;
    const driftH = data.clock_drift_sec != null ? `${(data.clock_drift_sec / 3600).toFixed(1)}h drift` : "OK";
    $("rob-disk").textContent = `${data.disk_free_gb}/${data.disk_total_gb} GB free • ${driftH}`;
    $("rob-usb-list").innerHTML = `<strong>USB Devices:</strong><br>` + (data.usb_devices || []).map((u) => `<code>${u}</code>`).join("<br>");
    refreshHealth();
  }
  $("btn-inspect-robot").addEventListener("click", loadRobotInspection);

  $("btn-sync-clock").addEventListener("click", async () => {
    const ok = await confirmModal(
      "Synchronize Robot System Clock?",
      "This sets the robot's UTC clock from the student laptop so ROS 2 TF2 transforms and SLAM timestamps align cleanly.",
      "sudo date -u -s '@<laptop_utc_epoch>'",
      "Sync Clock"
    );
    if (!ok) return;
    const { data } = await api("/api/v1/setup/sync-clock", { method: "POST", body: JSON.stringify({ confirm: true }) });
    if (data.ok) { showToast("Robot UTC clock synchronized."); loadRobotInspection(); }
    else showToast(data.error || "Clock sync failed", true);
  });

  $("btn-preview-profile").addEventListener("click", async () => {
    const profile_name = $("sel-net-profile").value;
    const { data } = await api("/api/v1/setup/network-profiles/preview", {
      method: "POST",
      body: JSON.stringify({ profile_name, confirm: false }),
    });
    if (!data.ok) return showToast(data.error || "Preview failed", true);
    const previewText = `--- Laptop cyclonedds.xml ---\n${data.proposed_laptop_cyclonedds_xml}\n--- Robot cyclonedds.xml ---\n${data.proposed_robot_cyclonedds_xml}`;
    const ok = await confirmModal(
      `Switch Network Profile to '${profile_name}'?`,
      "Review the proposed CycloneDDS interface XML changes before applying:",
      previewText,
      "Apply Profile"
    );
    if (!ok) return;
    const res = await api("/api/v1/setup/network-profiles/apply", {
      method: "POST",
      body: JSON.stringify({ profile_name, confirm: true }),
    });
    if (res.data.applied) {
      $("inp-robot-ip").value = data.profile.robot.default_ip;
      showToast(`Switched to ${profile_name}. ${res.data.robot_note}`);
      refreshHealth();
    } else showToast(res.data.error || "Profile switch failed", true);
  });

  $("btn-ping-robot").addEventListener("click", async () => {
    const ip = $("inp-robot-ip").value.trim();
    const { data } = await api(`/api/v1/setup/ping/${encodeURIComponent(ip)}`);
    showToast(data.reachable ? `Ping OK: ${ip}` : `Ping FAILED: ${ip}`, !data.reachable);
  });

  $("btn-git-status").addEventListener("click", async () => {
    const { data } = await api("/api/v1/setup/git-sync");
    $("git-sync-info").textContent = data.ok
      ? `Branch: ${data.branch} @ ${data.head} | State: ${data.state} | Ahead: ${data.ahead}, Behind: ${data.behind} | Dirty files: ${(data.dirty_files || []).length}`
      : `Git status: ${data.state}`;
  });

  $("btn-git-pull").addEventListener("click", async () => {
    const { data } = await api("/api/v1/setup/git-sync/pull", { method: "POST" });
    $("git-sync-info").textContent = data.message || JSON.stringify(data);
    showToast(data.message || "Git sync complete", !data.synced);
  });

  function renderInstallJob(job) {
    if (!job) return;
    $("install-task-label").textContent = `${job.status.toUpperCase()} — ${job.current_task} (${job.progress_percent}%)`;
    $("install-progress-fill").style.width = `${job.progress_percent}%`;
    const con = $("install-console");
    con.innerHTML = (job.logs || [])
      .map((l) => `<div class="log-line-${l.level}">[${l.target}] ${l.message}</div>`)
      .join("");
    con.scrollTop = con.scrollHeight;
  }

  $("btn-run-install").addEventListener("click", async () => {
    const mode = $("sel-install-mode").value;
    const target = $("sel-install-target").value;
    const workspace_action = $("sel-ws-action").value;
    let confirm_clean = false;
    if (workspace_action === "clean") {
      confirm_clean = await confirmModal(
        "Confirm Option A — Clean Installation",
        "This will back up your existing <code>~/RDMS_Workspace</code> to <code>~/RDMS_Backups</code>, then delete and reinstall it cleanly. Official Studica workspaces are NEVER touched.",
        `Mode: ${mode}\nTarget: ${target}\nAction: CLEAN (backup first)`,
        "Backup & Clean Install",
        true
      );
      if (!confirm_clean) return;
    }
    const { data } = await api("/api/v1/setup/install", {
      method: "POST",
      body: JSON.stringify({ mode, target, workspace_action, confirm_clean, skip_apt: true }),
    });
    if (data.ok) {
      showToast(`Started ${mode} deployment (${target}). Streaming live logs...`);
      renderInstallJob(data.job);
    } else showToast(data.error || "Failed to start installation", true);
  });

  // --- Robot Clean & Fresh Installation Wizard Modal (Tab 1) ---
  const wizDlg = $("robot-fresh-dialog");
  $("btn-open-robot-wizard").addEventListener("click", () => {
    $("wiz-robot-ip").value = $("inp-robot-ip").value.trim() || "172.22.11.2";
    $("wiz-robot-user").value = $("inp-robot-user").value.trim() || "vmx";
    $("wiz-chk-confirm").checked = false;
    $("wiz-robot-status").innerHTML =
      `Target: <code>${$("wiz-robot-user").value}@${$("wiz-robot-ip").value}:/home/${$("wiz-robot-user").value}/RDMS_Workspace</code><br>` +
      `Official <code>/usr/local/lib/vmxpi</code> and <code>~/studica_ws</code> remain untouched.`;
    wizDlg.showModal();
  });
  $("wiz-btn-cancel").addEventListener("click", () => wizDlg.close("cancel"));
  $("wiz-btn-start").addEventListener("click", async () => {
    const action = $("wiz-action").value;
    const mode = $("wiz-mode").value;
    const confirmed = $("wiz-chk-confirm").checked;
    if (action === "clean" && !confirmed) {
      showToast("Please check the confirmation box before clearing and reinstalling the robot workspace.", true);
      return;
    }
    const host = $("wiz-robot-ip").value.trim();
    const username = $("wiz-robot-user").value.trim() || "vmx";
    const adminPw = await promptAdminPassword(`Robot ${action.toUpperCase()} Setup (${mode}) on ${username}@${host}`);
    if (!adminPw) {
      showToast("Robot setup cancelled (supervisor password required).", true);
      return;
    }
    const authHeaders = { "X-RDMS-Admin-Password": adminPw };
    $("inp-robot-ip").value = host;
    $("inp-robot-user").value = username;
    wizDlg.close("start");

    // 1. Verify SSH connection first
    const conn = await api("/api/v1/setup/connect", { method: "POST", body: JSON.stringify({ host, username }) });
    if (!conn.data?.connected) {
      showToast(`Robot SSH failed (${host}): ${conn.data?.error || "unreachable"}`, true);
      return;
    }
    // 2. Optional clock sync
    if ($("wiz-chk-clock").checked) {
      await api("/api/v1/setup/sync-clock", {
        method: "POST",
        headers: authHeaders,
        body: JSON.stringify({ confirm: true }),
      });
    }
    // 3. Launch robot clean/fresh installation job
    const inst = await api("/api/v1/setup/install", {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({ mode, target: "robot", workspace_action: action, confirm_clean: confirmed, skip_apt: true }),
    });
    if (inst.data?.ok) {
      showToast(`Robot ${action.toUpperCase()} installation started (${mode}). Watching live [ROBOT] logs...`);
      renderInstallJob(inst.data.job);
      if ($("wiz-chk-configs").checked) {
        setTimeout(
          () => api("/api/v1/config/generate-ros?push_to_robot=true", { method: "POST", headers: authHeaders }).catch(() => {}),
          8000
        );
      }
    } else {
      showToast(inst.data?.error || "Failed to launch robot installation", true);
    }
  });

  $("btn-verify-install").addEventListener("click", async () => {
    await loadSetupTab();
    await loadRobotInspection();
    showToast("Installation & workspace verification refreshed.");
  });

  $("btn-gen-push-configs").addEventListener("click", async () => {
    const ok = await confirmModal(
      "Generate & Push ROS 2 Configs?",
      "Generates <code>studica_params.yaml</code>, <code>ydlidar_params.yaml</code>, <code>slam_toolbox.yaml</code>, <code>nav2_params.yaml</code>, and <code>robot.urdf</code> from your Mechanical & Sensor YAMLs, and pushes them to the robot if connected.",
      null,
      "Generate & Push"
    );
    if (!ok) return;
    const { data } = await api("/api/v1/config/generate-ros?push_to_robot=true", { method: "POST" });
    if (data.ok) showToast(`ROS 2 configs generated (${data.pushed_to_robot ? "pushed to robot" : "saved locally"}).`);
    else showToast(data.error || "Config generation failed", true);
  });

  // ==================== TAB 2: ROBOT STATUS ====================
  async function loadRobotStatus() {
    const { data } = await api("/api/v1/status/live");
    const m = data.metrics || {};
    const t = data.ros2_telemetry || {};
    $("st-cpu").textContent = m.ssh_reachable ? `${m.cpu_percent_est}% (load ${m.cpu_load_1m})` : "Offline";
    $("st-ram").textContent = m.ssh_reachable ? `${m.ram_used_percent}% / ${m.ram_total_gb} GB` : "Offline";
    $("st-temp").textContent = m.temp_c != null ? `${m.temp_c} °C` : "—";
    $("st-disk").textContent = m.disk_free_gb != null ? `${m.disk_free_gb} / ${m.disk_total_gb} GB` : "—";
    const b = t.battery || {};
    $("st-batt").textContent = b.voltage != null ? `${b.voltage} V (${b.percentage ?? "?"}%)` : "No /battery_state";
    const o = t.odom || {};
    $("st-odom").textContent = o.updated_at ? `${o.x}, ${o.y} m (${o.yaw_deg}°)` : "No /odom";
    const im = t.imu || {};
    $("st-imu").textContent = im.yaw_deg != null ? `${im.yaw_deg}°` : "No /imu";
    const li = t.lidar || {};
    $("st-lidar").textContent = li.min_range != null ? `${li.min_range} m (${li.points_count} pts)` : "No /scan";
  }

  $("btn-st-refresh").addEventListener("click", async () => {
    await loadRobotStatus();
    $("status-output").textContent = "Live status refreshed at " + new Date().toLocaleTimeString();
  });
  $("btn-st-nodes").addEventListener("click", async () => {
    const { data } = await api("/api/v1/diagnostics/ros2");
    $("status-output").textContent = "Running ROS 2 Nodes:\n" + ((data.graph?.nodes || []).join("\n") || "(none detected)");
  });
  $("btn-st-ros").addEventListener("click", async () => {
    const { data } = await api("/api/v1/diagnostics/ros2");
    $("status-output").textContent = JSON.stringify({ packages: data.packages, ros2_running: data.telemetry?.ros2_running }, null, 2);
  });
  $("btn-st-topics").addEventListener("click", async () => {
    const { data } = await api("/api/v1/diagnostics/ros2");
    $("status-output").textContent = "ROS 2 Topics:\n" + ((data.graph?.topics || []).join("\n") || "(none detected)");
  });
  $("btn-st-services").addEventListener("click", async () => {
    const { data } = await api("/api/v1/diagnostics/ros2");
    $("status-output").textContent = "ROS 2 Services:\n" + ((data.graph?.services || []).join("\n") || "(none detected)");
  });
  $("btn-st-logs").addEventListener("click", async () => {
    const { data } = await api("/api/v1/diagnostics/logs?limit=60");
    $("status-output").textContent = (data.logs || []).map((l) => `[${l.timestamp}] [${l.target}] [${l.level}] ${l.message}`).join("\n") || "(no logs yet)";
  });

  // Robot stack control buttons (shared across Tabs 2, 3, 4, 5, 7, 8)
  document.querySelectorAll("[data-robot-ctl]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const action = btn.dataset.robotCtl;
      showToast(`Running robot action '${action}'...`);
      const { data } = await api("/api/v1/robot/control", { method: "POST", body: JSON.stringify({ action }) });
      if (data.ok) {
        showToast(`Robot action '${action}' executed.`);
        setTimeout(() => {
          refreshHealth();
          if (state.activeTab === "gpio") loadGpioConfig();
        }, 2200);
      } else {
        showToast(data.error || data.stderr || `Action '${action}' failed`, true);
      }
      if ($("status-output")) $("status-output").textContent = `[ROBOT] ${action}:\n${data.stdout || data.stderr || data.error}`;
    });
  });

  // Tab 2: Safe Raspberry Pi Reboot & Shutdown controls (require explicit confirmation)
  async function requestRobotPower(action) {
    const isShutdown = action === "shutdown";
    const ok = await confirmModal(
      isShutdown ? "Confirm Safe Shutdown of Raspberry Pi" : "Confirm Safe Reboot of Raspberry Pi",
      isShutdown
        ? "All motors and ROS 2 nodes will be stopped first, then the Studica VMX Raspberry Pi will <strong>power off</strong>. Wait ~15 seconds for the green LED to stop blinking before switching off battery power."
        : "All motors and ROS 2 nodes will be stopped first, then the Studica VMX Raspberry Pi will <strong>reboot</strong>. SSH and ROS 2 will reconnect in ~45 seconds.",
      null,
      isShutdown ? "Stop Motors & Shutdown Pi" : "Stop Motors & Reboot Pi",
      true
    );
    if (!ok) return;
    showToast(`Halting robot and initiating Raspberry Pi ${action}...`);
    const { data } = await api("/api/v1/robot/power", {
      method: "POST",
      body: JSON.stringify({ action, confirm: true }),
    });
    showToast(data.message || data.error || `Power ${action} requested`, !data.ok);
    if ($("status-output")) {
      $("status-output").textContent = `[ROBOT] power/${action}:\n${data.message || data.error || JSON.stringify(data)}`;
    }
    refreshHealth();
  }
  if ($("btn-robot-reboot")) $("btn-robot-reboot").addEventListener("click", () => requestRobotPower("reboot"));
  if ($("btn-robot-shutdown")) $("btn-robot-shutdown").addEventListener("click", () => requestRobotPower("shutdown"));

  // ==================== TAB 3: MOTOR & MECHANICAL ====================
  const unitFactor = () => {
    const u = $("sel-mech-unit").value;
    return u === "mm" ? 1000 : (u === "cm" ? 100 : 1);
  };

  function populateMechanicalForm() {
    const m = state.mechanical;
    if (!m) return;
    const f = unitFactor();
    document.querySelectorAll(".u-lbl").forEach((el) => { el.textContent = $("sel-mech-unit").value; });
    const dt = m.drive_type || "2wd_diff";
    $("sel-drive-type").value = dt;
    const g = (m.drive_geometry || {})[dt] || {};

    const wt = m.drivetrain?.wheel_type || "studica_100mm_traction";
    const wheelPresets = window.RDMSParamHelp?.STUDICA_WHEELS || {};
    if ($("sel-wheel-preset")) {
      $("sel-wheel-preset").value = wheelPresets[wt] ? wt : "custom";
      const presetInfo = wheelPresets[$("sel-wheel-preset").value];
      if ($("wheel-preset-note") && presetInfo) {
        $("wheel-preset-note").textContent = `${presetInfo.name} — ${presetInfo.notes}`;
      }
    }

    $("fld-track").hidden = dt === "3wd_omni";
    $("fld-wheelbase").hidden = dt === "2wd_diff" || dt === "3wd_omni";
    $("fld-omni-r").hidden = dt !== "3wd_omni";

    $("inp-wheel-dia").value = ((m.drivetrain?.wheel_diameter_m || 0.1) * f).toFixed(3).replace(/\.?0+$/, "");
    if ($("inp-wheel-width")) {
      $("inp-wheel-width").value = ((m.drivetrain?.wheel_width_m || 0.03) * f).toFixed(3).replace(/\.?0+$/, "");
    }
    $("inp-track-w").value = ((g.track_width_m || 0.235) * f).toFixed(3).replace(/\.?0+$/, "");
    $("inp-wheelbase").value = ((g.wheelbase_m || 0.24) * f).toFixed(3).replace(/\.?0+$/, "");
    $("inp-omni-r").value = ((g.wheel_radius_from_center_m || 0.16) * f).toFixed(3).replace(/\.?0+$/, "");
    $("inp-chassis-l").value = ((m.chassis?.length_m || 0.36) * f).toFixed(3).replace(/\.?0+$/, "");
    $("inp-chassis-w").value = ((m.chassis?.width_m || 0.28) * f).toFixed(3).replace(/\.?0+$/, "");
    $("inp-chassis-h").value = ((m.chassis?.height_m || 0.24) * f).toFixed(3).replace(/\.?0+$/, "");
    $("inp-gear-ratio").value = m.drivetrain?.internal_gearbox_ratio ?? 60;
    if ($("inp-motor-teeth")) $("inp-motor-teeth").value = m.drivetrain?.motor_gear_teeth ?? 1;
    if ($("inp-wheel-teeth")) $("inp-wheel-teeth").value = m.drivetrain?.wheel_gear_teeth ?? 1;
    if ($("sel-motor-gearbox")) {
      const gbMap = window.RDMSParamHelp?.STUDICA_MOTOR_GEARBOXES || {};
      const gbKey = m.drivetrain?.motor_gearbox_preset || "maverick_60_1_titan";
      $("sel-motor-gearbox").value = gbMap[gbKey] ? gbKey : "custom";
    }
    if ($("sel-ext-gear")) {
      const egMap = window.RDMSParamHelp?.STUDICA_EXTERNAL_GEARS || {};
      const egKey = m.drivetrain?.external_gear_preset || "direct_1_1";
      $("sel-ext-gear").value = egMap[egKey] ? egKey : "custom";
    }
    if ($("gear-preset-note")) {
      const mt = Number(m.drivetrain?.motor_gear_teeth || 1);
      const wt2 = Number(m.drivetrain?.wheel_gear_teeth || 1);
      const extR = wt2 / Math.max(1, mt);
      const intR = Number(m.drivetrain?.internal_gearbox_ratio || 60);
      const totR = intR * extR;
      const effTicks = Number(m.drivetrain?.encoder?.ticks_per_wheel_rev || 460);
      $("gear-preset-note").textContent = `Drivetrain Ratio: ${totR.toFixed(1)}:1 (Internal ${intR}:1 × External ${wt2}T/${mt}T = ${extR.toFixed(2)}×) • Effective Ticks/Wheel Rev: ${Math.round(effTicks)}`;
    }
    $("inp-dist-tick").value = m.drivetrain?.encoder?.dist_per_tick_m ?? 0.0006830601;
    $("inp-chain-l").value = ((m.drivetrain?.chain_length_m || 0) * f).toFixed(3).replace(/\.?0+$/, "");

    renderWheelMappingTable();
    refreshMotorChannelDropdown();
    window.RDMSViz.drawMechanicalTopView($("canvas-mech-2d"), m);
  }

  function formatWheelLabel(key) {
    const map = {
      left: "Left Wheel",
      right: "Right Wheel",
      front_left: "Front-Left Wheel",
      front_right: "Front-Right Wheel",
      rear_left: "Rear-Left Wheel",
      rear_right: "Rear-Right Wheel",
      wheel_0: "Wheel 0 (Back)",
      wheel_1: "Wheel 1 (Front-Right)",
      wheel_2: "Wheel 2 (Front-Left)",
    };
    return map[key] || key.replace(/_/g, " ");
  }

  function renderWheelMappingTable() {
    const tbody = $("wheel-mapping-body");
    if (!tbody || !state.mechanical) return;
    const m = state.mechanical;
    const g = m.drive_geometry?.[m.drive_type] || {};
    const wheels = g.wheels || {};
    tbody.innerHTML = Object.entries(wheels)
      .map(([wkey, wcfg]) => {
        const ch = Number(wcfg.motor_channel ?? 0);
        const invM = Boolean(wcfg.invert_motor);
        const invE = Boolean(wcfg.invert_encoder);
        const invR = Boolean(wcfg.invert_rpm);
        const portOpts = [0, 1, 2, 3]
          .map((p) => `<option value="${p}" ${ch === p ? "selected" : ""}>Titan M${p}</option>`)
          .join("");
        return `<tr data-wheel-key="${wkey}">
          <td><strong>${formatWheelLabel(wkey)}</strong></td>
          <td><select class="mini-select wm-port">${portOpts}</select></td>
          <td>
            <select class="mini-select wm-dir">
              <option value="false" ${!invM ? "selected" : ""}>CW Forward (Normal)</option>
              <option value="true" ${invM ? "selected" : ""}>CCW Forward / Backward (Inverted)</option>
            </select>
          </td>
          <td><input type="checkbox" class="wm-inv-enc" ${invE ? "checked" : ""}></td>
          <td><input type="checkbox" class="wm-inv-rpm" ${invR ? "checked" : ""}></td>
        </tr>`;
      })
      .join("");

    tbody.querySelectorAll("tr[data-wheel-key]").forEach((tr) => {
      const wkey = tr.dataset.wheelKey;
      const syncRow = () => {
        const wcfg = state.mechanical.drive_geometry[state.mechanical.drive_type].wheels[wkey];
        wcfg.motor_channel = Number(tr.querySelector(".wm-port").value);
        wcfg.invert_motor = tr.querySelector(".wm-dir").value === "true";
        wcfg.invert_encoder = tr.querySelector(".wm-inv-enc").checked;
        wcfg.invert_rpm = tr.querySelector(".wm-inv-rpm").checked;
        refreshMotorChannelDropdown();
        renderMotorTable(state.lastMotors || {});
      };
      tr.querySelectorAll("select, input").forEach((el) => el.addEventListener("change", syncRow));
    });
  }

  function getChannelRoleInfo(ch) {
    const m = state.mechanical;
    if (m && m.drive_geometry?.[m.drive_type]?.wheels) {
      for (const [wkey, wcfg] of Object.entries(m.drive_geometry[m.drive_type].wheels)) {
        if (Number(wcfg.motor_channel) === ch) {
          return {
            assigned: true,
            label: formatWheelLabel(wkey),
            dir: wcfg.invert_motor ? "CCW (Inverted)" : "CW (Normal)",
          };
        }
      }
    }
    return { assigned: false, label: "Auxiliary / Unassigned", dir: "CW (Normal)" };
  }

  function refreshMotorChannelDropdown() {
    const sel = $("sel-motor-ch");
    if (!sel) return;
    const prev = sel.value || "0";
    sel.innerHTML = [0, 1, 2, 3]
      .map((ch) => {
        const info = getChannelRoleInfo(ch);
        return `<option value="${ch}">M${ch} — ${info.label} [${info.dir}]</option>`;
      })
      .join("");
    sel.value = prev;
  }

  function syncFormToMechanical() {
    if (!state.mechanical) return;
    const m = state.mechanical;
    const f = unitFactor();
    m.display_unit = $("sel-mech-unit").value;
    m.drive_type = $("sel-drive-type").value;
    const g = m.drive_geometry[m.drive_type];

    const wd = Number($("inp-wheel-dia").value) / f;
    if (wd > 0) {
      m.drivetrain.wheel_diameter_m = wd;
      m.drivetrain.wheel_radius_m = wd / 2;
      m.chassis.base_footprint_z_offset_m = -(wd / 2);
    }
    if ($("inp-wheel-width")) {
      const ww = Number($("inp-wheel-width").value) / f;
      if (ww > 0) m.drivetrain.wheel_width_m = ww;
    }
    if ($("sel-wheel-preset")) {
      m.drivetrain.wheel_type = $("sel-wheel-preset").value;
    }
    m.chassis.length_m = Number($("inp-chassis-l").value) / f;
    m.chassis.width_m = Number($("inp-chassis-w").value) / f;
    m.chassis.height_m = Number($("inp-chassis-h").value) / f;
    m.drivetrain.internal_gearbox_ratio = Number($("inp-gear-ratio").value) || 60;
    if ($("inp-motor-teeth")) m.drivetrain.motor_gear_teeth = Math.max(1, Number($("inp-motor-teeth").value) || 1);
    if ($("inp-wheel-teeth")) m.drivetrain.wheel_gear_teeth = Math.max(1, Number($("inp-wheel-teeth").value) || 1);
    m.drivetrain.external_gear_ratio = Number((m.drivetrain.wheel_gear_teeth / Math.max(1, m.drivetrain.motor_gear_teeth)).toFixed(4));
    if ($("sel-motor-gearbox")) m.drivetrain.motor_gearbox_preset = $("sel-motor-gearbox").value;
    if ($("sel-ext-gear")) m.drivetrain.external_gear_preset = $("sel-ext-gear").value;
    m.drivetrain.encoder.dist_per_tick_m = Number($("inp-dist-tick").value) || 0.0006830601;
    m.drivetrain.chain_length_m = Number($("inp-chain-l").value) / f;

    if (m.drive_type !== "3wd_omni") {
      const tw = Number($("inp-track-w").value) / f;
      g.track_width_m = tw;
      if (m.drive_type === "2wd_diff") {
        g.wheels.left.y_m = tw / 2;
        g.wheels.right.y_m = -tw / 2;
      } else {
        const wb = Number($("inp-wheelbase").value) / f;
        g.wheelbase_m = wb;
        g.wheels.front_left.x_m = wb / 2; g.wheels.front_left.y_m = tw / 2;
        g.wheels.front_right.x_m = wb / 2; g.wheels.front_right.y_m = -tw / 2;
        g.wheels.rear_left.x_m = -wb / 2; g.wheels.rear_left.y_m = tw / 2;
        g.wheels.rear_right.x_m = -wb / 2; g.wheels.rear_right.y_m = -tw / 2;
      }
    } else {
      g.wheel_radius_from_center_m = Number($("inp-omni-r").value) / f;
    }
    window.RDMSViz.drawMechanicalTopView($("canvas-mech-2d"), m);
  }

  async function loadMechanicalConfig() {
    const { data } = await api("/api/v1/mechanical");
    if (data?.config_type === "mechanical_geometry") {
      state.mechanical = data;
      $("sel-mech-unit").value = data.display_unit || "mm";
      populateMechanicalForm();
    }
    renderMotorTable({});
  }

  $("sel-mech-unit").addEventListener("change", populateMechanicalForm);
  $("sel-drive-type").addEventListener("change", () => {
    if (state.mechanical) state.mechanical.drive_type = $("sel-drive-type").value;
    populateMechanicalForm();
  });

  function recalculateDrivetrainEncoder() {
    if (!state.mechanical) return;
    const d_m = Number(state.mechanical.drivetrain?.wheel_diameter_m || 0.10);
    const gbKey = $("sel-motor-gearbox")?.value || state.mechanical.drivetrain?.motor_gearbox_preset || "maverick_60_1_titan";
    const gbPreset = window.RDMSParamHelp?.STUDICA_MOTOR_GEARBOXES?.[gbKey];
    const motorTicks = gbPreset?.ticks_per_motor_rev || Number(state.mechanical.drivetrain?.encoder?.motor_ticks_per_rev || 459.9292);
    const mt = Math.max(1, Number(state.mechanical.drivetrain?.motor_gear_teeth || 1));
    const wt = Math.max(1, Number(state.mechanical.drivetrain?.wheel_gear_teeth || 1));
    const extRatio = wt / mt;
    const effTicks = motorTicks * extRatio;
    state.mechanical.drivetrain.external_gear_ratio = Number(extRatio.toFixed(4));
    state.mechanical.drivetrain.encoder.motor_ticks_per_rev = motorTicks;
    state.mechanical.drivetrain.encoder.ticks_per_wheel_rev = Number(effTicks.toFixed(2));
    state.mechanical.drivetrain.encoder.dist_per_tick_m = Number(((Math.PI * d_m) / effTicks).toFixed(10));
  }

  if ($("sel-wheel-preset")) {
    $("sel-wheel-preset").addEventListener("change", () => {
      if (!state.mechanical) return;
      const key = $("sel-wheel-preset").value;
      const preset = window.RDMSParamHelp?.STUDICA_WHEELS?.[key];
      state.mechanical.drivetrain.wheel_type = key;
      if (preset && preset.diameter_mm != null) {
        const d_m = preset.diameter_mm / 1000.0;
        const w_m = preset.width_mm / 1000.0;
        state.mechanical.drivetrain.wheel_diameter_m = d_m;
        state.mechanical.drivetrain.wheel_radius_m = d_m / 2.0;
        state.mechanical.drivetrain.wheel_width_m = w_m;
        state.mechanical.chassis.base_footprint_z_offset_m = -(d_m / 2.0);
        recalculateDrivetrainEncoder();
        populateMechanicalForm();
        showToast(`Applied ${preset.name}: D=${preset.diameter_mm}mm, W=${preset.width_mm}mm, dist/tick=${state.mechanical.drivetrain.encoder.dist_per_tick_m} m`);
      } else {
        populateMechanicalForm();
      }
    });
  }

  if ($("sel-motor-gearbox")) {
    $("sel-motor-gearbox").addEventListener("change", () => {
      if (!state.mechanical) return;
      const key = $("sel-motor-gearbox").value;
      const preset = window.RDMSParamHelp?.STUDICA_MOTOR_GEARBOXES?.[key];
      state.mechanical.drivetrain.motor_gearbox_preset = key;
      if (preset && preset.ratio != null) {
        state.mechanical.drivetrain.internal_gearbox_ratio = preset.ratio;
        recalculateDrivetrainEncoder();
        populateMechanicalForm();
        showToast(`Applied ${preset.name} (${preset.ratio}:1) -> dist/tick = ${state.mechanical.drivetrain.encoder.dist_per_tick_m} m`);
      } else {
        populateMechanicalForm();
      }
    });
  }

  if ($("sel-ext-gear")) {
    $("sel-ext-gear").addEventListener("change", () => {
      if (!state.mechanical) return;
      const key = $("sel-ext-gear").value;
      const preset = window.RDMSParamHelp?.STUDICA_EXTERNAL_GEARS?.[key];
      state.mechanical.drivetrain.external_gear_preset = key;
      if (preset && preset.motor_t != null) {
        state.mechanical.drivetrain.motor_gear_teeth = preset.motor_t;
        state.mechanical.drivetrain.wheel_gear_teeth = preset.wheel_t;
        recalculateDrivetrainEncoder();
        populateMechanicalForm();
        showToast(`Applied ${preset.name} -> dist/tick = ${state.mechanical.drivetrain.encoder.dist_per_tick_m} m`);
      } else {
        populateMechanicalForm();
      }
    });
  }

  ["inp-wheel-dia","inp-wheel-width","inp-track-w","inp-wheelbase","inp-omni-r","inp-chassis-l","inp-chassis-w","inp-chassis-h","inp-gear-ratio","inp-motor-teeth","inp-wheel-teeth","inp-dist-tick","inp-chain-l"].forEach((id) => {
    if ($(id)) {
      $(id).addEventListener("input", () => {
        if ((id === "inp-wheel-dia" || id === "inp-wheel-width") && $("sel-wheel-preset")) {
          $("sel-wheel-preset").value = "custom";
        }
        if (id === "inp-gear-ratio" && $("sel-motor-gearbox")) {
          $("sel-motor-gearbox").value = "custom";
        }
        if ((id === "inp-motor-teeth" || id === "inp-wheel-teeth") && $("sel-ext-gear")) {
          $("sel-ext-gear").value = "custom";
          syncFormToMechanical();
          recalculateDrivetrainEncoder();
          $("inp-dist-tick").value = state.mechanical.drivetrain.encoder.dist_per_tick_m;
          return;
        }
        syncFormToMechanical();
      });
    }
  });

  document.querySelectorAll("[data-help]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      window.RDMSParamHelp?.openHelpModal(btn.dataset.help);
    });
  });

  $("btn-save-mech").addEventListener("click", async () => {
    syncFormToMechanical();
    const { ok, data } = await api("/api/v1/mechanical", { method: "PUT", body: JSON.stringify(state.mechanical) });
    if (ok) showToast(`Mechanical configuration validated & saved to ${data.saved_to}`);
    else showToast(data.error || JSON.stringify(data.detail || "Validation failed"), true);
  });

  $("btn-apply-mech").addEventListener("click", async () => {
    syncFormToMechanical();
    showToast("Saving mechanical & motor ports, pushing to robot & restarting core...");
    const { ok, data } = await api("/api/v1/mechanical/apply", { method: "POST", body: JSON.stringify(state.mechanical) });
    if (ok && data.core_restarted) {
      showToast("Saved, pushed to robot & restarted studica_control + drive bridge!");
    } else if (ok) {
      showToast(`Saved locally. Robot restart note: ${data.detail || "Connect robot in Tab 1"}`, true);
    } else {
      showToast(data.error || JSON.stringify(data.detail || "Apply failed"), true);
    }
  });

  $("btn-motor-reset-enc").addEventListener("click", async () => {
    const { data } = await api("/api/v1/motors/reset-encoders", { method: "POST" });
    showToast(data.message || data.error || "Reset sent", !data.ok);
  });

  $("rng-motor-speed").addEventListener("input", () => {
    $("lbl-motor-speed").textContent = Number($("rng-motor-speed").value).toFixed(2);
  });

  async function runMotorTest(sign) {
    const ch = Number($("sel-motor-ch").value);
    const speed = Number($("rng-motor-speed").value) * sign;
    const dur = Number($("inp-motor-dur").value);
    const ok = await confirmModal(
      `Confirm Bench Motor Test (Titan M${ch})`,
      `Are the robot wheels <strong>elevated safely off the ground</strong>? This will command Titan M${ch} at duty <code>${speed.toFixed(2)}</code> for <code>${dur}s</code> then automatically stop.`,
      null,
      "Wheels Elevated — Run Pulse",
      true
    );
    if (!ok) return;
    const { data } = await api("/api/v1/motors/test", {
      method: "POST",
      body: JSON.stringify({ channel: ch, speed, duration_sec: dur, confirm_wheels_elevated: true }),
    });
    if (data.ok) showToast(`Motor M${ch} test pulse sent (${speed.toFixed(2)} for ${dur}s).`);
    else showToast(data.error || "Motor test blocked", true);
  }
  $("btn-motor-fwd").addEventListener("click", () => runMotorTest(1));
  $("btn-motor-rev").addEventListener("click", () => runMotorTest(-1));
  const stopMotors = async () => {
    const { data } = await api("/api/v1/motors/stop", { method: "POST" });
    showToast(data.message || data.error || "Stop sent", !data.ok);
  };
  $("btn-motor-stop").addEventListener("click", stopMotors);
  $("btn-motor-stop-all").addEventListener("click", stopMotors);

  function renderMotorTable(motors) {
    state.lastMotors = motors || {};
    const tbody = $("motor-telemetry-body");
    if (!tbody) return;
    tbody.innerHTML = [0, 1, 2, 3]
      .map((i) => {
        const m = motors[`m_${i}`] || {};
        const info = getChannelRoleInfo(i);
        return `<tr>
          <td><strong>M${i}</strong></td>
          <td>${info.label}</td>
          <td>${info.dir}</td>
          <td>${m.encoder != null ? m.encoder : "—"}</td>
          <td>${m.rpm != null ? m.rpm : "—"}</td>
          <td><span class="badge ${info.assigned ? "ok" : "pending"}">${info.assigned ? "Assigned" : "Aux"}</span></td>
        </tr>`;
      })
      .join("");
  }

  function updateDriverBadges(health) {
    if (!health) return;
    const tBadge = $("badge-titan-status");
    if (tBadge) {
      tBadge.className = `badge ${health.titan_connected ? "ok" : "warn"}`;
      tBadge.textContent = health.titan_connected ? "Titan: Connected (Live)" : "Titan: Stopped — Click Start Core";
    }
    const gBadge = $("badge-gpio-driver");
    if (gBadge) {
      gBadge.className = `badge ${health.titan_connected ? "ok" : "warn"}`;
      gBadge.textContent = health.titan_connected ? "Studica DIO: Live (10 Hz)" : "Studica DIO: Stopped — Click Start Core";
    }
    const kBadge = $("badge-kbd-bridge");
    if (kBadge) {
      kBadge.className = `badge ${health.drive_bridge_connected ? "ok" : "warn"}`;
      kBadge.textContent = health.drive_bridge_connected ? "Drive Bridge: Connected (/cmd_vel)" : "Drive Bridge: Stopped — Click Start Core";
    }
  }

  // ==================== TAB 4: RC CONTROLLER ====================
  async function loadControllerState() {
    const { data } = await api("/api/v1/controller/state");
    state.controller = data;
    renderController(data);
  }

  function renderController(c) {
    if (!c) return;
    const al = $("ctrl-status-alert");
    if (c.connected) {
      al.className = "alert ok";
      al.textContent = `Connected: ${c.device_name} (${c.device_path}) • Teleop: ${c.teleop_enabled ? "ENABLED (Hold Dead-Man)" : "DISABLED (Safe)"}`;
    } else {
      al.className = c.permission_warning ? "alert warn" : "alert info";
      al.textContent = c.permission_warning || c.last_disconnect_event || "No USB/Wireless controller connected. Plug in a controller and click Rescan.";
    }
    const btn = $("btn-toggle-teleop");
    btn.textContent = c.teleop_enabled ? "Disable Teleoperation" : "Enable Teleoperation";
    btn.className = c.teleop_enabled ? "btn btn-danger" : "btn btn-warn";
    $("ctrl-vx").textContent = `${Number(c.last_cmd_vel?.vx || 0).toFixed(2)} m/s`;
    $("ctrl-vy").textContent = `${Number(c.last_cmd_vel?.vy || 0).toFixed(2)} m/s`;
    $("ctrl-wz").textContent = `${Number(c.last_cmd_vel?.wz || 0).toFixed(2)} r/s`;
    window.RDMSViz.renderGamepadSVG($("ctrl-svg-wrap"), c);
    $("ctrl-live-raw").textContent = `Axes: ${JSON.stringify(c.axes || {})}\nButtons: ${JSON.stringify(c.buttons || {})}`;
  }

  $("btn-scan-ctrl").addEventListener("click", async () => {
    const { data } = await api("/api/v1/controller/scan", { method: "POST" });
    renderController(data.state);
    showToast(`Controller scan complete (${(data.devices || []).length} device(s)).`);
  });

  $("btn-toggle-teleop").addEventListener("click", async () => {
    const enable = !state.controller?.teleop_enabled;
    const { data } = await api("/api/v1/controller/teleop", { method: "POST", body: JSON.stringify({ enabled: enable }) });
    if (data.ok) { showToast(`Teleoperation ${enable ? "ENABLED" : "DISABLED"}.`); loadControllerState(); }
    else showToast(data.error || "Cannot toggle teleop", true);
  });

  $("btn-save-ctrl").addEventListener("click", async () => {
    const cfg = state.controller?.config || { schema_version: "1.0", config_type: "controller_profiles", active_profile: "default_usb_gamepad", safety: { require_deadman: true, stop_on_disconnect: true, teleop_enabled_on_connect: false }, profiles: { default_usb_gamepad: { axes: { linear_x: {}, linear_y: { index: -1 }, angular_z: {} }, buttons: {}, speeds: {} } } };
    const p = cfg.profiles[cfg.active_profile];
    p.deadzone = Number($("inp-ctrl-dz").value);
    p.speeds.normal_linear_mps = Number($("inp-ctrl-vnorm").value);
    p.speeds.turbo_linear_mps = Number($("inp-ctrl-vturb").value);
    p.speeds.normal_angular_radps = Number($("inp-ctrl-wnorm").value);
    p.axes.linear_x.index = Number($("inp-ax-x").value);
    p.axes.angular_z.index = Number($("inp-ax-z").value);
    p.buttons.deadman = Number($("inp-btn-dm").value);
    p.buttons.software_estop = Number($("inp-btn-es").value);
    const { data } = await api("/api/v1/controller/profile", { method: "PUT", body: JSON.stringify(cfg) });
    if (data.ok) showToast(`Controller profile saved to ${data.saved_to}`);
  });

  // ---- TAB 4B: KEYBOARD TELEOPERATION CONSOLE ----
  const kbdState = {
    enabled: false,
    pressed: new Set(),
    timer: null,
  };
  const kbdDialog = $("kbd-teleop-dialog");

  function setKbdEnabled(enable) {
    kbdState.enabled = Boolean(enable);
    const btn = $("btn-kbd-enable");
    if (btn) {
      btn.textContent = kbdState.enabled ? "Disable Keyboard Drive (ACTIVE)" : "Enable Keyboard Drive";
      btn.className = kbdState.enabled ? "btn btn-danger" : "btn btn-warn";
    }
    if (!kbdState.enabled) {
      kbdState.pressed.clear();
      updateKbdKeyHighlights();
      sendKbdCmd(0, 0, 0, true);
    }
  }

  function updateKbdKeyHighlights() {
    document.querySelectorAll("#kbd-pad .kbd-key").forEach((el) => {
      el.classList.toggle("active", kbdState.pressed.has(el.dataset.k));
    });
  }

  function computeKbdTwist() {
    const lin = Number($("rng-kbd-lin").value) || 0.25;
    const ang = Number($("rng-kbd-ang").value) || 0.80;
    let vx = 0, vy = 0, wz = 0;
    if (kbdState.pressed.has("w")) vx += lin;
    if (kbdState.pressed.has("s")) vx -= lin;
    if (kbdState.pressed.has("a")) wz += ang;
    if (kbdState.pressed.has("d")) wz -= ang;
    if (kbdState.pressed.has("q")) vy += lin;
    if (kbdState.pressed.has("e")) vy -= lin;
    return { vx, vy, wz };
  }

  async function sendKbdCmd(vx, vy, wz, force = false) {
    $("kbd-vx").textContent = `${vx.toFixed(2)} m/s`;
    $("kbd-vy").textContent = `${vy.toFixed(2)} m/s`;
    $("kbd-wz").textContent = `${wz.toFixed(2)} r/s`;
    if (!kbdState.enabled && !force) return;
    const { data } = await api("/api/v1/drive/cmd_vel", {
      method: "POST",
      body: JSON.stringify({ vx, vy, wz }),
    });
    if (data && data.ok === false && (vx !== 0 || vy !== 0 || wz !== 0)) {
      showToast(data.error || "Keyboard drive blocked", true);
      setKbdEnabled(false);
    }
  }

  function startKbdLoop() {
    if (kbdState.timer) return;
    kbdState.timer = setInterval(() => {
      if (!kbdDialog?.open || !kbdState.enabled) return;
      if (kbdState.pressed.size > 0) {
        const { vx, vy, wz } = computeKbdTwist();
        sendKbdCmd(vx, vy, wz);
      }
    }, 100);
  }

  function stopKbdLoop() {
    if (kbdState.timer) {
      clearInterval(kbdState.timer);
      kbdState.timer = null;
    }
    setKbdEnabled(false);
  }

  function mapEventKey(evKey) {
    const k = String(evKey || "").toLowerCase();
    if (k === "arrowup" || k === "w") return "w";
    if (k === "arrowdown" || k === "s") return "s";
    if (k === "arrowleft" || k === "a") return "a";
    if (k === "arrowright" || k === "d") return "d";
    if (k === "q") return "q";
    if (k === "e") return "e";
    if (k === " ") return "space";
    return null;
  }

  $("rng-kbd-lin").addEventListener("input", () => { $("lbl-kbd-lin").textContent = Number($("rng-kbd-lin").value).toFixed(2); });
  $("rng-kbd-ang").addEventListener("input", () => { $("lbl-kbd-ang").textContent = Number($("rng-kbd-ang").value).toFixed(2); });

  $("btn-open-kbd-teleop").addEventListener("click", () => {
    setKbdEnabled(false);
    kbdDialog.showModal();
    startKbdLoop();
  });

  $("btn-kbd-enable").addEventListener("click", () => {
    setKbdEnabled(!kbdState.enabled);
    showToast(kbdState.enabled ? "Keyboard Drive ENABLED — hold W/A/S/D or Arrows to move, release to stop." : "Keyboard Drive DISABLED.");
  });

  $("btn-kbd-stop").addEventListener("click", () => {
    kbdState.pressed.clear();
    updateKbdKeyHighlights();
    sendKbdCmd(0, 0, 0, true);
  });

  $("btn-kbd-estop").addEventListener("click", async () => {
    setKbdEnabled(false);
    await api("/api/v1/estop/engage", { method: "POST" });
    showToast("Software-Interlocked E-STOP ENGAGED!", true);
    refreshHealth();
  });

  $("btn-kbd-close").addEventListener("click", () => {
    stopKbdLoop();
    kbdDialog.close();
  });
  kbdDialog.addEventListener("close", stopKbdLoop);

  window.addEventListener("keydown", (ev) => {
    if (!kbdDialog?.open) return;
    const mapped = mapEventKey(ev.key);
    if (!mapped) return;
    ev.preventDefault();
    if (mapped === "space") {
      kbdState.pressed.clear();
      updateKbdKeyHighlights();
      sendKbdCmd(0, 0, 0, true);
      return;
    }
    if (!kbdState.enabled) return;
    if (!kbdState.pressed.has(mapped)) {
      kbdState.pressed.add(mapped);
      updateKbdKeyHighlights();
      const { vx, vy, wz } = computeKbdTwist();
      sendKbdCmd(vx, vy, wz);
    }
  });

  window.addEventListener("keyup", (ev) => {
    if (!kbdDialog?.open) return;
    const mapped = mapEventKey(ev.key);
    if (!mapped || mapped === "space") return;
    if (kbdState.pressed.has(mapped)) {
      kbdState.pressed.delete(mapped);
      updateKbdKeyHighlights();
      const { vx, vy, wz } = computeKbdTwist();
      sendKbdCmd(vx, vy, wz, true);
    }
  });

  window.addEventListener("blur", () => {
    if (kbdDialog?.open && kbdState.pressed.size > 0) {
      kbdState.pressed.clear();
      updateKbdKeyHighlights();
      sendKbdCmd(0, 0, 0, true);
    }
  });

  // Mouse / touch hold support on keypad buttons
  document.querySelectorAll("#kbd-pad .kbd-key").forEach((btn) => {
    const k = btn.dataset.k;
    const press = (e) => {
      e.preventDefault();
      if (!kbdState.enabled) { showToast("Click 'Enable Keyboard Drive' first!", true); return; }
      kbdState.pressed.add(k);
      updateKbdKeyHighlights();
      const { vx, vy, wz } = computeKbdTwist();
      sendKbdCmd(vx, vy, wz);
    };
    const release = () => {
      if (!kbdState.pressed.has(k)) return;
      kbdState.pressed.delete(k);
      updateKbdKeyHighlights();
      const { vx, vy, wz } = computeKbdTwist();
      sendKbdCmd(vx, vy, wz, true);
    };
    btn.addEventListener("pointerdown", press);
    btn.addEventListener("pointerup", release);
    btn.addEventListener("pointerleave", release);
    btn.addEventListener("pointercancel", release);
  });

  // ==================== TAB 5: GPIO & ACTUATORS ====================
  function renderGpioTables(cfg, liveDio, dioChannels) {
    state.gpioConfig = cfg;
    const live = liveDio || {};
    const chans = dioChannels || {};

    $("gpio-outputs-body").innerHTML = Object.entries(cfg.digital_outputs || {})
      .map(([k, v]) => {
        const chInfo = chans[k];
        const cur = chInfo ? chInfo.state : live[k];
        const active = Boolean(v.installed && v.enabled && v.vmx_channel != null);
        const stateText = !active
          ? "Disabled / Pending"
          : (cur == null ? "Waiting for Core" : (cur ? "HIGH (ON)" : "LOW (OFF)"));
        const stateCls = !active ? "pending" : (cur == null ? "warn" : (cur ? "ok" : "warn"));
        return `<tr data-dio-sec="digital_outputs" data-dio-key="${k}">
          <td><strong>${k}</strong><div class="muted">${v.bank || (Number(v.vmx_channel) >= 12 ? "HiCurrDIO" : "FlexDIO")}</div></td>
          <td><input type="number" min="0" max="21" class="mini-input dio-ch-inp" value="${v.vmx_channel ?? ""}" placeholder="0-21"></td>
          <td><input type="checkbox" class="dio-en-chk" ${active ? "checked" : ""}></td>
          <td><span class="badge ${stateCls}">${stateText}</span></td>
          <td>
            <div class="btn-row">
              <button type="button" class="btn btn-xs btn-ok" data-dio-act="set" data-dio-name="${k}" data-dio-val="true" ${active ? "" : "disabled"}>ON</button>
              <button type="button" class="btn btn-xs" data-dio-act="set" data-dio-name="${k}" data-dio-val="false" ${active ? "" : "disabled"}>OFF</button>
              <button type="button" class="btn btn-xs btn-primary" data-dio-act="toggle" data-dio-name="${k}" ${active ? "" : "disabled"}>Toggle</button>
              <button type="button" class="btn btn-xs btn-warn" data-dio-act="pulse" data-dio-name="${k}" ${active ? "" : "disabled"}>Pulse 1s</button>
            </div>
          </td>
        </tr>`;
      })
      .join("");

    $("gpio-outputs-body").querySelectorAll("[data-dio-act]").forEach((b) => {
      b.addEventListener("click", async () => {
        const { data: res } = await api("/api/v1/gpio/output", {
          method: "POST",
          body: JSON.stringify({
            name: b.dataset.dioName,
            value: b.dataset.dioVal === "true",
            action: b.dataset.dioAct,
          }),
        });
        showToast(res.ok ? `DIO ${b.dataset.dioName} -> ${b.dataset.dioAct.toUpperCase()} (${res.value ? "HIGH" : "LOW"})` : (res.error || "Failed"), !res.ok);
        setTimeout(loadGpioConfig, 200);
      });
    });

    $("gpio-inputs-body").innerHTML = Object.entries(cfg.digital_inputs || {})
      .map(([k, v]) => {
        const isDirectDio = v.bus !== "I2C" && v.vmx_analog_channel === undefined && v.ping_channel === undefined;
        const active = Boolean(v.installed && v.enabled && v.vmx_channel != null);
        const chInfo = chans[k];
        const raw = chInfo ? chInfo.state : (k === "estop" ? live.estop_signal_normal : (k === "push_button" && live.push_button_pressed != null ? !live.push_button_pressed : null));

        let pinBadge = `<span class="badge pending">Pending HW</span>`;
        let reading = v.status_note || "Pending HW";
        if (active) {
          if (raw === null || raw === undefined) {
            pinBadge = `<span class="badge warn">Waiting for Core</span>`;
            reading = "Start Robot Core to monitor";
          } else {
            const triggered = v.active_low ? !raw : raw;
            pinBadge = `<span class="badge ${raw ? "ok" : "danger"}">${raw ? "HIGH (1)" : "LOW (0)"}</span>`;
            if (k === "estop") reading = raw ? "NORMAL (Released)" : "TRIGGERED (Ch 8 E-STOP!)";
            else if (k === "push_button") reading = triggered ? "PRESSED" : "RELEASED";
            else reading = triggered ? "ACTIVE / TRIGGERED" : "IDLE";
          }
        }
        return `<tr data-dio-sec="digital_inputs" data-dio-key="${k}">
          <td><strong>${k}</strong><div class="muted">${v.active_low ? "Active-Low" : "Active-High"}</div></td>
          <td>${isDirectDio ? `<input type="number" min="0" max="21" class="mini-input dio-ch-inp" value="${v.vmx_channel ?? ""}" placeholder="0-21">` : (v.bus || "Bus/Analog")}</td>
          <td>${isDirectDio ? `<input type="checkbox" class="dio-en-chk" ${active ? "checked" : ""}>` : `<span class="badge pending">Bus</span>`}</td>
          <td>${pinBadge}</td>
          <td>${reading}</td>
        </tr>`;
      })
      .join("");

    // Bind inline channel/enable editors to state.gpioConfig
    ["gpio-outputs-body", "gpio-inputs-body"].forEach((tid) => {
      $(tid).querySelectorAll("tr[data-dio-key]").forEach((tr) => {
        const sec = tr.dataset.dioSec;
        const key = tr.dataset.dioKey;
        const chInp = tr.querySelector(".dio-ch-inp");
        const enChk = tr.querySelector(".dio-en-chk");
        if (chInp) {
          chInp.addEventListener("change", () => {
            const val = chInp.value === "" ? null : Number(chInp.value);
            state.gpioConfig[sec][key].vmx_channel = val;
            if (val != null) state.gpioConfig[sec][key].bank = val >= 12 ? "HiCurrDIO" : "FlexDIO";
          });
        }
        if (enChk) {
          enChk.addEventListener("change", () => {
            state.gpioConfig[sec][key].installed = enChk.checked;
            state.gpioConfig[sec][key].enabled = enChk.checked;
          });
        }
      });
    });

    $("gpio-actuators-body").innerHTML = `
      <tr><td><strong>DC Drive Motors (M0, M1)</strong></td><td>Titan CAN ID 42</td><td><span class="badge ok">Installed (2WD)</span></td></tr>
      <tr><td><strong>Aux DC Motors (M2, M3)</strong></td><td>Titan CAN ID 42</td><td><span class="badge pending">Pending HW</span></td></tr>
      <tr><td><strong>Servos</strong></td><td>VMX PWM (studica_control)</td><td><span class="badge pending">Pending HW</span></td></tr>
      <tr><td><strong>Elevator</strong></td><td>Titan / Limit Switches</td><td><span class="badge pending">Pending HW</span></td></tr>
      <tr><td><strong>Gripper</strong></td><td>VMX Servo</td><td><span class="badge pending">Pending HW</span></td></tr>
      <tr><td><strong>Light Tower</strong></td><td>studica_control LightTower</td><td><span class="badge pending">Pending HW</span></td></tr>`;
  }

  async function loadGpioConfig() {
    const { data } = await api("/api/v1/gpio/config");
    if (!data?.config) return;
    renderGpioTables(data.config, data.live_dio || {}, data.dio_channels || {});
    updateDriverBadges({ titan_connected: data.titan_connected, drive_bridge_connected: data.titan_connected });
  }

  $("btn-gpio-refresh").addEventListener("click", loadGpioConfig);

  $("btn-add-gpio-pin").addEventListener("click", () => {
    if (!state.gpioConfig) return;
    const rawName = ($("inp-new-gpio-name").value || "").trim().toLowerCase().replace(/[^a-z0-9_]/g, "_");
    const ch = Number($("inp-new-gpio-ch").value);
    const kind = $("sel-new-gpio-type").value;
    const actLow = $("chk-new-gpio-actlow").checked;
    if (!rawName) { showToast("Enter a pin name first (e.g. aux_led).", true); return; }
    if (!Number.isInteger(ch) || ch < 0 || ch > 21) { showToast("VMX channel must be an integer 0..21.", true); return; }

    const bank = ch >= 12 ? "HiCurrDIO" : "FlexDIO";
    if (kind === "output") {
      state.gpioConfig.digital_outputs = state.gpioConfig.digital_outputs || {};
      state.gpioConfig.digital_outputs[rawName] = {
        installed: true,
        enabled: true,
        vmx_channel: ch,
        bank,
        active_high: !actLow,
        topic_cmd: `/${rawName}/cmd`,
        topic_state: `/${rawName}/state`,
      };
    } else {
      state.gpioConfig.digital_inputs = state.gpioConfig.digital_inputs || {};
      state.gpioConfig.digital_inputs[rawName] = {
        installed: true,
        enabled: true,
        vmx_channel: ch,
        bank,
        active_low: actLow,
        interrupt_edge: "falling",
        debounce_ms: 50,
        topic_state: `/${rawName}/state`,
      };
    }
    $("inp-new-gpio-name").value = "";
    renderGpioTables(state.gpioConfig, state.lastLiveDio || {}, state.lastDioChannels || {});
    showToast(`Added ${rawName} on VMX Ch ${ch} (${bank}). Click 'Save & Apply GPIO to Robot' to activate.`);
  });

  $("btn-gpio-apply").addEventListener("click", async () => {
    if (!state.gpioConfig) return;
    showToast("Saving GPIO config, pushing to robot & restarting studica_control...");
    const { ok, data } = await api("/api/v1/gpio/apply", {
      method: "POST",
      body: JSON.stringify(state.gpioConfig),
    });
    if (ok && data.core_restarted) {
      showToast("GPIO saved, pushed to robot & studica_control restarted! Monitoring live.");
      setTimeout(loadGpioConfig, 2200);
    } else if (ok) {
      showToast(`GPIO saved locally. Robot note: ${data.detail || "Connect robot in Tab 1"}`, true);
    } else {
      const errMsg = data?.detail?.errors ? data.detail.errors.join("; ") : (data?.error || "GPIO validation failed");
      showToast(errMsg, true);
    }
  });

  // ---- TAB 5B: FULL GPIO HARDWARE TEST SUITE MODAL ----
  const gpioTestDialog = $("gpio-test-dialog");
  const gpioTestState = {
    outputResults: {},   // name -> { status, detail }
    inputPrev: {},       // name -> last bool
    inputChanges: {},    // name -> transition count
    logs: [],
  };

  function gtLog(line) {
    const ts = new Date().toISOString().slice(11, 19);
    gpioTestState.logs.push(`[${ts}] ${line}`);
    gpioTestState.logs = gpioTestState.logs.slice(-80);
    if ($("gt-log")) {
      $("gt-log").textContent = gpioTestState.logs.join("\n");
      $("gt-log").scrollTop = $("gt-log").scrollHeight;
    }
  }

  function renderGpioTestModal(cfg, dioChannels, health) {
    if (!gpioTestDialog?.open || !cfg) return;
    const chans = dioChannels || {};
    const drvBadge = $("badge-gpio-test-drv");
    if (drvBadge && health) {
      drvBadge.className = `badge ${health.titan_connected ? "ok" : "warn"}`;
      drvBadge.textContent = health.titan_connected ? "Studica DIO: Live (10 Hz)" : "Studica DIO: Stopped";
    }

    $("gt-outputs-body").innerHTML = Object.entries(cfg.digital_outputs || {})
      .map(([k, v]) => {
        const active = Boolean(v.installed && v.enabled && v.vmx_channel != null);
        const cur = chans[k]?.state;
        const res = gpioTestState.outputResults[k];
        let resHtml = `<span class="badge ${active ? "warn" : "pending"}">${active ? "Not Tested" : "Pending HW"}</span>`;
        if (res) {
          const cls = res.status === "PASS" ? "ok" : (res.status === "SKIPPED" ? "pending" : "danger");
          resHtml = `<span class="badge ${cls}" title="${res.detail || ""}">${res.status}</span>`;
        }
        return `<tr>
          <td><strong>${k}</strong></td>
          <td>${v.vmx_channel != null ? `Ch ${v.vmx_channel}` : "—"}</td>
          <td><span class="badge ${cur == null ? "warn" : (cur ? "ok" : "warn")}">${cur == null ? "—" : (cur ? "HIGH" : "LOW")}</span></td>
          <td>${resHtml}</td>
        </tr>`;
      })
      .join("");

    $("gt-inputs-body").innerHTML = Object.entries(cfg.digital_inputs || {})
      .map(([k, v]) => {
        const active = Boolean(v.installed && v.enabled && v.vmx_channel != null);
        const cur = chans[k]?.state;
        if (active && cur !== undefined && cur !== null) {
          if (gpioTestState.inputPrev[k] !== undefined && gpioTestState.inputPrev[k] !== cur) {
            gpioTestState.inputChanges[k] = (gpioTestState.inputChanges[k] || 0) + 1;
            gtLog(`INPUT EDGE DETECTED: ${k} (Ch ${v.vmx_channel}) -> ${cur ? "HIGH (1)" : "LOW (0)"} [total transitions: ${gpioTestState.inputChanges[k]}]`);
          }
          gpioTestState.inputPrev[k] = cur;
        }
        const cnt = gpioTestState.inputChanges[k] || 0;
        const stBadge = !active
          ? `<span class="badge pending">Pending HW</span>`
          : (cnt > 0
              ? `<span class="badge ok">VERIFIED (${cnt} edges)</span>`
              : (cur == null ? `<span class="badge warn">No Signal</span>` : `<span class="badge info">Live — Trigger to verify</span>`));
        return `<tr>
          <td><strong>${k}</strong></td>
          <td>${v.vmx_channel != null ? `Ch ${v.vmx_channel}` : (v.bus || "—")}</td>
          <td><span class="badge ${cur == null ? "warn" : (cur ? "ok" : "danger")}">${cur == null ? "—" : (cur ? "HIGH (1)" : "LOW (0)")}</span></td>
          <td>${stBadge}</td>
        </tr>`;
      })
      .join("");
  }

  $("btn-open-gpio-tester").addEventListener("click", async () => {
    gpioTestState.outputResults = {};
    gpioTestState.inputPrev = {};
    gpioTestState.inputChanges = {};
    gpioTestState.logs = ["[GPIO-TEST] Opened Full VMX GPIO Test Suite. Listening for live /state updates..."];
    if ($("gt-log")) $("gt-log").textContent = gpioTestState.logs.join("\n");
    if (!state.gpioConfig) await loadGpioConfig();
    gpioTestDialog.showModal();
    renderGpioTestModal(state.gpioConfig, state.lastDioChannels || {}, state.health);
  });

  $("btn-gt-close").addEventListener("click", () => gpioTestDialog.close());

  $("btn-gt-reset-in").addEventListener("click", () => {
    gpioTestState.inputPrev = {};
    gpioTestState.inputChanges = {};
    gtLog("Input transition counters reset.");
    renderGpioTestModal(state.gpioConfig, state.lastDioChannels || {}, state.health);
  });

  $("btn-gt-run-all").addEventListener("click", async () => {
    gtLog("Starting automated HIGH -> LOW VMX readback verification on all enabled digital outputs...");
    const { data } = await api("/api/v1/gpio/test-all", { method: "POST" });
    (data.outputs || []).forEach((r) => {
      gpioTestState.outputResults[r.name] = r;
      gtLog(`OUTPUT ${r.name} (Ch ${r.vmx_channel ?? "-"}): ${r.status} — ${r.detail}`);
    });
    gtLog(`SUMMARY: ${data.summary || (data.ok ? "ALL PASSED" : "CHECK FAILURES")}`);
    showToast(data.summary || "GPIO test finished", !data.ok);
    await loadGpioConfig();
    renderGpioTestModal(state.gpioConfig, state.lastDioChannels || {}, state.health);
  });

  async function setAllGpioOutputs(val) {
    if (!state.gpioConfig) return;
    const entries = Object.entries(state.gpioConfig.digital_outputs || {}).filter(
      ([, v]) => v.installed && v.enabled && v.vmx_channel != null
    );
    for (const [name] of entries) {
      const { data } = await api("/api/v1/gpio/output", {
        method: "POST",
        body: JSON.stringify({ name, value: val, action: "set" }),
      });
      gtLog(`SET ${name} = ${val ? "HIGH (ON)" : "LOW (OFF)"} -> ${data.ok ? "OK" : (data.error || "ERR")}`);
    }
    setTimeout(loadGpioConfig, 250);
  }
  $("btn-gt-all-on").addEventListener("click", () => setAllGpioOutputs(true));
  $("btn-gt-all-off").addEventListener("click", () => setAllGpioOutputs(false));

  $("btn-gt-export").addEventListener("click", () => {
    const lines = [
      "RDMS Studica WorldSkills — Full VMX GPIO Test Report",
      `Generated: ${new Date().toISOString()}`,
      "",
      "=== OUTPUT RESULTS ===",
      ...Object.entries(gpioTestState.outputResults).map(([k, r]) => `${k} (Ch ${r.vmx_channel ?? "-"}): ${r.status} — ${r.detail}`),
      "",
      "=== INPUT TRANSITIONS DETECTED ===",
      ...Object.entries(gpioTestState.inputChanges).map(([k, c]) => `${k}: ${c} transitions detected`),
      "",
      "=== DIAGNOSTIC LOG ===",
      ...gpioTestState.logs,
    ];
    const blob = new Blob([lines.join("\n") + "\n"], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `rdms_gpio_test_report_${Date.now()}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  });

  // ==================== TAB 6: SENSORS & SENSOR POSITIONING ====================
  function attachSensorStreams(active) {
    const rgbImg = $("img-live-rgb");
    const depImg = $("img-live-depth");
    if (!rgbImg || !depImg) return;
    if (active) {
      if (!rgbImg.src || !rgbImg.src.includes("/api/v1/sensors/stream/rgb.mjpeg")) {
        rgbImg.src = `/api/v1/sensors/stream/rgb.mjpeg?t=${Date.now()}`;
      }
      if (!depImg.src || !depImg.src.includes("/api/v1/sensors/stream/depth.mjpeg")) {
        depImg.src = `/api/v1/sensors/stream/depth.mjpeg?t=${Date.now()}`;
      }
    } else {
      rgbImg.removeAttribute("src");
      depImg.removeAttribute("src");
    }
  }

  function renderLiveSensorMonitor(tel) {
    if (!tel) return;
    const lid = tel.lidar || {};
    const rgb = tel.camera_rgb || {};
    const dep = tel.camera_depth || {};
    const pc = tel.camera_pointcloud || {};
    const imu = tel.imu || {};

    // 1. LiDAR Radar & Sectors
    const bLid = $("badge-live-lidar");
    if (bLid) {
      bLid.className = `badge ${lid.available ? "ok" : "warn"}`;
      bLid.textContent = lid.available ? `LIVE (${lid.hz || 0} Hz)` : "Standby";
    }
    const fmtM = (v) => (v != null ? `${Number(v).toFixed(2)} m` : "—");
    if ($("mon-lid-f")) $("mon-lid-f").textContent = fmtM(lid.sectors?.front);
    if ($("mon-lid-l")) $("mon-lid-l").textContent = fmtM(lid.sectors?.left);
    if ($("mon-lid-r")) $("mon-lid-r").textContent = fmtM(lid.sectors?.right);
    if ($("mon-lid-hz")) $("mon-lid-hz").textContent = lid.available ? `${lid.hz || 0} Hz / ${lid.points_count || 0}` : "—";
    window.RDMSViz.drawLiveLidarRadar($("canvas-live-lidar"), lid);

    // 2. RGB Camera
    const bRgb = $("badge-live-rgb");
    if (bRgb) {
      bRgb.className = `badge ${rgb.available ? "ok" : "warn"}`;
      bRgb.textContent = rgb.available ? `LIVE (${rgb.fps || 0} FPS)` : "Standby";
    }
    if ($("mon-rgb-res")) $("mon-rgb-res").textContent = rgb.width ? `${rgb.width}×${rgb.height}` : "—";
    if ($("mon-rgb-fps")) $("mon-rgb-fps").textContent = rgb.available ? `${rgb.fps || 0} FPS` : "—";
    if ($("mon-rgb-enc")) $("mon-rgb-enc").textContent = rgb.encoding || "—";

    // 3. 3D Depth Camera
    const bDep = $("badge-live-depth");
    if (bDep) {
      bDep.className = `badge ${dep.available ? "ok" : "warn"}`;
      bDep.textContent = dep.available ? `LIVE (${dep.fps || 0} FPS)` : "Standby";
    }
    if ($("mon-dep-center")) $("mon-dep-center").textContent = fmtM(dep.center_m);
    if ($("mon-dep-range")) $("mon-dep-range").textContent = dep.min_m != null ? `${dep.min_m}–${dep.max_m} m` : "—";
    if ($("mon-dep-fps")) $("mon-dep-fps").textContent = dep.available ? `${dep.fps || 0} FPS` : "—";

    // 4. 3D PointCloud & IMU
    const bPc = $("badge-live-pc");
    if (bPc) {
      bPc.className = `badge ${pc.available ? "ok" : "warn"}`;
      bPc.textContent = pc.available ? `LIVE (${pc.fps || 0} Hz)` : "Standby";
    }
    if ($("mon-imu-r")) $("mon-imu-r").textContent = imu.roll_deg != null ? `${imu.roll_deg}°` : "—";
    if ($("mon-imu-p")) $("mon-imu-p").textContent = imu.pitch_deg != null ? `${imu.pitch_deg}°` : "—";
    if ($("mon-imu-y")) $("mon-imu-y").textContent = imu.yaw_deg != null ? `${imu.yaw_deg}°` : "—";
    if ($("mon-pc-pts")) $("mon-pc-pts").textContent = pc.available ? `${(pc.points_count || 0).toLocaleString()}` : "—";

    if (!state.pc3d && $("canvas-live-pointcloud")) {
      state.pc3d = new window.RDMSViz.PointCloud3DViewer($("canvas-live-pointcloud"));
    }
    if (state.pc3d) state.pc3d.setPoints(pc.preview_xyz || []);
  }

  async function loadSensorsTab() {
    if (!state.mechanical) {
      const mRes = await api("/api/v1/mechanical");
      if (mRes.ok) state.mechanical = mRes.data;
    }
    const { data } = await api("/api/v1/sensors");
    state.sensors = data.config;
    const usbStr = (data.detected_usb_devices || []).join(" ").toLowerCase();

    $("sensors-table-body").innerHTML = Object.entries(state.sensors?.sensors || {})
      .map(([k, s]) => {
        const topics = Object.values(s.topics || {}).join(", ");
        let usbOk = s.category === "imu";
        if (s.usb_match?.vendor_id && usbStr.includes(s.usb_match.vendor_id.toLowerCase())) usbOk = true;
        return `<tr>
          <td><strong>${s.name}</strong></td>
          <td><code>${s.driver_package}</code> / ${s.ros_node}</td>
          <td><code>${s.frame_id}</code></td>
          <td><code>${topics}</code></td>
          <td><span class="badge ${usbOk ? "ok" : "warn"}">${usbOk ? "Detected / Ready" : "Configured (Inspect Robot)"}</span></td>
        </tr>`;
      })
      .join("");

    attachSensorStreams(true);
    renderLiveSensorMonitor(data.live_telemetry || {});

    if (!state.sensor3d) state.sensor3d = new window.RDMSViz.Sensor3DViewer($("canvas-sensor-3d"));
    state.sensor3d.mech = state.mechanical;
    state.sensor3d.sensors = state.sensors;
    populateSensorExtrinsics();
  }

  function populateSensorExtrinsics() {
    const key = $("sel-sensor-key").value;
    const s = state.sensors?.sensors?.[key];
    if (!s) return;
    const e = s.extrinsics;
    $("inp-s-x").value = e.x_m;
    $("inp-s-y").value = e.y_m;
    $("inp-s-z").value = e.z_m;
    $("inp-s-r").value = e.roll_deg;
    $("inp-s-p").value = e.pitch_deg;
    $("inp-s-yaw").value = e.yaw_deg;
    if (state.sensor3d) {
      state.sensor3d.selectedKey = key;
      state.sensor3d.render();
    }
  }

  $("sel-sensor-key").addEventListener("change", populateSensorExtrinsics);
  ["inp-s-x","inp-s-y","inp-s-z","inp-s-r","inp-s-p","inp-s-yaw"].forEach((id) => {
    $(id).addEventListener("input", () => {
      const key = $("sel-sensor-key").value;
      const s = state.sensors?.sensors?.[key];
      if (!s) return;
      s.extrinsics.x_m = Number($("inp-s-x").value) || 0;
      s.extrinsics.y_m = Number($("inp-s-y").value) || 0;
      s.extrinsics.z_m = Number($("inp-s-z").value) || 0;
      s.extrinsics.roll_deg = Number($("inp-s-r").value) || 0;
      s.extrinsics.pitch_deg = Number($("inp-s-p").value) || 0;
      s.extrinsics.yaw_deg = Number($("inp-s-yaw").value) || 0;
      if (state.sensor3d) state.sensor3d.render();
    });
  });

  $("btn-save-sensors").addEventListener("click", async () => {
    const { ok, data } = await api("/api/v1/sensors", { method: "PUT", body: JSON.stringify(state.sensors) });
    if (ok) showToast(`Sensor extrinsics saved to ${data.saved_to}`);
    else showToast(data.error || "Validation error", true);
  });
  $("btn-refresh-sensors").addEventListener("click", loadSensorsTab);

  // ==================== TAB 7: SLAM, MAPPING & NAVIGATION ====================
  async function loadSlamTab() {
    const { data } = await api("/api/v1/slam/overview");
    state.slam = data;
    $("slam-readiness").innerHTML = `
      <div>Installed SLAM Packages: <code>${(data.packages?.slam_packages || []).join(", ") || "None (offline mode)"}</code></div>
      <div>LiDAR (/scan): <span class="badge ${data.lidar_available ? "ok" : "warn"}">${data.lidar_available ? "Active" : "Standby"}</span> &nbsp; Odometry (/odom): <span class="badge ${data.odom_available ? "ok" : "warn"}">${data.odom_available ? "Active" : "Standby"}</span></div>
      <div>VSLAM Mutual Exclusion: <span class="badge ${data.vslam_active_conflict ? "danger" : "ok"}">${data.vslam_active_conflict ? "CONFLICT (Stop VSLAM first)" : "Clear"}</span></div>`;
    $("nav-pose-xy").textContent = `${data.odom?.x ?? 0}, ${data.odom?.y ?? 0} m`;
    $("nav-pose-yaw").textContent = `${data.odom?.yaw_deg ?? 0}°`;
    $("saved-maps-body").innerHTML = (data.saved_maps || []).length
      ? data.saved_maps.map((m) => `<tr><td><strong>${m.name}</strong></td><td>${m.size_kb} KB</td><td>${m.modified_utc.slice(0, 16)}</td></tr>`).join("")
      : `<tr><td colspan="3" class="muted">No saved maps in ~/RDMS_Workspace/maps yet.</td></tr>`;
    window.RDMSViz.drawSlamMapCanvas($("canvas-slam-map"), data, state.goal);
  }

  $("canvas-slam-map").addEventListener("click", (e) => {
    const rect = e.target.getBoundingClientRect();
    const px = (e.clientX - rect.left) * (e.target.width / rect.width);
    const py = (e.clientY - rect.top) * (e.target.height / rect.height);
    const gx = Number(((px - e.target.width / 2) / 48).toFixed(2));
    const gy = Number(((e.target.height / 2 - py) / 48).toFixed(2));
    state.goal = { x: gx, y: gy, yaw_deg: Number($("inp-goal-yaw").value) || 0 };
    $("inp-goal-x").value = gx;
    $("inp-goal-y").value = gy;
    window.RDMSViz.drawSlamMapCanvas($("canvas-slam-map"), state.slam, state.goal);
  });

  $("btn-save-map").addEventListener("click", async () => {
    const name = $("inp-map-name").value.trim() || "arena_map";
    const { data } = await api("/api/v1/slam/maps/save", { method: "POST", body: JSON.stringify({ name }) });
    showToast(data.ok ? `Map saved: ${data.map_name}` : (data.error || data.output || "Map saver requires active /map topic"), !data.ok);
    loadSlamTab();
  });

  $("btn-send-goal").addEventListener("click", async () => {
    const x = Number($("inp-goal-x").value), y = Number($("inp-goal-y").value), yaw_deg = Number($("inp-goal-yaw").value);
    const ok = await confirmModal(
      "Confirm Autonomous Navigation Goal",
      `Confirm the arena path is clear before sending the robot to <code>(x=${x}m, y=${y}m, yaw=${yaw_deg}°)</code>.`,
      null,
      "Confirm & Navigate",
      true
    );
    if (!ok) return;
    const { data } = await api("/api/v1/slam/nav/goal", { method: "POST", body: JSON.stringify({ x, y, yaw_deg, confirmed: true }) });
    showToast(data.ok ? `Navigation goal sent (${x}, ${y}).` : (data.error || "Goal rejected"), !data.ok);
  });

  // ==================== TAB 8: VSLAM ====================
  async function loadVslamTab() {
    const { data } = await api("/api/v1/vslam/overview");
    $("vslam-cam-model").textContent = data.camera_model || "Orbbec Gemini E";
    $("vslam-cam-frame").textContent = data.sensor_config?.frame_id || "camera_link";
    $("vslam-rtab-pkgs").textContent = (data.vslam_packages || []).join(", ") || "None on this host";
    $("vslam-tracking").textContent = data.vslam_running ? "RUNNING (Laptop Offload)" : "STOPPED";
    $("badge-vslam-cam").className = `badge ${data.camera_detected ? "ok" : "warn"}`;
    $("badge-vslam-cam").textContent = data.camera_detected ? "Orbbec Gemini E Detected" : "Inspect Robot to Verify USB";
  }

  $("btn-vslam-start").addEventListener("click", async () => {
    const { data } = await api("/api/v1/vslam/start", { method: "POST" });
    showToast(data.message || data.error, !data.ok);
    loadVslamTab();
  });
  $("btn-vslam-stop").addEventListener("click", async () => {
    const { data } = await api("/api/v1/vslam/stop", { method: "POST" });
    showToast(data.message || "Stopped VSLAM");
    loadVslamTab();
  });

  // ==================== TAB 9: DIAGNOSTICS & ROS 2 ====================
  async function loadDiagnosticsTab() {
    const { data } = await api("/api/v1/diagnostics/ros2");
    const g = data.graph || {};
    $("cnt-nodes").textContent = (g.nodes || []).length;
    $("cnt-topics").textContent = (g.topics || []).length;
    $("cnt-services").textContent = (g.services || []).length + (g.actions || []).length;
    $("diag-nodes").textContent = (g.nodes || []).join("\n") || "(no active ROS 2 nodes)";
    $("diag-topics").textContent = (g.topics || []).join("\n") || "(no active ROS 2 topics)";
    $("diag-services").textContent = `--- Services ---\n${(g.services || []).join("\n") || "(none)"}\n\n--- Actions ---\n${(g.actions || []).join("\n") || "(none)"}`;

    const logRes = await api("/api/v1/diagnostics/logs?limit=120");
    $("diag-logs").textContent = (logRes.data.logs || [])
      .map((l) => `[${l.timestamp}] [${l.target}] [${l.level}] [${l.component}] ${l.message}`)
      .join("\n") || "(no audit logs yet)";
  }
  $("btn-diag-refresh").addEventListener("click", loadDiagnosticsTab);
  $("btn-diag-logs").addEventListener("click", loadDiagnosticsTab);

  // ==================== WEBSOCKET LIVE STREAM ====================
  function connectWebSocket() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/stream`);
    state.ws = ws;
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === "heartbeat") {
          updateSafetyBar(msg.health);
          updateDriverBadges(msg.health);
          if (msg.telemetry?.motors && state.activeTab === "motor") renderMotorTable(msg.telemetry.motors);
          if (msg.telemetry?.dio && state.gpioConfig) {
            state.lastLiveDio = msg.telemetry.dio;
            state.lastDioChannels = msg.telemetry.dio_channels || {};
            if (state.activeTab === "gpio") {
              const focused = document.activeElement?.closest("#panel-gpio input");
              if (!focused) renderGpioTables(state.gpioConfig, state.lastLiveDio, state.lastDioChannels);
            }
            if (gpioTestDialog?.open) {
              renderGpioTestModal(state.gpioConfig, state.lastDioChannels, msg.health);
            }
          }
          if (msg.gamepad && state.activeTab === "controller") renderController({ ...state.controller, ...msg.gamepad });
          if (msg.install?.current_job && state.activeTab === "setup") renderInstallJob(msg.install.current_job);
          if (msg.telemetry && state.activeTab === "sensors") {
            renderLiveSensorMonitor(msg.telemetry);
          }
          if (msg.telemetry && state.activeTab === "slam") {
            state.slam = { ...state.slam, odom: msg.telemetry.odom, lidar: msg.telemetry.lidar, map: msg.telemetry.map };
            window.RDMSViz.drawSlamMapCanvas($("canvas-slam-map"), state.slam, state.goal);
          }
          window.dispatchEvent(new CustomEvent("rdms:heartbeat", { detail: msg }));
        } else if (msg.type === "install_log") {
          const con = $("install-console");
          if (con && msg.entry) {
            const div = document.createElement("div");
            div.className = `log-line-${msg.entry.level}`;
            div.textContent = `[${msg.entry.target}] ${msg.entry.message}`;
            con.appendChild(div);
            con.scrollTop = con.scrollHeight;
            $("install-progress-fill").style.width = `${msg.progress || 0}%`;
            $("install-task-label").textContent = msg.current_task || "Running...";
          }
        }
      } catch (_) {}
    };
    ws.onclose = () => setTimeout(connectWebSocket, 2500);
  }

  window.RDMSApp = {
    api,
    showToast,
    confirmModal,
    promptAdminPassword,
    refreshHealth,
    openAdvancedTab(tabName) {
      if (window.RDMSSimpleCockpit) window.RDMSSimpleCockpit.setMode("advanced");
      const btn = document.querySelector(`.tab-btn[data-tab="${tabName}"]`);
      if (btn) btn.click();
    },
  };

  // Initial load + deep-link support for VS Code extension (?tab=<id>&wizard=fresh&step=step-1&view=build)
  refreshHealth();
  loadSetupTab();
  connectWebSocket();
  try {
    const params = new URLSearchParams(window.location.search);
    const reqTab = params.get("tab");
    const reqStep = params.get("step") || "";
    const reqView = params.get("view");
    if (reqTab) {
      document.documentElement.dataset.uiMode = "advanced";
      const btn = document.querySelector(`.tab-btn[data-tab="${reqTab}"]`);
      if (btn) btn.click();
      if (reqTab === "build" && window.RoboSkillsBuild) {
        setTimeout(() => window.RoboSkillsBuild.open(reqStep), 120);
      }
    } else if (reqView === "build") {
      setTimeout(() => {
        if (window.RDMSSimpleCockpit) window.RDMSSimpleCockpit.switchView("build");
        if (window.RoboSkillsBuild) window.RoboSkillsBuild.open(reqStep);
      }, 120);
    }
    if (params.get("wizard") === "fresh") {
      setTimeout(() => {
        const wBtn = $("btn-open-robot-wizard");
        if (wBtn) wBtn.click();
      }, 300);
    }
  } catch (_) {}
})();
