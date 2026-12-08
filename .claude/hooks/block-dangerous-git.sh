#!/usr/bin/env bash
set -u

INPUT=$(cat || true)

parse_command_node() {
  node -e '
    let raw = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", (chunk) => { raw += chunk; });
    process.stdin.on("end", () => {
      try {
        const data = JSON.parse(raw);
        if (!data || typeof data !== "object" || Array.isArray(data)) process.exit(1);
        const ti = data.tool_input;
        if (!ti || typeof ti !== "object" || Array.isArray(ti)) process.exit(1);
        if (typeof ti.command !== "string") process.exit(1);
        process.stdout.write(ti.command);
      } catch {
        process.exit(1);
      }
    });
  '
}

parse_command_python() {
  local py_bin="$1"
  "$py_bin" -c '
import json, sys
try:
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        sys.exit(1)
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        sys.exit(1)
    cmd = ti.get("command")
    if not isinstance(cmd, str):
        sys.exit(1)
    sys.stdout.write(cmd)
except Exception:
    sys.exit(1)
'
}

parse_command_jq() {
  jq -e -j '.tool_input.command | strings'
}

extract_command() {
  local payload="$1"
  local cmd=""
  if command -v node >/dev/null 2>&1; then
    if cmd=$(printf '%s' "$payload" | parse_command_node 2>/dev/null); then
      printf '%s' "$cmd"
      return 0
    fi
    return 1
  fi
  if command -v python >/dev/null 2>&1 && python -c "import sys" >/dev/null 2>&1; then
    if cmd=$(printf '%s' "$payload" | parse_command_python python 2>/dev/null); then
      printf '%s' "$cmd"
      return 0
    fi
    return 1
  fi
  if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1; then
    if cmd=$(printf '%s' "$payload" | parse_command_python python3 2>/dev/null); then
      printf '%s' "$cmd"
      return 0
    fi
    return 1
  fi
  if command -v jq >/dev/null 2>&1; then
    if cmd=$(printf '%s' "$payload" | parse_command_jq 2>/dev/null); then
      printf '%s' "$cmd"
      return 0
    fi
    return 1
  fi
  return 1
}

if ! COMMAND=$(extract_command "$INPUT"); then
  echo "BLOCKED: failed to parse hook input JSON (fail-closed)." >&2
  exit 2
fi

if [ -z "${COMMAND//[[:space:]]/}" ]; then
  exit 0
fi

block() {
  echo "BLOCKED: $1 (command: '$COMMAND')." >&2
  exit 2
}

check_git_segment_node() {
  node -e '
    const { execFileSync } = require("child_process");
    const path = require("path");
    const cmdStr = process.argv[1];

    function resolveShellPath(baseDir, target) {
      const m = /^\/([a-zA-Z])(\/.*)?$/.exec(target);
      if (m && process.platform === "win32") {
        const drive = m[1].toUpperCase() + ":";
        const rest = m[2] || "/";
        return path.win32.resolve(drive + rest);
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
        if (quote === "\x27") {
          if (ch === "\x27") quote = null;
          else cur += ch;
          continue;
        }
        if (quote === "\"") {
          if (ch === "\\") { escaped = true; continue; }
          if (ch === "\"") { quote = null; continue; }
          cur += ch;
          continue;
        }
        if (ch === "\\") { escaped = true; continue; }
        if (ch === "\x27" || ch === "\"") { quote = ch; continue; }
        if (ch === ";" || ch === "\n" || ch === "\r" || ch === "|" || ch === "&" || ch === "(" || ch === ")" || ch === "{" || ch === "}") {
          flush();
          if ((ch === "|" && input[i + 1] === "|") || (ch === "&" && input[i + 1] === "&")) {
            i++;
          }
          tokens.push({ type: "sep" });
          continue;
        }
        if (/\s/.test(ch)) { flush(); continue; }
        cur += ch;
      }
      flush();
      const segments = [];
      let seg = [];
      for (const t of tokens) {
        if (t.type === "sep") {
          if (seg.length > 0) { segments.push(seg); seg = []; }
        } else {
          seg.push(t.value);
        }
      }
      if (seg.length > 0) segments.push(seg);
      return segments;
    }

    function stripCommandWrappers(seg) {
      let idx = 0;
      while (idx < seg.length) {
        const tok = seg[idx];
        if (/^[A-Za-z_][A-Za-z0-9_]*=/.test(tok)) {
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
            if (t === "--") { idx++; break; }
            if (t === "-u" || t === "--unset" || t === "-C" || t === "--chdir") {
              idx += 2;
              continue;
            }
            if (t.startsWith("-") || /^[A-Za-z_][A-Za-z0-9_]*=/.test(t)) {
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
            if ((base === "exec") && (f === "-a")) {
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
      return idx;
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
          console.error(`force push flag \x27${a}\x27 is forbidden`);
          process.exit(2);
        }
        if (a.startsWith("-") && !a.startsWith("--") && a.length > 2 && a.slice(1).includes("f")) {
          console.error(`force push short flag \x27${a}\x27 is forbidden`);
          process.exit(2);
        }
        if (a === "--delete" || a === "-d") {
          hasDelete = true;
          continue;
        }
        if (a === "--all" || a === "--mirror") {
          hasAllOrMirror = true;
          continue;
        }
        if (a === "--repo") {
          hasRepoFlag = true;
          i++;
          continue;
        }
        if (a.startsWith("--repo=")) {
          hasRepoFlag = true;
          continue;
        }
        if (valueFlags.has(a)) {
          i++;
          continue;
        }
        if (a.startsWith("--push-option=") || a.startsWith("--receive-pack=") || a.startsWith("--exec=")) {
          continue;
        }
        if (a.startsWith("-")) {
          continue;
        }
        positional.push(a);
      }

      if (hasAllOrMirror) {
        console.error("pushing --all or --mirror may affect protected branches");
        process.exit(2);
      }

      const refspecs = hasRepoFlag ? positional : positional.slice(1);
      if (refspecs.length === 0) {
        const headBranch = getHeadBranch(repoCwd, gitDirArg);
        if (headBranch === "main" || headBranch === "master" || headBranch === null) {
          if (headBranch === null) {
            console.error("implicit git push blocked because HEAD branch could not be verified (fail-closed)");
          } else {
            console.error(`implicit git push on protected branch \x27${headBranch}\x27 is forbidden`);
          }
          process.exit(2);
        }
        return;
      }

      for (const rs of refspecs) {
        if (rs.startsWith("+")) {
          console.error(`force push refspec \x27${rs}\x27 is forbidden`);
          process.exit(2);
        }
        if (rs === ":") {
          console.error("matching push refspec \x27:\x27 may affect protected branches");
          process.exit(2);
        }
        if (rs.includes(":")) {
          const colonIdx = rs.indexOf(":");
          const src = rs.slice(0, colonIdx);
          const dst = rs.slice(colonIdx + 1);
          if (isProtectedRef(dst)) {
            console.error(`push target \x27${rs}\x27 targets protected branch`);
            process.exit(2);
          }
          if (dst === "HEAD") {
            const headBranch = getHeadBranch(repoCwd, gitDirArg);
            if (headBranch === "main" || headBranch === "master" || headBranch === null) {
              console.error(`push target \x27${rs}\x27 resolves to protected or unknown HEAD`);
              process.exit(2);
            }
          }
          if (dst === "" && src !== "") {
            if (isProtectedRef(src)) {
              console.error(`push refspec \x27${rs}\x27 targets protected branch`);
              process.exit(2);
            }
            if (src === "HEAD") {
              const headBranch = getHeadBranch(repoCwd, gitDirArg);
              if (headBranch === "main" || headBranch === "master" || headBranch === null) {
                console.error(`push refspec \x27${rs}\x27 targets protected or unknown HEAD`);
                process.exit(2);
              }
            }
          }
        } else {
          if (isProtectedRef(rs)) {
            console.error(`push target \x27${rs}\x27 is a protected branch`);
            process.exit(2);
          }
          if (rs === "HEAD") {
            if (hasDelete) {
              console.error("deleting remote HEAD or current branch via \x27--delete HEAD\x27 is forbidden");
              process.exit(2);
            }
            const headBranch = getHeadBranch(repoCwd, gitDirArg);
            if (headBranch === "main" || headBranch === "master" || headBranch === null) {
              console.error("pushing HEAD while on protected or unknown branch is forbidden");
              process.exit(2);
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
          console.error("git branch -D is forbidden");
          process.exit(2);
        }
        if (a === "--delete" || a === "-d") hasDelete = true;
        if (a === "--force" || a === "-f") hasForce = true;
        if (a.startsWith("-") && !a.startsWith("--") && a.length > 2) {
          const flags = a.slice(1);
          if (flags.includes("D")) {
            console.error(`git branch ${a} is forbidden`);
            process.exit(2);
          }
          if (flags.includes("d")) hasDelete = true;
          if (flags.includes("f")) hasForce = true;
        }
      }
      if (hasDelete && hasForce) {
        console.error("git branch --delete --force (-df) is forbidden");
        process.exit(2);
      }
    }

    let currentCwd = process.cwd();
    const segments = splitShellCommands(cmdStr);
    for (const seg of segments) {
      const idx = stripCommandWrappers(seg);
      if (idx >= seg.length) continue;
      const bin = seg[idx].replace(/\\/g, "/").split("/").pop().toLowerCase();
      if (bin === "cd" && idx + 1 < seg.length && !seg[idx + 1].startsWith("-")) {
        currentCwd = resolveShellPath(currentCwd, seg[idx + 1]);
        continue;
      }
      if (bin !== "git" && bin !== "git.exe") continue;

      let i = idx + 1;
      let repoCwd = currentCwd;
      let gitDirArg = null;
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
        if (tok === "-c" || tok === "--work-tree" || tok === "--namespace" || tok === "--exec-path") {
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
        if (subArgs.includes("--hard")) {
          console.error("git reset --hard is forbidden");
          process.exit(2);
        }
      } else if (sub === "clean") {
        for (const a of subArgs) {
          if (a === "--") break;
          if (a === "--force" || (a.startsWith("-") && !a.startsWith("--") && a.slice(1).includes("f"))) {
            console.error(`git clean ${a} is forbidden`);
            process.exit(2);
          }
        }
      } else if (sub === "branch") {
        checkBranch(subArgs);
      } else if (sub === "checkout") {
        if (subArgs.some(isDotPath)) {
          console.error("git checkout . is forbidden");
          process.exit(2);
        }
      } else if (sub === "restore") {
        if (subArgs.some(isDotPath)) {
          console.error("git restore . is forbidden");
          process.exit(2);
        }
      }
    }
    process.exit(0);
  ' "$1"
}

check_git_segment_python() {
  local py_bin="$1"
  local cmd_str="$2"
  "$py_bin" -c '
import os, re, subprocess, sys

cmd_str = sys.argv[1]

def resolve_shell_path(base_dir, target):
    m = re.match(r"^/([a-zA-Z])(/.*)?$", target)
    if m and os.name == "nt":
        drive = m.group(1).upper() + ":"
        rest = m.group(2) or "/"
        return os.path.abspath(drive + rest)
    return os.path.abspath(os.path.join(base_dir, target))

def split_segments(s):
    tokens = []
    cur = []
    quote = None
    escaped = False
    def flush():
        if cur:
            tokens.append(("word", "".join(cur)))
            cur.clear()
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if escaped:
            cur.append(ch)
            escaped = False
            i += 1
            continue
        if quote == "\x27":
            if ch == "\x27":
                quote = None
            else:
                cur.append(ch)
            i += 1
            continue
        if quote == "\"":
            if ch == "\\":
                escaped = True
            elif ch == "\"":
                quote = None
            else:
                cur.append(ch)
            i += 1
            continue
        if ch == "\\":
            escaped = True
            i += 1
            continue
        if ch in ("\x27", "\""):
            quote = ch
            i += 1
            continue
        if ch in (";", "\n", "\r", "|", "&", "(", ")", "{", "}"):
            flush()
            if (ch == "|" and i + 1 < n and s[i + 1] == "|") or (ch == "&" and i + 1 < n and s[i + 1] == "&"):
                i += 1
            tokens.append(("sep", ""))
            i += 1
            continue
        if ch.isspace():
            flush()
            i += 1
            continue
        cur.append(ch)
        i += 1
    flush()
    segments = []
    seg = []
    for kind, val in tokens:
        if kind == "sep":
            if seg:
                segments.append(seg)
                seg = []
        else:
            seg.append(val)
    if seg:
        segments.append(seg)
    return segments

def strip_command_wrappers(seg):
    idx = 0
    while idx < len(seg):
        tok = seg[idx]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
            idx += 1
            continue
        base = os.path.basename(tok.replace("\\", "/")).lower()
        if base == "command":
            idx += 1
            while idx < len(seg) and seg[idx].startswith("-"):
                f = seg[idx]
                idx += 1
                if f == "--":
                    break
            continue
        if base == "env":
            idx += 1
            while idx < len(seg):
                t = seg[idx]
                if t == "--":
                    idx += 1
                    break
                if t in ("-u", "--unset", "-C", "--chdir"):
                    idx += 2
                    continue
                if t.startswith("-") or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
                    idx += 1
                    continue
                break
            continue
        if base in ("exec", "nohup", "time", "builtin"):
            idx += 1
            while idx < len(seg) and seg[idx].startswith("-"):
                f = seg[idx]
                if base == "exec" and f == "-a":
                    idx += 2
                    continue
                idx += 1
                if f == "--":
                    break
            continue
        break
    return idx

def get_head_branch(repo_cwd, git_dir_arg):
    try:
        args = ["git"]
        if git_dir_arg:
            args.extend(["--git-dir", git_dir_arg])
        args.extend(["symbolic-ref", "--short", "HEAD"])
        res = subprocess.run(args, cwd=repo_cwd, capture_output=True, text=True, check=True)
        return res.stdout.strip()
    except Exception:
        return None

def is_protected_ref(ref_name):
    if not ref_name:
        return False
    r = ref_name.strip()
    if r.startswith("+"):
        r = r[1:]
    if r in ("main", "master", "refs/heads/main", "refs/heads/master"):
        return True
    if r in ("*", "refs/heads/*") or r.endswith("/*"):
        return True
    return False

def is_dot_path(tok):
    if tok in (".", "./", ".\\"):
        return True
    return bool(re.match(r"^(\./|\.\\)+$", tok))

def check_push(args, repo_cwd, git_dir_arg):
    value_flags = {"-o", "--push-option", "--receive-pack", "--exec"}
    positional = []
    has_delete = False
    has_all_or_mirror = False
    has_repo_flag = False
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            positional.extend(args[i + 1:])
            break
        if a in ("--force", "-f", "--force-with-lease", "--force-if-includes") or a.startswith("--force-with-lease="):
            print(f"force push flag {a!r} is forbidden", file=sys.stderr)
            sys.exit(2)
        if a.startswith("-") and not a.startswith("--") and len(a) > 2 and "f" in a[1:]:
            print(f"force push short flag {a!r} is forbidden", file=sys.stderr)
            sys.exit(2)
        if a in ("--delete", "-d"):
            has_delete = True
            i += 1
            continue
        if a in ("--all", "--mirror"):
            has_all_or_mirror = True
            i += 1
            continue
        if a == "--repo":
            has_repo_flag = True
            i += 2
            continue
        if a.startswith("--repo="):
            has_repo_flag = True
            i += 1
            continue
        if a in value_flags:
            i += 2
            continue
        if a.startswith(("--push-option=", "--receive-pack=", "--exec=")) or a.startswith("-"):
            i += 1
            continue
        positional.append(a)
        i += 1
    if has_all_or_mirror:
        print("pushing --all or --mirror may affect protected branches", file=sys.stderr)
        sys.exit(2)
    refspecs = positional if has_repo_flag else positional[1:]
    if not refspecs:
        head_branch = get_head_branch(repo_cwd, git_dir_arg)
        if head_branch in ("main", "master", None):
            if head_branch is None:
                print("implicit git push blocked because HEAD branch could not be verified (fail-closed)", file=sys.stderr)
            else:
                print(f"implicit git push on protected branch {head_branch!r} is forbidden", file=sys.stderr)
            sys.exit(2)
        return
    for rs in refspecs:
        if rs.startswith("+"):
            print(f"force push refspec {rs!r} is forbidden", file=sys.stderr)
            sys.exit(2)
        if rs == ":":
            print("matching push refspec \x27:\x27 may affect protected branches", file=sys.stderr)
            sys.exit(2)
        if ":" in rs:
            src, dst = rs.split(":", 1)
            if is_protected_ref(dst):
                print(f"push target {rs!r} targets protected branch", file=sys.stderr)
                sys.exit(2)
            if dst == "HEAD":
                head_branch = get_head_branch(repo_cwd, git_dir_arg)
                if head_branch in ("main", "master", None):
                    print(f"push target {rs!r} resolves to protected or unknown HEAD", file=sys.stderr)
                    sys.exit(2)
            if dst == "" and src != "":
                if is_protected_ref(src):
                    print(f"push refspec {rs!r} targets protected branch", file=sys.stderr)
                    sys.exit(2)
                if src == "HEAD":
                    head_branch = get_head_branch(repo_cwd, git_dir_arg)
                    if head_branch in ("main", "master", None):
                        print(f"push refspec {rs!r} targets protected or unknown HEAD", file=sys.stderr)
                        sys.exit(2)
        else:
            if is_protected_ref(rs):
                print(f"push target {rs!r} is a protected branch", file=sys.stderr)
                sys.exit(2)
            if rs == "HEAD":
                if has_delete:
                    print("deleting remote HEAD or current branch via \x27--delete HEAD\x27 is forbidden", file=sys.stderr)
                    sys.exit(2)
                head_branch = get_head_branch(repo_cwd, git_dir_arg)
                if head_branch in ("main", "master", None):
                    print("pushing HEAD while on protected or unknown branch is forbidden", file=sys.stderr)
                    sys.exit(2)

def check_branch(sub_args):
    has_delete = False
    has_force = False
    for a in sub_args:
        if a == "--":
            break
        if a == "-D":
            print("git branch -D is forbidden", file=sys.stderr)
            sys.exit(2)
        if a in ("--delete", "-d"):
            has_delete = True
        if a in ("--force", "-f"):
            has_force = True
        if a.startswith("-") and not a.startswith("--") and len(a) > 2:
            flags = a[1:]
            if "D" in flags:
                print(f"git branch {a} is forbidden", file=sys.stderr)
                sys.exit(2)
            if "d" in flags:
                has_delete = True
            if "f" in flags:
                has_force = True
    if has_delete and has_force:
        print("git branch --delete --force (-df) is forbidden", file=sys.stderr)
        sys.exit(2)

current_cwd = os.getcwd()
try:
    segments = split_segments(cmd_str)
except Exception:
    print("failed to parse shell command (fail-closed)", file=sys.stderr)
    sys.exit(2)

for seg in segments:
    idx = strip_command_wrappers(seg)
    if idx >= len(seg):
        continue
    bin_name = os.path.basename(seg[idx].replace("\\", "/")).lower()
    if bin_name == "cd" and idx + 1 < len(seg) and not seg[idx + 1].startswith("-"):
        current_cwd = resolve_shell_path(current_cwd, seg[idx + 1])
        continue
    if bin_name not in ("git", "git.exe"):
        continue
    i = idx + 1
    repo_cwd = current_cwd
    git_dir_arg = None
    while i < len(seg):
        tok = seg[i]
        if tok == "-C" and i + 1 < len(seg):
            repo_cwd = resolve_shell_path(repo_cwd, seg[i + 1])
            i += 2
            continue
        if tok.startswith("-C") and len(tok) > 2:
            repo_cwd = resolve_shell_path(repo_cwd, tok[2:])
            i += 1
            continue
        if tok == "--git-dir" and i + 1 < len(seg):
            git_dir_arg = resolve_shell_path(repo_cwd, seg[i + 1])
            i += 2
            continue
        if tok.startswith("--git-dir="):
            git_dir_arg = resolve_shell_path(repo_cwd, tok[len("--git-dir="):])
            i += 1
            continue
        if tok in ("-c", "--work-tree", "--namespace", "--exec-path"):
            i += 2
            continue
        if tok.startswith("-"):
            i += 1
            continue
        break
    if i >= len(seg):
        continue
    sub = seg[i]
    sub_args = seg[i + 1:]
    if sub == "push":
        check_push(sub_args, repo_cwd, git_dir_arg)
    elif sub == "reset" and "--hard" in sub_args:
        print("git reset --hard is forbidden", file=sys.stderr)
        sys.exit(2)
    elif sub == "clean":
        for a in sub_args:
            if a == "--":
                break
            if a == "--force" or (a.startswith("-") and not a.startswith("--") and "f" in a[1:]):
                print(f"git clean {a} is forbidden", file=sys.stderr)
                sys.exit(2)
    elif sub == "branch":
        check_branch(sub_args)
    elif sub == "checkout" and any(is_dot_path(a) for a in sub_args):
        print("git checkout . is forbidden", file=sys.stderr)
        sys.exit(2)
    elif sub == "restore" and any(is_dot_path(a) for a in sub_args):
        print("git restore . is forbidden", file=sys.stderr)
        sys.exit(2)
sys.exit(0)
' "$cmd_str"
}

check_git_segment() {
  local cmd_str="$1"
  if command -v node >/dev/null 2>&1; then
    check_git_segment_node "$cmd_str"
    return $?
  fi
  if command -v python >/dev/null 2>&1 && python -c "import sys" >/dev/null 2>&1; then
    check_git_segment_python python "$cmd_str"
    return $?
  fi
  if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1; then
    check_git_segment_python python3 "$cmd_str"
    return $?
  fi
  return 2
}

ERR_MSG=""
if ! ERR_MSG=$(check_git_segment "$COMMAND" 2>&1); then
  if [ -n "$ERR_MSG" ]; then
    block "$ERR_MSG"
  else
    block "dangerous or unverified git command (fail-closed)"
  fi
fi

exit 0
