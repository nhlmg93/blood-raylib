ARG BASE=ubuntu:24.04
FROM ${BASE}
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    build-essential clang git curl ca-certificates python3 libgl1-mesa-dev libgl1-mesa-dri \
    libx11-dev libxrandr-dev libxi-dev libxcursor-dev libxinerama-dev libasound2-dev \
    xvfb xauth imagemagick pulseaudio pulseaudio-utils && rm -rf /var/lib/apt/lists/*
RUN mkdir /opt/blood && cd /opt/blood && \
    curl --retry 3 -fsSLo blood.tar.gz https://github.com/anomalyco/blood/releases/download/v0.0.19/blood-0.0.19-linux-x86_64.tar.gz && \
    echo '1ed9c1a22f26a5de04901a0cd2ac4e5dc86fc74dc1151231d30cc01f88a1b9c8  blood.tar.gz' | sha256sum -c - && \
    tar xf blood.tar.gz && rm blood.tar.gz
# GNU ld on Noble and Trixie rejects mixed TLS references to __blood_heap_allocs
# in the Blood 0.0.19 std archive. Select LLD inside this image only.
RUN apt-get update && apt-get install -y --no-install-recommends lld && rm -rf /var/lib/apt/lists/* && ln -s /usr/bin/ld.lld /usr/local/bin/ld
# Debian 13 splits Linux UAPI headers into /usr/lib/linux/uapi. Blood
# 0.0.19 accepts system includes under /usr/include but not those symlinks.
# Install regular copies of just the distro's x86-64 UAPI headers in the image.
RUN set -e; for header in /usr/include/x86_64-linux-gnu/asm/*.h; do \
      case "$(readlink -f "$header")" in /usr/lib/linux/uapi/*) \
        cp -L "$header" "$header.copy" && mv "$header.copy" "$header" ;; esac; \
    done
RUN useradd -m tester && mkdir /work && chown tester /work
USER tester
ENV PATH="/opt/blood:${PATH}" LIBGL_ALWAYS_SOFTWARE=1
WORKDIR /work
