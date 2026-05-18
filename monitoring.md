# Centralized Monitoring System — Component Reference

**Stack:** Grafana OSS + VictoriaMetrics + Loki + Prometheus
**Targets:** EKS, EC2 (Linux/Windows), RDS, Applications

---

## 1. Overview

### 1.1 Stack at a Glance

| Layer | Tool | License | Role |
|---|---|---|---|
| Visualization | Grafana OSS | AGPL v3 | Dashboards, alerting, unified UI |
| Metrics store | VictoriaMetrics | Apache 2.0 | Long-term metrics, PromQL, remote_write target |
| Log store | Grafana Loki | AGPL v3 | Infra log aggregation, label-indexed |
| Metrics collector | Prometheus | Apache 2.0 | Scrape EKS targets, remote_write to VictoriaMetrics |
| Log shipper | Fluent Bit | Apache 2.0 | Ship logs from all sources to Loki |
| Host exporters | node_exporter / windows_exporter | Apache 2.0 | OS-level metrics for EC2 |
| Cloud exporter | YACE | Apache 2.0 | Pull CloudWatch metrics for RDS |
| APM / app logs | Dynatrace | Commercial | App-level logs, tracing, APM (separate UI) |

### 1.2 Data Flow

**Metrics:** Prometheus scrapes EKS workloads + remote_writes to VictoriaMetrics. `vmagent` scrapes EC2 exporters (node_exporter / windows_exporter) directly. YACE pulls RDS CloudWatch metrics and exposes them in Prometheus format for VictoriaMetrics to scrape. Grafana queries VictoriaMetrics via its Prometheus data source.

```mermaid
flowchart LR
    subgraph EKS["EKS Cluster"]
        KSM[kube-state-metrics]
        CAD[cAdvisor / kubelet]
        APP[App /metrics endpoints]
    end
    subgraph EC2L["EC2 Linux"]
        NE[node_exporter :9100]
    end
    subgraph EC2W["EC2 Windows"]
        WE[windows_exporter :9182]
    end
    subgraph AWS["AWS CloudWatch"]
        RDS[(RDS metrics)]
    end

    PROM[Prometheus]
    VMAGENT[vmagent]
    YACE[YACE exporter]
    VM[(VictoriaMetrics)]
    GRAF[Grafana OSS]

    KSM --> PROM
    CAD --> PROM
    APP --> PROM
    PROM -- remote_write --> VM

    NE --> VMAGENT
    WE --> VMAGENT
    VMAGENT --> VM

    RDS --> YACE
    YACE --> VMAGENT

    VM -- PromQL --> GRAF
```

**Logs:** Fluent Bit runs everywhere — DaemonSet in EKS, agent on EC2 Linux/Windows — shipping to Loki. RDS logs land in CloudWatch and are forwarded to Loki via a Lambda function. Application logs continue flowing to Dynatrace via its existing agents. Grafana queries Loki via LogQL.

```mermaid
flowchart LR
    subgraph EKS["EKS Cluster"]
        POD[Container stdout/stderr]
        FBK[Fluent Bit DaemonSet]
    end
    subgraph EC2L["EC2 Linux"]
        SYSL[syslog / journald / app logs]
        FBL[Fluent Bit]
    end
    subgraph EC2W["EC2 Windows"]
        EVT[Event Log / app logs]
        FBW[Fluent Bit]
    end
    subgraph AWS["AWS"]
        RDSL[(RDS logs)]
        CW[CloudWatch Logs]
        LAM[Lambda forwarder]
    end

    LOKI[(Loki)]
    DT[Dynatrace]
    GRAF[Grafana OSS]

    POD --> FBK
    FBK --> LOKI
    FBK -- app logs --> DT

    SYSL --> FBL --> LOKI
    EVT --> FBW --> LOKI

    RDSL --> CW --> LAM --> LOKI

    LOKI -- LogQL --> GRAF
```

---

## 2. Core Infrastructure

### 2.1 Visualization — Grafana OSS

**Tool:** Grafana OSS (latest stable)

**Why this tool:**
- Single pane for VictoriaMetrics, Loki, and CloudWatch via built-in data sources
- Unified Alerting is fully included in OSS (no Enterprise needed for alert routing)
- AGPL v3, no per-user licensing
- Folder-based RBAC sufficient for team isolation

**Install / deploy:**
- Run as container or EC2 service (systemd)
- Backend DB: SQLite for single node, PostgreSQL for HA
- Front with ALB or Nginx for TLS termination
- Auth via OAuth2/OIDC against corporate IdP
- Add three data sources: VictoriaMetrics (as Prometheus type), Loki, CloudWatch (IAM role-based)

### 2.2 Metrics Store — VictoriaMetrics

**Tool:** VictoriaMetrics single-node

**Why this tool:**
- Drop-in `remote_write` target for Prometheus, speaks PromQL
- Single binary, low footprint, handles millions of active series on a t3.medium
- Better compression than Prometheus TSDB → cheaper long-term retention
- Apache 2.0; clean upgrade path to clustered VM if HA needed later

**Install / deploy:**
- Install on EC2 (binary or container)
- Data directory on gp3 EBS, sized for 90-day retention (~50–100 GB starting point)
- Flag: `-retentionPeriod=90d`
- Expose `:8428` to Prometheus, vmagent, and Grafana within VPC only
- Add `vmagent` alongside if scraping EC2/YACE targets directly (skip a second Prometheus)

### 2.3 Log Store — Grafana Loki

**Tool:** Loki single-binary mode

**Why this tool:**
- Label-indexed, not full-text — cheap to run vs Elasticsearch
- Native Grafana integration via LogQL
- S3 backend keeps storage costs predictable and scales without disk management
- Same vendor as Grafana → consistent UX with metrics panels

**Install / deploy:**
- Install on EC2 (binary or container) in single-binary mode
- Chunks → S3 bucket (versioning enabled)
- Index → BoltDB-shipper on local EBS
- Retention 30 days; archive to S3 Glacier for longer
- Expose `:3100` to Fluent Bit and Grafana within VPC only

---

## 3. EKS Monitoring

### 3.1 Metrics — Prometheus + kube-state-metrics + cAdvisor

**Tool:** Prometheus (existing), kube-state-metrics, cAdvisor (built into kubelet)

**Why this tool:**
- Already deployed and trusted for EKS
- kube-state-metrics covers HPA, replicas, restarts, pod conditions
- cAdvisor covers per-container CPU, RAM, network
- `remote_write` to VictoriaMetrics keeps existing scrape config intact

**Install / deploy:**
- Keep current Prometheus Helm release (`kube-prometheus-stack` or equivalent)
- Add `remote_write` block pointing to VictoriaMetrics `:8428/api/v1/write`
- Confirm kube-state-metrics deployment is healthy
- Application pods expose `/metrics` (Micrometer for Spring, prom-client for Node, etc.) for JDBC pool, custom counters

### 3.2 Logs — Fluent Bit DaemonSet → Loki

**Tool:** Fluent Bit DaemonSet

**Why this tool:**
- ~50 MB RAM per node, negligible overhead
- Native Loki output plugin with label mapping
- Multi-output: can ship to both Dynatrace (app logs) and Loki (infra logs) simultaneously
- Apache 2.0, no per-GB ingest cost

**Install / deploy:**
- Deploy via Fluent Bit Helm chart as DaemonSet
- Input: `tail` on `/var/log/containers/*.log` with Kubernetes filter for pod/namespace labels
- Output: Loki endpoint with labels `{namespace, pod, container, node}`
- Keep existing Dynatrace output for app log routing

---

## 4. EC2 Linux Monitoring

### 4.1 Metrics — node_exporter

**Tool:** Prometheus node_exporter

**Why this tool:**
- CloudWatch does not expose EC2 memory, disk usage, or per-process metrics without the CW agent — node_exporter fills the gap natively
- ~10 MB RAM, single static binary
- Default collectors cover CPU, memory, disk, network, filesystem, load
- Apache 2.0

**Install / deploy:**
- Push binary via Ansible playbook or AWS SSM Run Command
- Run as systemd service (`node_exporter.service`)
- Listen on `:9100`
- Open SG inbound 9100 from Prometheus/vmagent SG only
- Register targets in Prometheus/vmagent via EC2 service discovery (or static targets file)

### 4.2 Logs — Fluent Bit → Loki

**Tool:** Fluent Bit (Linux package)

**Why this tool:**
- Same shipper as EKS — one tool to operate
- Reads syslog, journald, and arbitrary app log files in a single agent
- Tail with checkpointing → no log loss on restart

**Install / deploy:**
- Install via APT/YUM (`fluent-bit` package from upstream repo)
- Run as systemd service
- Inputs: `systemd` (journald), `tail` (app log files), optional `syslog`
- Output: Loki endpoint with labels `{host, instance_id, log_source}`
- Memory + filesystem buffer enabled for backpressure resilience

---

## 5. EC2 Windows Monitoring

### 5.1 Metrics — windows_exporter

**Tool:** windows_exporter (formerly wmi_exporter)

**Why this tool:**
- Windows-native equivalent of node_exporter, Prometheus-format output
- Collectors include `service` (for .exe service state), `iis`, `logical_disk`, `memory`, `cpu`, `net`, `process`
- ~30 MB RAM
- Apache 2.0

**Install / deploy:**
- Deploy MSI via AWS SSM Run Command or GPO
- Install as Windows service (auto-start)
- Enable collectors: `cpu, cs, logical_disk, memory, net, os, process, service, iis`
- Listen on `:9182`
- Open SG inbound 9182 from Prometheus/vmagent SG only
- Validate the specific service names you want alerted on appear in `windows_service_state`

### 5.2 Logs — Fluent Bit → Loki

**Tool:** Fluent Bit (Windows MSI)

**Why this tool:**
- Same shipper as Linux + EKS — single config pattern across platforms
- Native `winlog` input plugin reads Windows Event Log channels directly
- Avoids running a second agent (winlogbeat etc.)

**Install / deploy:**
- Install via MSI delivered through SSM
- Run as Windows service
- Inputs: `winlog` (channels: Application, System, Security as needed), `tail` (app log files)
- Output: Loki endpoint with labels `{host, instance_id, channel}`

---

## 6. RDS Monitoring

### 6.1 Metrics — YACE → CloudWatch → VictoriaMetrics

**Tool:** YACE (Yet Another CloudWatch Exporter)

**Why this tool:**
- RDS metrics live in CloudWatch — YACE pulls and re-exposes in Prometheus format
- Lighter and more configurable than the official `cloudwatch_exporter`
- Single deployment covers all RDS instances via tag-based discovery
- Apache 2.0

**Install / deploy:**
- Run as container (ECS task or EC2) — t3.micro sufficient
- IAM role with `cloudwatch:GetMetricData`, `cloudwatch:ListMetrics`, `tag:GetResources`
- Config: discovery job for `AWS/RDS` namespace, metrics list (CPUUtilization, DatabaseConnections, ReadIOPS, WriteIOPS, FreeStorageSpace, ReplicaLag, Read/WriteLatency)
- Expose `:5000/metrics` for VictoriaMetrics/vmagent to scrape
- Enable RDS Enhanced Monitoring for OS-level metrics

### 6.2 Logs — CloudWatch Logs → Loki

**Tool:** CloudWatch Logs subscription → Lambda forwarder → Loki

**Why this tool:**
- RDS slow query, error, and general logs are published natively to CloudWatch — no agent on the DB host possible
- Lambda forwarder keeps logs flowing into the same Loki tenant as EKS/EC2 for unified LogQL queries
- Avoids a second log UI for DB issues

**Install / deploy:**
- On each RDS instance: enable log export to CloudWatch (slowquery, error, general as needed)
- Create CloudWatch Logs subscription filter on each log group → Lambda
- Lambda forwards batches to Loki `/loki/api/v1/push` with labels `{aws_account, region, db_instance, log_type}`
- Alternative: Fluent Bit with `cloudwatch_logs` input on a forwarder EC2 if Lambda not preferred

---

## 7. Application Layer

### 7.1 APM + Application Logs — Dynatrace

**Tool:** Dynatrace OneAgent (existing)

**Why this tool:**
- Already deployed and licensed — no migration cost
- Full APM, distributed tracing, and code-level diagnostics that Grafana stack does not provide
- Application logs stay correlated with traces in Dynatrace UI

**Install / deploy:**
- No change — keep existing OneAgent installations on EKS and EC2
- Boundary: infrastructure metrics + infra logs → Grafana; application logs + APM + tracing → Dynatrace
- Optional bridge: Grafana Infinity plugin (OSS) can call Dynatrace REST APIs to render selected data in Grafana dashboards if a unified view becomes a priority
