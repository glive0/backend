# SRS TLS certificate mount

SRS uses the read-only certificate mount configured by `MEDIAMTX_CERT_DIR`
for RTMPS and HTTPS. Local development certificate generation and secure
deployment-certificate requirements are documented in
[`infra/mediamtx/certificates/README.md`](../../mediamtx/certificates/README.md).

Do not store or commit private keys in this directory.
