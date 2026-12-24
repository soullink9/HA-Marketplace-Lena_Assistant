#!/usr/bin/env bash
# Publishes the voice server's Docker image (voice/chatterbox/) in a container registry, so
# voice/chatterbox/docker-compose.example.yml only has to pull it. Both release workflows use it: GitHub's publishes
# on ghcr.io, Gitea's in Gitea's own registry.
#
#   IMAGE=ghcr.io/soullink9/lena-voice TAG=v2026.12.23 LATEST=true \
#   REGISTRY_USER=... REGISTRY_PASSWORD=... SOURCE_URL=https://github.com/soullink9/HA-Marketplace-Lena_Assistant \
#   scripts/publish_voice_image.sh
#
# IMAGE      the image's name without a tag; it starts with the registry's host
# TAG        the release's tag; the image is tagged with its version (2026.12.23)
# LATEST     true also tags it latest. Only the newest of Lena's versions gets it (the workflows ask
#            scripts/missing_releases.py), so releases run together in any order leave the newest as latest.
# REGISTRY_HTTP  true when the registry is reached over plain HTTP, as a Gitea without a certificate is. The runner's
#            Docker may know that already (insecure-registries), but what builds the image here has to be told.
# SOURCE_URL the public repository, written into the image's labels (ghcr.io links the package to it)
#
# It's a big image (4.5 GB to download) that most releases don't change, so it's built only when voice/chatterbox/ did:
# each build is also tagged build-<git's hash of that folder>, and a release that finds its folder's build there only
# gives it the new version's name. Nobody downloads it again for a release that changed nothing in it. When something
# did change, the steps that didn't are taken from the latest image, so only the changed pieces are new.
#
# Run it from the top of the code to publish (GitHub's workflow runs main's copy of it on a tag's code, which may be
# older than the voice server: then there's nothing to publish). Needs git, and Docker with buildx.
set -euo pipefail
: "${IMAGE:?Set IMAGE, the image name without a tag}"
: "${TAG:?Set TAG, the release tag}"
: "${REGISTRY_USER:?Set REGISTRY_USER}"
: "${REGISTRY_PASSWORD:?Set REGISTRY_PASSWORD}"
: "${SOURCE_URL:?Set SOURCE_URL, the public repository}"
folder=voice/chatterbox
# What builds it, from Docker Hub, pinned like every image here
BUILDKIT=moby/buildkit:buildx-stable-1@sha256:806a47f64ca083ba5729962932a9a5221cce2caf09948e20e671161835091f0c
version="${TAG#[vV]}"

if ! [ -f "$folder/Dockerfile" ]; then
  echo "$TAG is older than the voice server: it has no image."
  exit 0
fi
if ! docker info > /dev/null 2>&1; then
  echo "::error::This job can't reach a Docker daemon. On Gitea, the job mounts the runner's /var/run/docker.sock, which act_runner allows only when its config.yaml lists it under container.valid_volumes. See CONTRIBUTING.md#releasing."
  exit 1
fi

# A login only for this run, in its own folder, removed afterwards: nothing is left in the runner's Docker setup. The
# builder goes too, and with it the 12 GB it worked in. (buildx keeps its builders in that folder, so it's made first.)
DOCKER_CONFIG="$(mktemp -d)"
export DOCKER_CONFIG
trap 'docker buildx rm lena-voice > /dev/null 2>&1 || true; rm -rf "$DOCKER_CONFIG"' EXIT
printf '%s' "$REGISTRY_PASSWORD" | docker login "${IMAGE%%/*}" --username "$REGISTRY_USER" --password-stdin

names=(--tag "$IMAGE:$version")
if [ "${LATEST:-false}" = true ]; then
  names+=(--tag "$IMAGE:latest")
fi

# BuildKit in a container of its own, on the runner's network: it sends the image straight to the registry, without
# keeping a copy in the runner's Docker. It doesn't know the runner's Docker settings, so a registry on plain HTTP goes
# into its own; every step that asks the registry something goes through this builder and uses them too.
settings="$DOCKER_CONFIG/buildkitd.toml"
: > "$settings"
if [ "${REGISTRY_HTTP:-false}" = true ]; then
  printf '[registry."%s"]\n  http = true\n' "${IMAGE%%/*}" > "$settings"
fi
docker buildx create --name lena-voice --driver docker-container --driver-opt network=host \
  --driver-opt "image=$BUILDKIT" --buildkitd-config "$settings" > /dev/null

contents=$(git rev-parse "HEAD:$folder")
build="$IMAGE:build-${contents:0:12}"
if docker buildx imagetools inspect --builder lena-voice "$build" > /dev/null 2>&1; then
  docker buildx imagetools create --builder lena-voice --prefer-index=false "${names[@]}" "$build"
  echo "Nothing in $folder changed: $version is the same image as before ($build)."
  exit 0
fi

docker buildx build --builder lena-voice --platform linux/amd64 --push --provenance=false \
  --cache-from "type=registry,ref=$IMAGE:latest" --cache-to type=inline \
  "${names[@]}" --tag "$build" \
  --label "org.opencontainers.image.title=Lena's voice server" \
  --label "org.opencontainers.image.description=Lena's voice with feeling: Resemble AI's Chatterbox, for Home Assistant's Wyoming integration" \
  --label "org.opencontainers.image.source=$SOURCE_URL" \
  --label "org.opencontainers.image.version=$version" \
  --label "org.opencontainers.image.revision=$(git rev-parse HEAD)" \
  --label "org.opencontainers.image.licenses=GPL-3.0" \
  "$folder"
echo "Published $version as $build."
