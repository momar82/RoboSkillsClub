/* ============================================================================
   RoboSkills Studio Ultra-HD Animated Multi-Color 3D WebGL Viewer (WebGL)
   Works 100% offline on file:// URLs with zero external dependencies.
   Upgrades:
   - Ultra-HD Indexed VBOs (522k+ native OpenCASCADE triangles, u16 + u32)
   - SolidWorks / Onshape-style "Shaded With Edges" crisp CAD crease lines
   - 2x-3x Retina supersampled anti-aliased rendering (zero jagged pixels!)
   - PBR-inspired Fresnel rim & 4-light studio CAD shading
   - Sub-step sequential installation animations + glowing 3D guide lines
   - Multi-Color Role Coding with instant toggle to True SolidWorks Colors
   ============================================================================ */
(function () {
  "use strict";

  const VERT_SRC = `
    attribute vec3 aPos;
    attribute vec3 aNrm;
    attribute vec3 aCol;

    uniform mat4 uProj;
    uniform mat4 uView;
    uniform mat4 uModel;
    uniform mat3 uNormalMat;
    uniform vec3 uOffset;

    varying vec3 vNrm;
    varying vec3 vWorldPos;
    varying vec3 vCol;

    void main() {
      vec4 wp = uModel * vec4(aPos, 1.0);
      wp.xyz += uOffset;
      vWorldPos = wp.xyz;
      vNrm = normalize(uNormalMat * aNrm);
      vCol = aCol;
      gl_Position = uProj * uView * wp;
    }
  `;

  const FRAG_SRC = `
    precision highp float;

    varying vec3 vNrm;
    varying vec3 vWorldPos;
    varying vec3 vCol;

    uniform vec3 uCamPos;
    uniform int uColorMode;

    vec3 roleColor(int mode, vec3 orig) {
      float lum = dot(orig, vec3(0.299, 0.587, 0.114));
      if (mode == 1) {
        // Previous main steps: crisp matte silver-gray
        float b = clamp(0.73 + 0.16 * lum, 0.68, 0.90);
        return vec3(b * 0.94, b * 0.97, min(0.94, b * 1.03));
      }
      if (mode == 2) {
        // Earlier sub-steps of THIS main step: calm steel-blue
        float b = clamp(0.56 + 0.24 * lum, 0.46, 0.83);
        return vec3(b * 0.68, b * 0.84, min(0.96, b * 1.12));
      }
      if (mode == 3) {
        return mix(vec3(0.08, 0.36, 0.88), vec3(0.24, 0.58, 0.99), clamp(lum * 0.72, 0.0, 1.0));
      }
      if (mode == 4) {
        return mix(vec3(0.04, 0.62, 0.44), vec3(0.18, 0.84, 0.62), clamp(lum * 0.62, 0.0, 1.0));
      }
      if (mode == 5) {
        return mix(vec3(0.84, 0.62, 0.05), vec3(0.99, 0.84, 0.22), clamp(lum * 0.62, 0.0, 1.0));
      }
      if (mode == 6) {
        return mix(vec3(0.44, 0.22, 0.86), vec3(0.64, 0.44, 0.99), clamp(lum * 0.62, 0.0, 1.0));
      }
      if (mode == 7) {
        return vec3(0.02, 0.76, 0.83);
      }
      if (mode == 8) {
        return vec3(0.98, 0.46, 0.09);
      }
      if (mode == 9) {
        return vec3(0.94, 0.24, 0.26);
      }
      if (mode == 10) {
        float m = (orig.r + orig.g + orig.b) / 3.0;
        return clamp(vec3(m) + (orig - vec3(m)) * 1.24, 0.08, 0.98);
      }
      // Natural SolidWorks color (lift deep blacks slightly so holes/bevels stay crisp!)
      return max(orig, vec3(0.085, 0.092, 0.105));
    }

    void main() {
      vec3 N = normalize(vNrm);
      if (!gl_FrontFacing) N = -N;
      vec3 V = normalize(uCamPos - vWorldPos);

      vec3 base = roleColor(uColorMode, vCol);
      float ndv = max(dot(N, V), 0.0);
      float fresnel = pow(1.0 - ndv, 3.0);

      float specStr = (uColorMode == 1) ? 0.07 : ((uColorMode == 2) ? 0.14 : 0.30);
      float shininess = (uColorMode == 1) ? 14.0 : 38.0;

      // 4-light studio rig + hemisphere ambient + subtle Fresnel rim
      float hemi = 0.5 * N.y + 0.5;
      vec3 ambient = mix(vec3(0.25, 0.28, 0.33), vec3(0.39, 0.42, 0.47), hemi);

      vec3 L1 = normalize(vec3( 0.62,  0.84,  0.56)); // Key light
      vec3 L2 = normalize(vec3(-0.78,  0.46,  0.52)); // Cool fill
      vec3 L3 = normalize(vec3( 0.15, -0.72, -0.66)); // Underside bounce
      vec3 L4 = normalize(vec3( 0.05,  0.96, -0.28)); // Overhead softbox

      float d1 = max(dot(N, L1), 0.0);
      float d2 = max(dot(N, L2), 0.0);
      float d3 = max(dot(N, L3), 0.0);
      float d4 = max(dot(N, L4), 0.0);

      vec3 H1 = normalize(L1 + V);
      vec3 H2 = normalize(L2 + V);
      float s1 = pow(max(dot(N, H1), 0.0), shininess);
      float s2 = pow(max(dot(N, H2), 0.0), shininess) * 0.45;

      vec3 diffuse = d1 * vec3(0.74, 0.73, 0.71)
                   + d2 * vec3(0.35, 0.38, 0.44)
                   + d3 * vec3(0.25, 0.27, 0.31)
                   + d4 * vec3(0.18, 0.19, 0.20);

      vec3 rim = vec3(0.14, 0.17, 0.22) * fresnel * ((uColorMode == 1) ? 0.35 : 0.95);
      vec3 color = base * (ambient + diffuse) + vec3(specStr * (s1 + s2)) + rim;
      gl_FragColor = vec4(clamp(color, 0.0, 1.0), 1.0);
    }
  `;

  // Crisp SolidWorks-style CAD Feature Edge shader
  const EDGE_VERT_SRC = `
    attribute vec3 aPos;
    uniform mat4 uProj;
    uniform mat4 uView;
    uniform mat4 uModel;
    uniform vec3 uOffset;
    void main() {
      vec4 wp = uModel * vec4(aPos, 1.0);
      wp.xyz += uOffset;
      gl_Position = uProj * uView * wp;
    }
  `;
  const EDGE_FRAG_SRC = `
    precision mediump float;
    uniform vec4 uEdgeColor;
    void main() {
      gl_FragColor = uEdgeColor;
    }
  `;

  // Glowing 3D trajectory guide lines during installation animation
  const LINE_VERT_SRC = `
    attribute vec3 aPos;
    attribute vec3 aCol;
    uniform mat4 uProj;
    uniform mat4 uView;
    varying vec3 vCol;
    void main() {
      vCol = aCol;
      gl_Position = uProj * uView * vec4(aPos, 1.0);
    }
  `;
  const LINE_FRAG_SRC = `
    precision mediump float;
    varying vec3 vCol;
    void main() {
      gl_FragColor = vec4(vCol, 0.90);
    }
  `;

  // ---------- Base64 & Geometry Decoding (cached once in CPU RAM) ----------
  const decodedCache = {};
  function b64ToBytes(b64) {
    const bin = atob(b64);
    const len = bin.length;
    const u8 = new Uint8Array(len);
    for (let i = 0; i < len; i++) u8[i] = bin.charCodeAt(i);
    return u8;
  }

  function decodeQuantizedPos(b64, count, bmin, bmax) {
    const u8 = b64ToBytes(b64);
    const i16 = new Int16Array(u8.buffer, u8.byteOffset, count * 3);
    const f32 = new Float32Array(count * 3);
    const sx = Math.max(bmax[0] - bmin[0], 1e-5);
    const sy = Math.max(bmax[1] - bmin[1], 1e-5);
    const sz = Math.max(bmax[2] - bmin[2], 1e-5);
    for (let i = 0; i < count; i++) {
      const k = i * 3;
      f32[k]     = bmin[0] + ((i16[k]     + 32767.0) / 65534.0) * sx;
      f32[k + 1] = bmin[1] + ((i16[k + 1] + 32767.0) / 65534.0) * sy;
      f32[k + 2] = bmin[2] + ((i16[k + 2] + 32767.0) / 65534.0) * sz;
    }
    return f32;
  }

  function getDecodedProto(name) {
    if (decodedCache[name]) return decodedCache[name];
    const data = window.ROBOT_3D_DATA;
    const pm = data && data.protos && data.protos[name];
    if (!pm) return null;

    const indexed = !!pm.indexed;
    const nVerts = indexed ? pm.n_verts : (pm.n_tris * 3);
    const posF32 = decodeQuantizedPos(pm.pos_b64, nVerts, pm.bmin, pm.bmax);

    const nrmU8 = b64ToBytes(pm.nrm_b64);
    const nrmI8 = new Int8Array(nrmU8.buffer, nrmU8.byteOffset, nVerts * 3);
    const nrmF32 = new Float32Array(nVerts * 3);
    for (let i = 0; i < nVerts * 3; i++) nrmF32[i] = nrmI8[i] / 127.0;

    const colU8 = b64ToBytes(pm.col_b64);
    const colF32 = new Float32Array(nVerts * 3);
    for (let i = 0; i < nVerts * 3; i++) colF32[i] = colU8[i] / 255.0;

    let idxArr = null;
    let idxBits = 16;
    if (indexed && pm.idx_b64) {
      const idxU8 = b64ToBytes(pm.idx_b64);
      idxBits = pm.idx_bits || 16;
      idxArr = idxBits === 32
        ? new Uint32Array(idxU8.buffer, idxU8.byteOffset, pm.n_tris * 3)
        : new Uint16Array(idxU8.buffer, idxU8.byteOffset, pm.n_tris * 3);
    }

    let edgeF32 = null;
    const nEdgeVerts = (pm.n_edges || 0) * 2;
    if (nEdgeVerts > 0 && pm.edge_b64) {
      edgeF32 = decodeQuantizedPos(pm.edge_b64, nEdgeVerts, pm.bmin, pm.bmax);
    }

    const entry = {
      indexed, idxBits, idxArr,
      nVerts, nTris: pm.n_tris, nIndex: pm.n_tris * 3,
      posF32, nrmF32, colF32,
      edgeF32, nEdgeVerts,
      bmin: pm.bmin, bmax: pm.bmax
    };
    decodedCache[name] = entry;
    return entry;
  }

  // ---------- Matrix Helpers ----------
  function mat4Perspective(fovRad, aspect, near, far) {
    const f = 1.0 / Math.tan(fovRad * 0.5);
    const nf = 1.0 / (near - far);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, (2 * far * near) * nf, 0
    ]);
  }

  function mat4LookAt(eye, center, up) {
    let zx = eye[0] - center[0], zy = eye[1] - center[1], zz = eye[2] - center[2];
    let len = Math.hypot(zx, zy, zz) || 1;
    zx /= len; zy /= len; zz /= len;
    let xx = up[1] * zz - up[2] * zy;
    let xy = up[2] * zx - up[0] * zz;
    let xz = up[0] * zy - up[1] * zx;
    len = Math.hypot(xx, xy, xz);
    if (len < 1e-6) { xx = 1; xy = 0; xz = 0; } else { xx /= len; xy /= len; xz /= len; }
    let yx = zy * xz - zz * xy;
    let yy = zz * xx - zx * xz;
    let yz = zx * xy - zy * xx;
    return new Float32Array([
      xx, yx, zx, 0,
      xy, yy, zy, 0,
      xz, yz, zz, 0,
      -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
      -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
      -(zx * eye[0] + zy * eye[1] + zz * eye[2]),
      1
    ]);
  }

  function rowMajorToColMajorMat4(m) {
    return new Float32Array([
      m[0], m[4], m[8],  m[12],
      m[1], m[5], m[9],  m[13],
      m[2], m[6], m[10], m[14],
      m[3], m[7], m[11], m[15]
    ]);
  }
  function rowMajorToColMajorMat3(m) {
    return new Float32Array([
      m[0], m[4], m[8],
      m[1], m[5], m[9],
      m[2], m[6], m[10]
    ]);
  }
  const IDENTITY_MAT4 = new Float32Array([1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]);
  const IDENTITY_MAT3 = new Float32Array([1,0,0, 0,1,0, 0,0,1]);

  function easeOutCubic(t) {
    const u = 1.0 - Math.max(0.0, Math.min(1.0, t));
    return 1.0 - u * u * u;
  }

  // ---------- LRU WebGL Context Pool ----------
  const MAX_ACTIVE_INLINE = 4;
  const activeInlinePool = [];
  function touchPool(viewer) {
    if (viewer.isModal) return;
    const idx = activeInlinePool.indexOf(viewer);
    if (idx !== -1) activeInlinePool.splice(idx, 1);
    activeInlinePool.push(viewer);
    while (activeInlinePool.length > MAX_ACTIVE_INLINE) {
      const oldest = activeInlinePool.shift();
      if (oldest && oldest !== viewer) oldest.suspend();
    }
  }

  // ---------- Interactive Ultra-HD Animated 3D Viewport ----------
  class CADViewport {
    constructor(container, opts) {
      this.container = container;
      this.opts = Object.assign({
        mode: "step",
        step: 12,
        subCount: 1,
        subLabels: [],
        partName: null,
        posterSrc: null,
        initYaw: 2.35,
        initPitch: 0.50,
        initZoom: 1.05,
        explodePct: 0,
        multiColor: true,
        showEdges: true,
        isModal: false,
        onSubStepChange: null,
      }, opts || {});

      this.isModal = !!this.opts.isModal;
      this.multiColor = this.opts.multiColor;
      this.showEdges = this.opts.showEdges !== false;
      this.explodePct = this.opts.explodePct;
      this.autoSpin = false;
      this.focused = this.isModal;

      this.subCount = Math.max(1, this.opts.subCount || 1);
      this.activeSub = this.subCount;
      this.animT = 1.0;
      this.isPlaying = false;
      this.playSequence = false;
      this.playHoldUntil = 0;
      this.lastFrameTs = 0;

      this.gl = null;
      this.hasUint32 = false;
      this.program = null;
      this.edgeProg = null;
      this.lineProg = null;
      this.linePosBuf = null;
      this.lineColBuf = null;
      this.gpuProtos = {};
      this.rafId = null;
      this.needsDraw = true;
      this.suspended = true;

      this.items = [];
      this.bounds = { min: [-1,-1,-1], max: [1,1,1], center: [0,0,0], radius: 100 };

      this._buildItems();
      this.yaw = this.opts.initYaw;
      this.pitch = this.opts.initPitch;
      this.dist = this.bounds.radius * 2.80 / this.opts.initZoom;
      this.target = this.bounds.center.slice();

      this._buildDOM();
      this._bindEvents();
    }

    _buildItems() {
      const data = window.ROBOT_3D_DATA;
      if (!data) return;
      const items = [];
      let bmin = [Infinity, Infinity, Infinity];
      let bmax = [-Infinity, -Infinity, -Infinity];

      if (this.opts.mode === "part" && this.opts.partName) {
        const pm = data.protos[this.opts.partName];
        if (pm) {
          items.push({
            proto: this.opts.partName,
            mat4: IDENTITY_MAT4,
            mat3: IDENTITY_MAT3,
            step: 1, sub: 1, role: 10, kind: "part", level: 0,
            anim: [0, 0, 0],
            center: [0.5*(pm.bmin[0]+pm.bmax[0]), 0.5*(pm.bmin[1]+pm.bmax[1]), 0.5*(pm.bmin[2]+pm.bmax[2])],
            waveIdx: 0, waveTotal: 1,
          });
          bmin = pm.bmin.slice();
          bmax = pm.bmax.slice();
        }
      } else {
        const maxStep = this.opts.mode === "step" ? this.opts.step : 999;
        const subCounts = {};
        for (const inst of data.instances) {
          if (inst.s > maxStep) continue;
          const lvl = inst.s <= 4 ? 0 : (inst.s <= 7 ? 1 : (inst.s <= 10 ? 2 : 3));
          const b = inst.b;
          const sub = inst.sub || 1;
          const key = inst.s + "." + sub;
          const wIdx = subCounts[key] || 0;
          subCounts[key] = wIdx + 1;
          items.push({
            proto: inst.p,
            mat4: rowMajorToColMajorMat4(inst.m),
            mat3: rowMajorToColMajorMat3(inst.m),
            step: inst.s,
            sub: sub,
            role: inst.r || 10,
            kind: inst.k,
            level: lvl,
            anim: inst.a || [0, 75, 0],
            center: [0.5*(b[0]+b[3]), 0.5*(b[1]+b[4]), 0.5*(b[2]+b[5])],
            waveIdx: wIdx,
            waveTotal: 1,
          });
          const yOff = this.opts.mode === "exploded" ? lvl * 95.0 * (this.explodePct / 100.0) : 0;
          if (b[0] < bmin[0]) bmin[0] = b[0];
          if (b[1] + yOff < bmin[1]) bmin[1] = b[1] + yOff;
          if (b[2] < bmin[2]) bmin[2] = b[2];
          if (b[3] > bmax[0]) bmax[0] = b[3];
          if (b[4] + yOff > bmax[1]) bmax[1] = b[4] + yOff;
          if (b[5] > bmax[2]) bmax[2] = b[5];
        }
        for (const it of items) {
          it.waveTotal = Math.max(1, subCounts[it.step + "." + it.sub] || 1);
        }
      }

      if (!isFinite(bmin[0])) { bmin = [-50,-50,-50]; bmax = [50,50,50]; }
      items.sort((a, b) => (a.proto < b.proto ? -1 : a.proto > b.proto ? 1 : 0));
      const cx = 0.5 * (bmin[0] + bmax[0]);
      const cy = 0.5 * (bmin[1] + bmax[1]);
      const cz = 0.5 * (bmin[2] + bmax[2]);
      const r = 0.5 * Math.hypot(bmax[0] - bmin[0], bmax[1] - bmin[1], bmax[2] - bmin[2]);
      this.items = items;
      this.bounds = { min: bmin, max: bmax, center: [cx, cy, cz], radius: Math.max(r, 10) };
    }

    _buildDOM() {
      this.container.innerHTML = "";
      this.container.classList.add("cad3d-host");

      this.stage = document.createElement("div");
      this.stage.className = "cad3d-stage";

      if (this.opts.posterSrc) {
        this.poster = document.createElement("img");
        this.poster.className = "cad3d-poster";
        this.poster.src = this.opts.posterSrc;
        this.poster.alt = "3D CAD View";
        this.stage.appendChild(this.poster);
      }

      this.canvas = document.createElement("canvas");
      this.canvas.className = "cad3d-canvas";
      this.stage.appendChild(this.canvas);

      this.badge = document.createElement("div");
      this.badge.className = "cad3d-badge";
      this._updateBadge();
      this.stage.appendChild(this.badge);

      if (this.opts.mode === "step") {
        this.quickPlayBtn = document.createElement("button");
        this.quickPlayBtn.type = "button";
        this.quickPlayBtn.className = "cad3d-play-pill";
        this.quickPlayBtn.innerHTML = "▶ Animate Step";
        this.quickPlayBtn.title = "Play full step sub-step installation animation";
        this.quickPlayBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          this.activate();
          if (this.isPlaying) this.pauseAnimation();
          else this.playAllSubSteps();
        });
        this.stage.appendChild(this.quickPlayBtn);
      }

      this.toolbar = document.createElement("div");
      this.toolbar.className = "cad3d-toolbar";

      const addBtn = (label, title, cb, extraCls) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "cad3d-btn" + (extraCls ? " " + extraCls : "");
        b.textContent = label;
        b.title = title;
        b.addEventListener("click", (e) => { e.stopPropagation(); this.activate(); cb(b); });
        this.toolbar.appendChild(b);
        return b;
      };

      addBtn("Iso", "Isometric 3/4 View", () => this.setPreset("iso"));
      addBtn("Front", "Front View", () => this.setPreset("front"));
      addBtn("Top", "Top-Down View", () => this.setPreset("top"));
      addBtn("Under", "Underside View", () => this.setPreset("under"));
      addBtn("Rear", "Rear View", () => this.setPreset("rear"));

      const sep1 = document.createElement("span"); sep1.className = "cad3d-sep"; this.toolbar.appendChild(sep1);
      addBtn("+", "Zoom In", () => { this.dist = Math.max(this.bounds.radius * 0.60, this.dist * 0.82); this.requestDraw(); });
      addBtn("−", "Zoom Out", () => { this.dist = Math.min(this.bounds.radius * 7.0, this.dist * 1.22); this.requestDraw(); });

      const sep2 = document.createElement("span"); sep2.className = "cad3d-sep"; this.toolbar.appendChild(sep2);
      this.edgeBtn = addBtn("Edges", "Toggle SolidWorks-style CAD Feature Edges", (btn) => {
        this.showEdges = !this.showEdges;
        btn.classList.toggle("active", this.showEdges);
        this.requestDraw();
      }, this.showEdges ? "active" : "");

      if (this.opts.mode === "step") {
        this.colorBtn = addBtn(this.multiColor ? "Multi" : "Real", "Toggle Multi-Color Role Coding vs True SolidWorks Colors", (btn) => {
          this.multiColor = !this.multiColor;
          btn.classList.toggle("active", this.multiColor);
          btn.textContent = this.multiColor ? "Multi" : "Real";
          this.requestDraw();
        }, this.multiColor ? "active" : "");
      }

      if (this.opts.mode === "exploded") {
        const wrap = document.createElement("label");
        wrap.className = "cad3d-slider-wrap";
        wrap.innerHTML = `<span>Explode</span>`;
        const rng = document.createElement("input");
        rng.type = "range"; rng.min = "0"; rng.max = "100"; rng.value = String(this.explodePct);
        rng.addEventListener("input", (e) => {
          e.stopPropagation();
          this.activate();
          this.explodePct = Number(rng.value);
          this.target[1] = 0.5 * (-78.2 + 216.2 + 285.0 * (this.explodePct / 100.0));
          this.requestDraw();
        });
        wrap.appendChild(rng);
        this.toolbar.appendChild(wrap);
      }

      const sep3 = document.createElement("span"); sep3.className = "cad3d-sep"; this.toolbar.appendChild(sep3);
      this.spinBtn = addBtn("Spin", "Toggle Auto-Rotate", (btn) => {
        this.autoSpin = !this.autoSpin;
        btn.classList.toggle("active", this.autoSpin);
        this.requestDraw();
      });

      if (!this.isModal) {
        addBtn("⛶", "Open Fullscreen Ultra-HD 3D Studio", () => {
          if (window.openFullscreen3D) {
            const snapOpts = Object.assign({}, this.opts, {
              multiColor: this.multiColor,
              showEdges: this.showEdges,
              initSub: this.activeSub,
            });
            window.openFullscreen3D(snapOpts);
          }
        }, "cad3d-btn-accent");
      }

      this.stage.appendChild(this.toolbar);
      this.container.appendChild(this.stage);

      if (this.isModal && this.opts.mode === "step") {
        this._buildModalAnimBar();
      }
    }

    _buildModalAnimBar() {
      const bar = document.createElement("div");
      bar.className = "cad3d-modal-animbar";

      const pBtn = document.createElement("button");
      pBtn.type = "button";
      pBtn.className = "anim-ctrl-btn primary";
      pBtn.textContent = "▶ Play All";
      pBtn.addEventListener("click", () => {
        if (this.isPlaying) this.pauseAnimation();
        else this.playAllSubSteps();
      });
      this.modalPlayBtn = pBtn;
      bar.appendChild(pBtn);

      const rBtn = document.createElement("button");
      rBtn.type = "button";
      rBtn.className = "anim-ctrl-btn";
      rBtn.textContent = "⟲ Replay";
      rBtn.addEventListener("click", () => this.playSubStep(this.activeSub, false));
      bar.appendChild(rBtn);

      this.modalPills = [];
      for (let k = 1; k <= this.subCount; k++) {
        const lbl = (this.opts.subLabels && this.opts.subLabels[k - 1]) || `${this.opts.step}.${k}`;
        const pb = document.createElement("button");
        pb.type = "button";
        pb.className = "sub-pill" + (k === this.activeSub ? " active" : "");
        pb.textContent = lbl;
        pb.addEventListener("click", () => this.playSubStep(k, false));
        bar.appendChild(pb);
        this.modalPills.push(pb);
      }

      const scrub = document.createElement("input");
      scrub.type = "range"; scrub.min = "0"; scrub.max = "100"; scrub.value = "100";
      scrub.className = "anim-scrub";
      scrub.title = "Scrub installation animation manually";
      scrub.addEventListener("input", () => this.setScrub(Number(scrub.value) / 100.0));
      this.modalScrub = scrub;
      bar.appendChild(scrub);

      this.stage.appendChild(bar);
    }

    _updateBadge() {
      if (!this.badge) return;
      if (this.opts.mode === "step") {
        const pct = Math.round(this.animT * 100);
        const stateTxt = this.isPlaying ? `Animating ${pct}%` : (pct < 100 ? `Paused ${pct}%` : "Seated");
        this.badge.innerHTML = `<span class="cad3d-dot"></span> HD 3D &bull; Step ${this.opts.step}.${this.activeSub} &bull; ${stateTxt}`;
      } else {
        this.badge.innerHTML = `<span class="cad3d-dot"></span> Ultra-HD 3D &bull; Drag to rotate`;
      }
      if (this.quickPlayBtn) {
        this.quickPlayBtn.innerHTML = this.isPlaying ? "⏸ Pause" : "▶ Animate Step";
        this.quickPlayBtn.classList.toggle("playing", this.isPlaying);
      }
      if (this.modalPlayBtn) {
        this.modalPlayBtn.textContent = this.isPlaying ? "⏸ Pause" : "▶ Play All";
      }
      if (this.modalPills) {
        this.modalPills.forEach((b, i) => b.classList.toggle("active", i + 1 === this.activeSub));
      }
      if (this.modalScrub && !this.modalScrub.matches(":active")) {
        this.modalScrub.value = String(Math.round(this.animT * 100));
      }
    }

    playAllSubSteps() {
      this.activate();
      this.activeSub = 1;
      this.animT = 0.0;
      this.isPlaying = true;
      this.playSequence = true;
      this.playHoldUntil = 0;
      this.lastFrameTs = performance.now();
      this._notifySubStep();
      this._updateBadge();
      this.requestDraw();
    }

    playSubStep(subNum, continueSequence) {
      this.activate();
      this.activeSub = Math.max(1, Math.min(this.subCount, subNum));
      this.animT = 0.0;
      this.isPlaying = true;
      this.playSequence = !!continueSequence;
      this.playHoldUntil = 0;
      this.lastFrameTs = performance.now();
      this._notifySubStep();
      this._updateBadge();
      this.requestDraw();
    }

    pauseAnimation() {
      this.isPlaying = false;
      this.playSequence = false;
      this._updateBadge();
      this.requestDraw();
    }

    setScrub(t01) {
      this.activate();
      this.isPlaying = false;
      this.playSequence = false;
      this.animT = Math.max(0.0, Math.min(1.0, t01));
      this._notifySubStep();
      this._updateBadge();
      this.requestDraw();
    }

    _notifySubStep() {
      if (typeof this.opts.onSubStepChange === "function") {
        this.opts.onSubStepChange(this.activeSub, this.animT, this.isPlaying);
      }
    }

    setPreset(name) {
      this.target = this.bounds.center.slice();
      if (this.opts.mode === "exploded") {
        this.target[1] = 0.5 * (-78.2 + 216.2 + 285.0 * (this.explodePct / 100.0));
      }
      this.dist = this.bounds.radius * 2.80 / (this.opts.initZoom || 1.0);
      if (name === "iso") {
        this.yaw = this.opts.initYaw;
        this.pitch = this.opts.initPitch;
      } else if (name === "front") {
        this.yaw = Math.PI; this.pitch = 0.12;
      } else if (name === "rear") {
        this.yaw = 0.0; this.pitch = 0.25;
      } else if (name === "top") {
        this.yaw = -Math.PI * 0.5; this.pitch = 1.48;
      } else if (name === "under") {
        this.yaw = 2.25; this.pitch = -0.92;
      }
      this.requestDraw();
    }

    _bindEvents() {
      let dragging = false, panMode = false, lastX = 0, lastY = 0;

      const onDown = (e) => {
        if (e.target.closest(".cad3d-toolbar") || e.target.closest(".cad3d-play-pill") || e.target.closest(".cad3d-modal-animbar")) return;
        this.activate();
        this.focused = true;
        dragging = true;
        panMode = (e.button === 2) || e.shiftKey;
        lastX = e.clientX; lastY = e.clientY;
        this.stage.classList.add("grabbing");
        if (this.autoSpin) {
          this.autoSpin = false;
          if (this.spinBtn) this.spinBtn.classList.remove("active");
        }
      };

      const onMove = (e) => {
        if (!dragging) return;
        const dx = e.clientX - lastX;
        const dy = e.clientY - lastY;
        lastX = e.clientX; lastY = e.clientY;
        if (panMode) {
          const panScale = this.dist * 0.0014;
          const sinY = Math.sin(this.yaw), cosY = Math.cos(this.yaw);
          const right = [-sinY, 0, cosY];
          const up = [-Math.sin(this.pitch) * cosY, Math.cos(this.pitch), -Math.sin(this.pitch) * sinY];
          this.target[0] -= (right[0] * dx - up[0] * dy) * panScale;
          this.target[1] -= (right[1] * dx - up[1] * dy) * panScale;
          this.target[2] -= (right[2] * dx - up[2] * dy) * panScale;
        } else {
          this.yaw -= dx * 0.0085;
          this.pitch = Math.max(-1.52, Math.min(1.52, this.pitch + dy * 0.0085));
        }
        this.requestDraw();
      };

      const onUp = () => {
        if (!dragging) return;
        dragging = false;
        this.stage.classList.remove("grabbing");
      };

      this.stage.addEventListener("pointerdown", onDown);
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
      this.stage.addEventListener("contextmenu", (e) => e.preventDefault());

      this.stage.addEventListener("wheel", (e) => {
        if (!this.isModal && !this.focused && !e.ctrlKey && !e.metaKey) return;
        e.preventDefault();
        this.activate();
        const factor = e.deltaY > 0 ? 1.10 : 0.91;
        this.dist = Math.max(this.bounds.radius * 0.50, Math.min(this.bounds.radius * 7.5, this.dist * factor));
        this.requestDraw();
      }, { passive: false });

      document.addEventListener("pointerdown", (e) => {
        if (!this.isModal && !this.stage.contains(e.target)) this.focused = false;
      });
    }

    _initGL() {
      const gl = this.canvas.getContext("webgl", {
        antialias: true,
        alpha: true,
        preserveDrawingBuffer: true,
        powerPreference: "high-performance"
      });
      if (!gl) return false;
      this.gl = gl;
      this.hasUint32 = !!gl.getExtension("OES_element_index_uint");

      const compile = (type, src) => {
        const s = gl.createShader(type);
        gl.shaderSource(s, src);
        gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
          console.error("Shader compile error:", gl.getShaderInfoLog(s));
        }
        return s;
      };

      const prog = gl.createProgram();
      gl.attachShader(prog, compile(gl.VERTEX_SHADER, VERT_SRC));
      gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, FRAG_SRC));
      gl.linkProgram(prog);
      this.program = prog;
      this.loc = {
        aPos: gl.getAttribLocation(prog, "aPos"),
        aNrm: gl.getAttribLocation(prog, "aNrm"),
        aCol: gl.getAttribLocation(prog, "aCol"),
        uProj: gl.getUniformLocation(prog, "uProj"),
        uView: gl.getUniformLocation(prog, "uView"),
        uModel: gl.getUniformLocation(prog, "uModel"),
        uNormalMat: gl.getUniformLocation(prog, "uNormalMat"),
        uOffset: gl.getUniformLocation(prog, "uOffset"),
        uCamPos: gl.getUniformLocation(prog, "uCamPos"),
        uColorMode: gl.getUniformLocation(prog, "uColorMode"),
      };

      const eprog = gl.createProgram();
      gl.attachShader(eprog, compile(gl.VERTEX_SHADER, EDGE_VERT_SRC));
      gl.attachShader(eprog, compile(gl.FRAGMENT_SHADER, EDGE_FRAG_SRC));
      gl.linkProgram(eprog);
      this.edgeProg = eprog;
      this.edgeLoc = {
        aPos: gl.getAttribLocation(eprog, "aPos"),
        uProj: gl.getUniformLocation(eprog, "uProj"),
        uView: gl.getUniformLocation(eprog, "uView"),
        uModel: gl.getUniformLocation(eprog, "uModel"),
        uOffset: gl.getUniformLocation(eprog, "uOffset"),
        uEdgeColor: gl.getUniformLocation(eprog, "uEdgeColor"),
      };

      const lprog = gl.createProgram();
      gl.attachShader(lprog, compile(gl.VERTEX_SHADER, LINE_VERT_SRC));
      gl.attachShader(lprog, compile(gl.FRAGMENT_SHADER, LINE_FRAG_SRC));
      gl.linkProgram(lprog);
      this.lineProg = lprog;
      this.lineLoc = {
        aPos: gl.getAttribLocation(lprog, "aPos"),
        aCol: gl.getAttribLocation(lprog, "aCol"),
        uProj: gl.getUniformLocation(lprog, "uProj"),
        uView: gl.getUniformLocation(lprog, "uView"),
      };
      this.linePosBuf = gl.createBuffer();
      this.lineColBuf = gl.createBuffer();

      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.clearColor(0, 0, 0, 0);

      this.gpuProtos = {};
      const needed = new Set(this.items.map(it => it.proto));
      for (const name of needed) {
        const dec = getDecodedProto(name);
        if (!dec || dec.nVerts === 0) continue;

        const posBuf = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
        gl.bufferData(gl.ARRAY_BUFFER, dec.posF32, gl.STATIC_DRAW);

        const nrmBuf = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, nrmBuf);
        gl.bufferData(gl.ARRAY_BUFFER, dec.nrmF32, gl.STATIC_DRAW);

        const colBuf = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, colBuf);
        gl.bufferData(gl.ARRAY_BUFFER, dec.colF32, gl.STATIC_DRAW);

        let idxBuf = null, glIdxType = gl.UNSIGNED_SHORT;
        if (dec.indexed && dec.idxArr) {
          idxBuf = gl.createBuffer();
          gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, idxBuf);
          gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, dec.idxArr, gl.STATIC_DRAW);
          glIdxType = (dec.idxBits === 32 && this.hasUint32) ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT;
        }

        let edgeBuf = null;
        if (dec.edgeF32 && dec.nEdgeVerts > 0) {
          edgeBuf = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER, edgeBuf);
          gl.bufferData(gl.ARRAY_BUFFER, dec.edgeF32, gl.STATIC_DRAW);
        }

        this.gpuProtos[name] = {
          indexed: dec.indexed && !!idxBuf,
          idxBuf, glIdxType,
          nVerts: dec.nVerts,
          nIndex: dec.nIndex,
          posBuf, nrmBuf, colBuf,
          edgeBuf, nEdgeVerts: dec.nEdgeVerts,
        };
      }
      return true;
    }

    activate() {
      touchPool(this);
      if (!this.suspended && this.gl) {
        this.requestDraw();
        return;
      }
      if (!this._initGL()) return;
      this.suspended = false;
      this.stage.classList.add("is-live");
      this.requestDraw();
    }

    suspend() {
      if (this.suspended) return;
      this.suspended = true;
      this.isPlaying = false;
      this.playSequence = false;
      if (this.rafId) { cancelAnimationFrame(this.rafId); this.rafId = null; }
      if (this.gl && this.poster) {
        try {
          const url = this.canvas.toDataURL("image/png");
          if (url && url.length > 200) this.poster.src = url;
        } catch (e) {}
      }
      if (this.gl) {
        const ext = this.gl.getExtension("WEBGL_lose_context");
        for (const k in this.gpuProtos) {
          const g = this.gpuProtos[k];
          this.gl.deleteBuffer(g.posBuf);
          this.gl.deleteBuffer(g.nrmBuf);
          this.gl.deleteBuffer(g.colBuf);
          if (g.idxBuf) this.gl.deleteBuffer(g.idxBuf);
          if (g.edgeBuf) this.gl.deleteBuffer(g.edgeBuf);
        }
        if (this.linePosBuf) this.gl.deleteBuffer(this.linePosBuf);
        if (this.lineColBuf) this.gl.deleteBuffer(this.lineColBuf);
        this.gpuProtos = {};
        if (ext) ext.loseContext();
        this.gl = null;
      }
      this.stage.classList.remove("is-live");
      this._updateBadge();
    }

    requestDraw() {
      this.needsDraw = true;
      if (!this.rafId && !this.suspended) {
        this.rafId = requestAnimationFrame((ts) => this._frame(ts));
      }
    }

    _frame(now) {
      this.rafId = null;
      if (this.suspended || !this.gl) return;

      if (this.autoSpin) {
        this.yaw += 0.008;
        this.needsDraw = true;
      }

      if (this.isPlaying) {
        const dt = Math.min(0.08, Math.max(0.001, (now - (this.lastFrameTs || now)) / 1000.0));
        this.lastFrameTs = now;
        if (this.playHoldUntil > 0) {
          if (now >= this.playHoldUntil) {
            this.playHoldUntil = 0;
            if (this.activeSub < this.subCount) {
              this.activeSub += 1;
              this.animT = 0.0;
              this._notifySubStep();
            } else {
              this.isPlaying = false;
              this.playSequence = false;
              this._notifySubStep();
            }
          }
        } else {
          this.animT = Math.min(1.0, this.animT + dt / 1.35);
          this._notifySubStep();
          if (this.animT >= 1.0) {
            if (this.playSequence && this.activeSub < this.subCount) {
              this.playHoldUntil = now + 550;
            } else {
              this.isPlaying = false;
              this.playSequence = false;
              this._notifySubStep();
            }
          }
        }
        this._updateBadge();
        this.needsDraw = true;
      }

      if (this.needsDraw) {
        this.needsDraw = false;
        this._draw();
      }

      if (this.autoSpin || this.isPlaying) {
        this.rafId = requestAnimationFrame((ts) => this._frame(ts));
      }
    }

    _draw() {
      const gl = this.gl;
      // Supersample at least 2x (and up to 3x on high-DPI Retina displays) for razor-sharp edges!
      const dpr = Math.min(Math.max(window.devicePixelRatio || 1, 2), 3);
      const w = Math.max(2, Math.floor(this.canvas.clientWidth * dpr));
      const h = Math.max(2, Math.floor(this.canvas.clientHeight * dpr));
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w;
        this.canvas.height = h;
      }
      gl.viewport(0, 0, w, h);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      const cp = Math.cos(this.pitch), sp = Math.sin(this.pitch);
      const cy = Math.cos(this.yaw),   sy = Math.sin(this.yaw);
      const eye = [
        this.target[0] + this.dist * cp * cy,
        this.target[1] + this.dist * sp,
        this.target[2] + this.dist * cp * sy,
      ];

      const proj = mat4Perspective(30 * Math.PI / 180, w / h, Math.max(1.0, this.dist * 0.02), this.dist * 12.0 + 2000.0);
      const view = mat4LookAt(eye, this.target, [0, 1, 0]);

      // Precompute visible instance states (offset & colorMode) once for both shaded + edge passes
      const explodeMult = this.opts.mode === "exploded" ? 95.0 * (this.explodePct / 100.0) : 0.0;
      const drawList = [];
      const guidePos = [];
      const guideCol = [];

      for (let i = 0; i < this.items.length; i++) {
        const it = this.items[i];
        if (this.opts.mode === "step" && it.step === this.opts.step && it.sub > this.activeSub) {
          continue;
        }
        const gp = this.gpuProtos[it.proto];
        if (!gp) continue;

        let ox = 0.0, oy = it.level * explodeMult, oz = 0.0;
        let colorMode = 0;
        let isGhost = false;

        if (this.opts.mode === "step") {
          const isPrevMain = it.step < this.opts.step;
          const isPrevSub  = (it.step === this.opts.step) && (it.sub < this.activeSub);
          const isActive   = (it.step === this.opts.step) && (it.sub === this.activeSub);
          isGhost = isPrevMain && this.multiColor;

          if (this.multiColor) {
            if (isPrevMain) colorMode = 1;
            else if (isPrevSub) colorMode = 2;
            else colorMode = it.role;
          } else {
            colorMode = 0;
          }

          if (isActive && this.animT < 0.999) {
            const staggerMax = it.waveTotal > 1 ? 0.30 : 0.0;
            const startAt = staggerMax * (it.waveIdx / Math.max(1, it.waveTotal - 1));
            const localT = (this.animT - startAt) / Math.max(0.05, 1.0 - staggerMax);
            const eased = easeOutCubic(localT);
            const rem = 1.0 - eased;
            ox = it.anim[0] * rem;
            oy = it.anim[1] * rem;
            oz = it.anim[2] * rem;

            if (rem > 0.03) {
              const cx = it.center[0], cy0 = it.center[1], cz = it.center[2];
              guidePos.push(cx + ox, cy0 + oy, cz + oz, cx, cy0, cz);
              const gc = (it.role === 8 || it.role === 9) ? [0.98, 0.45, 0.08] : [0.06, 0.65, 0.92];
              guideCol.push(gc[0], gc[1], gc[2], gc[0], gc[1], gc[2]);
            }
          }
        }
        drawList.push({ it, gp, ox, oy, oz, colorMode, isGhost });
      }

      // ---- PASS 1: SHADED ULTRA-HD SOLIDS (with polygon offset so CAD edges sit cleanly on top!) ----
      if (this.showEdges) {
        gl.enable(gl.POLYGON_OFFSET_FILL);
        gl.polygonOffset(1.0, 1.0);
      } else {
        gl.disable(gl.POLYGON_OFFSET_FILL);
      }

      gl.useProgram(this.program);
      gl.uniformMatrix4fv(this.loc.uProj, false, proj);
      gl.uniformMatrix4fv(this.loc.uView, false, view);
      gl.uniform3f(this.loc.uCamPos, eye[0], eye[1], eye[2]);

      gl.enableVertexAttribArray(this.loc.aPos);
      gl.enableVertexAttribArray(this.loc.aNrm);
      gl.enableVertexAttribArray(this.loc.aCol);

      let lastProto = null;
      for (let i = 0; i < drawList.length; i++) {
        const d = drawList[i];
        const gp = d.gp;
        if (d.it.proto !== lastProto) {
          lastProto = d.it.proto;
          gl.bindBuffer(gl.ARRAY_BUFFER, gp.posBuf);
          gl.vertexAttribPointer(this.loc.aPos, 3, gl.FLOAT, false, 0, 0);
          gl.bindBuffer(gl.ARRAY_BUFFER, gp.nrmBuf);
          gl.vertexAttribPointer(this.loc.aNrm, 3, gl.FLOAT, false, 0, 0);
          gl.bindBuffer(gl.ARRAY_BUFFER, gp.colBuf);
          gl.vertexAttribPointer(this.loc.aCol, 3, gl.FLOAT, false, 0, 0);
          if (gp.indexed) gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gp.idxBuf);
        }
        gl.uniformMatrix4fv(this.loc.uModel, false, d.it.mat4);
        gl.uniformMatrix3fv(this.loc.uNormalMat, false, d.it.mat3);
        gl.uniform3f(this.loc.uOffset, d.ox, d.oy, d.oz);
        gl.uniform1i(this.loc.uColorMode, d.colorMode);

        if (gp.indexed) {
          gl.drawElements(gl.TRIANGLES, gp.nIndex, gp.glIdxType, 0);
        } else {
          gl.drawArrays(gl.TRIANGLES, 0, gp.nVerts);
        }
      }
      gl.disable(gl.POLYGON_OFFSET_FILL);

      // ---- PASS 2: SOLIDWORKS-STYLE CRISP CAD FEATURE EDGES ----
      if (this.showEdges && this.edgeProg) {
        gl.useProgram(this.edgeProg);
        gl.uniformMatrix4fv(this.edgeLoc.uProj, false, proj);
        gl.uniformMatrix4fv(this.edgeLoc.uView, false, view);
        gl.disableVertexAttribArray(this.loc.aNrm);
        gl.disableVertexAttribArray(this.loc.aCol);
        gl.enableVertexAttribArray(this.edgeLoc.aPos);

        let lastEdgeProto = null;
        for (let i = 0; i < drawList.length; i++) {
          const d = drawList[i];
          const gp = d.gp;
          if (!gp.edgeBuf || gp.nEdgeVerts === 0) continue;
          if (d.it.proto !== lastEdgeProto) {
            lastEdgeProto = d.it.proto;
            gl.bindBuffer(gl.ARRAY_BUFFER, gp.edgeBuf);
            gl.vertexAttribPointer(this.edgeLoc.aPos, 3, gl.FLOAT, false, 0, 0);
          }
          gl.uniformMatrix4fv(this.edgeLoc.uModel, false, d.it.mat4);
          gl.uniform3f(this.edgeLoc.uOffset, d.ox, d.oy, d.oz);
          if (d.isGhost) {
            gl.uniform4f(this.edgeLoc.uEdgeColor, 0.28, 0.36, 0.48, 0.28);
          } else {
            gl.uniform4f(this.edgeLoc.uEdgeColor, 0.06, 0.10, 0.18, 0.44);
          }
          gl.drawArrays(gl.LINES, 0, gp.nEdgeVerts);
        }
      }

      // ---- PASS 3: GLOWING TRAJECTORY INSERTION GUIDE LINES ----
      if (guidePos.length > 0 && this.lineProg) {
        gl.useProgram(this.lineProg);
        gl.uniformMatrix4fv(this.lineLoc.uProj, false, proj);
        gl.uniformMatrix4fv(this.lineLoc.uView, false, view);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.linePosBuf);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(guidePos), gl.DYNAMIC_DRAW);
        gl.enableVertexAttribArray(this.lineLoc.aPos);
        gl.vertexAttribPointer(this.lineLoc.aPos, 3, gl.FLOAT, false, 0, 0);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.lineColBuf);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(guideCol), gl.DYNAMIC_DRAW);
        gl.enableVertexAttribArray(this.lineLoc.aCol);
        gl.vertexAttribPointer(this.lineLoc.aCol, 3, gl.FLOAT, false, 0, 0);

        gl.drawArrays(gl.LINES, 0, guidePos.length / 3);
      }
    }
  }

  window.CADViewport = CADViewport;
  window.initAllCADViewports = function () {
    const hosts = document.querySelectorAll("[data-cad3d]");
    const viewers = [];
    hosts.forEach((el) => {
      const cfg = JSON.parse(el.getAttribute("data-cad3d"));
      const stepNum = cfg.step;
      if (cfg.mode === "step") {
        cfg.onSubStepChange = function (subNum, animT, isPlaying) {
          if (window.syncStepCardUI) window.syncStepCardUI(stepNum, subNum, animT, isPlaying);
        };
      }
      const v = new CADViewport(el, cfg);
      el._cadViewer = v;
      viewers.push({ el, v });
    });

    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((ent) => {
          const v = ent.target._cadViewer;
          if (!v) return;
          if (ent.isIntersecting && ent.intersectionRatio >= 0.25) {
            v.activate();
          }
        });
      }, { threshold: [0.25, 0.5] });
      viewers.forEach(({ el }) => io.observe(el));
    } else {
      if (viewers[0]) viewers[0].v.activate();
    }
  };
})();
