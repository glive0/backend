# 5-Node Production Live-Streaming & Control Plane Architecture (OVHcloud + Kubernetes)

## 1. Executive Summary & Architectural Goals

This document consolidates the infrastructure, data-layer, security, and high-availability (HA) design for a cost-effective, production-grade live-streaming platform hosted on **5 OVHcloud dedicated servers** running **Kubernetes**.

### Core Design Principles
* **Strict 5-Node Budget with True Quorum:** Maintain `etcd` quorum (3 control-plane nodes) alongside quorum-backed data stores and isolated live media workloads without expanding node count.
* **Separation of Hot Media vs. Control Traffic:** Keep real-time media ingest (`RTMP/S`, `SRT`, `WHIP/WHEP`) and HLS segment delivery (**Cloudflare R2 + CDN**) off the HTTP API Gateway and Identity Provider.
* **Single Source of Truth per Data Store:** Avoid cross-database dual writes on hot paths by isolating ephemeral state (**Valkey**), durable event history (**MongoDB**), relational/identity data (**PostgreSQL**), and async jobs (**NATS JetStream**).
* **Zero-Disruption Publisher Reconnects:** Handle broadcaster network drops (`5s–30s`) gracefully across pods using `epoch` / `connectionId` fencing, monotonic `hls_seq` counters, `#EXT-X-DISCONTINUITY` tags, and in-memory `tmpfs` segment staging.

---

## 2. Final Technology Stack & Justification

| Layer | Selected Component | Why It Fits | Key Operational Guardrails |
| :--- | :--- | :--- | :--- |
| **Container Orchestration & CNI** | **Kubernetes + Cilium eBPF** (`kubeProxyReplacement: true`, `LB-IPAM` + `L2 Announcements`) | High-performance L4/L7 eBPF routing without `kube-proxy` overhead; native VIP assignment via L2 announcements. | Run `etcd` + control plane across **3 nodes** (`Nodes 1–3`) so losing 1 node preserves quorum (`2 of 3`). |
| **Edge HTTP Entry** | **OVHcloud Load Balancer** (Active-Active HTTPS) | True active-active load balancing across gateway replicas (unlike a standalone failover IP, which is active-passive). | Route HTTP/HTTPS control & auth traffic only; media ports bypass this LB. |
| **API Gateway** | **Kong Gateway (OSS, DB-less mode)** | Declarative YAML/JSON config (`KONG_DATABASE=off`) managed via Git; zero extra PostgreSQL schema/migration overhead. | Kong OSS `jwt` plugin does not auto-rotate Keycloak JWKS; automate key sync in CI/CD (or use an OIDC-capable gateway) and push full config to all replicas on rollout. |
| **Identity Provider** | **Keycloak (Clustered HA)** | Battle-tested OIDC/OAuth2 provider under Apache-2.0; stores realms, users, and clients in a logical PostgreSQL database. | Run 2+ replicas across control nodes with identical external issuer hostname and bounded DB connection pools. |
| **Live Media Ingest** | **SRS** + **MediaMTX** (Separate Workloads) + **Go Sidecars** | Supports `RTMP/S`, `SRT`, and `WHIP/WHEP`. Go sidecars manage `tmpfs` (`/dev/shm`) HLS staging, `hls_seq`, `#EXT-X-DISCONTINUITY`, and R2 uploads. | **Never** co-locate SRS and MediaMTX in the same pod (avoids RTMP port `1935` conflicts and coupled restarts). Wire SRS `on_publish`/`on_unpublish` and MediaMTX HTTP auth + `runOnReady` to `API/Orch`. |
| **CDN & HLS Delivery** | **Cloudflare R2 + CDN** (with Signed URLs / Edge Worker Auth) | Offloads 100% of viewer HLS `.m3u8` and segment bandwidth from OVHcloud servers. | Enforce playback authorization at the edge (signed URLs/tokens or Cloudflare Worker) so HLS URLs cannot be freely shared. |
| **Ephemeral State & Locks** | **Valkey** (Split: Stream State HA + Separate Rate-Limit Instance) | Lightweight, BSD-licensed in-memory store for sub-millisecond stream locks, `epoch`, `hls_seq`, discontinuity flags, and `15–30s` reconnect grace TTLs. | Isolate stream-state Valkey (`maxmemory-policy noeviction` + Sentinel) from rate-limit counters so rate-limit bursts never block lock writes. Reconcile async failover gaps via `epoch` + MongoDB. |
| **Document Store** | **MongoDB (3-Node Replica Set)** | Stores durable stream sessions, publish/pause/resume intervals, QoS logs, and flexible event records. | 3-member replica set (`1 Primary + 2 Secondaries`) across 3 nodes; cap `wiredTigerCacheSizeGB` to prevent OOMs. |
| **Relational Store** | **PostgreSQL (1 Primary + 2 Replicas via CNPG / Patroni)** | Stores Keycloak identity tables plus relational users, plans, entitlements, and billing records. | Automated failover across 3 nodes; enforce `shared_buffers` caps and connection pooling (`MaxOpenConns`). |
| **Message Queue** | **NATS JetStream (3-Node Cluster)** | Lightweight Go binary with Raft consensus for async lifecycle events, cross-store sync, webhooks, and post-processing. | Keep off the hot ingest/segment path; enforce explicit acks (`AckExplicit`), stream size/age caps, and idempotent consumers. |

---

## 3. Production Hardening Decisions (Key Fixes Applied)

1. **3-Node `etcd` Quorum on a 5-Node Budget:**
   * Instead of running only 2 control nodes (where losing 1 node breaks `etcd` quorum), **Nodes 1, 2, and 3** host the Kubernetes control plane + `etcd` (`quorum = 2/3`), while workloads spread across all 5 nodes with strict resource limits.
2. **Kong OSS Key Rotation & Declarative Rollouts:**
   * Because DB-less Kong OSS lacks enterprise OIDC auto-discovery, CI/CD pipelines synchronize Keycloak public keys into `kong.yml` and roll out the full declarative configuration across all Kong replicas (`POST /config` or hashed `ConfigMap` rolling restart).
3. **Valkey Workload Isolation & Failover Safety:**
   * Separating rate-limit counters from the `noeviction` stream-state Valkey cluster prevents high-cardinality rate-limit traffic from exhausting memory and blocking `on_publish` / `hls_seq` writes. Because Valkey replication is asynchronous, `API/Orch` validates `epoch` and reconciles session intervals against **MongoDB** after a failover.
4. **Decoupled SRS & MediaMTX + WHIP/WHEP Session Affinity:**
   * SRS and MediaMTX run as independent Kubernetes workloads with distinct ports/VIPs via **Cilium LB-IPAM + L2 Announcements**. WHIP/WHEP signaling and UDP media pin to the specific pod holding the stream (or route via SRS Proxy / MediaMTX session routing).
5. **Noisy-Neighbor Protection & Operations:**
   * Hard CPU/memory requests and limits, capped `tmpfs` volume sizes, Prometheus/Loki observability, and scheduled off-cluster backups to object storage protect database I/O and memory during live stream spikes.

---

## 4. 5-Node Kubernetes Topology & Placement Matrix

| Node | Control Plane (`etcd`) | Gateway & Identity | Live Media & Orchestration | Quorum Data Stores & Queue |
| :--- | :--- | :--- | :--- | :--- |
| **Node 1** | K8s Control Plane + `etcd` (1) | Kong (DB-less) + Keycloak (1) | `API/Orch` + Media Pods | PostgreSQL (Primary) + Valkey Stream (Primary) |
| **Node 2** | K8s Control Plane + `etcd` (2) | Kong (DB-less) + Keycloak (2) | `API/Orch` + Media Pods | MongoDB (Primary) + NATS JetStream (1) + Valkey RateLimit |
| **Node 3** | K8s Control Plane + `etcd` (3) | — (Headroom for quorum/media) | `API/Orch` + SRS + Go Sidecar | PostgreSQL (Replica 1) + MongoDB (Secondary 1) + Valkey Stream (Replica 1) + NATS (2) |
| **Node 4** | Worker Node | — | SRS + MediaMTX + Go Sidecars | PostgreSQL (Replica 2) + MongoDB (Secondary 2) + Valkey Stream (Replica 2) + NATS (3) |
| **Node 5** | Worker Node | — | SRS + MediaMTX + Go Sidecars + Monitoring/Logs | Dedicated Media & Observability Headroom (Off-cluster backup agent) |

---

## 5. High-Level Architecture Diagram (SVG)

<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 820" width="1160" height="820" font-family="Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif">
  <defs>
    <marker id="arrow-blue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#2563EB"/>
    </marker>
    <marker id="arrow-emerald" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#059669"/>
    </marker>
    <marker id="arrow-purple" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#7C3AED"/>
    </marker>
    <marker id="arrow-amber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#D97706"/>
    </marker>
    <filter id="shadow" x="-4%" y="-4%" width="108%" height="108%">
      <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0F172A" flood-opacity="0.06"/>
    </filter>
  </defs>

  <!-- Background -->
  <rect width="1160" height="820" fill="#F8FAFC"/>

  <!-- Title & Legend -->
  <text x="32" y="40" font-size="20" font-weight="700" fill="#0F172A">Hardened 5-Node Kubernetes Live-Streaming &amp; Control Architecture</text>
  <text x="32" y="62" font-size="12.5" fill="#475569">3-Node etcd Quorum (Nodes 1–3) • Isolated Media &amp; Quorum Data Stores (Nodes 1–5) • R2 + Edge-Authenticated HLS</text>

  <g transform="translate(680, 24)">
    <rect width="448" height="42" rx="8" fill="#FFFFFF" stroke="#E2E8F0"/>
    <line x1="14" y1="21" x2="38" y2="21" stroke="#2563EB" stroke-width="2" marker-end="url(#arrow-blue)"/>
    <text x="46" y="25" font-size="11" font-weight="600" fill="#334155">HTTPS Control/Auth</text>

    <line x1="168" y1="21" x2="192" y2="21" stroke="#059669" stroke-width="2" marker-end="url(#arrow-emerald)"/>
    <text x="200" y="25" font-size="11" font-weight="600" fill="#334155">Live Media Ingest</text>

    <line x1="312" y1="21" x2="336" y2="21" stroke="#D97706" stroke-width="2" marker-end="url(#arrow-amber)"/>
    <text x="344" y="25" font-size="11" font-weight="600" fill="#334155">HLS R2 / Playback</text>
  </g>

  <!-- ==================== ROW 1: EXTERNAL CLIENTS & EDGE ==================== -->
  <!-- Web / Mobile App -->
  <g transform="translate(32, 92)" filter="url(#shadow)">
    <rect width="210" height="66" rx="10" fill="#FFFFFF" stroke="#93C5FD" stroke-width="1.5"/>
    <text x="105" y="27" text-anchor="middle" font-size="13" font-weight="700" fill="#1E3A8A">Web / Mobile Clients</text>
    <text x="105" y="47" text-anchor="middle" font-size="11" fill="#475569">OIDC Login, Stream &amp; Playback Auth</text>
  </g>

  <!-- OVHcloud Active-Active LB -->
  <g transform="translate(292, 92)" filter="url(#shadow)">
    <rect width="230" height="66" rx="10" fill="#EFF6FF" stroke="#3B82F6" stroke-width="1.5"/>
    <text x="115" y="27" text-anchor="middle" font-size="13" font-weight="700" fill="#1D4ED8">OVHcloud Load Balancer</text>
    <text x="115" y="47" text-anchor="middle" font-size="11" fill="#1E40AF">Active-Active HTTPS Ingress</text>
  </g>

  <!-- Broadcasters -->
  <g transform="translate(572, 92)" filter="url(#shadow)">
    <rect width="230" height="66" rx="10" fill="#FFFFFF" stroke="#6EE7B7" stroke-width="1.5"/>
    <text x="115" y="27" text-anchor="middle" font-size="13" font-weight="700" fill="#065F46">Publishers &amp; WHEP Viewers</text>
    <text x="115" y="47" text-anchor="middle" font-size="11" fill="#475569">RTMP/S • SRT • WHIP/WHEP (UDP)</text>
  </g>

  <!-- Cloudflare R2 + CDN + Edge Auth -->
  <g transform="translate(852, 92)" filter="url(#shadow)">
    <rect width="276" height="66" rx="10" fill="#FFFBEB" stroke="#F59E0B" stroke-width="1.5"/>
    <text x="138" y="26" text-anchor="middle" font-size="13" font-weight="700" fill="#92400E">Cloudflare R2 + CDN + Edge Auth</text>
    <text x="138" y="46" text-anchor="middle" font-size="11" fill="#B45309">Signed URL / Worker Token ──► Video.js</text>
  </g>

  <line x1="242" y1="125" x2="286" y2="125" stroke="#2563EB" stroke-width="2" marker-end="url(#arrow-blue)"/>

  <!-- ==================== ROW 2: 5-NODE KUBERNETES CLUSTER ==================== -->
  <g transform="translate(32, 192)">
    <rect width="1096" height="596" rx="14" fill="#F1F5F9" stroke="#CBD5E1" stroke-width="1.5"/>
    <rect x="16" y="14" width="330" height="26" rx="6" fill="#0F172A"/>
    <text x="181" y="31" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">5-NODE KUBERNETES CLUSTER (OVHcloud vRack)</text>
    <text x="360" y="31" font-size="11.5" font-weight="600" fill="#334155">Hard CPU/RAM Limits • Capped tmpfs • Cilium eBPF (kubeProxyReplacement + LB-IPAM + L2 Announcements)</text>

    <!-- Top Strip: 3-Node etcd Quorum Banner -->
    <g transform="translate(16, 52)">
      <rect width="636" height="44" rx="8" fill="#E0E7FF" stroke="#818CF8" stroke-width="1.5"/>
      <text x="318" y="19" text-anchor="middle" font-size="12" font-weight="700" fill="#312E81">Kubernetes Control Plane &amp; etcd Quorum (Nodes 1, 2 &amp; 3 — Tolerates 1 Node Failure)</text>
      <text x="318" y="35" text-anchor="middle" font-size="10.5" fill="#3730A3">Quorum = 2 of 3 • Nodes 4 &amp; 5 act as dedicated media/data workers</text>
    </g>

    <!-- Top Right Strip: Media VIP Entry -->
    <g transform="translate(668, 52)">
      <rect width="412" height="44" rx="8" fill="#D1FAE5" stroke="#34D399" stroke-width="1.5"/>
      <text x="206" y="19" text-anchor="middle" font-size="12" font-weight="700" fill="#065F46">Cilium LB-IPAM + L2 Media VIPs</text>
      <text x="206" y="35" text-anchor="middle" font-size="10.5" fill="#047857">Session-Pinned WHIP/WHEP + RTMP/SRT Routing</text>
    </g>

    <!-- LEFT BLOCK: GATEWAY, IDENTITY & ORCHESTRATION -->
    <g transform="translate(16, 112)" filter="url(#shadow)">
      <rect width="460" height="236" rx="10" fill="#FFFFFF" stroke="#93C5FD" stroke-width="1.5"/>
      <rect x="0" y="0" width="460" height="32" rx="10" fill="#2563EB"/>
      <text x="230" y="21" text-anchor="middle" font-size="12.5" font-weight="700" fill="#FFFFFF">HTTP Control, Identity &amp; Stream Orchestration</text>

      <!-- Kong + Keycloak -->
      <rect x="14" y="44" width="210" height="176" rx="8" fill="#EFF6FF" stroke="#BFDBFE"/>
      <text x="119" y="64" text-anchor="middle" font-size="12" font-weight="700" fill="#1E3A8A">Kong OSS + Keycloak HA</text>
      <text x="22" y="84" font-size="10.5" fill="#334155">• 2+ replicas across Control Nodes</text>
      <text x="22" y="102" font-size="10.5" fill="#334155">• Kong DB-less declarative YAML</text>
      <text x="22" y="120" font-size="10.5" fill="#334155">• CI/CD automated JWKS key sync</text>
      <text x="22" y="138" font-size="10.5" fill="#334155">• Isolated Valkey rate-limit store</text>
      <text x="22" y="156" font-size="10.5" fill="#334155">• Keycloak OIDC/OAuth2 issuer</text>
      <rect x="22" y="172" width="194" height="34" rx="5" fill="#DBEAFE"/>
      <text x="119" y="187" text-anchor="middle" font-size="10" font-weight="700" fill="#1E40AF">HTTP Control Only</text>
      <text x="119" y="200" text-anchor="middle" font-size="9.5" fill="#1E3A8A">Zero Media / HLS Bandwidth</text>

      <!-- API / Orchestrator -->
      <rect x="236" y="44" width="210" height="176" rx="8" fill="#F8FAFC" stroke="#CBD5E1"/>
      <text x="341" y="64" text-anchor="middle" font-size="12" font-weight="700" fill="#0F172A">API / Orchestrator (3 Replicas)</text>
      <text x="244" y="84" font-size="10.5" fill="#334155">• SRS <tspan font-weight="600">on_publish / on_unpublish</tspan></text>
      <text x="244" y="102" font-size="10.5" fill="#334155">• MediaMTX <tspan font-weight="600">HTTP auth &amp; runOnReady</tspan></text>
      <text x="244" y="120" font-size="10.5" fill="#334155">• <tspan font-weight="600">epoch</tspan> + 15–30s reconnect grace</text>
      <text x="244" y="138" font-size="10.5" fill="#334155">• Issues signed R2 playback tokens</text>
      <text x="244" y="156" font-size="10.5" fill="#334155">• Emits async events to JetStream</text>
      <rect x="244" y="172" width="194" height="34" rx="5" fill="#E2E8F0"/>
      <text x="341" y="187" text-anchor="middle" font-size="10" font-weight="700" fill="#1E293B">Anti-Affinity Across Nodes</text>
      <text x="341" y="200" text-anchor="middle" font-size="9.5" fill="#475569">Stateless Go Control Service</text>
    </g>

    <!-- RIGHT BLOCK: SEPARATED LIVE MEDIA PLANE -->
    <g transform="translate(492, 112)" filter="url(#shadow)">
      <rect width="588" height="236" rx="10" fill="#FFFFFF" stroke="#6EE7B7" stroke-width="1.5"/>
      <rect x="0" y="0" width="588" height="32" rx="10" fill="#059669"/>
      <text x="294" y="21" text-anchor="middle" font-size="12.5" font-weight="700" fill="#FFFFFF">Isolated Media Plane (Separate Pods — No Port 1935 Collisions)</text>

      <!-- SRS Pod -->
      <rect x="14" y="44" width="180" height="176" rx="8" fill="#ECFDF5" stroke="#A7F3D0"/>
      <text x="104" y="64" text-anchor="middle" font-size="12" font-weight="700" fill="#065F46">SRS Deployment</text>
      <text x="22" y="84" font-size="10.5" fill="#334155">• Dedicated RTMP/SRT/WHIP</text>
      <text x="22" y="102" font-size="10.5" fill="#334155">• SRS Proxy / WHEP affinity</text>
      <text x="22" y="120" font-size="10.5" fill="#334155">• Independent restarts/scale</text>
      <text x="22" y="138" font-size="10.5" fill="#334155">• Hooks → API/Orch</text>
      <rect x="22" y="172" width="164" height="34" rx="5" fill="#D1FAE5"/>
      <text x="104" y="193" text-anchor="middle" font-size="10" font-weight="700" fill="#065F46">Nodes 3, 4 &amp; 5</text>

      <!-- MediaMTX Pod -->
      <rect x="204" y="44" width="180" height="176" rx="8" fill="#ECFDF5" stroke="#A7F3D0"/>
      <text x="294" y="64" text-anchor="middle" font-size="12" font-weight="700" fill="#065F46">MediaMTX Deployment</text>
      <text x="212" y="84" font-size="10.5" fill="#334155">• Dedicated VIP / NodePort</text>
      <text x="212" y="102" font-size="10.5" fill="#334155">• WebRTC WHIP/WHEP pod</text>
      <text x="212" y="120" font-size="10.5" fill="#334155">• HTTP auth + runOnReady</text>
      <text x="212" y="138" font-size="10.5" fill="#334155">• Isolated from SRS lifecycle</text>
      <rect x="212" y="172" width="164" height="34" rx="5" fill="#D1FAE5"/>
      <text x="294" y="193" text-anchor="middle" font-size="10" font-weight="700" fill="#065F46">Nodes 4 &amp; 5</text>

      <!-- Go Sidecar + tmpfs -->
      <rect x="394" y="44" width="180" height="176" rx="8" fill="#FFFBEB" stroke="#FDE68A"/>
      <text x="484" y="64" text-anchor="middle" font-size="12" font-weight="700" fill="#92400E">Go Sidecar + tmpfs</text>
      <text x="402" y="84" font-size="10.5" fill="#334155">• Capped RAM <tspan font-weight="600">/dev/shm</tspan></text>
      <text x="402" y="102" font-size="10.5" fill="#334155">• Atomic <tspan font-weight="600">hls_seq</tspan> via Valkey</text>
      <text x="402" y="120" font-size="10.5" fill="#334155">• <tspan font-weight="600">#EXT-X-DISCONTINUITY</tspan></text>
      <text x="402" y="138" font-size="10.5" fill="#334155">• Uploads .ts/.m3u8 → R2</text>
      <rect x="402" y="172" width="164" height="34" rx="5" fill="#FEF3C7"/>
      <text x="484" y="193" text-anchor="middle" font-size="10" font-weight="700" fill="#92400E">Immediate tmpfs Prune</text>
    </g>

    <!-- BOTTOM BLOCK: QUORUM DATA STORES, QUEUE & OPERATIONS -->
    <g transform="translate(16, 366)">
      <text x="4" y="14" font-size="12" font-weight="700" fill="#4C1D95">QUORUM DATA STORES, ISOLATED VALKEY, ASYNC QUEUE &amp; OPERATIONS (Anti-Affinity Across 3 Nodes)</text>

      <!-- Valkey Split -->
      <g transform="translate(0, 24)" filter="url(#shadow)">
        <rect width="256" height="186" rx="10" fill="#FFFFFF" stroke="#C4B5FD" stroke-width="1.5"/>
        <text x="128" y="24" text-anchor="middle" font-size="12" font-weight="700" fill="#5B21B6">Valkey (Split Instances)</text>
        <text x="12" y="46" font-size="10.5" fill="#334155"><tspan font-weight="700" fill="#5B21B6">1. Stream State (Sentinel HA):</tspan></text>
        <text x="18" y="63" font-size="10" fill="#475569">• Locks, epoch, hls_seq, grace TTLs</text>
        <text x="18" y="78" font-size="10" fill="#475569">• noeviction + MongoDB fallback</text>
        <text x="12" y="102" font-size="10.5" fill="#334155"><tspan font-weight="700" fill="#5B21B6">2. Rate-Limit Instance:</tspan></text>
        <text x="18" y="119" font-size="10" fill="#475569">• Isolated Kong burst counters</text>
        <text x="18" y="134" font-size="10" fill="#475569">• Never blocks stream locks</text>
        <rect x="12" y="148" width="232" height="26" rx="5" fill="#EDE9FE"/>
        <text x="128" y="165" text-anchor="middle" font-size="10" font-weight="700" fill="#5B21B6">1 Primary + 2 Replicas + Sentinel</text>
      </g>

      <!-- MongoDB -->
      <g transform="translate(272, 24)" filter="url(#shadow)">
        <rect width="256" height="186" rx="10" fill="#FFFFFF" stroke="#C4B5FD" stroke-width="1.5"/>
        <text x="128" y="24" text-anchor="middle" font-size="12" font-weight="700" fill="#5B21B6">MongoDB Replica Set</text>
        <text x="12" y="48" font-size="10.5" fill="#334155">• Durable broadcast &amp; event records</text>
        <text x="12" y="68" font-size="10.5" fill="#334155">• Publish / pause / resume intervals</text>
        <text x="12" y="88" font-size="10.5" fill="#334155">• Fallback reconciliation for Valkey</text>
        <text x="12" y="108" font-size="10.5" fill="#334155">• Capped WiredTiger RAM cache</text>
        <text x="12" y="128" font-size="10.5" fill="#334155">• No per-segment hot writes</text>
        <rect x="12" y="148" width="232" height="26" rx="5" fill="#EDE9FE"/>
        <text x="128" y="165" text-anchor="middle" font-size="10" font-weight="700" fill="#5B21B6">3-Member RS (Quorum 2 of 3)</text>
      </g>

      <!-- PostgreSQL -->
      <g transform="translate(544, 24)" filter="url(#shadow)">
        <rect width="256" height="186" rx="10" fill="#FFFFFF" stroke="#C4B5FD" stroke-width="1.5"/>
        <text x="128" y="24" text-anchor="middle" font-size="12" font-weight="700" fill="#5B21B6">PostgreSQL HA (CNPG / Patroni)</text>
        <text x="12" y="48" font-size="10.5" fill="#334155">• Keycloak realms, users &amp; sessions</text>
        <text x="12" y="68" font-size="10.5" fill="#334155">• Relational accounts, plans &amp; quotas</text>
        <text x="12" y="88" font-size="10.5" fill="#334155">• Bounded connection pools</text>
        <text x="12" y="108" font-size="10.5" fill="#334155">• Automated primary failover</text>
        <text x="12" y="128" font-size="10.5" fill="#334155">• WAL archiving to object storage</text>
        <rect x="12" y="148" width="232" height="26" rx="5" fill="#EDE9FE"/>
        <text x="128" y="165" text-anchor="middle" font-size="10" font-weight="700" fill="#5B21B6">1 Primary + 2 Replicas</text>
      </g>

      <!-- NATS JetStream + Ops -->
      <g transform="translate(816, 24)" filter="url(#shadow)">
        <rect width="248" height="186" rx="10" fill="#FFFFFF" stroke="#94A3B8" stroke-width="1.5"/>
        <text x="124" y="24" text-anchor="middle" font-size="12" font-weight="700" fill="#0F172A">NATS JetStream + Ops</text>
        <text x="12" y="48" font-size="10.5" fill="#334155">• <tspan font-weight="700">JetStream (3-node):</tspan> Async events,</text>
        <text x="18" y="64" font-size="10" fill="#475569">cross-DB sync &amp; idempotent workers</text>
        <text x="12" y="86" font-size="10.5" fill="#334155">• <tspan font-weight="700">Observability:</tspan> Metrics &amp; logs</text>
        <text x="18" y="102" font-size="10" fill="#475569">(Prometheus / Loki / Alerts)</text>
        <text x="12" y="124" font-size="10.5" fill="#334155">• <tspan font-weight="700">Off-Cluster Backups:</tspan> Scheduled</text>
        <text x="18" y="140" font-size="10" fill="#475569">PG + Mongo snapshots to R2/S3</text>
        <rect x="12" y="148" width="224" height="26" rx="5" fill="#E2E8F0"/>
        <text x="124" y="165" text-anchor="middle" font-size="10" font-weight="700" fill="#1E293B">Quorum Queue + Full Telemetry</text>
      </g>
    </g>
  </g>

  <!-- ==================== FLOW ARROWS ==================== -->
  <!-- OVH LB -> Kong -->
  <path d="M 407 158 L 407 178 L 165 178 L 165 342" fill="none" stroke="#2563EB" stroke-width="2" marker-end="url(#arrow-blue)"/>

  <!-- Kong -> API/Orch -->
  <line x1="272" y1="430" x2="278" y2="430" stroke="#2563EB" stroke-width="2" marker-end="url(#arrow-blue)"/>

  <!-- Broadcaster -> Cilium Media VIP -->
  <line x1="687" y1="158" x2="687" y2="238" stroke="#059669" stroke-width="2.2" marker-end="url(#arrow-emerald)"/>

  <!-- Cilium Media VIP -> SRS & MediaMTX -->
  <line x1="628" y1="288" x2="628" y2="342" stroke="#059669" stroke-width="2" marker-end="url(#arrow-emerald)"/>
  <line x1="818" y1="288" x2="818" y2="342" stroke="#059669" stroke-width="2" marker-end="url(#arrow-emerald)"/>

  <!-- Go Sidecar -> Cloudflare R2 -->
  <path d="M 1008 348 L 1008 164" fill="none" stroke="#D97706" stroke-width="2.2" marker-end="url(#arrow-amber)"/>
  <rect x="932" y="170" width="152" height="16" rx="4" fill="#FFFBEB"/>
  <text x="1008" y="181" text-anchor="middle" font-size="9.5" font-weight="700" fill="#B45309">HLS Upload (tmpfs → R2)</text>

  <!-- Media Hooks <-> API/Orch -->
  <path d="M 524 415 L 498 415" fill="none" stroke="#7C3AED" stroke-width="1.8" stroke-dasharray="4,3" marker-end="url(#arrow-purple)"/>
</svg>

---

## 6. Operational & Pre-Production Verification Checklist

1. **Quorum & Failover Drill:**
   * Verify `etcd` has 3 healthy members across Nodes 1–3 (`etcdctl endpoint status`), and simulate draining/rebooting 1 control-plane node during live streaming and authenticated API requests.
2. **Gateway Key Rotation & Rate-Limit Isolation:**
   * Rotate a signing key in Keycloak, verify automated sync updates all Kong DB-less replicas without `401` errors, and trigger a `429` burst rate-limit test while confirming Valkey stream-lock writes (`SET NX PX`) remain unaffected.
3. **Media Separation & 5-Second Publisher Reconnect:**
   * Confirm SRS (`on_publish`/`on_unpublish`) and MediaMTX (HTTP auth + `runOnReady`) run in separate pods without port conflicts, stop a publisher mid-stream for 5 seconds, and confirm monotonic `hls_seq`, `#EXT-X-DISCONTINUITY`, and uninterrupted Video.js playback via signed Cloudflare R2/CDN URLs.
4. **Resource Caps & Backup Restore:**
   * Verify hard CPU/memory limits, `tmpfs` size caps, Prometheus/Loki alerts, and a clean test restore of PostgreSQL and MongoDB snapshots from off-cluster object storage.