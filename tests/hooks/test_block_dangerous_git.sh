#!/usr/bin/env bash
set -u

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_DIR=$(cd "$SCRIPT_DIR/../.." && pwd)
HOOK="$REPO_DIR/.claude/hooks/block-dangerous-git.sh"

FIXTURE_ROOT=$(mktemp -d)
trap 'rm -rf "$FIXTURE_ROOT"' EXIT

MAIN_REPO="$FIXTURE_ROOT/repo-main"
FEAT_REPO="$FIXTURE_ROOT/repo-feat"
DETACHED_REPO="$FIXTURE_ROOT/repo-detached"

init_repo() {
  local dir="$1"
  local branch="$2"
  mkdir -p "$dir"
  git -C "$dir" init -q -b main
  git -C "$dir" config user.email "test@example.com"
  git -C "$dir" config user.name "Test User"
  printf 'init\n' > "$dir/README.md"
  git -C "$dir" add README.md
  git -C "$dir" commit -q -m "init"
  if [ "$branch" != "main" ]; then
    git -C "$dir" checkout -q -b "$branch"
  fi
}

init_repo "$MAIN_REPO" "main"
init_repo "$FEAT_REPO" "feat/T022"
init_repo "$DETACHED_REPO" "main"
git -C "$DETACHED_REPO" checkout -q --detach HEAD

MAIN_REPO_NATIVE="$MAIN_REPO"
if command -v cygpath >/dev/null 2>&1; then
  MAIN_REPO_NATIVE=$(cygpath -m "$MAIN_REPO")
fi

PASS=0
FAIL=0
SKIP=0

resolve_node_bin() {
  if [ -n "${NODE_BIN:-}" ] && [ -x "$NODE_BIN" ]; then
    printf '%s' "$NODE_BIN"
    return 0
  fi
  if n=$(command -v node 2>/dev/null); then
    printf '%s' "$n"
    return 0
  fi
  for cand in \
    "/d/Program Files/nodejs_v24.12/node.exe" \
    "/c/Program Files/nodejs/node.exe" \
    "/c/Program Files (x86)/nodejs/node.exe" \
    "/usr/local/bin/node" \
    "/usr/bin/node"; do
    if [ -x "$cand" ]; then
      printf '%s' "$cand"
      return 0
    fi
  done
  return 1
}

make_payload() {
  local cmd="$1"
  if [ -n "${NODE_EXE:-}" ] && [ -x "$NODE_EXE" ]; then
    "$NODE_EXE" -e 'process.stdout.write(JSON.stringify({tool_input:{command:process.argv[1]}}))' "$cmd"
    return
  fi
  if command -v node >/dev/null 2>&1; then
    node -e 'process.stdout.write(JSON.stringify({tool_input:{command:process.argv[1]}}))' "$cmd"
    return
  fi
  if command -v python >/dev/null 2>&1 && python -c "import sys" >/dev/null 2>&1; then
    python -c 'import json,sys; sys.stdout.write(json.dumps({"tool_input":{"command":sys.argv[1]}}))' "$cmd"
    return
  fi
  if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1; then
    python3 -c 'import json,sys; sys.stdout.write(json.dumps({"tool_input":{"command":sys.argv[1]}}))' "$cmd"
    return
  fi
  # Minimal POSIX fallback escaping backslash, double-quote, CR, LF, tab
  local esc="$cmd"
  esc=${esc//\\/\\\\}
  esc=${esc//\"/\\\"}
  esc=${esc//$'\r'/\\r}
  esc=${esc//$'\n'/\\n}
  esc=${esc//$'\t'/\\t}
  printf '{"tool_input":{"command":"%s"}}' "$esc"
}

run_hook_case() {
  local mode="$1"
  local label="$2"
  local json_payload="$3"
  local expected_rc="$4"
  local expected_substr="${5:-}"
  local path_override="${6:-}"
  local workdir="${7:-$FEAT_REPO}"

  local out=""
  local rc=0
  if [ -n "$path_override" ]; then
    out=$(cd "$workdir" && PATH="$path_override" "$BASH" "$HOOK" <<<"$json_payload" 2>&1)
    rc=$?
  else
    out=$(cd "$workdir" && "$BASH" "$HOOK" <<<"$json_payload" 2>&1)
    rc=$?
  fi

  if [ "$rc" -ne "$expected_rc" ]; then
    FAIL=$((FAIL + 1))
    printf 'FAIL [%s] %s: expected_rc=%s actual_rc=%s output=%s\n' "$mode" "$label" "$expected_rc" "$rc" "$out" >&2
    return
  fi

  if [ -n "$expected_substr" ]; then
    case "$out" in
      *"$expected_substr"*)
        PASS=$((PASS + 1))
        ;;
      *)
        FAIL=$((FAIL + 1))
        printf 'FAIL [%s] %s: missing expected stderr %s in output=%s\n' "$mode" "$label" "$expected_substr" "$out" >&2
        ;;
    esac
  else
    PASS=$((PASS + 1))
  fi
}

run_suite_for_mode() {
  local mode="$1"
  local path_override="${2:-}"

  # 1. Allowed non-protected branch pushes (including branch names containing "main" and -o<val>)
  run_hook_case "$mode" "allow_feat_T022" "$(make_payload 'git push origin feat/T022')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_feat_fix_main_panel" "$(make_payload 'git push -u origin feat/fix-main-panel')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_domain_model_main" "$(make_payload 'git push origin domain-model-main')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_refs_heads_feat_main" "$(make_payload 'git push origin refs/heads/feat/main')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_repo_eq_feat" "$(make_payload 'git push --repo=origin feat/T022')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_repo_space_feat" "$(make_payload 'git push --repo origin feat/T022')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_push_option_attached_f" "$(make_payload 'git push -ofoo origin feat/T022')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_push_option_attached_eq_f" "$(make_payload 'git push -ofoo=bar origin feat/T022')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_implicit_on_feat" "$(make_payload 'git push')" 0 "" "$path_override" "$FEAT_REPO"
  run_hook_case "$mode" "allow_implicit_origin_on_feat" "$(make_payload 'git push origin')" 0 "" "$path_override" "$FEAT_REPO"
  run_hook_case "$mode" "allow_HEAD_on_feat" "$(make_payload 'git push origin HEAD')" 0 "" "$path_override" "$FEAT_REPO"
  run_hook_case "$mode" "allow_HEAD_to_feat_on_main" "$(make_payload 'git push origin HEAD:feat/T022')" 0 "" "$path_override" "$MAIN_REPO"
  run_hook_case "$mode" "allow_delete_feat" "$(make_payload 'git push origin --delete feat/T022')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_safe_git_status" "$(make_payload 'git status')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_safe_checkout_file" "$(make_payload 'git checkout -- README.md')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_safe_branch_d" "$(make_payload 'git branch -d feat/done')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_reset_dashdash_hard" "$(make_payload 'git reset -- --hard')" 0 "" "$path_override"
  run_hook_case "$mode" "allow_commit_msg_with_push_main" "$(make_payload "git commit -m 'fix(main): handle git push origin main'")" 0 "" "$path_override"
  run_hook_case "$mode" "allow_empty_command" "$(make_payload '   ')" 0 "" "$path_override"

  # 2. Protected branch main/master explicit & wildcard pushes
  run_hook_case "$mode" "block_origin_main" "$(make_payload 'git push origin main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_origin_master" "$(make_payload 'git push origin master')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_refs_heads_main" "$(make_payload 'git push origin refs/heads/main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_refs_heads_master" "$(make_payload 'git push origin refs/heads/master')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_HEAD_main" "$(make_payload 'git push origin HEAD:main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_HEAD_refs_heads_main" "$(make_payload 'git push origin HEAD:refs/heads/main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_star_main" "$(make_payload 'git push origin *:main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_colon_main" "$(make_payload 'git push origin :main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_main_colon" "$(make_payload 'git push origin main:')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_colon_refs_master" "$(make_payload 'git push origin :refs/heads/master')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_delete_main" "$(make_payload 'git push origin --delete main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_matching_colon" "$(make_payload 'git push origin :')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_wildcard_refs" "$(make_payload 'git push origin refs/heads/*:refs/heads/*')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_wildcard_star" "$(make_payload 'git push origin *:*')" 2 "BLOCKED:" "$path_override"

  # 3. --repo flag bypasses
  run_hook_case "$mode" "block_repo_eq_main" "$(make_payload 'git push --repo=origin main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_repo_space_main" "$(make_payload 'git push --repo origin main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_repo_eq_plus_feat" "$(make_payload 'git push --repo=origin +feat/x')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_repo_eq_HEAD_main" "$(make_payload 'git push --repo=origin HEAD:main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_repo_eq_colon" "$(make_payload 'git push --repo=origin :')" 2 "BLOCKED:" "$path_override"

  # 4. Force push variants & combined short flags
  run_hook_case "$mode" "block_origin_main_force" "$(make_payload 'git push origin main --force')" 2 "BLOCKED: force push flag" "$path_override"
  run_hook_case "$mode" "block_force_origin_main" "$(make_payload 'git push --force origin main')" 2 "BLOCKED: force push flag" "$path_override"
  run_hook_case "$mode" "block_f_feat" "$(make_payload 'git push -f origin feat/x')" 2 "BLOCKED: force push flag" "$path_override"
  run_hook_case "$mode" "block_feat_f" "$(make_payload 'git push origin feat/x -f')" 2 "BLOCKED: force push flag" "$path_override"
  run_hook_case "$mode" "block_short_uf_feat" "$(make_payload 'git push -uf origin feat/x')" 2 "BLOCKED: force push short flag" "$path_override"
  run_hook_case "$mode" "block_force_with_lease" "$(make_payload 'git push --force-with-lease origin feat/x')" 2 "BLOCKED: force push flag" "$path_override"
  run_hook_case "$mode" "block_force_with_lease_eq" "$(make_payload 'git push origin feat/main-fix --force-with-lease=feat/main-fix')" 2 "BLOCKED: force push flag" "$path_override"
  run_hook_case "$mode" "block_force_if_includes" "$(make_payload 'git push --force-if-includes origin feat/x')" 2 "BLOCKED: force push flag" "$path_override"
  run_hook_case "$mode" "block_plus_feat" "$(make_payload 'git push origin +feat/x')" 2 "BLOCKED: force push refspec" "$path_override"
  run_hook_case "$mode" "block_all" "$(make_payload 'git push --all origin')" 2 "BLOCKED: pushing --all or --mirror" "$path_override"
  run_hook_case "$mode" "block_mirror" "$(make_payload 'git push --mirror origin')" 2 "BLOCKED: pushing --all or --mirror" "$path_override"
  run_hook_case "$mode" "block_ud_HEAD" "$(make_payload 'git push -ud origin HEAD')" 2 "BLOCKED: deleting remote HEAD" "$path_override"

  # 5. Multiline LF / CRLF & shell wrappers
  run_hook_case "$mode" "block_multiline_lf" "$(make_payload $'echo ok\ngit push origin main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_multiline_crlf" "$(make_payload $'echo ok\r\ngit push origin main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_subshell_parens" "$(make_payload '(git push origin main)')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_subshell_parens_reset" "$(make_payload '(echo hi; git reset --hard)')" 2 "BLOCKED: git reset --hard" "$path_override"
  run_hook_case "$mode" "block_command_wrapper" "$(make_payload 'command git push origin main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_env_wrapper" "$(make_payload 'env FOO=1 git push origin main')" 2 "BLOCKED:" "$path_override"
  run_hook_case "$mode" "block_exec_wrapper" "$(make_payload 'exec git push origin main')" 2 "BLOCKED:" "$path_override"

  # 6. Implicit push / delete HEAD / env & git-dir overrides on main & detached repos
  run_hook_case "$mode" "block_implicit_on_main" "$(make_payload 'git push')" 2 "BLOCKED: implicit git push on protected branch" "$path_override" "$MAIN_REPO"
  run_hook_case "$mode" "block_implicit_origin_on_main" "$(make_payload 'git push origin')" 2 "BLOCKED: implicit git push on protected branch" "$path_override" "$MAIN_REPO"
  run_hook_case "$mode" "block_C_space_main_push" "$(make_payload "git -C \"$MAIN_REPO\" push")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_C_attached_main_push" "$(make_payload "git -C\"$MAIN_REPO\" push")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_C_main_push_origin" "$(make_payload "git -C \"$MAIN_REPO\" push origin")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_cd_main_push" "$(make_payload "cd \"$MAIN_REPO\" && git push")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_cd_main_delete_HEAD" "$(make_payload "cd \"$MAIN_REPO\" && git push origin --delete HEAD")" 2 "BLOCKED: deleting remote HEAD" "$path_override"
  run_hook_case "$mode" "block_C_main_HEAD" "$(make_payload "git -C \"$MAIN_REPO\" push origin HEAD")" 2 "BLOCKED: pushing HEAD" "$path_override"
  run_hook_case "$mode" "block_git_dir_space_main_push" "$(make_payload "git --git-dir \"$MAIN_REPO/.git\" push")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_git_dir_eq_main_push" "$(make_payload "git --git-dir=\"$MAIN_REPO/.git\" push")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_env_git_dir_main_push" "$(make_payload "GIT_DIR=\"$MAIN_REPO/.git\" git push")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_env_git_dir_native_main_push" "$(make_payload "GIT_DIR=\"$MAIN_REPO_NATIVE/.git\" git push")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_env_C_main_push" "$(make_payload "env -C \"$MAIN_REPO\" git push")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_env_chdir_space_main_push" "$(make_payload "env --chdir \"$MAIN_REPO\" git push")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_env_chdir_eq_main_push" "$(make_payload "env --chdir=\"$MAIN_REPO\" git push")" 2 "BLOCKED: implicit git push on protected branch" "$path_override"
  run_hook_case "$mode" "block_delete_HEAD_on_non_main" "$(make_payload 'git push origin --delete HEAD')" 2 "BLOCKED: deleting remote HEAD" "$path_override"
  run_hook_case "$mode" "block_implicit_detached_HEAD" "$(make_payload 'git push')" 2 "BLOCKED: implicit git push blocked" "$path_override" "$DETACHED_REPO"
  run_hook_case "$mode" "block_implicit_non_git_dir" "$(make_payload 'git push')" 2 "BLOCKED: implicit git push blocked" "$path_override" "$FIXTURE_ROOT"

  # 7. Destructive git commands
  run_hook_case "$mode" "block_reset_hard" "$(make_payload 'git reset --hard')" 2 "BLOCKED: git reset --hard" "$path_override"
  run_hook_case "$mode" "block_reset_q_hard" "$(make_payload 'git reset -q --hard')" 2 "BLOCKED: git reset --hard" "$path_override"
  run_hook_case "$mode" "block_clean_f" "$(make_payload 'git clean -f')" 2 "BLOCKED: git clean" "$path_override"
  run_hook_case "$mode" "block_clean_fd" "$(make_payload 'git clean -fd')" 2 "BLOCKED: git clean" "$path_override"
  run_hook_case "$mode" "block_branch_D" "$(make_payload 'git branch -D feat/x')" 2 "BLOCKED: git branch -D" "$path_override"
  run_hook_case "$mode" "block_branch_df" "$(make_payload 'git branch -df feat/x')" 2 "BLOCKED: git branch --delete --force" "$path_override"
  run_hook_case "$mode" "block_branch_delete_force" "$(make_payload 'git branch --delete --force feat/x')" 2 "BLOCKED: git branch --delete --force" "$path_override"
  run_hook_case "$mode" "block_checkout_dot" "$(make_payload 'git checkout .')" 2 "BLOCKED: git checkout ." "$path_override"
  run_hook_case "$mode" "block_checkout_dot_slash" "$(make_payload 'git checkout ./')" 2 "BLOCKED: git checkout ." "$path_override"
  run_hook_case "$mode" "block_restore_dot" "$(make_payload 'git restore .')" 2 "BLOCKED: git restore ." "$path_override"
  run_hook_case "$mode" "block_restore_dot_slash" "$(make_payload 'git restore ./')" 2 "BLOCKED: git restore ." "$path_override"

  # 8. Fail-closed invalid JSON inputs
  run_hook_case "$mode" "block_invalid_json" '{bad json' 2 "BLOCKED: failed to parse hook input JSON" "$path_override"
  run_hook_case "$mode" "block_empty_input" '' 2 "BLOCKED: failed to parse hook input JSON" "$path_override"
  run_hook_case "$mode" "block_missing_command" '{"tool_input":{}}' 2 "BLOCKED: failed to parse hook input JSON" "$path_override"
}

NODE_EXE=$(resolve_node_bin || true)
if [ -n "$NODE_EXE" ]; then
  NODE_DIR=$(dirname "$NODE_EXE")
  NODE_MODE_PATH="$NODE_DIR:$PATH"
  run_suite_for_mode "node" "$NODE_MODE_PATH"
else
  SKIP=$((SKIP + 1))
  echo "SKIP [node] no node runtime found (set NODE_BIN to test the node path)" >&2
fi

PY_EXE=$(python -c "import sys; print(sys.executable)" 2>/dev/null || python3 -c "import sys; print(sys.executable)" 2>/dev/null || true)
if [ -n "$PY_EXE" ]; then
  TMPBIN="$FIXTURE_ROOT/pybin"
  mkdir -p "$TMPBIN"
  PY_EXE_UNIX="$PY_EXE"
  if command -v cygpath >/dev/null 2>&1; then
    PY_EXE_UNIX=$(cygpath -u "$PY_EXE")
  fi
  cat > "$TMPBIN/python" <<EOF
#!/usr/bin/env bash
exec "$PY_EXE_UNIX" "\$@"
EOF
  chmod +x "$TMPBIN/python"
  GIT_EXE=$(command -v git)
  GIT_DIR_BIN=$(dirname "$GIT_EXE")
  ln -s "$GIT_EXE" "$TMPBIN/git" 2>/dev/null || cp "$GIT_EXE" "$TMPBIN/git.exe"
  PY_MODE_PATH="$TMPBIN:$GIT_DIR_BIN:/usr/bin:/bin"
  if env PATH="$PY_MODE_PATH" command -v node >/dev/null 2>&1; then
    FAIL=$((FAIL + 1))
    echo "FAIL [python] node still reachable in python-mode PATH; fallback not exercised" >&2
  fi
  run_suite_for_mode "python" "$PY_MODE_PATH"
else
  SKIP=$((SKIP + 1))
  echo "SKIP [python] python runtime not found" >&2
fi

# 9. No-runtime fail-closed check (neither node nor valid python in PATH)
NO_RUNTIME_BIN="$FIXTURE_ROOT/noruntime"
mkdir -p "$NO_RUNTIME_BIN"
for tool in dirname basename; do
  if t_path=$(command -v "$tool" 2>/dev/null); then
    ln -s "$t_path" "$NO_RUNTIME_BIN/$tool" 2>/dev/null || cp "$t_path" "$NO_RUNTIME_BIN/$tool"
  fi
done
if command -v cygpath >/dev/null 2>&1; then
  cp_path=$(command -v cygpath)
  ln -s "$cp_path" "$NO_RUNTIME_BIN/cygpath" 2>/dev/null || cp "$cp_path" "$NO_RUNTIME_BIN/cygpath"
fi
run_hook_case "no-runtime" "block_no_runtime_fail_closed" '{"tool_input":{"command":"git status"}}' 2 "BLOCKED: no supported runtime" "$NO_RUNTIME_BIN" "$FEAT_REPO"

printf 'SUMMARY: pass=%d fail=%d skip=%d\n' "$PASS" "$FAIL" "$SKIP"
if [ "$FAIL" -ne 0 ] || [ "$PASS" -eq 0 ]; then
  exit 1
fi
exit 0
