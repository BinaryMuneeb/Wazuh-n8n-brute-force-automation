# 🛡️ Wazuh + n8n — Automated SSH Brute-Force Response

**A self-built SOC automation pipeline: detect → enrich → decide → respond → notify**

<p>
  <img src="https://img.shields.io/badge/SIEM-Wazuh%204.9-blue" />
  <img src="https://img.shields.io/badge/Automation-n8n-orange" />
  <img src="https://img.shields.io/badge/Enrichment-AbuseIPDB-9cf" />
  <img src="https://img.shields.io/badge/Notification-Discord-5865F2" />
  <img src="https://img.shields.io/badge/Status-Active-brightgreen" />
</p>

---

## 📌 Overview

This project connects **Wazuh** (SIEM/HIDS) to **n8n** (workflow automation)
to turn a raw SSH brute-force alert into a fully automated response: the
source IP's reputation is checked against AbuseIPDB, a block decision is made
based on that score, and a formatted alert is pushed to Discord in real time —
all without a human touching a keyboard.

> 💡 **Why this matters:** Most SIEM setups stop at "alert fires, analyst
> reads it." This pipeline goes one step further — every high-severity SSH
> alert is automatically enriched with threat intel, triaged against a
> confidence threshold, and acted on, with a full audit trail saved to disk.

---

## 🏗️ Architecture

```
┌─────────────────────┐        ┌──────────────────────┐
│   Ubuntu VM          │        │   Ubuntu VM (same     │
│                       │        │   or separate host)   │
│  Wazuh Manager        │        │                        │
│  Wazuh Indexer        │──────▶ │  n8n (Docker)          │
│  Wazuh Dashboard      │  HTTP  │  Webhook → Filter →    │
│  custom-n8n.py        │  POST  │  Enrich → Decide →     │
│  (integration script) │        │  Notify → Log          │
└──────────┬────────────┘        └──────────┬─────────────┘
           │                                 │
           │ SSH auth logs                   │ HTTPS
           ▼                                 ▼
   ┌───────────────┐                ┌────────────────┐
   │ Wazuh Agent(s) │                │  AbuseIPDB API  │
   │ (monitored     │                │  Discord Webhook│
   │  hosts)        │                └────────────────┘
   └───────────────┘
```

**Pipeline stages:** `webhook receive → normalize → filter (rule match) →
enrich (AbuseIPDB) → decide (score threshold) → act (block / log) → notify
(Discord) → persist (incident record)`

---

## ⚙️ Stack

| Layer | Tool |
|---|---|
| SIEM / Detection | Wazuh Manager 4.9 |
| Automation Engine | n8n (self-hosted, Docker) |
| Threat Intel Enrichment | AbuseIPDB API |
| Notification | Discord Webhook |
| Transport | HTTP Webhook (Wazuh → n8n) |

---

## 🔁 Workflow Logic

```
Wazuh Alert Webhook
        │
        ▼
Extract Alert Fields  (normalizes payload — handles both flat and .body-wrapped JSON)
        │
        ▼
Is Brute Force?  (rule.id == 5712)
    │                       │
   true                   false
    │                       │
    ▼                       ▼
AbuseIPDB Lookup      Log Only No Check
    │
    ▼
Normalize Abuse Data
    │
    ▼
Score Above 50?
    │              │
   true           false
    │              │
    ▼              ▼
Auto Block IP   Log Only Low Score
    │              │
    └──────┬───────┘
           ▼
    Discord Notify
           │
           ▼
      Merge Data
           │
           ▼
     Save Incident
           │
           ▼
      Respond OK
```

Full importable workflow: [`workflows/wazuh-bruteforce-workflow.json`](workflows/wazuh-bruteforce-workflow.json)

**Design principle:** every node reads only its own direct input (`$json`) or
`Extract Alert Fields` (which always runs before any branch). No node ever
references another node it might not have executed alongside — this avoids
the "Node X hasn't been executed" class of failure entirely when alerts take
different paths through the workflow.

---

## 🎯 Use Case

**Detect → enrich → decide → respond, for SSH brute-force attempts.**

1. Wazuh flags repeated failed SSH logins (`rule.id: 5712`, severity level 10)
2. Alert is forwarded to n8n via webhook
3. n8n queries AbuseIPDB for the source IP's abuse confidence score
4. **Score > 50%** → IP is added to a blocklist automatically
5. **Score ≤ 50%**, or not a brute-force match → logged only, no action
6. Either outcome triggers a real-time Discord notification with full context

---

## ✅ Alert Processing Results

<p>
  <img src="screenshots/workflow-canvas.webp" width="800" alt="n8n workflow canvas" />
</p>

<p>
  <img src="screenshots/execution-success.webp" width="800" alt="Successful execution, all nodes green" />
</p>

Execution completed in **2.287s**, all 13 nodes succeeded, no errors.

---

## 🔔 Notification Evidence

<p>
  <img src="screenshots/discord-alert.webp" width="500" alt="Discord alert notification" />
</p>

```
🚨 SECURITY ALERT

Rule: SSHD brute force trying to get access to the system.
Severity: Level 10
Attacker IP: 185.220.101.47
Target Agent: wazuh-siem (192.168.1.10)
Time: 2026-08-22T16:05:23Z
🔍 AbuseIPDB Score: 0%
ℹ️ AbuseIPDB score 0% — below threshold, not blocked
```

---

## 🔍 Findings & Recommendations

- **Payload shape varies by delivery path** — n8n's Webhook node can deliver
  the body flat or nested under `.body`. Handled with a null-coalescing check
  (`$input.item.json.body ?? $input.item.json`) so the workflow is portable
  across environments.
- **Cross-branch references break silently** — referencing a node by name
  (`$('AbuseIPDB Lookup')`) fails if that node didn't execute on the path
  taken. Fixed by normalizing data immediately after every branch so
  downstream nodes only ever read `$json`.
- **Threshold tuning matters** — the `<level>5</level>` Wazuh filter and the
  `abuse_score > 50` block threshold are both adjustable; lower values catch
  more but risk false positives, higher values reduce noise but may miss
  borderline attackers.
- **Single-VM lab vs. production** — this setup runs everything on one host
  for simplicity. Production deployments should separate the (resource-heavy)
  Wazuh indexer from the manager, and run n8n on its own host for resilience.

---

## 🚀 Setup

<details>
<summary><b>1. Install Wazuh</b></summary>

```bash
curl -sO https://packages.wazuh.com/4.9/wazuh-install.sh
sudo bash wazuh-install.sh -a
```
</details>

<details>
<summary><b>2. Run n8n via Docker</b></summary>

```bash
sudo docker run -d --restart unless-stopped \
  --name n8n \
  -p 5678:5678 \
  -e N8N_HOST="0.0.0.0" \
  -e WEBHOOK_URL="http://localhost:5678/" \
  -e NODE_FUNCTION_ALLOW_BUILTIN="child_process,fs" \
  -v n8n_data:/home/node/.n8n \
  n8nio/n8n
```
</details>

<details>
<summary><b>3. Wire up the Wazuh → n8n integration</b></summary>

```bash
sudo cp scripts/custom-n8n.py /var/ossec/integrations/custom-n8n.py
sudo chmod 750 /var/ossec/integrations/custom-n8n.py
sudo chown root:wazuh /var/ossec/integrations/custom-n8n.py
```

Add [`config/ossec-integration-snippet.xml`](config/ossec-integration-snippet.xml)
into `/var/ossec/etc/ossec.conf` (before `</ossec_config>`), then:

```bash
sudo systemctl restart wazuh-manager
```
</details>

<details>
<summary><b>4. Import the n8n workflow</b></summary>

1. Open n8n → **⋮ menu → Import from File** → `workflows/wazuh-bruteforce-workflow.json`
2. Set your real **AbuseIPDB API key** in the `AbuseIPDB Lookup` node
3. Set your real **Discord webhook URL** in the `Discord Notify` node
4. **Save** → toggle **Publish/Active**
</details>

<details>
<summary><b>5. Test it</b></summary>

```bash
curl -X POST http://localhost:5678/webhook/wazuh-bruteforce \
  -H "Content-Type: application/json" \
  -d @test-data/test-bruteforce.json
```
</details>

> 🔒 No real credentials are committed to this repo — see [`.env.example`](.env.example)
> for the variables you'll need to supply yourself.

---

## 📁 Repository Structure

```
.
├── README.md
├── .env.example
├── .gitignore
├── workflows/
│   └── wazuh-bruteforce-workflow.json
├── scripts/
│   └── custom-n8n.py
├── config/
│   └── ossec-integration-snippet.xml
├── test-data/
│   └── test-bruteforce.json
└── screenshots/
    ├── workflow-canvas.png
    ├── execution-success.png
    └── discord-alert.png
