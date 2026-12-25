/**
 * RoboSkills Studio V0.2 — Unified VS Code Extension Entry Point.
 *
 * Single main robotics application combining:
 *  - Interactive 3D Robot Building Instructions & Kit 70211 Explorer
 *  - Student Laptop Setup (Online / Offline, ROS 2 Humble, CycloneDDS, VS Code suite)
 *  - Robot Discovery, SSH Connection, Clock Sync & Zero-Internet Robot Fresh Setup Wizard
 *  - Full Hardware Configuration (2WD/4WD/Mecanum/3WD Omni, Sensors, VMX GPIO, ROS 2 YAML gen)
 *  - Live Robot Control (Beginner Digital Twin Cockpit + 10-Tab Pro Console, SLAM/Nav2, VSLAM)
 *  - Software-Interlocked E-STOP & Python Robotics Mission Runner
 */
import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';
import { RoboSkillsClient } from './backendClient';
import { BuildGuidePanel } from './buildGuidePanel';
import { StudioPanel } from './studioPanel';
import {
    ActionsTreeProvider,
    BuildGuideTreeProvider,
    ConfigsTreeProvider,
    MapsAndExamplesTreeProvider,
    StatusTreeProvider,
} from './treeProviders';

let pollTimer: NodeJS.Timeout | undefined;

export function activate(context: vscode.ExtensionContext): void {
    const client = new RoboSkillsClient(context.extensionPath);

    const statusProvider = new StatusTreeProvider(client);
    const actionsProvider = new ActionsTreeProvider();
    const buildProvider = new BuildGuideTreeProvider(client);
    const configsProvider = new ConfigsTreeProvider(client);
    const mapsProvider = new MapsAndExamplesTreeProvider(client);

    context.subscriptions.push(
        vscode.window.registerTreeDataProvider('roboskills.statusView', statusProvider),
        vscode.window.registerTreeDataProvider('roboskills.actionsView', actionsProvider),
        vscode.window.registerTreeDataProvider('roboskills.buildView', buildProvider),
        vscode.window.registerTreeDataProvider('roboskills.configsView', configsProvider),
        vscode.window.registerTreeDataProvider('roboskills.mapsView', mapsProvider)
    );

    // Persistent Status Bar items
    const statusBarRobot = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 102);
    statusBarRobot.command = 'roboskills.openStudio';
    statusBarRobot.tooltip = 'Open RoboSkills Studio V0.2 (Beginner Cockpit + 10-Tab Pro Console)';
    statusBarRobot.text = '$(rocket) RoboSkills: Starting...';
    statusBarRobot.show();

    const statusBarBuild = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 101);
    statusBarBuild.command = 'roboskills.openBuildGuide';
    statusBarBuild.tooltip = 'Open Interactive 3D Robot Building Instructions (WS Base Robot Mecanum)';
    statusBarBuild.text = '$(book) 3D Build Guide';
    statusBarBuild.show();

    const statusBarEstop = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 100);
    statusBarEstop.command = 'roboskills.estop';
    statusBarEstop.tooltip = 'Engage Software-Interlocked E-Stop (zeroes cmd_vel & disables Titan)';
    statusBarEstop.text = '$(stop-circle) E-STOP';
    statusBarEstop.backgroundColor = new vscode.ThemeColor('statusBarItem.errorBackground');
    statusBarEstop.show();

    context.subscriptions.push(statusBarRobot, statusBarBuild, statusBarEstop);

    const refreshTelemetry = async (): Promise<void> => {
        const health = await client.getHealth();
        let live: any = null;
        if (health.ok) {
            try {
                live = await client.request('GET', '/api/v1/status/live', undefined, 3000);
            } catch {
                live = null;
            }
        }
        statusProvider.update(health, live);

        if (!health.ok) {
            statusBarRobot.text = '$(rocket) RoboSkills: Backend Standby';
            statusBarRobot.backgroundColor = undefined;
        } else {
            const batV = live?.ros2_telemetry?.battery?.voltage;
            const batStr = batV != null ? ` | ${batV}V` : '';
            const connStr = health.robot_connected ? health.robot_host : 'No Robot';
            statusBarRobot.text = `$(rocket) RoboSkills: ${connStr}${batStr}`;
            statusBarEstop.text = health.estop_latched ? '$(error) E-STOP ACTIVE' : '$(stop-circle) E-STOP';
        }
    };

    // --- Register All RoboSkills Commands ---
    context.subscriptions.push(
        vscode.commands.registerCommand('roboskills.selectRobot', async () => {
            await client.ensureBackendRunning();
            const profRes = await client.getRobotProfiles();
            const profiles: any[] = profRes?.profiles || [];
            if (!profiles.length) {
                await StudioPanel.createOrShow(context.extensionUri, client, 'tab=robots');
                return;
            }
            const pick = await vscode.window.showQuickPick(
                profiles.map((p) => ({
                    label: p.name,
                    description: `${p.drive_type} • ${p.category}`,
                    detail: p.tagline,
                    robotId: p.id,
                    buildGuideId: p.build_guide_id,
                })),
                { placeHolder: 'Step 1: Select a Studica Robot (auto-presets all parameters) or Custom Robot' }
            );
            if (!pick) {
                return;
            }
            try {
                const res = await client.request('POST', '/api/v1/robots/select', {
                    robot_id: pick.robotId,
                    save_configs: true,
                });
                if (res.ok) {
                    vscode.window.showInformationMessage(
                        `Active Robot set to ${pick.label} — all Kit 70211 & kinematics parameters pre-set!`
                    );
                }
            } catch (err: any) {
                vscode.window.showWarningMessage(`Failed to preset robot: ${err?.message || err}`);
            }
            await StudioPanel.createOrShow(context.extensionUri, client, 'tab=robots');
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.openStudio', async (queryParams = '') => {
            await StudioPanel.createOrShow(context.extensionUri, client, typeof queryParams === 'string' ? queryParams : '');
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.openBuildGuide', async (stepAnchor = '', robotId = '') => {
            await BuildGuidePanel.createOrShow(
                context.extensionUri,
                client,
                typeof stepAnchor === 'string' ? stepAnchor : '',
                typeof robotId === 'string' ? robotId : ''
            );
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.openBuildStep', async () => {
            const catalog = await client.getBuildCatalog();
            const robots = catalog?.robots || [];
            if (!robots.length) {
                return;
            }
            const rPick = await vscode.window.showQuickPick(
                robots.map((r) => ({
                    label: r.name,
                    description: `${r.total_main_steps} steps • ${r.drive_type}`,
                    robot: r,
                })),
                { placeHolder: '1. Choose which Studica robot you are building' }
            );
            if (!rPick) {
                return;
            }
            const robot = rPick.robot;
            const picks: Array<vscode.QuickPickItem & { anchor: string }> = [
                { label: '$(globe) Overview & Exploded 3D Architecture', description: 'Top of manual', anchor: '' },
            ];
            for (const phase of robot.phases || []) {
                for (const s of phase.steps) {
                    picks.push({
                        label: `Step ${String(s.step).padStart(2, '0')}: ${s.title}`,
                        description: `${phase.title} (${s.sub_steps} sub-steps)`,
                        anchor: s.anchor,
                    });
                }
            }
            const choice = await vscode.window.showQuickPick(picks, {
                placeHolder: `2. Select an assembly step for ${robot.name}`,
            });
            if (!choice) {
                return;
            }
            await BuildGuidePanel.createOrShow(context.extensionUri, client, choice.anchor, robot.id);
        }),

        vscode.commands.registerCommand('roboskills.openBuildBom', async () => {
            await StudioPanel.createOrShow(context.extensionUri, client, 'tab=build');
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.setupStudentLaptop', async () => {
            const choice = await vscode.window.showQuickPick(
                [
                    {
                        label: '$(terminal) Run Offline Student Laptop Setup (Zero Internet)',
                        description: 'installers/setup_student_laptop.sh --mode offline',
                        mode: 'offline',
                    },
                    {
                        label: '$(cloud-download) Run Online Student Laptop Setup (ROS 2 + Python + VS Code)',
                        description: 'installers/setup_student_laptop.sh --mode online',
                        mode: 'online',
                    },
                    {
                        label: '$(dashboard) Open Setup & Installation Console Inside Studio',
                        description: 'Visual laptop check, network profile & installer',
                        mode: 'ui',
                    },
                ],
                { placeHolder: 'Choose how to setup this Student Laptop for RoboSkills V0.1' }
            );
            if (!choice) {
                return;
            }
            if (choice.mode === 'ui') {
                await StudioPanel.createOrShow(context.extensionUri, client, 'tab=setup');
                return;
            }
            const appRoot = client.findAppRoot();
            if (!appRoot) {
                vscode.window.showErrorMessage(
                    'Could not locate RoboSkills_Studio repository root. Open the RoboSkills_Studio folder or set roboskills.appPath.'
                );
                return;
            }
            const script = path.join(appRoot, 'installers', 'setup_student_laptop.sh');
            const fallback = path.join(appRoot, 'installers', 'common', 'deploy_student_laptop.sh');
            const targetScript = fs.existsSync(script) ? script : fallback;
            const term = vscode.window.createTerminal({ name: 'RoboSkills Laptop Setup' });
            term.show();
            term.sendText(`bash "${targetScript}" --mode ${choice.mode} --workspace-action preserve`);
        }),

        vscode.commands.registerCommand('roboskills.openFreshWizard', async () => {
            await StudioPanel.createOrShow(context.extensionUri, client, 'tab=setup&wizard=fresh');
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.refreshAll', async () => {
            await buildProvider.refresh();
            configsProvider.refresh();
            mapsProvider.refresh();
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.startBackend', async () => {
            const ok = await vscode.window.withProgress(
                { location: vscode.ProgressLocation.Notification, title: 'Starting RoboSkills Studio V0.2 backend...' },
                () => client.ensureBackendRunning()
            );
            if (ok) {
                vscode.window.showInformationMessage('RoboSkills Studio backend is running on ' + client.getBackendUrl());
                await buildProvider.refresh();
                await refreshTelemetry();
            } else {
                vscode.window.showErrorMessage(
                    'Failed to start RoboSkills backend. Run "RoboSkills: Setup Student Laptop" or check Python/uvicorn.'
                );
            }
        }),

        vscode.commands.registerCommand('roboskills.connectRobot', async () => {
            await client.ensureBackendRunning();
            const host = await vscode.window.showInputBox({
                prompt: 'Enter Studica VMX Robot IP (Dev Ethernet: 172.22.11.2, Hotspot: 10.12.34.2)',
                value: '172.22.11.2',
            });
            if (!host) {
                return;
            }
            try {
                const res = await client.request('POST', '/api/v1/setup/connect', {
                    host: host.trim(),
                    username: 'vmx',
                    port: 22,
                });
                if (res.connected || res.ok) {
                    vscode.window.showInformationMessage(`Connected to Studica Robot at ${host.trim()}.`);
                } else {
                    vscode.window.showWarningMessage(`Robot connection failed: ${res.error || 'SSH unreachable'}`);
                }
            } catch (err: any) {
                vscode.window.showErrorMessage(`Connection error: ${err?.message || err}`);
            }
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.discoverRobot', async () => {
            await client.ensureBackendRunning();
            try {
                const res = await vscode.window.withProgress(
                    { location: vscode.ProgressLocation.Notification, title: 'Scanning network for Studica VMX robots...' },
                    () => client.request('POST', '/api/v1/setup/discover', { scan_subnet: false, verify_identity: true }, 15000)
                );
                const robots: any[] = res?.robots || [];
                if (robots.length === 0) {
                    vscode.window.showWarningMessage(
                        'No Studica robots auto-discovered. Check Ethernet/Wi-Fi or connect manually via IP.'
                    );
                    return;
                }
                const picked = await vscode.window.showQuickPick(
                    robots.map((r) => ({
                        label: `${r.ip} (${r.hostname || 'Studica VMX'})`,
                        description: r.source || 'discovered',
                        ip: r.ip,
                    })),
                    { placeHolder: 'Select discovered Studica robot to connect' }
                );
                if (picked) {
                    const conn = await client.request('POST', '/api/v1/setup/connect', {
                        host: picked.ip,
                        username: 'vmx',
                        port: 22,
                    });
                    if (conn.connected || conn.ok) {
                        vscode.window.showInformationMessage(`Connected to ${picked.ip}!`);
                    } else {
                        vscode.window.showWarningMessage(`SSH connect failed: ${conn.error || 'Check credentials in Setup tab'}`);
                    }
                    await refreshTelemetry();
                }
            } catch (err: any) {
                vscode.window.showErrorMessage(`Robot discovery failed: ${err?.message || err}`);
            }
        }),

        vscode.commands.registerCommand('roboskills.openConfigTab', async () => {
            const pick = await vscode.window.showQuickPick(
                [
                    { label: '1. Student Laptop & Network Setup', tab: 'setup' },
                    { label: '2. Robot Status & Power', tab: 'status' },
                    { label: '3. Motor, Wheels, Gears & Mechanical', tab: 'motor' },
                    { label: '4. RC / Gamepad Controller Mapping', tab: 'controller' },
                    { label: '5. VMX GPIO & Actuators Hardware Test', tab: 'gpio' },
                    { label: '6. Sensors (YDLidar, Orbbec Camera, IMU)', tab: 'sensors' },
                    { label: '7. 2D SLAM Mapping & Nav2 Navigation', tab: 'slam' },
                    { label: '8. 3D Visual SLAM (RTAB-Map)', tab: 'vslam' },
                    { label: '9. ROS 2 Diagnostics & Audit Logs', tab: 'diagnostics' },
                ],
                { placeHolder: 'Open RoboSkills Studio configuration or control tab' }
            );
            if (!pick) {
                return;
            }
            await StudioPanel.createOrShow(context.extensionUri, client, `tab=${pick.tab}`);
        }),

        vscode.commands.registerCommand('roboskills.wakeAllSystems', async () => {
            try {
                await client.ensureBackendRunning();
                const res = await vscode.window.withProgress(
                    { location: vscode.ProgressLocation.Notification, title: 'Waking up Robot Core, LiDAR & Camera (safe standby)...' },
                    () => client.request('POST', '/api/v1/robot/wake-all', {}, 25000)
                );
                if (res.ok) {
                    vscode.window.showInformationMessage('All Studica robot systems are awake and ready!');
                } else {
                    vscode.window.showWarningMessage(`Wake-all completed with notices: ${res.error || JSON.stringify(res)}`);
                }
            } catch (err: any) {
                vscode.window.showErrorMessage(`Wake-all failed: ${err?.message || err}`);
            }
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.estop', async () => {
            try {
                await client.ensureBackendRunning();
                const res = await client.request('POST', '/api/v1/estop/engage');
                vscode.window.showWarningMessage(
                    `RoboSkills Software-Interlocked E-STOP ENGAGED. ${res.safety_notice || ''}`
                );
            } catch (err: any) {
                vscode.window.showErrorMessage(`E-Stop command error: ${err?.message || err}`);
            }
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.resetEstop', async () => {
            try {
                const res = await client.request('POST', '/api/v1/estop/reset');
                if (res.ok) {
                    vscode.window.showInformationMessage('RoboSkills E-Stop latch reset.');
                } else {
                    vscode.window.showWarningMessage(`Cannot reset E-Stop: ${res.error || 'Unknown error'}`);
                }
            } catch (err: any) {
                vscode.window.showErrorMessage(`Reset E-Stop failed: ${err?.message || err}`);
            }
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.robotAction', async () => {
            const pick = await vscode.window.showQuickPick(
                [
                    { label: 'Start Core Stack (studica_control + TF + Drive Bridge)', action: 'start-core', endpoint: 'robot' },
                    { label: 'Stop Core Stack', action: 'stop-core', endpoint: 'robot' },
                    { label: 'Start YDLidar 360° Driver', action: 'start-lidar', endpoint: 'robot' },
                    { label: 'Stop YDLidar Driver', action: 'stop-lidar', endpoint: 'robot' },
                    { label: 'Start 2D SLAM (slam_toolbox)', action: 'start-slam', endpoint: 'robot' },
                    { label: 'Stop 2D SLAM', action: 'stop-slam', endpoint: 'robot' },
                    { label: 'Start Nav2 Autonomous Navigation', action: 'start-nav2', endpoint: 'robot' },
                    { label: 'Stop Nav2', action: 'stop-nav2', endpoint: 'robot' },
                    { label: 'Start Orbbec Gemini E 3D Camera (Robot)', action: 'start-camera', endpoint: 'robot' },
                    { label: 'Start 3D VSLAM (Offloaded Laptop RTAB-Map)', action: 'start-vslam', endpoint: 'vslam' },
                    { label: 'Stop 3D VSLAM (Laptop RTAB-Map)', action: 'stop-vslam', endpoint: 'vslam' },
                    { label: 'Stop All Robot Stacks', action: 'stop-all', endpoint: 'robot' },
                ],
                { placeHolder: 'Select Studica Robot ROS 2 Stack Action' }
            );
            if (!pick) {
                return;
            }
            try {
                await client.ensureBackendRunning();
                let res: any;
                if (pick.endpoint === 'vslam') {
                    res = await client.request(
                        'POST',
                        pick.action === 'start-vslam' ? '/api/v1/vslam/start' : '/api/v1/vslam/stop',
                        undefined,
                        15000
                    );
                } else {
                    res = await client.request('POST', '/api/v1/robot/control', { action: pick.action }, 20000);
                }
                if (res.ok) {
                    vscode.window.showInformationMessage(`Robot action succeeded: ${pick.label}`);
                } else {
                    vscode.window.showWarningMessage(`Robot action warning: ${res.stderr || res.error || JSON.stringify(res)}`);
                }
            } catch (err: any) {
                vscode.window.showErrorMessage(`Action failed: ${err?.message || err}`);
            }
            await refreshTelemetry();
        }),

        vscode.commands.registerCommand('roboskills.generateConfigs', async () => {
            try {
                await client.ensureBackendRunning();
                const push = await vscode.window.showQuickPick(
                    [
                        { label: 'Generate Locally Only', push: false },
                        { label: 'Generate & Push to Connected Robot over SSH', push: true },
                    ],
                    { placeHolder: 'Validate mechanical.yaml + sensors.yaml and generate ROS 2 files' }
                );
                if (!push) {
                    return;
                }
                const res = await client.request(
                    'POST',
                    `/api/v1/config/generate-ros?push_to_robot=${push.push ? 'true' : 'false'}`,
                    undefined,
                    15000
                );
                if (res.ok) {
                    vscode.window.showInformationMessage(
                        `ROS 2 configs generated cleanly${res.pushed_to_robot ? ' and pushed to robot!' : '.'}`
                    );
                } else {
                    vscode.window.showWarningMessage(
                        `Config generation requires Supervisor authorization or failed: ${JSON.stringify(res.detail || res)}`
                    );
                }
            } catch (err: any) {
                vscode.window.showErrorMessage(`Config generation failed: ${err?.message || err}`);
            }
        }),

        vscode.commands.registerCommand('roboskills.newMissionScript', async () => {
            const ws = client.getWorkspacePath();
            const scriptsDir = path.join(ws, 'missions');
            fs.mkdirSync(scriptsDir, { recursive: true });
            const filename = await vscode.window.showInputBox({
                prompt: 'New Python mission filename (saved in workspace missions/)',
                value: 'my_worldskills_mission.py',
            });
            if (!filename) {
                return;
            }
            const cleanName = filename.endsWith('.py') ? filename : `${filename}.py`;
            const targetPath = path.join(scriptsDir, cleanName);
            if (!fs.existsSync(targetPath)) {
                const template = `#!/usr/bin/env python3
"""RoboSkills Studio V0.2 — WorldSkills AMR Python Mission Script."""
from __future__ import annotations

from roboskills_api import StudicaRobot

ALLOW_PHYSICAL_MOTION = False  # Set True ONLY when robot floor area is clear & supervised

with StudicaRobot(host="172.22.11.2") as robot:
    health = robot.health()
    print(f"RoboSkills v{health.version} | Mode: {health.mode} | Battery: {robot.battery.voltage} V")
    print(f"LiDAR front min distance: {robot.lidar.min_distance(-30, 30)} m")

    if ALLOW_PHYSICAL_MOTION and robot.lidar.is_path_clear(min_clearance_m=0.55):
        robot.drive.move_distance(0.50, speed=0.20, confirmed=True)
        robot.drive.turn_angle(90.0, angular_speed=0.45, confirmed=True)
`;
                fs.writeFileSync(targetPath, template, 'utf-8');
            }
            mapsProvider.refresh();
            const doc = await vscode.workspace.openTextDocument(targetPath);
            await vscode.window.showTextDocument(doc);
        }),

        vscode.commands.registerCommand('roboskills.runCurrentScript', async () => {
            const editor = vscode.window.activeTextEditor;
            if (!editor) {
                vscode.window.showWarningMessage('Open a Python script first to run it with RoboSkills.');
                return;
            }
            await editor.document.save();
            const filePath = editor.document.uri.fsPath;
            const appRoot = client.findAppRoot();
            const pyExec = client.findPythonExecutable(appRoot);
            const term = vscode.window.createTerminal({ name: 'RoboSkills Python Runner' });
            term.show();
            const rosSetup = '[ -f /opt/ros/humble/setup.bash ] && source /opt/ros/humble/setup.bash; ';
            const pyPathPrefix = appRoot ? `PYTHONPATH="${appRoot}:\${PYTHONPATH:-}" ` : '';
            term.sendText(`${rosSetup}${pyPathPrefix}"${pyExec}" "${filePath}"`);
        })
    );

    // Start background polling
    const pollMs = vscode.workspace.getConfiguration('roboskills').get<number>('pollIntervalMs', 4000);
    refreshTelemetry();
    pollTimer = setInterval(refreshTelemetry, Math.max(1500, pollMs));
}

export function deactivate(): void {
    if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = undefined;
    }
}
