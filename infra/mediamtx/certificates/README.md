# Local development certificates

This directory is reserved for local development TLS files. Generated
certificates and keys are ignored by Git.

From the repository root, generate a one-year self-signed certificate for
`localhost` and `127.0.0.1`:

```powershell
.\infra\mediamtx\generate-dev-certs.ps1
```

The script requires OpenSSL on `PATH` and creates `server.crt` and
`server.key`. It refuses to overwrite an existing certificate unless invoked
with `-Force`. This pair is mounted read-only and used by MediaMTX for RTSPS
and SRS for RTMPS and HTTPS.

The certificate is for local development only. It is not trusted by clients
by default and must never be deployed to Staging or Production. Install
cloud-issued certificate and matching private-key PEM files on each target
host, with access limited to the deployment/runtime account, and point
`MEDIAMTX_CERT_DIR` at that host directory. The certificate file should
contain the served certificate chain. After replacing a certificate or key,
recreate both services so they reload the files.
