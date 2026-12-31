#!/bin/zsh -f
# Bihani local launcher. All installs stay in this folder unless you choose Homebrew.
emulate -L zsh
setopt ERR_EXIT NO_UNSET PIPE_FAIL
umask 077
cd -- "${0:A:h}/nepal-news"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
print 'Bihani  ·  Nepal morning desk'
typeset -a missing
choose_python(){
  local candidate
  for candidate in python3.13 python3.12 python3.14 python3.11 python3; do
    if command -v "$candidate" >/dev/null && "$candidate" -c 'import sys, ensurepip, venv; sys.exit(0 if sys.version_info >= (3,11) else 1)' 2>/dev/null; then
      py="$candidate"
      return 0
    fi
  done
  return 1
}
missing=()
choose_python || missing+=(python@3.13)
if ! command -v npm >/dev/null || ! node -e 'process.exit(Number(process.versions.node.split(".")[0])>=20 ? 0 : 1)' 2>/dev/null; then missing+=(node); fi
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then missing+=(ffmpeg); fi
if (( ${#missing} )); then
  print "Missing software  $missing"
  if ! command -v brew >/dev/null; then
    print 'Install Homebrew from https://brew.sh and run this launcher again.'
    print 'You can also install Python 3.11+, Node 20+ and FFmpeg separately.'
    exit 1
  fi
  read -r "answer?Install the missing packages with Homebrew? [y/N] "
  [[ "$answer" == [Yy] ]] || exit 1
  brew install "${missing[@]}"
  rehash
  choose_python || { print 'Python 3.11+ is required.'; exit 1; }
fi
if [[ ! -x .venv/bin/python ]]; then "$py" -m venv .venv; fi
if [[ ! -f .venv/.bihani-installed || requirements.txt -nt .venv/.bihani-installed ]] || ! .venv/bin/python -c 'import flask,waitress,googleapiclient,google_auth_oauthlib,keyring,trafilatura' 2>/dev/null; then
  print 'Setting up Python dependencies in .venv …'
  .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
  touch .venv/.bihani-installed
fi
if [[ ! -f node_modules/.package-lock.json || package-lock.json -nt node_modules/.package-lock.json ]] || ! node fonts.cjs >/dev/null 2>&1; then
  print 'Installing local banner renderer …'
  npm ci --no-fund --no-audit
fi
.venv/bin/python run.py check
exec .venv/bin/python studio.py
