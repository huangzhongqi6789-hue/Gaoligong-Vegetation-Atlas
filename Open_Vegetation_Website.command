#!/bin/zsh
cd "$(dirname "$0")"
python3 scripts/bootstrap.py
if [ $? -ne 0 ]; then
  read -r '?Press Return to close…'
fi
