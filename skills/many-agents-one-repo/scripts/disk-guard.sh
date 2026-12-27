#!/usr/bin/env bash
# Stop a long job before it fills the disk.
#
#   disk-guard.sh --check                        # exit 1 if under 25 GB free (use between steps)
#   disk-guard.sh -- docker build -t mine .      # run a job; stop it if free space drops under 25 GB
#   disk-guard.sh --min-gb 40 --every 15 --cleanup "rm -rf ./.cache/build" -- ./long-job.sh
#
# Options: --min-gb N (25)  --path DIR (.)  --every SECONDS (30)
#          --cleanup "CMD"  run once when space runs low, before stopping the job: clear only caches
#                           YOUR job made, never shared ones (no docker system/volume prune)
# Exit codes: the job's own code; 75 when the guard stopped it; 1 from --check when space is low.
set -uo pipefail

min_gb=25 path=. every=30 cleanup="" check=0
while [ $# -gt 0 ]; do
  case "$1" in
    --min-gb) min_gb="$2"; shift 2 ;;
    --path) path="$2"; shift 2 ;;
    --every) every="$2"; shift 2 ;;
    --cleanup) cleanup="$2"; shift 2 ;;
    --check) check=1; shift ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    --) shift; break ;;
    *) break ;;
  esac
done

free_gb() {
  # POSIX df: 1K blocks, 4th column is space available to this user.
  df -Pk "$path" 2>/dev/null | awk 'NR==2 { printf "%d", $4 / 1048576 }'
}

now=$(free_gb)
if [ -z "$now" ]; then echo "disk-guard: can't read free space for $path" >&2; exit 2; fi

if [ $check -eq 1 ]; then
  if [ "$now" -lt "$min_gb" ]; then
    echo "disk-guard: only ${now} GB free on $path (minimum ${min_gb} GB). Stop and clear your own caches." >&2
    exit 1
  fi
  echo "disk-guard: ${now} GB free on $path (minimum ${min_gb} GB)."
  exit 0
fi

[ $# -gt 0 ] || { echo "disk-guard: give a command after --, or use --check" >&2; exit 2; }
if [ "$now" -lt "$min_gb" ]; then
  echo "disk-guard: only ${now} GB free before starting (minimum ${min_gb} GB). Not starting." >&2
  exit 75
fi

set -m                    # the job gets its own process group, so the whole group can be stopped
"$@" &
job=$!
set +m
echo "disk-guard: started pid $job with ${now} GB free; stops it under ${min_gb} GB (checks every ${every}s)." >&2

stop_job() {
  kill -TERM -- "-$job" 2>/dev/null || kill -TERM "$job" 2>/dev/null
  for _ in $(seq 1 20); do kill -0 "$job" 2>/dev/null || return 0; sleep 1; done
  kill -KILL -- "-$job" 2>/dev/null || kill -KILL "$job" 2>/dev/null
}
trap 'stop_job; exit 130' INT TERM

cleaned=0
while kill -0 "$job" 2>/dev/null; do
  sleep "$every" &
  wait $! 2>/dev/null
  kill -0 "$job" 2>/dev/null || break
  now=$(free_gb)
  [ -n "$now" ] || continue
  if [ "$now" -lt "$min_gb" ]; then
    if [ -n "$cleanup" ] && [ $cleaned -eq 0 ]; then
      echo "disk-guard: ${now} GB free; running cleanup: $cleanup" >&2
      bash -c "$cleanup" || true
      cleaned=1
      now=$(free_gb)
      [ "$now" -lt "$min_gb" ] || { echo "disk-guard: ${now} GB free after cleanup; job continues." >&2; continue; }
    fi
    echo "disk-guard: only ${now} GB free (minimum ${min_gb} GB). Stopping the job." >&2
    stop_job
    wait "$job" 2>/dev/null
    exit 75
  fi
done
wait "$job"
exit $?
