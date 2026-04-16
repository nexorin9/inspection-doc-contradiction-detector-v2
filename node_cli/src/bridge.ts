/**
 * Python Bridge - 调用 Python 后端的封装
 */

import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';

export interface PythonResult {
  stdout: string;
  stderr: string;
  exitCode: number;
}

export interface PythonOptions {
  cwd?: string;
  env?: NodeJS.ProcessEnv;
  timeout?: number; // 超时时间（毫秒）
}

/**
 * 获取项目根目录
 */
export function getProjectRoot(): string {
  return path.resolve(__dirname, '..');
}

/**
 * 调用 Python 脚本
 *
 * @param modulePath Python 模块路径（如 src.cli）
 * @param args Python 模块参数
 * @param options 调用选项
 */
export async function callPythonModule(
  modulePath: string,
  args: string[],
  options: PythonOptions = {}
): Promise<PythonResult> {
  const projectRoot = options.cwd || getProjectRoot();

  return new Promise((resolve, reject) => {
    let stdout = '';
    let stderr = '';
    let timedOut = false;

    const pythonProcess = spawn(
      'python',
      ['-m', modulePath, ...args],
      {
        cwd: projectRoot,
        shell: true,
        env: { ...process.env, ...options.env }
      }
    );

    // 设置超时
    const timeout = options.timeout;
    let timeoutHandle: NodeJS.Timeout | null = null;

    if (timeout && timeout > 0) {
      timeoutHandle = setTimeout(() => {
        timedOut = true;
        pythonProcess.kill('SIGTERM');
        reject(new Error(`Python 进程超时 (${timeout}ms)`));
      }, timeout);
    }

    // 收集 stdout
    if (pythonProcess.stdout) {
      pythonProcess.stdout.on('data', (data: Buffer) => {
        stdout += data.toString();
      });
    }

    // 收集 stderr
    if (pythonProcess.stderr) {
      pythonProcess.stderr.on('data', (data: Buffer) => {
        stderr += data.toString();
      });
    }

    pythonProcess.on('error', (err) => {
      if (timeoutHandle) clearTimeout(timeoutHandle);
      reject(err);
    });

    pythonProcess.on('close', (code) => {
      if (timeoutHandle) clearTimeout(timeoutHandle);
      if (timedOut) return; // 已经通过 reject 处理

      resolve({
        stdout,
        stderr,
        exitCode: code || 0
      });
    });
  });
}

/**
 * 检查 Python 环境是否可用
 */
export async function checkPython(): Promise<{ available: boolean; version: string }> {
  try {
    const result = await callPythonModule('sys', ['--version'], { timeout: 5000 });
    return {
      available: result.exitCode === 0,
      version: result.stdout.trim()
    };
  } catch {
    return {
      available: false,
      version: ''
    };
  }
}

/**
 * 检查项目依赖是否已安装
 */
export async function checkPythonDependencies(): Promise<{ installed: boolean; missing: string[] }> {
  const requirementsPath = path.join(getProjectRoot(), 'requirements.txt');

  if (!fs.existsSync(requirementsPath)) {
    return { installed: true, missing: [] }; // 没有 requirements.txt，假设已安装
  }

  try {
    const result = await callPythonModule(
      'src.config',
      [],
      { timeout: 5000 }
    );
    return {
      installed: result.exitCode === 0,
      missing: []
    };
  } catch {
    return {
      installed: false,
      missing: ['请运行: pip install -r requirements.txt']
    };
  }
}

export default {
  callPythonModule,
  checkPython,
  checkPythonDependencies,
  getProjectRoot
};
