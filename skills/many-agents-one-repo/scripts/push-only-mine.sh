#!/usr/bin/env bash
# Push only your own paths to a shared branch, on top of the remote, without pushing anyone
# else's local commits and without touching the checkout, the index, HEAD or other sessions' work.
#
#   push-only-mine.sh -m "docs: fix typo" apps/mine docs/mine.md           # dry run: shows the commit
#   push-only-mine.sh -m "docs: fix typo" --test "npm test" apps/mine      # also tests it in a clean copy
#   push-only-mine.sh -m "docs: fix typo" --yes apps/mine                  # really push
#
# How: fetch the remote branch, load its tree into a temporary index, add the working-tree
# version of ONLY the given paths (new, changed and deleted files), write that tree, make one
# commit whose parent is the remote branch, and push that commit to the branch.
#
# Options: --remote NAME (origin)  --branch NAME (main)  --test "CMD"  --yes
#          --allow-upstream (someone else changed your paths upstream; you've merged and checked)
set -euo pipefail

remote=origin branch=main msg="" test_cmd="" yes=0 allow_upstream=0
paths=()
while [ $# -gt 0 ]; do
  case "$1" in
    -m|--message) msg="$2"; shift 2 ;;
    --remote) remote="$2"; shift 2 ;;
    --branch) branch="$2"; shift 2 ;;
    --test) test_cmd="$2"; shift 2 ;;
    --yes) yes=1; shift ;;
    --allow-upstream) allow_upstream=1; shift ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    --) shift; while [ $# -gt 0 ]; do paths+=("$1"); shift; done ;;
    -*) echo "unknown option: $1" >&2; exit 2 ;;
    *) paths+=("$1"); shift ;;
  esac
done
[ -n "$msg" ] || { echo "need -m \"commit message\"" >&2; exit 2; }
[ ${#paths[@]} -gt 0 ] || { echo "name the paths that are yours" >&2; exit 2; }

top=$(git rev-parse --show-toplevel)
cd "$top"
for p in "${paths[@]}"; do
  case "$p" in /*|../*|*/../*|..) echo "use paths inside the repo, relative to its top: $p" >&2; exit 2 ;; esac
  if [ "$p" = "." ] || [ "$p" = "./" ]; then echo "\".\" is the whole repo, not your paths" >&2; exit 2; fi
done

echo "Fetching $remote/$branch ..."
git fetch --quiet "$remote" "$branch"
base=$(git rev-parse "refs/remotes/$remote/$branch")

# Files in your paths that someone else changed upstream since this checkout last merged it. If your
# copy differs from theirs, pushing would overwrite their change: stop. Commits this script pushed
# from this checkout are listed in .git/push-only-mine.pushed and skipped: they came from this
# working tree.
log="$(git rev-parse --git-dir)/push-only-mine.pushed"
touch "$log"
mb=$(git merge-base HEAD "$base" 2>/dev/null || echo "")
conflicts=""
foreign=""
if [ -n "$mb" ]; then
  foreign=$(git rev-list "$mb..$base" -- "${paths[@]}" | grep -v -x -F -f "$log" || true)
  for c in $foreign; do
    git diff-tree --no-commit-id --name-only -r "$c" -- "${paths[@]}"
  done | sort -u > "$log.files"
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    if git cat-file -e "$base:$f" 2>/dev/null; then
      if [ ! -f "$f" ] || [ "$(git rev-parse "$base:$f")" != "$(git hash-object -- "$f")" ]; then
        conflicts="$conflicts  $f"$'\n'
      fi
    elif [ -e "$f" ]; then
      conflicts="$conflicts  $f (deleted upstream)"$'\n'
    fi
  done < "$log.files"
  rm -f "$log.files"
fi
if [ -n "$conflicts" ] && [ $allow_upstream -eq 0 ]; then
  echo "STOP: these files in your paths changed on $remote/$branch, and your copy differs:" >&2
  printf '%s' "$conflicts" >&2
  for c in $foreign; do git log -1 --oneline "$c"; done | head -5 | sed 's/^/  commit /' >&2
  echo "Merge first (git merge $remote/$branch), check the result, then rerun. --allow-upstream overrides." >&2
  exit 3
fi

tmp_index=$(mktemp "${TMPDIR:-/tmp}/pom-index.XXXXXX")
tmp_tree_dir=""
cleanup() { rm -f "$tmp_index"; [ -z "$tmp_tree_dir" ] || rm -rf "$tmp_tree_dir"; }
trap cleanup EXIT

GIT_INDEX_FILE="$tmp_index" git read-tree "$base"
GIT_INDEX_FILE="$tmp_index" git add -A -- "${paths[@]}"
tree=$(GIT_INDEX_FILE="$tmp_index" git write-tree)

if [ "$tree" = "$(git rev-parse "$base^{tree}")" ]; then
  echo "Nothing to push: your paths already match $remote/$branch."
  exit 0
fi

# Every changed file must sit under one of your paths.
outside=""
while IFS= read -r f; do
  inside=0
  for p in "${paths[@]}"; do
    p="${p%/}"
    case "$f" in "$p"|"$p"/*) inside=1 ;; esac
  done
  [ $inside -eq 1 ] || outside="$outside$f"$'\n'
done < <(git diff --name-only "$base" "$tree")
if [ -n "$outside" ]; then
  echo "STOP: these changed files are outside your paths:" >&2; printf '%s' "$outside" >&2; exit 4
fi

# A light secret scan of the added lines.
if git diff "$base" "$tree" | grep -E '^\+' | grep -E -q \
  'AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,}|sk-[A-Za-z0-9_-]{32,}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}'; then
  echo "STOP: the change adds something that looks like a secret key. Remove it (and rotate it if it was ever pushed)." >&2
  git diff "$base" "$tree" | grep -E -n '^\+.*(AKIA|PRIVATE KEY|ghp_|github_pat_|sk-|xox[baprs]-|AIza)' | head -5 >&2
  exit 5
fi

commit=$(git commit-tree "$tree" -p "$base" -m "$msg")
echo
echo "Commit $commit on top of $remote/$branch ($(git rev-parse --short "$base")):"
git diff --stat "$base" "$commit"

if [ -n "$test_cmd" ]; then
  tmp_tree_dir=$(mktemp -d "${TMPDIR:-/tmp}/pom-tree.XXXXXX")
  git archive "$commit" | tar -x -C "$tmp_tree_dir"
  echo
  echo "Testing the exact commit in a clean copy ($tmp_tree_dir): $test_cmd"
  if ! (cd "$tmp_tree_dir" && bash -c "$test_cmd"); then
    echo "STOP: the test failed on the exact commit. Nothing was pushed." >&2
    exit 6
  fi
  echo "Test passed."
fi

if [ $yes -eq 0 ]; then
  echo
  echo "Dry run: nothing pushed. To push this commit:"
  echo "  git push $remote \"${commit}:refs/heads/${branch}\""
  echo "or rerun with --yes."
  exit 0
fi

echo
if ! git push "$remote" "${commit}:refs/heads/${branch}"; then
  echo "Push refused (the branch probably moved). Rerun this script: it fetches again and rebuilds." >&2
  exit 7
fi
echo "$commit" >> "$log"
echo
echo "Pushed $commit to $remote/$branch."
echo "Your local branch doesn't contain it yet. When it suits the other sessions:"
echo "  git add -A -- ${paths[*]} && git commit -m \"$msg\" -- ${paths[*]}"
echo "  git merge $remote/$branch    # the same change on both sides merges cleanly"
