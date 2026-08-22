#!/usr/bin/env python3
"""
Wazuh -> n8n integration script.
Called automatically by the Wazuh manager whenever a matching alert fires.

Wazuh invokes integration scripts as:
    custom-n8n.py <alert_file> <api_key_placeholder> <hook_url>

<api_key_placeholder> is passed by Wazuh itself (usually empty for custom
integrations without a paid API) - it is NOT your Discord/AbuseIPDB key.
The n8n webhook URL is configured in ossec.conf, not hardcoded here.
"""

import sys
import json
import requests
import os
from datetime import datetime

DEBUG_LOG = "/var/ossec/logs/integrations-n8n.log"


def log(msg):
    try:
        with open(DEBUG_LOG, "a") as f:
            f.write(f"[{datetime.now().isoformat()}] {msg}\n")
    except Exception:
        pass


def main():
    try:
        alert_file = sys.argv[1] if len(sys.argv) > 1 else ""
        api_key = sys.argv[2] if len(sys.argv) > 2 else ""
        hook_url = sys.argv[3] if len(sys.argv) > 3 else ""

        log("=" * 50)
        log(f"Script started. File={alert_file}")

        if not alert_file or not os.path.exists(alert_file):
            log("ERROR: Alert file missing.")
            sys.exit(1)

        with open(alert_file, "r") as f:
            alert_json = json.load(f)

        rule_id = alert_json.get("rule", {}).get("id", "N/A")
        srcip = alert_json.get("data", {}).get("srcip", "N/A")
        log(f"Alert rule={rule_id} srcip={srcip}")

        if not hook_url:
            log("ERROR: Hook URL empty.")
            sys.exit(1)

        resp = requests.post(
            hook_url,
            json=alert_json,
            headers={"Content-Type": "application/json"},
            timeout=30,
        )
        log(f"n8n status={resp.status_code}")
        log("Done.")

    except Exception as e:
        log(f"EXCEPTION: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
