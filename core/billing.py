#!/usr/bin/env python3
"""HostStick billing / official-relay licensing (panel side).

This module defines the official relay plans and talks to the **licence
server** (the service that runs on the official VPS — see
``license-server/server.py``). Payments themselves are handled by the licence
server via a payment provider (Stripe); this side only starts a checkout and
asks the licence server to verify a licence / issue an official-relay
assignment.

Nothing here talks to Stripe directly. The single seam to wire a provider is
``license-server/server.py`` (see ``create_checkout`` / ``webhook``).
"""

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config" / "billing.json"

# The managed/official relay control endpoint (set once the VPS exists).
DEFAULT_LICENSE_SERVER = "https://relay.hoststick.example"

# ---------------------------------------------------------------------------
# Plans. Yearly is 30% cheaper than paying monthly for 12 months.
# ---------------------------------------------------------------------------

def _yearly(monthly_cents):
    return round(monthly_cents * 12 * 0.7)


PLANS = [
    {
        "id": "basic",
        "name": "Official Relay — Basic",
        "tagline": "A managed relay for your servers — we run it, you play.",
        "features": [
            "Managed relay — so you don't have to manage it yourself",
            "One random address that applies to all your servers (different ports)",
            "Maximum of 5 active server tunnels",
            "Your info stays safe; keep your internet safe and sacrifice ours instead :)",
        ],
        "monthly_cents": 300,
        "yearly_cents": _yearly(300),
        "custom_address": False,
    },
    {
        "id": "plus",
        "name": "Official Relay — Plus",
        "tagline": "Everything in Basic, plus your own address.",
        "features": [
            "Everything in the Basic Plan",
            "Custom address for your hoststick (e.g. yourname.hoststick.gg)",
            "Maximum of 20 active server tunnels",
            "Choose your relay server region (intended future feature)",
        ],
        "monthly_cents": 700,
        "yearly_cents": _yearly(700),
        "custom_address": True,
    },
]

CURRENCY = "AUD"
DEFAULT_PLAN = "basic"


def plans():
    """Return the plan catalogue with both billing cycles."""
    out = []
    for plan in PLANS:
        out.append({
            "id": plan["id"],
            "name": plan["name"],
            "tagline": plan["tagline"],
            "features": list(plan["features"]),
            "custom_address": plan["custom_address"],
            "currency": CURRENCY,
            "monthly_cents": plan["monthly_cents"],
            "yearly_cents": plan["yearly_cents"],
            "yearly_saving_percent": 30,
        })
    return out


# ---------------------------------------------------------------------------
# Local state (on the USB)
# ---------------------------------------------------------------------------

def _default_config():
    return {
        "license_server": DEFAULT_LICENSE_SERVER,
        "plan": "",
        "cycle": "",
        "license_key": "",
        "license_status": "",
        "expires_at": 0,
        "checkout_url": "",
    }


def _read():
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            merged = _default_config()
            merged.update(data)
            return merged
    except (OSError, ValueError):
        pass
    return _default_config()


def _write(updates):
    data = _read()
    if isinstance(updates, dict):
        data.update(updates)
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, CONFIG_FILE)
    try:
        os.chmod(CONFIG_FILE, 0o600)
    except OSError:
        pass
    return data


# ---------------------------------------------------------------------------
# Licence server client
# ---------------------------------------------------------------------------

def _post_json(url, payload, timeout=15):
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _get_json(url, timeout=15):
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def server_url():
    return str(_read().get("license_server") or DEFAULT_LICENSE_SERVER).rstrip("/")


def set_server(url):
    url = str(url or "").strip()
    if not url:
        raise ValueError("Licence server URL is required.")
    return _write({"license_server": url})


def status():
    data = _read()
    expires = int(data.get("expires_at") or 0)
    active = bool(data.get("license_key")) and (expires == 0 or expires > time.time())
    return {
        "server": data.get("license_server", ""),
        "plan": data.get("plan", ""),
        "cycle": data.get("cycle", ""),
        "license_key": data.get("license_key", ""),
        "license_status": data.get("license_status", ""),
        "expires_at": expires,
        "active": active,
        "checkout_url": data.get("checkout_url", ""),
        "auto_renew": False,
    }


def start_checkout(plan_id, cycle, box_id="", return_url=""):
    """Begin a checkout on the licence server; returns the URL to open.

    No payment is taken here — the licence server creates the session with the
    provider (Stripe) and returns a URL. Renewals are manual by design.
    """
    plan_id = str(plan_id or DEFAULT_PLAN)
    cycle = "yearly" if str(cycle).lower() == "yearly" else "monthly"
    known = {p["id"] for p in PLANS}
    if plan_id not in known:
        raise ValueError("Unknown plan.")

    url = f"{server_url()}/v1/checkout"
    try:
        result = _post_json(url, {
            "plan": plan_id,
            "cycle": cycle,
            "box_id": box_id,
            "return_url": return_url,
        })
    except (urllib.error.URLError, OSError, ValueError) as error:
        return {"success": False, "error": f"Could not reach the licence server: {error}"}

    checkout_url = result.get("checkout_url", "")
    _write({"plan": plan_id, "cycle": cycle, "checkout_url": checkout_url})
    return {"success": True, "checkout_url": checkout_url, "stub": result.get("stub", False)}


def claim_dev(plan_id="basic", cycle="monthly", box_id=""):
    """Developer/test path: ask the licence server for a free test licence."""
    url = f"{server_url()}/v1/dev-license"
    try:
        result = _post_json(url, {"plan": plan_id, "cycle": cycle, "box_id": box_id})
    except (urllib.error.URLError, OSError, ValueError) as error:
        return {"success": False, "error": f"Could not reach the licence server: {error}"}
    if not result.get("success"):
        return {"success": False, "error": result.get("error", "Licence refused.")}
    _write({
        "plan": result.get("plan", plan_id),
        "cycle": result.get("cycle", cycle),
        "license_key": result.get("license_key", ""),
        "license_status": "active",
        "expires_at": int(result.get("expires_at") or 0),
    })
    return {"success": True, "status": status()}


def verify(box_id=""):
    """Ask the licence server whether the stored licence is valid."""
    data = _read()
    key = data.get("license_key", "")
    if not key:
        return {"success": False, "error": "No licence key stored."}
    url = f"{server_url()}/v1/license/verify"
    try:
        result = _post_json(url, {"license_key": key, "box_id": box_id})
    except (urllib.error.URLError, OSError, ValueError) as error:
        return {"success": False, "error": f"Could not reach the licence server: {error}"}
    _write({
        "license_status": "active" if result.get("valid") else "invalid",
        "plan": result.get("plan", data.get("plan", "")),
        "cycle": result.get("cycle", data.get("cycle", "")),
        "expires_at": int(result.get("expires_at") or 0),
    })
    return {"success": True, "status": status(), "valid": bool(result.get("valid"))}


def clear():
    return _write({
        "plan": "", "cycle": "", "license_key": "",
        "license_status": "", "expires_at": 0, "checkout_url": "",
    })


__all__ = [
    "plans", "status", "server_url", "set_server", "start_checkout",
    "claim_dev", "verify", "clear", "PLANS", "DEFAULT_PLAN",
]
