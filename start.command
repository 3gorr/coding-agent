#!/bin/zsh
cd -- "$(dirname -- "$0")"
if [[ ! -x .venv/bin/python ]]; then
  echo 'Сначала выполните установку из README.md (Python 3.11+).'
  read 'reply?Нажмите Enter для выхода'
  exit 1
fi
.venv/bin/python -m agent gui
