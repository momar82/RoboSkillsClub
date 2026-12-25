"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || (function () {
    var ownKeys = function(o) {
        ownKeys = Object.getOwnPropertyNames || function (o) {
            var ar = [];
            for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) ar[ar.length] = k;
            return ar;
        };
        return ownKeys(o);
    };
    return function (mod) {
        if (mod && mod.__esModule) return mod;
        var result = {};
        if (mod != null) for (var k = ownKeys(mod), i = 0; i < k.length; i++) if (k[i] !== "default") __createBinding(result, mod, k[i]);
        __setModuleDefault(result, mod);
        return result;
    };
})();
Object.defineProperty(exports, "__esModule", { value: true });
exports.BuildGuidePanel = void 0;
/**
 * RoboSkills Studio V0.2 — Multi-Robot Interactive 3D Building Instructions Webview Panel.
 * Supports switching across ALL 9 imported Studica CAD robot assemblies with dynamic step jump
 * dropdown, BOM/Kit 70211 link, and direct switch back to the Robotics Cockpit.
 */
const vscode = __importStar(require("vscode"));
class BuildGuidePanel {
    static currentPanel;
    panel;
    client;
    disposables = [];
    currentRobotId = 'ws_base_robot_mecanum';
    currentAnchor = '';
    robots = [];
    static async createOrShow(extensionUri, client, stepAnchor = '', robotId = '') {
        const column = vscode.window.activeTextEditor
            ? vscode.window.activeTextEditor.viewColumn
            : vscode.ViewColumn.One;
        if (BuildGuidePanel.currentPanel) {
            BuildGuidePanel.currentPanel.panel.reveal(column);
            const targetRobot = robotId || BuildGuidePanel.currentPanel.currentRobotId;
            if (stepAnchor !== BuildGuidePanel.currentPanel.currentAnchor ||
                targetRobot !== BuildGuidePanel.currentPanel.currentRobotId) {
                await BuildGuidePanel.currentPanel.updateContent(stepAnchor, targetRobot);
            }
            return;
        }
        const panel = vscode.window.createWebviewPanel('roboskillsBuildGuide', 'RoboSkills 3D Building Instructions', column || vscode.ViewColumn.One, {
            enableScripts: true,
            retainContextWhenHidden: true,
            localResourceRoots: [vscode.Uri.joinPath(extensionUri, 'media')],
        });
        BuildGuidePanel.currentPanel = new BuildGuidePanel(panel, client);
        await BuildGuidePanel.currentPanel.updateContent(stepAnchor, robotId || 'ws_base_robot_mecanum');
    }
    constructor(panel, client) {
        this.panel = panel;
        this.client = client;
        this.panel.onDidDispose(() => this.dispose(), null, this.disposables);
        this.panel.webview.onDidReceiveMessage(async (msg) => {
            if (msg?.type === 'selectRobot') {
                await this.updateContent('', msg.robotId || this.currentRobotId);
            }
            else if (msg?.type === 'jumpStep') {
                await this.updateContent(msg.anchor || '', this.currentRobotId);
            }
            else if (msg?.type === 'openStudio') {
                await vscode.commands.executeCommand('roboskills.openStudio');
            }
            else if (msg?.type === 'openBom') {
                await vscode.commands.executeCommand('roboskills.openBuildBom');
            }
            else if (msg?.type === 'openExternal') {
                const active = this.getActiveRobot();
                const rel = active?.manual_url || '/build-guide/WS_Base_Robot_Mecanum/BUILDING_INSTRUCTIONS.html';
                const url = `${this.client.getBackendUrl()}${rel}${this.currentAnchor ? `#${this.currentAnchor}` : ''}`;
                vscode.env.openExternal(vscode.Uri.parse(url));
            }
            else if (msg?.type === 'startBackend') {
                await this.client.ensureBackendRunning();
                await this.updateContent(this.currentAnchor, this.currentRobotId);
            }
        }, null, this.disposables);
    }
    getActiveRobot() {
        return this.robots.find((r) => r.id === this.currentRobotId) || this.robots[0];
    }
    async updateContent(stepAnchor, robotId) {
        this.currentAnchor = stepAnchor;
        if (robotId) {
            this.currentRobotId = robotId;
        }
        const running = await this.client.ensureBackendRunning();
        const rawUrl = this.client.getBackendUrl();
        if (!running) {
            this.panel.webview.html = this.renderOfflineHtml(rawUrl);
            return;
        }
        const catalog = await this.client.getBuildCatalog();
        this.robots = catalog?.robots || [];
        const active = this.getActiveRobot();
        if (active) {
            this.currentRobotId = active.id;
            this.panel.title = `3D Build: ${active.name}`;
        }
        const externalUri = await vscode.env.asExternalUri(vscode.Uri.parse(rawUrl));
        const base = externalUri.toString().replace(/\/+$/, '');
        const rel = active?.manual_url || '/build-guide/WS_Base_Robot_Mecanum/BUILDING_INSTRUCTIONS.html';
        const hash = stepAnchor ? `#${stepAnchor}` : '';
        const manualUrl = `${base}${rel}${hash}`;
        this.panel.webview.html = this.renderManualHtml(manualUrl, rawUrl, stepAnchor, active);
    }
    renderManualHtml(manualUrl, rawUrl, selectedAnchor, active) {
        const nonce = String(Date.now());
        const robotOptionsHtml = this.robots
            .map((r) => `<option value="${r.id}"${r.id === this.currentRobotId ? ' selected' : ''}>${r.name} (${r.total_main_steps} steps)</option>`)
            .join('');
        const stepOptions = [
            { value: '', label: 'Overview & Exploded 3D View' },
        ];
        for (const phase of active?.phases || []) {
            for (const s of phase.steps || []) {
                stepOptions.push({
                    value: s.anchor,
                    label: `Step ${String(s.step).padStart(2, '0')} — ${s.title}`,
                });
            }
        }
        const stepOptionsHtml = stepOptions
            .map((o) => `<option value="${o.value}"${o.value === selectedAnchor ? ' selected' : ''}>${o.label}</option>`)
            .join('');
        return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'none'; frame-src ${rawUrl} http://127.0.0.1:* http://localhost:* https://*; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';" />
  <title>RoboSkills 3D Building Instructions</title>
  <style>
    html, body { margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; background: #0b2d5c; display: flex; flex-direction: column; font-family: var(--vscode-font-family, system-ui, sans-serif); }
    .toolbar { display: flex; align-items: center; justify-content: space-between; padding: 6px 12px; background: #0f172a; border-bottom: 1px solid #263445; color: #f8fafc; font-size: 12px; gap: 8px; flex-wrap: wrap; flex-shrink: 0; }
    .group { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .badge { background: linear-gradient(90deg, #f97316, #ea580c); color: #fff; padding: 2px 8px; border-radius: 999px; font-weight: 700; font-size: 11px; }
    select, button { background: #1e293b; color: #f1f5f9; border: 1px solid #334155; border-radius: 5px; padding: 4px 9px; font-size: 11.5px; font-weight: 600; cursor: pointer; max-width: 280px; }
    button:hover, select:hover { border-color: #38bdf8; background: #283548; }
    iframe { border: 0; width: 100%; flex: 1; background: #f4f7fb; }
  </style>
</head>
<body>
  <div class="toolbar">
    <div class="group">
      <span class="badge">3D BUILD MANUAL (${this.robots.length} ROBOTS)</span>
      <select id="robotSelect" aria-label="Select Robot">${robotOptionsHtml}</select>
      <select id="stepSelect" aria-label="Jump to Assembly Step">${stepOptionsHtml}</select>
    </div>
    <div class="group">
      <button id="btnBom">Parts BOM &amp; Kit 70211</button>
      <button id="btnStudio">Open Robotics Cockpit</button>
      <button id="btnExternal">Browser ↗</button>
    </div>
  </div>
  <iframe id="manualFrame" src="${manualUrl}"></iframe>
  <script nonce="${nonce}">
    const vscode = acquireVsCodeApi();
    document.getElementById('robotSelect').addEventListener('change', (e) => {
      vscode.postMessage({ type: 'selectRobot', robotId: e.target.value });
    });
    document.getElementById('stepSelect').addEventListener('change', (e) => {
      vscode.postMessage({ type: 'jumpStep', anchor: e.target.value });
    });
    document.getElementById('btnBom').addEventListener('click', () => vscode.postMessage({ type: 'openBom' }));
    document.getElementById('btnStudio').addEventListener('click', () => vscode.postMessage({ type: 'openStudio' }));
    document.getElementById('btnExternal').addEventListener('click', () => vscode.postMessage({ type: 'openExternal' }));
  </script>
</body>
</html>`;
    }
    renderOfflineHtml(rawUrl) {
        const nonce = String(Date.now());
        return `<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8" /><style>
  body { font-family: var(--vscode-font-family, system-ui, sans-serif); background: #0d131a; color: #e2e8f0; padding: 32px; }
  .card { max-width: 580px; margin: 40px auto; padding: 24px; border-radius: 10px; border: 1px solid #334155; background: #131c26; }
  button { background: #f97316; color: #fff; border: 0; padding: 9px 16px; border-radius: 6px; cursor: pointer; font-weight: 700; }
</style></head>
<body>
  <div class="card">
    <h2>Start RoboSkills Backend to View 3D Building Instructions</h2>
    <p>All 9 interactive 3D WebGL robot manuals are served offline from <code>${rawUrl}/build-guide/</code>.</p>
    <button id="btnStart">Start Backend &amp; Open 3D Manual</button>
  </div>
  <script nonce="${nonce}">
    const vscode = acquireVsCodeApi();
    document.getElementById('btnStart').addEventListener('click', () => vscode.postMessage({ type: 'startBackend' }));
  </script>
</body>
</html>`;
    }
    dispose() {
        BuildGuidePanel.currentPanel = undefined;
        this.panel.dispose();
        while (this.disposables.length) {
            const d = this.disposables.pop();
            if (d) {
                d.dispose();
            }
        }
    }
}
exports.BuildGuidePanel = BuildGuidePanel;
//# sourceMappingURL=buildGuidePanel.js.map