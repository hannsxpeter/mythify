#!/usr/bin/env node
'use strict';

// Packaging entry for `npx @hxp-tools/mythify`.
// No args / install flags -> scripts/install_user.sh
// Anything else -> python3 scripts/mythify.py (the real CLI)

const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const INSTALLER = path.join(ROOT, 'scripts', 'install_user.sh');
const CLI = path.join(ROOT, 'scripts', 'mythify.py');
const PKG = require('../package.json');

const COLORS = {
  reset: '\x1b[0m',
  bold: '\x1b[1m',
  dim: '\x1b[2m',
  cyan: '\x1b[36m',
  green: '\x1b[32m',
  red: '\x1b[31m',
};

const INSTALL_FLAGS = new Set([
  '--project',
  '--prefix',
  '--skills-root',
  '--skip-skills',
  '--skip-mcp',
  '--uninstall',
  '--install',
]);

function c(color, text) {
  return COLORS[color] + text + COLORS.reset;
}

function usage() {
  console.log(`
${c('bold', 'mythify')} ${c('dim', 'v' + PKG.version)}
Plan the work. Check each step.

${c('bold', 'Install')}
  npx @hxp-tools/mythify@latest
  npx @hxp-tools/mythify@latest --project .
  npx @hxp-tools/mythify@latest --uninstall

${c('bold', 'Run the CLI from the package')}
  npx @hxp-tools/mythify@latest doctor
  npx @hxp-tools/mythify@latest status
  npx @hxp-tools/mythify@latest plan create "GOAL" --steps '...'

${c('bold', 'Requirements')}
  Python 3.9+ and a POSIX shell. This npm wrapper also needs Node.js 18+.
`);
}

function wantsInstall(args) {
  if (args.length === 0) {
    return true;
  }
  if (args.includes('--install')) {
    return true;
  }
  return args.some(function (arg) {
    const name = arg.split('=', 1)[0];
    return INSTALL_FLAGS.has(name);
  }) && !args.some(function (arg) {
    return arg === 'status' || arg === 'plan' || arg === 'verify' || arg === 'step'
      || arg === 'route' || arg === 'init' || arg === 'campaign' || arg === 'map'
      || arg === 'outcome' || arg === 'review' || arg === 'memory' || arg === 'lesson'
      || arg === 'report' || arg === 'summary' || arg === 'history' || arg === 'reflect'
      || arg === 'protocol' || arg === 'prompt' || arg === 'loop-fit' || arg === 'logs'
      || arg === 'lineage' || arg === 'trial' || arg === 'mcp';
  });
}

function npxPrefixLength(entries, npmExec, launcherDir, npxBin) {
  const isLauncher = (entry) => entry === launcherDir || entry === npxBin;
  const offset = isLauncher(entries[0]) ? 1 : 0;
  if (!npmExec || !path.isAbsolute(npmExec) || path.basename(npmExec) !== 'npm-cli.js'
      || path.basename(path.dirname(npmExec)) !== 'bin') {
    return offset;
  }

  // npm's script runner prepends each ancestor's node_modules/.bin and its
  // own node-gyp-bin. Match the whole prefix before removing any of these.
  const prefix = [];
  let directory = process.cwd();
  while (true) {
    prefix.push(path.join(directory, 'node_modules', '.bin'));
    const parent = path.dirname(directory);
    if (parent === directory) {
      break;
    }
    directory = parent;
  }
  const npmRoot = path.dirname(path.dirname(npmExec));
  prefix.push(path.join(npmRoot, 'node_modules', '@npmcli', 'run-script', 'lib', 'node-gyp-bin'));
  // Older npm versions place the cache directory after the script runner's prefix.
  if (prefix.every((entry, index) => entry === entries[offset + index])
      && (offset || isLauncher(entries[prefix.length]))) {
    return prefix.length + 1;
  }
  return offset;
}

function doctorEnv(launcher) {
  const env = process.env;
  const nodeModules = path.resolve(ROOT, '..', '..');
  const npxInstall = path.dirname(nodeModules);
  const launcherDir = path.dirname(path.resolve(launcher));
  if (!env.PATH || path.basename(nodeModules) !== 'node_modules'
      || path.basename(path.dirname(npxInstall)) !== '_npx'
      || !/^[a-f0-9]{16}$/.test(path.basename(npxInstall))
      || path.basename(launcherDir) !== '.bin' || path.basename(launcher) !== 'mythify') {
    return env;
  }

  try {
    if (fs.realpathSync(path.dirname(launcherDir)) !== nodeModules
        || !fs.lstatSync(launcherDir).isDirectory()
        || fs.realpathSync(launcher) !== __filename) {
      return env;
    }
  } catch {
    return env;
  }

  const entries = env.PATH.split(path.delimiter);
  const prefix = npxPrefixLength(entries, env.npm_execpath, launcherDir, path.join(nodeModules, '.bin'));
  return prefix ? { ...env, PATH: entries.slice(prefix).join(path.delimiter) } : env;
}

function run(command, args, env = process.env) {
  const result = spawnSync(command, args, {
    stdio: 'inherit',
    env,
  });
  if (result.error) {
    console.error(c('red', String(result.error.message || result.error)));
    return 1;
  }
  return result.status == null ? 1 : result.status;
}

function runCli(args, pythonFlags = [], env = process.env) {
  if (!fs.existsSync(CLI)) {
    console.error(c('red', 'scripts/mythify.py missing from package.'));
    return 2;
  }
  return run('python3', pythonFlags.concat(CLI, args), env);
}

function main(argv) {
  const args = argv.slice(2);
  if (args[0] === 'doctor') {
    return runCli(args, ['-B'], doctorEnv(argv[1]));
  }
  if (args.includes('--help') || args.includes('-h')) {
    usage();
    return 0;
  }
  if (args.includes('--version') || args.includes('-v')) {
    console.log(PKG.version);
    return 0;
  }

  if (wantsInstall(args)) {
    if (process.platform === 'win32') {
      console.error(c('red', 'mythify installer does not support Windows.'));
      console.error('Clone the repository on a POSIX host and run ./scripts/install_user.sh.');
      return 2;
    }
    if (!fs.existsSync(INSTALLER)) {
      console.error(c('red', 'scripts/install_user.sh missing from package.'));
      return 2;
    }
    const installArgs = args.filter(function (arg) {
      return arg !== '--install';
    });
    console.log(c('cyan', 'mythify') + ' ' + c('dim', 'v' + PKG.version));
    const uninstall = installArgs.includes('--uninstall');
    console.log(c('dim', uninstall ? 'Uninstalling Mythify...' : 'Installing Mythify...'));
    console.log('');
    const code = run('sh', [INSTALLER].concat(installArgs));
    if (code === 0 && !uninstall) {
      console.log('');
      console.log(c('green', 'Run mythify status in your project. Keep existing agent instructions.'));
      console.log(c('dim', 'Optional protocol: https://github.com/hannsxpeter/mythify/blob/v' + PKG.version + '/AGENTS.md'));
      console.log(c('dim', 'Docs: ' + (PKG.homepage || 'https://github.com/hannsxpeter/mythify')));
    }
    return code;
  }

  return runCli(args);
}

process.exitCode = main(process.argv);
