# Lena's voice with feeling: Resemble AI's Chatterbox, and server.py to let Home Assistant talk to it.
# Lena's releases build this and publish it as ghcr.io/soullink9/lena-voice (scripts/publish_voice_image.sh), so
# nobody has to build it: docker-compose.example.yml pulls it.
#
# Everything comes from the official places: Python's image from Docker Hub, the packages from PyPI (each checked
# against its hash), Chatterbox from Resemble AI's own GitHub at one exact commit, and at the first start its model
# from Resemble AI's own Hugging Face page, at one exact version.
#
# For 64-bit PCs (amd64): NVIDIA's packages for the graphics card are.
FROM python:3.12-slim-trixie@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore PYTHONUNBUFFERED=1 \
    HF_HOME=/models HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1 HF_HUB_DISABLE_PROGRESS_BARS=1 TQDM_DISABLE=1 \
    NUMBA_CACHE_DIR=/tmp/numba TRANSFORMERS_VERBOSITY=error PYTHONWARNINGS=ignore

# The packages, all from requirements.txt. The biggest go in first, in steps of their own: a download or an upload of
# the image that breaks off then only has to do the piece it was at again, not all 4.5 GB.
COPY requirements.txt install.sh /app/
RUN sh /app/install.sh nvidia-cudnn
RUN sh /app/install.sh nvidia-
RUN sh /app/install.sh torch==
RUN sh /app/install.sh

# Perth, which marks the sound as made by a computer, looks up its own folder with pkg_resources. Newer setuptools don't
# have that any more, so it asks Python itself, as Perth's own newer code does. Without this, Chatterbox can't start.
RUN cd "$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')/perth/perth_net" && \
    sed -i -e 's/^from pkg_resources import resource_filename$/from importlib.resources import files/' \
      -e 's/resource_filename(__name__, "pretrained")/str(files(__name__) \/ "pretrained")/' __init__.py && \
    python -c 'import perth; perth.PerthImplicitWatermarker()'

# Chatterbox itself. Without its own list of packages, which adds a demo page and other languages.
ARG CHATTERBOX=ab55923c27757c90cfcc407baa57dc25a7d25217
RUN pip install --no-deps --no-build-isolation "https://github.com/resemble-ai/chatterbox/archive/$CHATTERBOX.tar.gz"

RUN useradd --create-home --uid 10304 lena && mkdir -p /models /out && chown lena /models /out
COPY voices /voices
COPY server.py /app/
USER lena
VOLUME /models
EXPOSE 10304
ENTRYPOINT ["python", "/app/server.py"]
