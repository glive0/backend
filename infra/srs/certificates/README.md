# SRS certificates

TLS certificates are not configured in the initial SRS deployment. Do not
commit private keys or certificates containing private material here. Add a
certificate mount and SRS TLS configuration only when a verified deployment
requirement and a secure runtime secret-delivery method are available.
