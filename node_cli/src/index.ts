/**
 * Node.js CLI 包装器主入口
 *
 * 调用 Python 后端 inspection-detector CLI，输出相同结果。
 */

import { Command } from 'commander';
import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import chalk from 'chalk';
import ora from 'ora';

interface CLIOptions {
  input: string;
  output: string;
  format?: string;
  useLlm?: boolean;
  mock?: boolean;
  recursive?: boolean;
  extensions?: string;
  forceOcr?: boolean;
  ocrLanguage?: string;
  parallel?: number;
  verbose?: boolean;
  quiet?: boolean;
  config?: string;
}

/**
 * 获取项目根目录
 * dist/index.js 在 node_cli/dist/ 下，需要向上两级到达项目根目录
 */
function getProjectRoot(): string {
  return path.resolve(__dirname, '../..');
}

/**
 * 获取 Python 后端的绝对路径
 */
function getPythonScript(): string {
  const projectRoot = getProjectRoot();
  const pythonMain = path.join(projectRoot, 'src', 'main.py');
  return pythonMain;
}

/**
 * 构建 Python CLI 参数
 */
function buildPythonArgs(options: CLIOptions): string[] {
  const args: string[] = ['-m', 'src.cli'];

  args.push('-i', options.input);
  args.push('-o', options.output);

  if (options.format && options.format !== 'md') {
    args.push('-f', options.format);
  }

  if (options.useLlm) {
    args.push('--use-llm');
  }

  if (options.mock) {
    args.push('--mock');
  }

  if (options.recursive === false) {
    args.push('--no-recursive');
  } else {
    args.push('--recursive');
  }

  if (options.extensions) {
    args.push('--extensions', options.extensions);
  }

  if (options.forceOcr) {
    args.push('--force-ocr');
  }

  if (options.ocrLanguage) {
    args.push('--ocr-language', options.ocrLanguage);
  }

  if (options.parallel && options.parallel > 1) {
    args.push('--parallel', String(options.parallel));
  }

  if (options.verbose) {
    args.push('-v');
  }

  if (options.quiet) {
    args.push('-q');
  }

  if (options.config) {
    args.push('--config', options.config);
  }

  return args;
}

/**
 * 检查 Python 环境
 */
async function checkPythonEnvironment(): Promise<boolean> {
  return new Promise((resolve) => {
    const pythonProcess = spawn('python', ['--version'], { shell: true });
    pythonProcess.on('error', () => {
      console.error(chalk.red('错误: 未找到 Python 环境'));
      console.error(chalk.yellow('请确保已安装 Python 3.8+'));
      resolve(false);
    });
    pythonProcess.on('close', (code) => {
      resolve(code === 0);
    });
  });
}

/**
 * 检查项目依赖
 */
async function checkDependencies(): Promise<boolean> {
  const projectRoot = getProjectRoot();
  const requirementsPath = path.join(projectRoot, 'requirements.txt');

  if (!fs.existsSync(requirementsPath)) {
    console.warn(chalk.yellow('警告: 未找到 requirements.txt，依赖可能未安装'));
    return true; // 不强制退出
  }

  return true;
}

/**
 * 运行 Python 后端
 */
async function runPythonBackend(args: string[], options: CLIOptions): Promise<number> {
  const projectRoot = getProjectRoot();

  return new Promise((resolve, reject) => {
    // args 格式: ['-m', 'src.cli', '-i', input, '-o', output, ...]
    // 直接传递给 spawn: python -m src.cli -i input -o output ...
    const pythonProcess = spawn('python', args, {
      cwd: projectRoot,
      shell: true,
      stdio: 'inherit'
    });

    pythonProcess.on('error', (err) => {
      console.error(chalk.red('启动 Python 进程失败:'), err.message);
      reject(err);
    });

    pythonProcess.on('close', (code) => {
      resolve(code || 0);
    });
  });
}

/**
 * 主程序入口
 */
async function main() {
  const program = new Command();

  program
    .name('inspection-detector')
    .description('迎检材料跨文档矛盾智能检测器 v2 - Node.js CLI 包装器')
    .version('2.0.0')
    .requiredOption('-i, --input <path>', '输入目录路径或文件列表')
    .requiredOption('-o, --output <path>', '输出报告路径')
    .option('-f, --format <format>', '报告格式 (md/json/html/all)', 'md')
    .option('--use-llm', '启用 LLM 语义矛盾检测（需配置 API Key）')
    .option('--mock', 'Mock 模式：跳过 LLM，使用预设矛盾进行演示')
    .option('--no-recursive', '不递归处理子目录')
    .option('--extensions <exts>', '指定处理的文件扩展名，逗号分隔')
    .option('--force-ocr', '强制对所有文档使用 OCR')
    .option('--ocr-language <lang>', 'OCR 语言设置 (ch/en/ch_cht)', 'ch')
    .option('--parallel <num>', '并发处理文档数', '1')
    .option('-v, --verbose', '输出详细日志')
    .option('-q, --quiet', '仅输出最终报告路径')
    .option('--config <path>', '配置文件路径', 'config.yaml');

  program.parse(process.argv);

  const options = program.opts() as CLIOptions;

  // 转换为数组形式（兼容命令行参数构建）
  const opts = {
    input: options.input,
    output: options.output,
    format: options.format,
    useLlm: options.useLlm,
    mock: options.mock,
    recursive: options.recursive,
    extensions: options.extensions,
    forceOcr: options.forceOcr,
    ocrLanguage: options.ocrLanguage,
    parallel: options.parallel ? parseInt(String(options.parallel), 10) : 1,
    verbose: options.verbose,
    quiet: options.quiet,
    config: options.config
  };

  // 检查环境
  const spinner = ora('检查环境...').start();

  const pythonOk = await checkPythonEnvironment();
  if (!pythonOk) {
    spinner.fail('Python 环境检查失败');
    process.exit(1);
  }

  await checkDependencies();
  spinner.succeed('环境检查完成');

  // 构建参数
  const args = buildPythonArgs(opts);

  // 运行 Python 后端
  if (opts.verbose) {
    console.log(chalk.gray(`调用 Python: python ${args.join(' ')}`));
  }

  const exitCode = await runPythonBackend(args, opts);
  process.exit(exitCode);
}

// 导出供测试使用
export { main, runPythonBackend, buildPythonArgs, getPythonScript };

// 运行主程序
main().catch((err) => {
  console.error(chalk.red('未预期的错误:'), err);
  process.exit(1);
});
