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
exports.RoboSkillsClient = void 0;
/**
 * RoboSkills Studio V0.2 — Local FastAPI Backend HTTP Client & Smart Auto-Launcher.
 * Zero external npm runtime dependencies.
 */
const cp = __importStar(require("child_process"));
const fs = __importStar(require("fs"));
const http = __importStar(require("http"));
const os = __importStar(require("os"));
const path = __importStar(require("path"));
const vscode = __importStar(require("vscode"));
class RoboSkillsClient {
    extensionPath;
    constructor(extensionPath) {
        this.extensionPath = extensionPath;
    }
    getBackendUrl() {
        const cfg = vscode.workspace.getConfiguration('roboskills');
        return (cfg.get('backendUrl') || 'http://127.0.0.1:8765').replace(/\/+$/, '');
    }
    getWorkspacePath() {
        const cfg = vscode.workspace.getConfiguration('roboskills');
        const raw = cfg.get('workspacePath') || '~/RoboSkills_Workspace';
        const resolved = raw.startsWith('~/') ? path.join(os.homedir(), raw.slice(2)) : raw;
        if (fs.existsSync(resolved)) {
            return resolved;
        }
        const legacy = path.join(os.homedir(), 'RDMS_Workspace');
        if (fs.existsSync(legacy)) {
            return legacy;
        }
        return resolved;
    }
    findAppRoot() {
        const cfg = vscode.workspace.getConfiguration('roboskills');
        const configured = (cfg.get('appPath') || '').trim();
        const candidates = [];
        if (configured) {
            candidates.push(configured.startsWith('~/') ? path.join(os.homedir(), configured.slice(2)) : configured);
        }
        // Parent of extension dir (when developing or running from repo)
        candidates.push(path.resolve(this.extensionPath, '..'));
        // Open VS Code workspace folders
        for (const wf of vscode.workspace.workspaceFolders || []) {
            candidates.push(wf.uri.fsPath);
            candidates.push(path.join(wf.uri.fsPath, 'RoboSkills_Studio'));
        }
        // Installed workspace app directory
        const ws = this.getWorkspacePath();
        candidates.push(path.join(ws, 'app'));
        candidates.push('/opt/roboskills');
        for (const cand of candidates) {
            if (fs.existsSync(path.join(cand, 'application', 'main.py'))) {
                return cand;
            }
        }
        return undefined;
    }
    findPythonExecutable(appRoot) {
        const ws = this.getWorkspacePath();
        const candidates = [
            path.join(ws, 'bin', 'roboskills-python'),
            path.join(ws, 'bin', 'rdms-python'),
            path.join(ws, 'venv', 'bin', 'python'),
            ...(appRoot ? [path.join(appRoot, '.venv', 'bin', 'python')] : []),
            'python3',
        ];
        for (const c of candidates) {
            if (c === 'python3' || fs.existsSync(c)) {
                return c;
            }
        }
        return 'python3';
    }
    request(method, apiPath, body, timeoutMs = 6000) {
        return new Promise((resolve, reject) => {
            const fullUrl = new URL(apiPath, this.getBackendUrl());
            const payload = body ? JSON.stringify(body) : undefined;
            const req = http.request({
                hostname: fullUrl.hostname,
                port: fullUrl.port || 80,
                path: `${fullUrl.pathname}${fullUrl.search}`,
                method,
                timeout: timeoutMs,
                headers: payload
                    ? {
                        'Content-Type': 'application/json',
                        'Content-Length': Buffer.byteLength(payload),
                    }
                    : undefined,
            }, (res) => {
                let raw = '';
                res.on('data', (chunk) => (raw += chunk));
                res.on('end', () => {
                    try {
                        const parsed = raw ? JSON.parse(raw) : { ok: true };
                        resolve(parsed);
                    }
                    catch {
                        resolve({ ok: (res.statusCode || 500) < 400, raw });
                    }
                });
            });
            req.on('error', (err) => reject(err));
            req.on('timeout', () => {
                req.destroy();
                reject(new Error(`Timeout contacting ${fullUrl.toString()}`));
            });
            if (payload) {
                req.write(payload);
            }
            req.end();
        });
    }
    async getHealth() {
        try {
            return await this.request('GET', '/api/v1/health', undefined, 2500);
        }
        catch (err) {
            return { ok: false, error: err?.message || 'Backend offline' };
        }
    }
    async getRobotProfiles() {
        try {
            return await this.request('GET', '/api/v1/robots/profiles', undefined, 3000);
        }
        catch {
            return null;
        }
    }
    async getBuildCatalog() {
        try {
            return await this.request('GET', '/api/v1/build/catalog', undefined, 3000);
        }
        catch {
            // Fallback: read local manifest.json directly if backend is offline
            const appRoot = this.findAppRoot();
            if (appRoot) {
                const manifestPath = path.join(appRoot, 'building_instructions', 'manifest.json');
                if (fs.existsSync(manifestPath)) {
                    try {
                        const raw = JSON.parse(fs.readFileSync(manifestPath, 'utf-8'));
                        const robots = (raw.robots || []).map((r) => ({
                            ...r,
                            manual_url: `/build-guide/${r.html_entry}`,
                            hero_url: `/build-guide/${r.hero_image}`,
                        }));
                        return {
                            ok: true,
                            default_robot_id: raw.default_robot_id,
                            kit_catalog: raw.kit_catalog,
                            robots,
                        };
                    }
                    catch {
                        return null;
                    }
                }
            }
            return null;
        }
    }
    async ensureBackendRunning() {
        const health = await this.getHealth();
        if (health.ok) {
            return true;
        }
        const cfg = vscode.workspace.getConfiguration('roboskills');
        if (!cfg.get('autoStartBackend', true)) {
            return false;
        }
        const wsPath = this.getWorkspacePath();
        const launcherCandidates = [
            path.join(wsPath, 'bin', 'launch_roboskills.sh'),
            path.join(wsPath, 'bin', 'launch_rdms_dashboard.sh'),
        ];
        let launched = false;
        for (const launcher of launcherCandidates) {
            if (fs.existsSync(launcher)) {
                const child = cp.spawn('bash', [launcher], {
                    detached: true,
                    stdio: 'ignore',
                    env: { ...process.env, ROBOSKILLS_NO_BROWSER: '1', RDMS_NO_BROWSER: '1' },
                });
                child.unref();
                launched = true;
                break;
            }
        }
        // Direct fallback: launch application/main.py from discovered repo root
        if (!launched) {
            const appRoot = this.findAppRoot();
            if (appRoot) {
                const py = this.findPythonExecutable(appRoot);
                const parsedUrl = new URL(this.getBackendUrl());
                const host = parsedUrl.hostname || '127.0.0.1';
                const port = parsedUrl.port || '8765';
                const child = cp.spawn(py, ['-m', 'application.main', '--host', host, '--port', port, '--workspace', wsPath], {
                    cwd: appRoot,
                    detached: true,
                    stdio: 'ignore',
                    env: {
                        ...process.env,
                        ROBOSKILLS_APP_ROOT: appRoot,
                        RDMS_APP_ROOT: appRoot,
                        ROBOSKILLS_WORKSPACE_DIR: wsPath,
                        RDMS_WORKSPACE_DIR: wsPath,
                    },
                });
                child.unref();
                launched = true;
            }
        }
        if (!launched) {
            return false;
        }
        for (let i = 0; i < 25; i++) {
            await new Promise((r) => setTimeout(r, 400));
            const check = await this.getHealth();
            if (check.ok) {
                return true;
            }
        }
        return false;
    }
}
exports.RoboSkillsClient = RoboSkillsClient;
//# sourceMappingURL=backendClient.js.map