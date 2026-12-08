#!/usr/bin/env python3
import json
import os
import re
import subprocess
import sys


def fail_closed(msg):
    sys.stderr.write(f"BLOCKED: {msg}\n")
    sys.exit(2)


try:
    raw_input = sys.stdin.read()
except Exception:
    fail_closed("failed to read hook input from stdin (fail-closed).")

try:
    data = json.loads(raw_input)
    if not isinstance(data, dict):
        fail_closed("failed to parse hook input JSON (fail-closed).")
    ti = data.get("tool_input")
    if not isinstance(ti, dict) or not isinstance(ti.get("command"), str):
        fail_closed("failed to parse hook input JSON (fail-closed).")
    command = ti["command"]
except Exception:
    fail_closed("failed to parse hook input JSON (fail-closed).")

if command.strip() == "":
    sys.exit(0)


def block(reason):
    sys.stderr.write(f"BLOCKED: {reason} (command: '{command}').\n")
    sys.exit(2)


def resolve_shell_path(base_dir, target):
    m = re.match(r"^/([a-zA-Z])(/.*)?$", target)
    if m and os.name == "nt":
        drive = m.group(1).upper() + ":"
        rest = m.group(2) or "/"
        return os.path.abspath(drive + rest)
    if os.name == "nt" and re.match(r"^/tmp(/|$)", target):
        tmp_root = os.environ.get("TEMP") or os.environ.get("TMP") or os.environ.get("TMPDIR")
        if tmp_root:
            rest = target[4:].lstrip("/")
            return os.path.abspath(os.path.join(tmp_root, rest))
    return os.path.abspath(os.path.join(base_dir, target))


def split_shell_commands(input_str):
    tokens = []
    cur = []
    quote = None
    escaped = False

    def flush():
        if cur:
            tokens.append(("word", "".join(cur)))
            cur.clear()

    i = 0
    n = len(input_str)
    while i < n:
        ch = input_str[i]
        if escaped:
            cur.append(ch)
            escaped = False
            i += 1
            continue
        if quote == "'":
            if ch == "'":
                quote = None
            else:
                cur.append(ch)
            i += 1
            continue
        if quote == '"':
            if ch == "\\":
                escaped = True
            elif ch == '"':
                quote = None
            else:
                cur.append(ch)
            i += 1
            continue
        if ch == "\\":
            escaped = True
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch in (";", "\n", "\r", "|", "&", "(", ")", "{", "}"):
            flush()
            if (ch == "|" and i + 1 < n and input_str[i + 1] == "|") or (
                ch == "&" and i + 1 < n and input_str[i + 1] == "&"
            ):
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


def strip_command_wrappers(seg, current_cwd):
    idx = 0
    repo_cwd = current_cwd
    env_git_dir = None
    env_work_tree = None

    def apply_env_assignment(assign):
        nonlocal env_git_dir, env_work_tree
        eq = assign.find("=")
        name = assign[:eq]
        val = assign[eq + 1 :]
        if name == "GIT_DIR" and val != "":
            env_git_dir = resolve_shell_path(repo_cwd, val)
        elif name == "GIT_WORK_TREE" and val != "":
            env_work_tree = resolve_shell_path(repo_cwd, val)

    while idx < len(seg):
        tok = seg[idx]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
            apply_env_assignment(tok)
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
                if t in ("-i", "--ignore-environment"):
                    env_git_dir = None
                    env_work_tree = None
                    idx += 1
                    continue
                if t in ("-C", "--chdir"):
                    if idx + 1 < len(seg):
                        repo_cwd = resolve_shell_path(repo_cwd, seg[idx + 1])
                        idx += 2
                        continue
                    idx += 1
                    continue
                if t.startswith("--chdir="):
                    repo_cwd = resolve_shell_path(repo_cwd, t[len("--chdir=") :])
                    idx += 1
                    continue
                if t.startswith("-C") and len(t) > 2:
                    repo_cwd = resolve_shell_path(repo_cwd, t[2:])
                    idx += 1
                    continue
                if t in ("-u", "--unset", "-S", "--split-string"):
                    idx += 2
                    continue
                if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
                    apply_env_assignment(t)
                    idx += 1
                    continue
                if t.startswith("-"):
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
    return idx, repo_cwd, env_git_dir, env_work_tree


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
            positional.extend(args[i + 1 :])
            break
        if a in ("--force", "-f", "--force-with-lease", "--force-if-includes") or a.startswith("--force-with-lease="):
            block(f"force push flag '{a}' is forbidden")
        if a.startswith("--repo="):
            has_repo_flag = True
            i += 1
            continue
        if a == "--repo":
            has_repo_flag = True
            i += 2
            continue
        if a.startswith("-o") and len(a) > 2:
            i += 1
            continue
        if a in value_flags:
            i += 2
            continue
        if a.startswith(("--push-option=", "--receive-pack=", "--exec=")):
            i += 1
            continue
        if a == "--delete":
            has_delete = True
            i += 1
            continue
        if a in ("--all", "--mirror"):
            has_all_or_mirror = True
            i += 1
            continue
        if a.startswith("-") and not a.startswith("--") and len(a) >= 2:
            flags = a[1:]
            if "f" in flags:
                block(f"force push short flag '{a}' is forbidden")
            if "d" in flags:
                has_delete = True
            i += 1
            continue
        if a.startswith("-"):
            i += 1
            continue
        positional.append(a)
        i += 1

    if has_all_or_mirror:
        block("pushing --all or --mirror may affect protected branches")

    refspecs = positional if has_repo_flag else positional[1:]
    if not refspecs:
        head_branch = get_head_branch(repo_cwd, git_dir_arg)
        if head_branch in ("main", "master", None):
            if head_branch is None:
                block("implicit git push blocked because HEAD branch could not be verified (fail-closed)")
            else:
                block(f"implicit git push on protected branch '{head_branch}' is forbidden")
        return

    for rs in refspecs:
        if rs.startswith("+"):
            block(f"force push refspec '{rs}' is forbidden")
        if rs == ":":
            block("matching push refspec ':' may affect protected branches")
        if ":" in rs:
            src, dst = rs.split(":", 1)
            if is_protected_ref(dst):
                block(f"push target '{rs}' targets protected branch")
            if dst == "HEAD":
                head_branch = get_head_branch(repo_cwd, git_dir_arg)
                if head_branch in ("main", "master", None):
                    block(f"push target '{rs}' resolves to protected or unknown HEAD")
            if dst == "" and src != "":
                if is_protected_ref(src):
                    block(f"push refspec '{rs}' targets protected branch")
                if src == "HEAD":
                    head_branch = get_head_branch(repo_cwd, git_dir_arg)
                    if head_branch in ("main", "master", None):
                        block(f"push refspec '{rs}' targets protected or unknown HEAD")
        else:
            if is_protected_ref(rs):
                block(f"push target '{rs}' is a protected branch")
            if rs == "HEAD":
                if has_delete:
                    block("deleting remote HEAD or current branch via '--delete HEAD' is forbidden")
                head_branch = get_head_branch(repo_cwd, git_dir_arg)
                if head_branch in ("main", "master", None):
                    block("pushing HEAD while on protected or unknown branch is forbidden")


def check_branch(sub_args):
    has_delete = False
    has_force = False
    for a in sub_args:
        if a == "--":
            break
        if a == "-D":
            block("git branch -D is forbidden")
        if a in ("--delete", "-d"):
            has_delete = True
        if a in ("--force", "-f"):
            has_force = True
        if a.startswith("-") and not a.startswith("--") and len(a) > 2:
            flags = a[1:]
            if "D" in flags:
                block(f"git branch {a} is forbidden")
            if "d" in flags:
                has_delete = True
            if "f" in flags:
                has_force = True
    if has_delete and has_force:
        block("git branch --delete --force (-df) is forbidden")


def check_reset(sub_args):
    for a in sub_args:
        if a == "--":
            break
        if a == "--hard" or a.startswith("--hard="):
            block("git reset --hard is forbidden")


def check_clean(sub_args):
    for a in sub_args:
        if a == "--":
            break
        if a == "--force" or (a.startswith("-") and not a.startswith("--") and "f" in a[1:]):
            block(f"git clean {a} is forbidden")


def check_discard_path(sub, sub_args):
    after_dash_dash = False
    for a in sub_args:
        if a == "--":
            after_dash_dash = True
            continue
        if not after_dash_dash and a.startswith("-"):
            continue
        if is_dot_path(a):
            block(f"git {sub} . is forbidden")


current_cwd = os.getcwd()
try:
    segments = split_shell_commands(command)
except Exception:
    fail_closed("failed to parse shell command (fail-closed)")

skip_next_opts = {"-c", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env"}

for seg in segments:
    idx, repo_cwd, git_dir_arg, _ = strip_command_wrappers(seg, current_cwd)
    if idx >= len(seg):
        continue
    bin_name = os.path.basename(seg[idx].replace("\\", "/")).lower()
    if bin_name == "cd" and idx + 1 < len(seg) and not seg[idx + 1].startswith("-"):
        current_cwd = resolve_shell_path(current_cwd, seg[idx + 1])
        continue
    if bin_name not in ("git", "git.exe"):
        continue

    i = idx + 1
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
            git_dir_arg = resolve_shell_path(repo_cwd, tok[len("--git-dir=") :])
            i += 1
            continue
        if tok == "--":
            i += 1
            break
        if tok in skip_next_opts:
            i += 2
            continue
        if tok.startswith("-"):
            i += 1
            continue
        break
    if i >= len(seg):
        continue
    sub = seg[i]
    sub_args = seg[i + 1 :]

    if sub == "push":
        check_push(sub_args, repo_cwd, git_dir_arg)
    elif sub == "reset":
        check_reset(sub_args)
    elif sub == "clean":
        check_clean(sub_args)
    elif sub == "branch":
        check_branch(sub_args)
    elif sub in ("checkout", "restore"):
        check_discard_path(sub, sub_args)

sys.exit(0)
