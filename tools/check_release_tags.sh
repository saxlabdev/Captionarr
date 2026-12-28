#!/usr/bin/env bash
# Stop unless every image tag is explicitly absent from the registry.
# docker manifest inspect exits nonzero for a missing tag and for every other
# failure (login, network, registry error), so only its explicit absence
# wording may let a push proceed.
set -u

if [ "$#" -eq 0 ]; then
  echo "usage: $0 IMAGE [IMAGE ...]" >&2
  exit 2
fi

for image in "$@"; do
  if output=$(docker manifest inspect "$image" 2>&1); then
    echo "tag already exists, refusing to overwrite: $image" >&2
    exit 1
  fi
  lowered=$(printf '%s\n' "$output" | tr '[:upper:]' '[:lower:]')
  case "$lowered" in
    *"no such manifest"*|*"manifest unknown"*) ;;
    *)
      echo "cannot tell whether the tag exists; refusing to push: $image" >&2
      printf '%s\n' "$output" >&2
      exit 1
      ;;
  esac
done
