/**
 * RoboSkills Studio V0.2 — VS Code Sidebar TreeView Providers.
 * Provides 5 unified views:
 *   1. Robot & Live Telemetry
 *   2. Quick Command Center
 *   3. 3D Building Instructions & Kit 70211 Explorer
 *   4. Robot Configurations (YAML)
 *   5. Missions, Maps & Python SDK
 */
import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';
import { BuildCatalogResponse, BuildPhaseMeta, RoboSkillsClient, StudioHealth } from './backendClient';

class StudioItem extends vscode.TreeItem {
    public readonly children?: StudioItem[];

    constructor(
        label: string,
        description?: string,
        iconId?: string,
        command?: vscode.Command,
        collapsibleState: vscode.TreeItemCollapsibleState = vscode.TreeItemCollapsibleState.None,
        children?: StudioItem[]
    ) {
        super(label, collapsibleState);
        if (description) {
            this.description = description;
        }
        if (iconId) {
            this.iconPath = new vscode.ThemeIcon(iconId);
        }
        if (command) {
            this.command = command;
        }
        this.children = children;
    }
}

export class StatusTreeProvider implements vscode.TreeDataProvider<StudioItem> {
    private readonly _onDidChangeTreeData = new vscode.EventEmitter<StudioItem | undefined | void>();
    public readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

    private lastHealth: StudioHealth = { ok: false };
    private lastLive: any = null;

    constructor(private readonly client: RoboSkillsClient) {}

    public update(health: StudioHealth, live: any): void {
        this.lastHealth = health;
        this.lastLive = live;
        this._onDidChangeTreeData.fire();
    }

    public getTreeItem(el: StudioItem): vscode.TreeItem {
        return el;
    }

    public getChildren(): StudioItem[] {
        if (!this.lastHealth.ok) {
            return [
                new StudioItem('Studio Backend', 'Offline (click to start)', 'warning', {
                    command: 'roboskills.startBackend',
                    title: 'Start Backend',
                }),
                new StudioItem('Workspace', this.client.getWorkspacePath(), 'folder'),
                new StudioItem('3D Building Guide', 'Available offline', 'book', {
                    command: 'roboskills.openBuildGuide',
                    title: 'Open 3D Building Guide',
                }),
            ];
        }

        const tel = this.lastLive?.ros2_telemetry || {};
        const bat = tel.battery || {};
        const imu = tel.imu || {};
        const batText =
            bat.voltage != null
                ? `${bat.voltage} V${bat.percentage != null ? ` (${bat.percentage}%)` : ''}`
                : 'No telemetry';
        const imuText = imu.yaw_deg != null ? `Yaw ${imu.yaw_deg}°` : 'Waiting for /imu';

        return [
            new StudioItem(
                'RoboSkills Studio',
                `v${this.lastHealth.version || '0.2.0'}`,
                'rocket',
                { command: 'roboskills.openStudio', title: 'Open Studio' }
            ),
            new StudioItem(
                'Active Robot',
                `${this.lastHealth.active_robot_name || 'WS Base Robot Mecanum'} (${this.lastHealth.active_drive_type || '4wd_mecanum'})`,
                'circuit-board',
                { command: 'roboskills.selectRobot', title: 'Select Robot Preset' }
            ),
            new StudioItem(
                'Robot SSH',
                this.lastHealth.robot_connected
                    ? `Connected (${this.lastHealth.robot_host})`
                    : `Disconnected (${this.lastHealth.robot_host || '172.22.11.2'})`,
                this.lastHealth.robot_connected ? 'pass-filled' : 'plug',
                { command: 'roboskills.connectRobot', title: 'Connect Robot' }
            ),
            new StudioItem(
                'Network Profile',
                this.lastHealth.active_network_profile || 'development',
                'radio-tower'
            ),
            new StudioItem(
                'ROS 2 Humble',
                this.lastHealth.ros2_running ? 'Bridge Active' : 'Offline / Standby',
                this.lastHealth.ros2_running ? 'pulse' : 'circle-slash'
            ),
            new StudioItem(
                'E-Stop Interlock',
                this.lastHealth.estop_latched ? 'ENGAGED (STOPPED)' : 'Ready (Ch 8 Signal)',
                this.lastHealth.estop_latched ? 'error' : 'shield',
                {
                    command: this.lastHealth.estop_latched ? 'roboskills.resetEstop' : 'roboskills.estop',
                    title: 'Toggle E-Stop',
                }
            ),
            new StudioItem('Battery', batText, 'zap'),
            new StudioItem('NavX IMU', imuText, 'compass'),
        ];
    }
}

export class ActionsTreeProvider implements vscode.TreeDataProvider<StudioItem> {
    public getTreeItem(el: StudioItem): vscode.TreeItem {
        return el;
    }

    public getChildren(): StudioItem[] {
        return [
            new StudioItem('1. Select Robot & Kit 70211 Config', '9 Modular AMR Robots + Custom Robot', 'circuit-board', {
                command: 'roboskills.selectRobot',
                title: 'Select Robot',
            }),
            new StudioItem('2. 3D Robot Building Instructions', 'All 9 Imported STEP Assemblies', 'book', {
                command: 'roboskills.openBuildGuide',
                title: 'Open 3D Building Instructions',
            }),
            new StudioItem('Open Unified Robotics Studio', 'Beginner Cockpit + 11-Tab Pro', 'dashboard', {
                command: 'roboskills.openStudio',
                title: 'Open Studio',
            }),
            new StudioItem('Setup Student Laptop', 'ROS 2 + Python SDK + VS Code', 'desktop-download', {
                command: 'roboskills.setupStudentLaptop',
                title: 'Setup Student Laptop',
            }),
            new StudioItem('Connect / Discover Robot', 'mDNS + ARP + SSH', 'plug', {
                command: 'roboskills.connectRobot',
                title: 'Connect Robot',
            }),
            new StudioItem('Robot Clean & Fresh Setup Wizard', 'Zero-internet ARM64 deploy', 'wrench', {
                command: 'roboskills.openFreshWizard',
                title: 'Open Fresh Wizard',
            }),
            new StudioItem('Configure Robot Hardware...', 'Drive / Wheels / Sensors / GPIO', 'sliders', {
                command: 'roboskills.openConfigTab',
                title: 'Configure Robot',
            }),
            new StudioItem('Wake Up All Systems', 'Core + LiDAR + Camera (Safe)', 'zap', {
                command: 'roboskills.wakeAllSystems',
                title: 'Wake Up All Systems',
            }),
            new StudioItem('Control Robot ROS 2 Stack...', 'Core / LiDAR / SLAM / VSLAM / Nav2', 'play-circle', {
                command: 'roboskills.robotAction',
                title: 'Robot Stack Action',
            }),
            new StudioItem('New Python Mission Script', 'rdms_api / roboskills template', 'new-file', {
                command: 'roboskills.newMissionScript',
                title: 'New Mission Script',
            }),
            new StudioItem('EMERGENCY STOP (SW Interlock)', 'Zero cmd_vel + Disable Titan', 'stop-circle', {
                command: 'roboskills.estop',
                title: 'Emergency Stop',
            }),
        ];
    }
}

export class BuildGuideTreeProvider implements vscode.TreeDataProvider<StudioItem> {
    private readonly _onDidChangeTreeData = new vscode.EventEmitter<StudioItem | undefined | void>();
    public readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

    private catalog: BuildCatalogResponse | null = null;

    constructor(private readonly client: RoboSkillsClient) {}

    public async refresh(): Promise<void> {
        this.catalog = await this.client.getBuildCatalog();
        this._onDidChangeTreeData.fire();
    }

    public getTreeItem(el: StudioItem): vscode.TreeItem {
        return el;
    }

    public async getChildren(element?: StudioItem): Promise<StudioItem[]> {
        if (element?.children) {
            return element.children;
        }
        if (!this.catalog) {
            this.catalog = await this.client.getBuildCatalog();
        }
        const robots = this.catalog?.robots || [];
        const items: StudioItem[] = [
            new StudioItem(
                'Kit 70211 Full Catalog & BOM Explorer',
                `${robots.length} Robots • 141 Kit 70211 Items`,
                'package',
                {
                    command: 'roboskills.openBuildBom',
                    title: 'Open BOM & Kit Catalog',
                }
            ),
        ];

        for (const robot of robots) {
            const completed = new Set(robot.completed_steps || []);
            const robotChildren: StudioItem[] = [
                new StudioItem(
                    'Open Interactive 3D Manual',
                    `${robot.total_main_steps} steps • ${robot.unique_part_types} parts`,
                    'globe',
                    {
                        command: 'roboskills.openBuildGuide',
                        title: `Open ${robot.name}`,
                        arguments: ['', robot.id],
                    }
                ),
            ];
            for (const phase of (robot.phases || []) as BuildPhaseMeta[]) {
                const stepItems = phase.steps.map((s) => {
                    const isDone = completed.has(s.step);
                    return new StudioItem(
                        `Step ${String(s.step).padStart(2, '0')}: ${s.title}`,
                        `${s.sub_steps} sub-steps${isDone ? ' ✓' : ''}`,
                        isDone ? 'pass-filled' : 'circle-outline',
                        {
                            command: 'roboskills.openBuildGuide',
                            title: `Open Step ${s.step}`,
                            arguments: [s.anchor, robot.id],
                        }
                    );
                });
                robotChildren.push(
                    new StudioItem(
                        phase.title,
                        `${phase.steps.length} steps`,
                        'layers',
                        undefined,
                        vscode.TreeItemCollapsibleState.Collapsed,
                        stepItems
                    )
                );
            }
            items.push(
                new StudioItem(
                    robot.name,
                    `${robot.total_main_steps} steps (${robot.drive_type})`,
                    'book',
                    undefined,
                    vscode.TreeItemCollapsibleState.Collapsed,
                    robotChildren
                )
            );
        }

        return items;
    }
}

export class ConfigsTreeProvider implements vscode.TreeDataProvider<StudioItem> {
    private readonly _onDidChangeTreeData = new vscode.EventEmitter<StudioItem | undefined | void>();
    public readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

    constructor(private readonly client: RoboSkillsClient) {}

    public refresh(): void {
        this._onDidChangeTreeData.fire();
    }

    public getTreeItem(el: StudioItem): vscode.TreeItem {
        return el;
    }

    public getChildren(): StudioItem[] {
        const ws = this.client.getWorkspacePath();
        const appRoot = this.client.findAppRoot();
        const cfgDir = path.join(ws, 'config', 'user');
        const files = [
            { name: 'mechanical.yaml', fallback: 'robot/configuration/mechanical.yaml', desc: 'Drive type, wheels, chassis' },
            { name: 'sensors.yaml', fallback: 'robot/configuration/sensors.yaml', desc: 'LiDAR, Camera, IMU extrinsics' },
            { name: 'hardware_io.yaml', fallback: 'robot/configuration/hardware_io.yaml', desc: 'Titan CAN 42, VMX DIO pins' },
            { name: 'network_profiles.yaml', fallback: 'application/configuration/network_profiles.yaml', desc: 'Dev Ethernet / Comp Hotspot' },
            { name: 'controller_profiles.yaml', fallback: 'application/configuration/controller_profiles.yaml', desc: 'Gamepad / RC mappings' },
        ];

        const items: StudioItem[] = files.map((f) => {
            const userPath = path.join(cfgDir, f.name);
            const fallbackPath = appRoot ? path.join(appRoot, f.fallback) : '';
            const target = fs.existsSync(userPath)
                ? userPath
                : fallbackPath && fs.existsSync(fallbackPath)
                  ? fallbackPath
                  : '';
            const labelDesc = fs.existsSync(userPath)
                ? f.desc
                : target
                  ? `${f.desc} (default)`
                  : '(not initialized)';

            return new StudioItem(
                f.name,
                labelDesc,
                'file-code',
                target
                    ? {
                          command: 'vscode.open',
                          title: `Open ${f.name}`,
                          arguments: [vscode.Uri.file(target)],
                      }
                    : undefined
            );
        });

        items.push(
            new StudioItem('Validate & Generate ROS 2 Files', 'studica / slam / nav2 / URDF', 'gear', {
                command: 'roboskills.generateConfigs',
                title: 'Generate ROS 2 Configs',
            })
        );
        return items;
    }
}

export class MapsAndExamplesTreeProvider implements vscode.TreeDataProvider<StudioItem> {
    private readonly _onDidChangeTreeData = new vscode.EventEmitter<StudioItem | undefined | void>();
    public readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

    constructor(private readonly client: RoboSkillsClient) {}

    public refresh(): void {
        this._onDidChangeTreeData.fire();
    }

    public getTreeItem(el: StudioItem): vscode.TreeItem {
        return el;
    }

    public getChildren(): StudioItem[] {
        const ws = this.client.getWorkspacePath();
        const appRoot = this.client.findAppRoot();
        const items: StudioItem[] = [];

        const userMissions = path.join(ws, 'missions');
        if (fs.existsSync(userMissions)) {
            const scripts = fs
                .readdirSync(userMissions)
                .filter((f) => f.endsWith('.py'))
                .sort();
            for (const s of scripts) {
                items.push(
                    new StudioItem(s, 'My Mission', 'rocket', {
                        command: 'vscode.open',
                        title: `Open ${s}`,
                        arguments: [vscode.Uri.file(path.join(userMissions, s))],
                    })
                );
            }
        }

        const examplesDirs = [
            path.join(ws, 'app', 'rdms_api', 'examples'),
            ...(appRoot ? [path.join(appRoot, 'rdms_api', 'examples')] : []),
        ];
        const seenExamples = new Set<string>();
        for (const examplesDir of examplesDirs) {
            if (!fs.existsSync(examplesDir)) {
                continue;
            }
            const scripts = fs
                .readdirSync(examplesDir)
                .filter((f) => f.endsWith('.py'))
                .sort();
            for (const s of scripts) {
                if (seenExamples.has(s)) {
                    continue;
                }
                seenExamples.add(s);
                items.push(
                    new StudioItem(s, 'SDK Example', 'symbol-method', {
                        command: 'vscode.open',
                        title: `Open ${s}`,
                        arguments: [vscode.Uri.file(path.join(examplesDir, s))],
                    })
                );
            }
        }

        const mapsDir = path.join(ws, 'maps');
        if (fs.existsSync(mapsDir)) {
            const maps = fs
                .readdirSync(mapsDir)
                .filter((f) => f.endsWith('.yaml'))
                .sort();
            for (const m of maps) {
                items.push(
                    new StudioItem(m, 'Saved 2D SLAM map', 'map', {
                        command: 'vscode.open',
                        title: `Open ${m}`,
                        arguments: [vscode.Uri.file(path.join(mapsDir, m))],
                    })
                );
            }
        }

        if (items.length === 0) {
            items.push(
                new StudioItem('Create your first Python mission...', 'Click to scaffold', 'new-file', {
                    command: 'roboskills.newMissionScript',
                    title: 'New Mission Script',
                })
            );
        }
        return items;
    }
}
