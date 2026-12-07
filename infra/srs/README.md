# SRS

SRS is the only infrastructure component in the initial scope. Root-level
Compose files own its deployment; this directory contains only SRS-specific
configuration and documentation.

The service uses the official `ossrs/srs:v7.0-b0` image pinned to the
multi-platform manifest digest `sha256:36c11cac65adac3e392da905d432df6a497e640ad58d177df958bf7e2e96386e`.
That digest was checked against the official Docker Hub tag metadata on
2026-12-07. All environments therefore use the same immutable image.

The configuration enables RTMP on container port 1935. The HTTP API, HTTP
server, and RTC server are disabled. The root Compose health check verifies a
local TCP connection to the RTMP listener. No media or other persistent state
is stored by this configuration.

The environment overlays bind RTMP to the configured host address. The
examples use loopback so deployment does not expose the port publicly by
default. Set an appropriate private or public interface only after configuring
the host firewall and network access. TLS is not configured.
