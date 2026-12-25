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
exports.StudioPanel = void 0;
/**
 * RoboSkills Studio V0.2 — Embedded Unified Robotics Studio Webview Panel inside VS Code.
 * Hosts Beginner Digital Twin Cockpit + 10-Tab WorldSkills Pro Console (Build, Setup, Status,
 * Mechanical, RC Controller, GPIO, Sensors, SLAM, VSLAM, Diagnostics).
 */
const vscode = __importStar(require("vscode"));
class StudioPanel {
    static currentPanel;
    panel;
    client;
    disposables = [];
    static async createOrShow(extensionUri, client, queryParams = '') {
        const column = vscode.window.activeTextEditor
            ? vscode.window.activeTextEditor.viewColumn
            : vscode.ViewColumn.One;
        if (StudioPanel.currentPanel) {
            StudioPanel.currentPanel.panel.reveal(column);
            if (queryParams) {
                await StudioPanel.currentPanel.updateContent(queryParams);
            }
            return;
        }
        const panel = vscode.window.createWebviewPanel('roboskillsStudio', 'RoboSkills Studio V0.2', column || vscode.ViewColumn.One, {
            enableScripts: true,
            retainContextWhenHidden: true,
            localResourceRoots: [vscode.Uri.joinPath(extensionUri, 'media')],
        });
        StudioPanel.currentPanel = new StudioPanel(panel, client);
        await StudioPanel.currentPanel.updateContent(queryParams);
    }
    constructor(panel, client) {
        this.panel = panel;
        this.client = client;
        this.panel.onDidDispose(() => this.dispose(), null, this.disposables);
        this.panel.webview.onDidReceiveMessage(async (msg) => {
            if (msg?.type === 'reload') {
                await this.updateContent(msg.query || '');
            }
            else if (msg?.type === 'navigate') {
                await this.updateContent(msg.query || '');
            }
            else if (msg?.type === 'openBuildGuide') {
                await vscode.commands.executeCommand('roboskills.openBuildGuide');
            }
            else if (msg?.type === 'openExternal') {
                const url = this.client.getBackendUrl();
                vscode.env.openExternal(vscode.Uri.parse(url));
            }
            else if (msg?.type === 'startBackend') {
                const ok = await this.client.ensureBackendRunning();
                if (!ok) {
                    vscode.window.showWarningMessage('RoboSkills backend could not auto-start. Run "RoboSkills: Setup Student Laptop" or check your Python environment.');
                }
                await this.updateContent('');
            }
            else if (msg?.type === 'setupLaptop') {
                await vscode.commands.executeCommand('roboskills.setupStudentLaptop');
            }
        }, null, this.disposables);
    }
    async updateContent(queryParams) {
        const running = await this.client.ensureBackendRunning();
        const rawUrl = this.client.getBackendUrl();
        const externalUri = await vscode.env.asExternalUri(vscode.Uri.parse(rawUrl));
        const targetUrl = `${externalUri.toString().replace(/\/+$/, '')}/${queryParams ? `?${queryParams}` : ''}`;
        if (!running) {
            this.panel.webview.html = this.renderOfflineFallback(rawUrl);
            return;
        }
        this.panel.webview.html = this.renderIframeHtml(targetUrl, rawUrl);
    }
    renderIframeHtml(iframeUrl, rawUrl) {
        const nonce = String(Date.now());
        return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'none'; frame-src ${rawUrl} http://127.0.0.1:* http://localhost:* https://*; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';" />
  <title>RoboSkills Studio V0.2</title>
  <style>
    html, body {
      margin: 0;
      padding: 0;
      width: 100%;
      height: 100%;
      overflow: hidden;
      background: #0d131a;
      display: flex;
      flex-direction: column;
      font-family: var(--vscode-font-family, system-ui, sans-serif);
    }
    .toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 5px 10px;
      background: #0f172a;
      border-bottom: 1px solid #263445;
      color: #e2e8f0;
      font-size: 12px;
      gap: 8px;
      flex-shrink: 0;
      flex-wrap: wrap;
    }
    .toolbar .group {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .badge {
      background: linear-gradient(90deg, #0ea5e9, #2563eb);
      color: #ffffff;
      padding: 2px 8px;
      border-radius: 999px;
      font-weight: 700;
      font-size: 11px;
    }
    .toolbar button {
      background: #1e293b;
      color: #e6eef8;
      border: 1px solid #334155;
      border-radius: 5px;
      padding: 3px 9px;
      cursor: pointer;
      font-size: 11px;
      font-weight: 600;
    }
    .toolbar button:hover {
      background: #2b3f56;
      border-color: #38bdf8;
    }
    .toolbar button.accent {
      background: #ea580c;
      border-color: #f97316;
      color: #fff;
    }
    .toolbar button.accent:hover {
      background: #c2410c;
    }
    iframe {
      border: 0;
      width: 100%;
      flex: 1;
      background: #0d131a;
    }
  </style>
</head>
<body>
  <div class="toolbar">
    <div class="group">
      <span class="badge">RoboSkills V0.1</span>
      <button id="btnCockpit">Cockpit</button>
      <button id="btnBuild" class="accent">3D Build Guide</button>
      <button id="btnSetup">Setup &amp; Connect</button>
      <button id="btnConfig">Configure Robot</button>
      <button id="btnSlam">SLAM &amp; Nav</button>
      <button id="btnFresh">Robot Fresh Wizard</button>
    </div>
    <div class="group">
      <button id="btnReload">Reload</button>
      <button id="btnExternal">Browser ↗</button>
    </div>
  </div>
  <iframe id="studioFrame" src="${iframeUrl}" allow="gamepad *; clipboard-read; clipboard-write"></iframe>
  <script nonce="${nonce}">
    const vscode = acquireVsCodeApi();
    document.getElementById('btnCockpit').addEventListener('click', () => vscode.postMessage({ type: 'navigate', query: '' }));
    document.getElementById('btnBuild').addEventListener('click', () => vscode.postMessage({ type: 'openBuildGuide' }));
    document.getElementById('btnSetup').addEventListener('click', () => vscode.postMessage({ type: 'navigate', query: 'tab=setup' }));
    document.getElementById('btnConfig').addEventListener('click', () => vscode.postMessage({ type: 'navigate', query: 'tab=motor' }));
    document.getElementById('btnSlam').addEventListener('click', () => vscode.postMessage({ type: 'navigate', query: 'tab=slam' }));
    document.getElementById('btnFresh').addEventListener('click', () => vscode.postMessage({ type: 'navigate', query: 'tab=setup&wizard=fresh' }));
    document.getElementById('btnReload').addEventListener('click', () => vscode.postMessage({ type: 'reload' }));
    document.getElementById('btnExternal').addEventListener('click', () => vscode.postMessage({ type: 'openExternal' }));
  </script>
</body>
</html>`;
    }
    renderOfflineFallback(rawUrl) {
        const nonce = String(Date.now());
        return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <style>
    body {
      font-family: var(--vscode-font-family, system-ui, sans-serif);
      background: var(--vscode-editor-background, #0d131a);
      color: var(--vscode-editor-foreground, #e2e8f0);
      padding: 32px;
      line-height: 1.6;
    }
    .card {
      max-width: 660px;
      margin: 40px auto;
      padding: 26px;
      border-radius: 12px;
      border: 1px solid #334155;
      background: #131c26;
    }
    button {
      background: #2563eb;
      color: #fff;
      border: 0;
      padding: 9px 16px;
      border-radius: 6px;
      cursor: pointer;
      margin-right: 10px;
      margin-top: 8px;
      font-weight: 600;
    }
    button.secondary {
      background: #334155;
    }
    code {
      background: #1e293b;
      padding: 2px 6px;
      border-radius: 4px;
    }
  </style>
</head>
<body>
  <div class="card">
    <h2>RoboSkills Studio V0.2 — Local Backend Offline</h2>
    <p>Could not reach <code>${rawUrl}/api/v1/health</code>.</p>
    <p>Click <strong>Start Studio Backend</strong> to auto-launch the unified FastAPI + ROS 2 server, or run <strong>Setup Student Laptop</strong> if this laptop has not been initialized yet.</p>
    <button id="btnStart">Start Studio Backend</button>
    <button id="btnSetup" class="secondary">Setup Student Laptop</button>
    <button id="btnReload" class="secondary">Retry</button>
  </div>
  <script nonce="${nonce}">
    const vscode = acquireVsCodeApi();
    document.getElementById('btnStart').addEventListener('click', () => vscode.postMessage({ type: 'startBackend' }));
    document.getElementById('btnSetup').addEventListener('click', () => vscode.postMessage({ type: 'setupLaptop' }));
    document.getElementById('btnReload').addEventListener('click', () => vscode.postMessage({ type: 'reload' }));
  </script>
</body>
</html>`;
    }
    dispose() {
        StudioPanel.currentPanel = undefined;
        this.panel.dispose();
        while (this.disposables.length) {
            const d = this.disposables.pop();
            if (d) {
                d.dispose();
            }
        }
    }
}
exports.StudioPanel = StudioPanel;
//# sourceMappingURL=studioPanel.js.map