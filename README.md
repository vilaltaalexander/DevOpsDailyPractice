# DevOpsDailyPractice

# Bootup Script for Mac and Linux 
#!/usr/bin/env bash
# workspace.sh
# Spins up daily devops containers, then opens up webpage that connects to it
# Works on macOS and Linux.

# ---------------- CONFIG: edit these ----------------

# One entry per tab. Add or remove lines to change how many tabs open.
URLS=(
  "http://localhost:8080"
)


# ----------------------------------------------------

minimize_terminal() {
  osascript -e 'tell application "Terminal" to set miniaturized of front window to true'
}

open_chrome() {
  case "$(uname -s)" in
    Darwin)
      # -n launches a fresh instance, which opens a new window
      open -na "Google Chrome" --args --new-window "${URLS[@]}"
      ;;
    Linux)
      for browser in google-chrome google-chrome-stable chromium chromium-browser; do
        if command -v "$browser" >/dev/null 2>&1; then
          "$browser" --new-window "${URLS[@]}" >/dev/null 2>&1 &
          return
        fi
      done
      echo "Chrome not found. Install it or edit this script with your browser's command." >&2
      ;;
    *)
      echo "Unsupported OS: $(uname -s)" >&2
      ;;
  esac
}

start_docker() {
  if ! command -v docker >/dev/null 2>&1; then
    echo "The 'docker' command isn't on your PATH." >&2
    echo "Install Docker Desktop, then open it once to finish setup." >&2
    return 1
  fi

  # 'docker info' only succeeds when the Docker engine is responding
  if docker info >/dev/null 2>&1; then
    echo "Docker is already running."
    return 0
  fi

  echo "Starting Docker Desktop..."
  docker desktop start || return 1

  # Wait for the engine to be ready (up to about 2 minutes)
  local tries=0
  until docker info >/dev/null 2>&1; do
    if (( ++tries > 60 )); then
      echo "Timed out waiting for Docker to start." >&2
      return 1
    fi
    sleep 2
  done

  echo "Docker is ready."
}
cd /Users/<INSERT-USER-NAME>/<NAME-OF-YOUR-PROJECT-FOLDER>
start_docker && 
	docker compose up -d --wait && 
	{ minmize_terminal; open_chrome; }
