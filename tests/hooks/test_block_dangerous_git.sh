#!/usr/bin/env bash
set -u

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_DIR=$(cd "$SCRIPT_DIR/../.." && pwd)
HOOK="$REPO_DIR/.claude/hooks/block-dangerous-git.sh"

MAIN_WORKTREE=""
while IFS= read -r line; do
  case "$line" in
    worktree\ *)
      current_wt=${line#worktree }
      ;;
    branch\ refs/heads/main)
      MAIN_WORKTREE="$current_wt"
      break
      ;;
  esac
done < <(git -C "$REPO_DIR" worktree list --porcelain 2>/dev/null)

PASS=0
FAIL=0

run_hook_case() {
  local mode="$1"
  local label="$2"
  local json_payload="$3"
  local expected_rc="$4"
  local path_override="${5:-}"

  local out=""
  local rc=0
  if [ -n "$path_override" ]; then
    out=$(cd "$REPO_DIR" && PATH="$path_override" "$BASH" "$HOOK" <<<"$json_payload" 2>&1)
    rc=$?
  else
    out=$(cd "$REPO_DIR" && "$BASH" "$HOOK" <<<"$json_payload" 2>&1)
    rc=$?
  fi

  if [ "$rc" -eq "$expected_rc" ]; then
    PASS=$((PASS + 1))
  else
    FAIL=$((FAIL + 1))
    printf 'FAIL [%s] %s: expected=%s actual=%s output=%s\n' "$mode" "$label" "$expected_rc" "$rc" "$out" >&2
  fi
}

make_payload() {
  node -e 'process.stdout.write(JSON.stringify({tool_input:{command:process.argv[1]}}))' "$1"
}

run_suite_for_mode() {
  local mode="$1"
  local path_override="${2:-}"

  # 1. Allowed non-protected branch pushes (including branch names containing "main")
  run_hook_case "$mode" "allow_feat_T022" "$(make_payload 'git push origin feat/T022')" 0 "$path_override"
  run_hook_case "$mode" "allow_feat_fix_main_panel" "$(make_payload 'git push -u origin feat/fix-main-panel')" 0 "$path_override"
  run_hook_case "$mode" "allow_domain_model_main" "$(make_payload 'git push origin domain-model-main')" 0 "$path_override"
  run_hook_case "$mode" "allow_refs_heads_feat_main" "$(make_payload 'git push origin refs/heads/feat/main')" 0 "$path_override"
  run_hook_case "$mode" "allow_repo_eq_feat" "$(make_payload 'git push --repo=origin feat/T022')" 0 "$path_override"
  run_hook_case "$mode" "allow_repo_space_feat" "$(make_payload 'git push --repo origin feat/T022')" 0 "$path_override"
  run_hook_case "$mode" "allow_implicit_on_chore" "$(make_payload 'git push')" 0 "$path_override"
  run_hook_case "$mode" "allow_implicit_origin_on_chore" "$(make_payload 'git push origin')" 0 "$path_override"
  run_hook_case "$mode" "allow_HEAD_on_chore" "$(make_payload 'git push origin HEAD')" 0 "$path_override"
  run_hook_case "$mode" "allow_safe_git_status" "$(make_payload 'git status')" 0 "$path_override"
  run_hook_case "$mode" "allow_safe_checkout_file" "$(make_payload 'git checkout -- README.md')" 0 "$path_override"
  run_hook_case "$mode" "allow_safe_branch_d" "$(make_payload 'git branch -d feat/done')" 0 "$path_override"

  # 2. Protected branch main/master explicit & implicit pushes
  run_hook_case "$mode" "block_origin_main" "$(make_payload 'git push origin main')" 2 "$path_override"
  run_hook_case "$mode" "block_origin_master" "$(make_payload 'git push origin master')" 2 "$path_override"
  run_hook_case "$mode" "block_refs_heads_main" "$(make_payload 'git push origin refs/heads/main')" 2 "$path_override"
  run_hook_case "$mode" "block_refs_heads_master" "$(make_payload 'git push origin refs/heads/master')" 2 "$path_override"
  run_hook_case "$mode" "block_HEAD_main" "$(make_payload 'git push origin HEAD:main')" 2 "$path_override"
  run_hook_case "$mode" "block_HEAD_refs_heads_main" "$(make_payload 'git push origin HEAD:refs/heads/main')" 2 "$path_override"
  run_hook_case "$mode" "block_star_main" "$(make_payload 'git push origin *:main')" 2 "$path_override"
  run_hook_case "$mode" "block_colon_main" "$(make_payload 'git push origin :main')" 2 "$path_override"
  run_hook_case "$mode" "block_colon_refs_master" "$(make_payload 'git push origin :refs/heads/master')" 2 "$path_override"
  run_hook_case "$mode" "block_delete_main" "$(make_payload 'git push origin --delete main')" 2 "$path_override"
  run_hook_case "$mode" "block_matching_colon" "$(make_payload 'git push origin :')" 2 "$path_override"
  run_hook_case "$mode" "block_wildcard_refs" "$(make_payload 'git push origin refs/heads/*:refs/heads/*')" 2 "$path_override"
  run_hook_case "$mode" "block_wildcard_star" "$(make_payload 'git push origin *:*')" 2 "$path_override"

  # 3. --repo flag bypasses
  run_hook_case "$mode" "block_repo_eq_main" "$(make_payload 'git push --repo=origin main')" 2 "$path_override"
  run_hook_case "$mode" "block_repo_space_main" "$(make_payload 'git push --repo origin main')" 2 "$path_override"
  run_hook_case "$mode" "block_repo_eq_plus_feat" "$(make_payload 'git push --repo=origin +feat/x')" 2 "$path_override"
  run_hook_case "$mode" "block_repo_eq_HEAD_main" "$(make_payload 'git push --repo=origin HEAD:main')" 2 "$path_override"
  run_hook_case "$mode" "block_repo_eq_colon" "$(make_payload 'git push --repo=origin :')" 2 "$path_override"

  # 4. Force push variants regardless of flag position
  run_hook_case "$mode" "block_origin_main_force" "$(make_payload 'git push origin main --force')" 2 "$path_override"
  run_hook_case "$mode" "block_force_origin_main" "$(make_payload 'git push --force origin main')" 2 "$path_override"
  run_hook_case "$mode" "block_f_feat" "$(make_payload 'git push -f origin feat/x')" 2 "$path_override"
  run_hook_case "$mode" "block_feat_f" "$(make_payload 'git push origin feat/x -f')" 2 "$path_override"
  run_hook_case "$mode" "block_force_with_lease" "$(make_payload 'git push --force-with-lease origin feat/x')" 2 "$path_override"
  run_hook_case "$mode" "block_force_with_lease_eq" "$(make_payload 'git push origin feat/main-fix --force-with-lease=feat/main-fix')" 2 "$path_override"
  run_hook_case "$mode" "block_force_if_includes" "$(make_payload 'git push --force-if-includes origin feat/x')" 2 "$path_override"
  run_hook_case "$mode" "block_plus_feat" "$(make_payload 'git push origin +feat/x')" 2 "$path_override"
  run_hook_case "$mode" "block_all" "$(make_payload 'git push --all origin')" 2 "$path_override"
  run_hook_case "$mode" "block_mirror" "$(make_payload 'git push --mirror origin')" 2 "$path_override"

  # 5. Multiline LF / CRLF & shell wrappers
  run_hook_case "$mode" "block_multiline_lf" "$(make_payload $'echo ok\ngit push origin main')" 2 "$path_override"
  run_hook_case "$mode" "block_multiline_crlf" "$(make_payload $'echo ok\r\ngit push origin main')" 2 "$path_override"
  run_hook_case "$mode" "block_subshell_parens" "$(make_payload '(git push origin main)')" 2 "$path_override"
  run_hook_case "$mode" "block_subshell_parens_reset" "$(make_payload '(echo hi; git reset --hard)')" 2 "$path_override"
  run_hook_case "$mode" "block_command_wrapper" "$(make_payload 'command git push origin main')" 2 "$path_override"
  run_hook_case "$mode" "block_env_wrapper" "$(make_payload 'env FOO=1 git push origin main')" 2 "$path_override"
  run_hook_case "$mode" "block_exec_wrapper" "$(make_payload 'exec git push origin main')" 2 "$path_override"

  # 6. Implicit push / delete HEAD on main worktree
  if [ -n "$MAIN_WORKTREE" ]; then
    run_hook_case "$mode" "block_C_space_main_push" "$(make_payload "git -C \"$MAIN_WORKTREE\" push")" 2 "$path_override"
    run_hook_case "$mode" "block_C_attached_main_push" "$(make_payload "git -C\"$MAIN_WORKTREE\" push")" 2 "$path_override"
    run_hook_case "$mode" "block_C_main_push_origin" "$(make_payload "git -C \"$MAIN_WORKTREE\" push origin")" 2 "$path_override"
    run_hook_case "$mode" "block_cd_main_push" "$(make_payload "cd \"$MAIN_WORKTREE\" && git push")" 2 "$path_override"
    run_hook_case "$mode" "block_cd_main_delete_HEAD" "$(make_payload "cd \"$MAIN_WORKTREE\" && git push origin --delete HEAD")" 2 "$path_override"
    run_hook_case "$mode" "block_C_main_HEAD" "$(make_payload "git -C \"$MAIN_WORKTREE\" push origin HEAD")" 2 "$path_override"
  fi
  run_hook_case "$mode" "block_delete_HEAD_on_non_main" "$(make_payload 'git push origin --delete HEAD')" 2 "$path_override"

  # 7. Destructive git commands
  run_hook_case "$mode" "block_reset_hard" "$(make_payload 'git reset --hard')" 2 "$path_override"
  run_hook_case "$mode" "block_clean_f" "$(make_payload 'git clean -f')" 2 "$path_override"
  run_hook_case "$mode" "block_clean_fd" "$(make_payload 'git clean -fd')" 2 "$path_override"
  run_hook_case "$mode" "block_branch_D" "$(make_payload 'git branch -D feat/x')" 2 "$path_override"
  run_hook_case "$mode" "block_branch_df" "$(make_payload 'git branch -df feat/x')" 2 "$path_override"
  run_hook_case "$mode" "block_branch_delete_force" "$(make_payload 'git branch --delete --force feat/x')" 2 "$path_override"
  run_hook_case "$mode" "block_checkout_dot" "$(make_payload 'git checkout .')" 2 "$path_override"
  run_hook_case "$mode" "block_checkout_dot_slash" "$(make_payload 'git checkout ./')" 2 "$path_override"
  run_hook_case "$mode" "block_restore_dot" "$(make_payload 'git restore .')" 2 "$path_override"
  run_hook_case "$mode" "block_restore_dot_slash" "$(make_payload 'git restore ./')" 2 "$path_override"

  # 8. Fail-closed invalid JSON inputs
  run_hook_case "$mode" "block_invalid_json" '{bad json' 2 "$path_override"
  run_hook_case "$mode" "block_empty_input" '' 2 "$path_override"
  run_hook_case "$mode" "block_missing_command" '{"tool_input":{}}' 2 "$path_override"
}

run_suite_for_mode "node"

PY_EXE=$(python -c "import sys; print(sys.executable)" 2>/dev/null || true)
if [ -n "$PY_EXE" ]; then
  TMPBIN=$(mktemp -d)
  trap 'rm -rf "$TMPBIN"' EXIT
  cat > "$TMPBIN/python" <<EOF
#!/usr/bin/env bash
exec "$(cygpath -u "$PY_EXE")" "\$@"
EOF
  chmod +x "$TMPBIN/python"
  GIT_EXE=$(command -v git)
  GIT_DIR_BIN=$(dirname "$GIT_EXE")
  ln -s "$GIT_EXE" "$TMPBIN/git" 2>/dev/null || cp "$GIT_EXE" "$TMPBIN/git.exe"
  run_suite_for_mode "python" "$TMPBIN:$GIT_DIR_BIN:/usr/bin:/bin"
else
  echo "SKIP python fallback suite: python not found" >&2
fi

printf 'SUMMARY: pass=%d fail=%d\n' "$PASS" "$FAIL"
if [ "$FAIL" -ne 0 ]; then
  exit 1
fi
exit 0
