FROM python:3.13-slim

ARG ANDROID_CMDLINE_TOOLS_REVISION=11076708

ENV ANDROID_SDK_ROOT=/opt/android-sdk \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        ca-certificates \
        curl \
        openjdk-17-jre-headless \
        unzip \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --no-cache-dir uv

RUN mkdir -p "${ANDROID_SDK_ROOT}/cmdline-tools" /tmp/android-cmdline-tools \
    && curl --fail --location --silent --show-error \
        "https://dl.google.com/android/repository/commandlinetools-linux-${ANDROID_CMDLINE_TOOLS_REVISION}_latest.zip" \
        --output /tmp/android-commandlinetools.zip \
    && unzip -q /tmp/android-commandlinetools.zip -d /tmp/android-cmdline-tools \
    && mv /tmp/android-cmdline-tools/cmdline-tools \
        "${ANDROID_SDK_ROOT}/cmdline-tools/latest" \
    && yes | "${ANDROID_SDK_ROOT}/cmdline-tools/latest/bin/sdkmanager" \
        --sdk_root="${ANDROID_SDK_ROOT}" --licenses >/dev/null \
    && "${ANDROID_SDK_ROOT}/cmdline-tools/latest/bin/sdkmanager" \
        --sdk_root="${ANDROID_SDK_ROOT}" \
        "platform-tools" \
        "build-tools;35.0.0" \
    && rm -rf /tmp/android-cmdline-tools /tmp/android-commandlinetools.zip

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src ./src

RUN uv sync --locked --no-dev --no-editable \
    && useradd --create-home --uid 10001 app \
    && mkdir -p /app/artifacts \
    && chown -R app:app /app /opt/venv

ENV PATH="/opt/venv/bin:/opt/android-sdk/platform-tools:/opt/android-sdk/build-tools/35.0.0:${PATH}"

USER app

EXPOSE 8000

CMD ["uvicorn", "testpilot_ai.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
