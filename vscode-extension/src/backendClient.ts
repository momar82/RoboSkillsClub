/**
 * RoboSkills Studio V0.2 — Local FastAPI Backend HTTP Client & Smart Auto-Launcher.
 * Zero external npm runtime dependencies.
 */
import * as cp from 'child_process';
import * as fs from 'fs';
import * as http from 'http';
import * as os from 'os';
import * as path from 'path';
import * as vscode from 'vscode';

export interface StudioHealth {
    ok: boolean;
    platform?: string;
    version?: string;
    build_guides_available?: boolean;
    active_robot_id?: string;
    active_robot_name?: string;
    active_drive_type?: string;
    robot_connected?: boolean;
    robot_host?: string;
    robot_user?: string;
    active_network_profile?: string;
    motion_state?: string;
    estop_latched?: boolean;
    estop_ch8_normal?: boolean | null;
    ros2_running?: boolean;
    titan_connected?: boolean;
    drive_bridge_connected?: boolean;
    active_errors_count?: number;
    error?: string;
}

export interface BuildStepMeta {
    step: number;
    anchor: string;
    title: string;
    sub_steps: number;
    image: string;
}

export interface BuildPhaseMeta {
    id: string;
    title: string;
    steps: BuildStepMeta[];
}

export interface BuildRobotMeta {
    id: string;
    name: string;
    subtitle: string;
    manual_version: string;
    drive_type: string;
    manual_url: string;
    hero_url: string;
    total_main_steps: number;
    total_sub_steps: number;
    unique_part_types: number;
    total_part_instances: number;
    completed_steps?: number[];
    completed_count?: number;
    phases: BuildPhaseMeta[];
}

export interface BuildCatalogResponse {
    ok: boolean;
    default_robot_id?: string;
    kit_catalog?: {
        kit_part_number: string;
        kit_name: string;
        total_line_items: number;
    };
    robots: BuildRobotMeta[];
}

export class RoboSkillsClient {
    constructor(private readonly extensionPath: string) {}

    public getBackendUrl(): string {
        const cfg = vscode.workspace.getConfiguration('roboskills');
        return (cfg.get<string>('backendUrl') || 'http://127.0.0.1:8765').replace(/\/+$/, '');
    }

    public getWorkspacePath(): string {
        const cfg = vscode.workspace.getConfiguration('roboskills');
        const raw = cfg.get<string>('workspacePath') || '~/RoboSkills_Workspace';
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

    public findAppRoot(): string | undefined {
        const cfg = vscode.workspace.getConfiguration('roboskills');
        const configured = (cfg.get<string>('appPath') || '').trim();
        const candidates: string[] = [];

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

    public findPythonExecutable(appRoot?: string): string {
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

    public request<T = any>(
        method: 'GET' | 'POST' | 'PUT',
        apiPath: string,
        body?: Record<string, any>,
        timeoutMs = 6000
    ): Promise<T> {
        return new Promise((resolve, reject) => {
            const fullUrl = new URL(apiPath, this.getBackendUrl());
            const payload = body ? JSON.stringify(body) : undefined;
            const req = http.request(
                {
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
                },
                (res) => {
                    let raw = '';
                    res.on('data', (chunk) => (raw += chunk));
                    res.on('end', () => {
                        try {
                            const parsed = raw ? JSON.parse(raw) : { ok: true };
                            resolve(parsed as T);
                        } catch {
                            resolve({ ok: (res.statusCode || 500) < 400, raw } as unknown as T);
                        }
                    });
                }
            );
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

    public async getHealth(): Promise<StudioHealth> {
        try {
            return await this.request<StudioHealth>('GET', '/api/v1/health', undefined, 2500);
        } catch (err: any) {
            return { ok: false, error: err?.message || 'Backend offline' };
        }
    }

    public async getRobotProfiles(): Promise<any | null> {
        try {
            return await this.request('GET', '/api/v1/robots/profiles', undefined, 3000);
        } catch {
            return null;
        }
    }

    public async getBuildCatalog(): Promise<BuildCatalogResponse | null> {
        try {
            return await this.request<BuildCatalogResponse>('GET', '/api/v1/build/catalog', undefined, 3000);
        } catch {
            // Fallback: read local manifest.json directly if backend is offline
            const appRoot = this.findAppRoot();
            if (appRoot) {
                const manifestPath = path.join(appRoot, 'building_instructions', 'manifest.json');
                if (fs.existsSync(manifestPath)) {
                    try {
                        const raw = JSON.parse(fs.readFileSync(manifestPath, 'utf-8'));
                        const robots = (raw.robots || []).map((r: any) => ({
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
                    } catch {
                        return null;
                    }
                }
            }
            return null;
        }
    }

    public async ensureBackendRunning(): Promise<boolean> {
        const health = await this.getHealth();
        if (health.ok) {
            return true;
        }
        const cfg = vscode.workspace.getConfiguration('roboskills');
        if (!cfg.get<boolean>('autoStartBackend', true)) {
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
                const child = cp.spawn(
                    py,
                    ['-m', 'application.main', '--host', host, '--port', port, '--workspace', wsPath],
                    {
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
                    }
                );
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
