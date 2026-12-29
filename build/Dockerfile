# SPDX-License-Identifier: MIT
FROM debian:trixie-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        e2fsprogs fdisk zstd python3 ca-certificates curl mount util-linux \
 && rm -rf /var/lib/apt/lists/* && mkdir -p /work /in /out
