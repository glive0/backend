# Kubernetes Manifests

- `base/`: Shared Deployments, Services, and ConfigMaps (`srs`, `mediamtx`, `api`, `hls-agent`).
- `overlays/dev|staging|production/`: Environment-specific Kustomize overlays.
