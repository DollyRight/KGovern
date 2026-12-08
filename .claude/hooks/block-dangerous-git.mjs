#!/usr/bin/env node
import { execFileSync } from "child_process";
import fs from "fs";
import path from "path";

function failClosed(msg) {
  process.stderr.write(`BLOCKED: ${msg}\n`);
  process.exit(2);
}

let rawInput = "";
try {
  rawInput = fs.readFileSync(0, "utf8");
} catch {
  failClosed("failed to read hook input from stdin (fail-closed).");
}

let command = "";
try {
  const data = JSON.parse(rawInput);
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    failClosed("failed to parse hook input JSON (fail-closed).");
  }
  const ti = data.tool_input;
  if (!ti || typeof ti !== "object" || Array.isArray(ti) || typeof ti.command !== "string") {
    failClosed("failed to parse hook input JSON (fail-closed).");
  }
  command = ti.command;
} catch {
  failClosed("failed to parse hook input JSON (fail-closed).");
}

if (command.trim() === "") {
  process.exit(0);
}

function block(reason) {
  process.stderr.write(`BLOCKED: ${reason} (command: '${command}').\n`);
  process.exit(2);
}

function resolveShellPath(baseDir, target) {
  const m = /^\/([a-zA-Z])(\/.*)?$/.exec(target);
  if (m && process.platform === "win32") {
    const drive = m[1].toUpperCase() + ":";
    const rest = m[2] || "/";
    return path.win32.resolve(drive + rest);
  }
  if (process.platform === "win32" && /^\/tmp(\/|$)/.test(target)) {
    const tmpRoot = process.env.TEMP || process.env.TMP || process.env.TMPDIR;
    if (tmpRoot) {
      return path.resolve(tmpRoot, target.slice(4).replace(/^\/+/, ""));
    }
  }
  return path.resolve(baseDir, target);
}

function splitShellCommands(input) {
  const tokens = [];
  let cur = "";
  let quote = null;
  let escaped = false;
  const flush = () => {
    if (cur.length > 0) {
      tokens.push({ type: "word", value: cur });
      cur = "";
    }
  };
  for (let i = 0; i < input.length; i++) {
    const ch = input[i];
    if (escaped) {
      cur += ch;
      escaped = false;
      continue;
    }
    if (quote === "'") {
      if (ch === "'") quote = null;
      else cur += ch;
      continue;
    }
    if (quote === '"') {
      if (ch === "\\") {
        escaped = true;
        continue;
      }
      if (ch === '"') {
        quote = null;
        continue;
      }
      cur += ch;
      continue;
    }
    if (ch === "\\") {
      escaped = true;
      continue;
    }
    if (ch === "'" || ch === '"') {
      quote = ch;
      continue;
    }
    if (ch === ";" || ch === "\n" || ch === "\r" || ch === "|" || ch === "&" || ch === "(" || ch === ")" || ch === "{" || ch === "}") {
      flush();
      if ((ch === "|" && input[i + 1] === "|") || (ch === "&" && input[i + 1] === "&")) {
        i++;
      }
      tokens.push({ type: "sep" });
      continue;
    }
    if (/\s/.test(ch)) {
      flush();
      continue;
    }
    cur += ch;
  }
  flush();
  const segments = [];
  let seg = [];
  for (const t of tokens) {
    if (t.type === "sep") {
      if (seg.length > 0) {
        segments.push(seg);
        seg = [];
      }
    } else {
      seg.push(t.value);
    }
  }
  if (seg.length > 0) segments.push(seg);
  return segments;
}

function stripCommandWrappers(seg, currentCwd) {
  let idx = 0;
  let repoCwd = currentCwd;
  let envGitDir = null;
  let envWorkTree = null;

  const applyEnvAssignment = (assign) => {
    const eq = assign.indexOf("=");
    const name = assign.slice(0, eq);
    const val = assign.slice(eq + 1);
    if (name === "GIT_DIR" && val !== "") {
      envGitDir = resolveShellPath(repoCwd, val);
    } else if (name === "GIT_WORK_TREE" && val !== "") {
      envWorkTree = resolveShellPath(repoCwd, val);
    }
  };

  while (idx < seg.length) {
    const tok = seg[idx];
    if (/^[A-Za-z_][A-Za-z0-9_]*=/.test(tok)) {
      applyEnvAssignment(tok);
      idx++;
      continue;
    }
    const base = tok.replace(/\\/g, "/").split("/").pop().toLowerCase();
    if (base === "command") {
      idx++;
      while (idx < seg.length && seg[idx].startsWith("-")) {
        const f = seg[idx];
        idx++;
        if (f === "--") break;
      }
      continue;
    }
    if (base === "env") {
      idx++;
      while (idx < seg.length) {
        const t = seg[idx];
        if (t === "--") {
          idx++;
          break;
        }
        if (t === "-i" || t === "--ignore-environment") {
          envGitDir = null;
          envWorkTree = null;
          idx++;
          continue;
        }
        if (t === "-C" || t === "--chdir") {
          if (idx + 1 < seg.length) {
            repoCwd = resolveShellPath(repoCwd, seg[idx + 1]);
            idx += 2;
            continue;
          }
          idx++;
          continue;
        }
        if (t.startsWith("--chdir=")) {
          repoCwd = resolveShellPath(repoCwd, t.slice("--chdir=".length));
          idx++;
          continue;
        }
        if (t.startsWith("-C") && t.length > 2) {
          repoCwd = resolveShellPath(repoCwd, t.slice(2));
          idx++;
          continue;
        }
        if (t === "-u" || t === "--unset" || t === "-S" || t === "--split-string") {
          idx += 2;
          continue;
        }
        if (/^[A-Za-z_][A-Za-z0-9_]*=/.test(t)) {
          applyEnvAssignment(t);
          idx++;
          continue;
        }
        if (t.startsWith("-")) {
          idx++;
          continue;
        }
        break;
      }
      continue;
    }
    if (base === "exec" || base === "nohup" || base === "time" || base === "builtin") {
      idx++;
      while (idx < seg.length && seg[idx].startsWith("-")) {
        const f = seg[idx];
        if (base === "exec" && f === "-a") {
          idx += 2;
          continue;
        }
        idx++;
        if (f === "--") break;
      }
      continue;
    }
    break;
  }
  return { idx, repoCwd, envGitDir, envWorkTree };
}

function getHeadBranch(repoCwd, gitDirArg) {
  try {
    const opts = { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] };
    if (repoCwd) opts.cwd = repoCwd;
    const args = gitDirArg ? ["--git-dir", gitDirArg, "symbolic-ref", "--short", "HEAD"] : ["symbolic-ref", "--short", "HEAD"];
    return execFileSync("git", args, opts).trim();
  } catch {
    return null;
  }
}

function isProtectedRef(refName) {
  if (!refName) return false;
  let r = refName.trim();
  if (r.startsWith("+")) r = r.slice(1);
  if (r === "main" || r === "master" || r === "refs/heads/main" || r === "refs/heads/master") return true;
  if (r === "*" || r === "refs/heads/*" || r.endsWith("/*")) return true;
  return false;
}

function isDotPath(tok) {
  if (tok === "." || tok === "./" || tok === ".\\") return true;
  return /^(\.\/|\.\\)+$/.test(tok);
}

function checkPush(args, repoCwd, gitDirArg) {
  const valueFlags = new Set(["-o", "--push-option", "--receive-pack", "--exec"]);
  const positional = [];
  let hasDelete = false;
  let hasAllOrMirror = false;
  let hasRepoFlag = false;

  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === "--") {
      positional.push(...args.slice(i + 1));
      break;
    }
    if (
      a === "--force" ||
      a === "-f" ||
      a === "--force-with-lease" ||
      a.startsWith("--force-with-lease=") ||
      a === "--force-if-includes"
    ) {
      block(`force push flag '${a}' is forbidden`);
    }
    if (a.startsWith("--repo=")) {
      hasRepoFlag = true;
      continue;
    }
    if (a === "--repo") {
      hasRepoFlag = true;
      i++;
      continue;
    }
    if (a.startsWith("-o") && a.length > 2) {
      continue;
    }
    if (valueFlags.has(a)) {
      i++;
      continue;
    }
    if (a.startsWith("--push-option=") || a.startsWith("--receive-pack=") || a.startsWith("--exec=")) {
      continue;
    }
    if (a === "--delete") {
      hasDelete = true;
      continue;
    }
    if (a === "--all" || a === "--mirror") {
      hasAllOrMirror = true;
      continue;
    }
    if (a.startsWith("-") && !a.startsWith("--") && a.length >= 2) {
      const flags = a.slice(1);
      if (flags.includes("f")) {
        block(`force push short flag '${a}' is forbidden`);
      }
      if (flags.includes("d")) {
        hasDelete = true;
      }
      continue;
    }
    if (a.startsWith("-")) {
      continue;
    }
    positional.push(a);
  }

  if (hasAllOrMirror) {
    block("pushing --all or --mirror may affect protected branches");
  }

  const refspecs = hasRepoFlag ? positional : positional.slice(1);
  if (refspecs.length === 0) {
    const headBranch = getHeadBranch(repoCwd, gitDirArg);
    if (headBranch === "main" || headBranch === "master" || headBranch === null) {
      if (headBranch === null) {
        block("implicit git push blocked because HEAD branch could not be verified (fail-closed)");
      } else {
        block(`implicit git push on protected branch '${headBranch}' is forbidden`);
      }
    }
    return;
  }

  for (const rs of refspecs) {
    if (rs.startsWith("+")) {
      block(`force push refspec '${rs}' is forbidden`);
    }
    if (rs === ":") {
      block("matching push refspec ':' may affect protected branches");
    }
    if (rs.includes(":")) {
      const colonIdx = rs.indexOf(":");
      const src = rs.slice(0, colonIdx);
      const dst = rs.slice(colonIdx + 1);
      if (isProtectedRef(dst)) {
        block(`push target '${rs}' targets protected branch`);
      }
      if (dst === "HEAD") {
        const headBranch = getHeadBranch(repoCwd, gitDirArg);
        if (headBranch === "main" || headBranch === "master" || headBranch === null) {
          block(`push target '${rs}' resolves to protected or unknown HEAD`);
        }
      }
      if (dst === "" && src !== "") {
        if (isProtectedRef(src)) {
          block(`push refspec '${rs}' targets protected branch`);
        }
        if (src === "HEAD") {
          const headBranch = getHeadBranch(repoCwd, gitDirArg);
          if (headBranch === "main" || headBranch === "master" || headBranch === null) {
            block(`push refspec '${rs}' targets protected or unknown HEAD`);
          }
        }
      }
    } else {
      if (isProtectedRef(rs)) {
        block(`push target '${rs}' is a protected branch`);
      }
      if (rs === "HEAD") {
        if (hasDelete) {
          block("deleting remote HEAD or current branch via '--delete HEAD' is forbidden");
        }
        const headBranch = getHeadBranch(repoCwd, gitDirArg);
        if (headBranch === "main" || headBranch === "master" || headBranch === null) {
          block("pushing HEAD while on protected or unknown branch is forbidden");
        }
      }
    }
  }
}

function checkBranch(subArgs) {
  let hasDelete = false;
  let hasForce = false;
  for (const a of subArgs) {
    if (a === "--") break;
    if (a === "-D") {
      block("git branch -D is forbidden");
    }
    if (a === "--delete" || a === "-d") hasDelete = true;
    if (a === "--force" || a === "-f") hasForce = true;
    if (a.startsWith("-") && !a.startsWith("--") && a.length > 2) {
      const flags = a.slice(1);
      if (flags.includes("D")) {
        block(`git branch ${a} is forbidden`);
      }
      if (flags.includes("d")) hasDelete = true;
      if (flags.includes("f")) hasForce = true;
    }
  }
  if (hasDelete && hasForce) {
    block("git branch --delete --force (-df) is forbidden");
  }
}

function checkReset(subArgs) {
  for (const a of subArgs) {
    if (a === "--") break;
    if (a === "--hard") {
      block("git reset --hard is forbidden");
    }
    if (a.startsWith("--hard=")) {
      block("git reset --hard is forbidden");
    }
  }
}

function checkClean(subArgs) {
  for (const a of subArgs) {
    if (a === "--") break;
    if (a === "--force" || (a.startsWith("-") && !a.startsWith("--") && a.slice(1).includes("f"))) {
      block(`git clean ${a} is forbidden`);
    }
  }
}

function checkDiscardPath(sub, subArgs) {
  let afterDashDash = false;
  for (const a of subArgs) {
    if (a === "--") {
      afterDashDash = true;
      continue;
    }
    if (!afterDashDash && a.startsWith("-")) continue;
    if (isDotPath(a)) {
      block(`git ${sub} . is forbidden`);
    }
  }
}

let currentCwd = process.cwd();
const segments = splitShellCommands(command);
for (const seg of segments) {
  const { idx, repoCwd: wrappedCwd, envGitDir } = stripCommandWrappers(seg, currentCwd);
  if (idx >= seg.length) continue;
  const bin = seg[idx].replace(/\\/g, "/").split("/").pop().toLowerCase();
  if (bin === "cd" && idx + 1 < seg.length && !seg[idx + 1].startsWith("-")) {
    currentCwd = resolveShellPath(currentCwd, seg[idx + 1]);
    continue;
  }
  if (bin !== "git" && bin !== "git.exe") continue;

  let i = idx + 1;
  let repoCwd = wrappedCwd;
  let gitDirArg = envGitDir;
  const skipNextOpts = new Set(["-c", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env"]);
  while (i < seg.length) {
    const tok = seg[i];
    if (tok === "-C" && i + 1 < seg.length) {
      repoCwd = resolveShellPath(repoCwd, seg[i + 1]);
      i += 2;
      continue;
    }
    if (tok.startsWith("-C") && tok.length > 2) {
      repoCwd = resolveShellPath(repoCwd, tok.slice(2));
      i++;
      continue;
    }
    if (tok === "--git-dir" && i + 1 < seg.length) {
      gitDirArg = resolveShellPath(repoCwd, seg[i + 1]);
      i += 2;
      continue;
    }
    if (tok.startsWith("--git-dir=")) {
      gitDirArg = resolveShellPath(repoCwd, tok.slice("--git-dir=".length));
      i++;
      continue;
    }
    if (tok === "--") {
      i++;
      break;
    }
    if (skipNextOpts.has(tok)) {
      i += 2;
      continue;
    }
    if (tok.startsWith("-")) {
      i++;
      continue;
    }
    break;
  }
  if (i >= seg.length) continue;
  const sub = seg[i];
  const subArgs = seg.slice(i + 1);

  if (sub === "push") {
    checkPush(subArgs, repoCwd, gitDirArg);
  } else if (sub === "reset") {
    checkReset(subArgs);
  } else if (sub === "clean") {
    checkClean(subArgs);
  } else if (sub === "branch") {
    checkBranch(subArgs);
  } else if (sub === "checkout" || sub === "restore") {
    checkDiscardPath(sub, subArgs);
  }
}

process.exit(0);
