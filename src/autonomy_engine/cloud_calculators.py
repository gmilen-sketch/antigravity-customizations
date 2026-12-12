#!/usr/bin/env python3
"""Clean-Room Cloud Architecture, Hybrid Networking, Observability & Financial Calculators (v1.6.0).

Role:
  Deterministic Enterprise Cloud & FinOps Calculator Suite (`src/autonomy_engine/cloud_calculators.py`).

Purpose:
  Provides zero-dependency, decimal-exact public cloud calculators supporting
  `universal-solution-architect` and `finops-focus-auditor`:
  1. `validate_hybrid_vpn_bgp_dns_and_ngfw`: Audits HA VPN IKEv2 route-based selectors,
     BGP ASN / MED symmetry, 1460-byte MTU ceilings, and Private Google Access DNS (`35.199.192.0/19`).
  2. `lint_stratigraph_l7_to_l3_topology`: Lints layered architecture graphs (L7 App -> L6 Data ->
     L5 Compute -> L4 Network -> L3 Security) for cross-layer skips, orphan nodes, and unencrypted
     sensitive flows (`STRAT-001..005`).
  3. `estimate_observability_tiered_billable_volume`: Computes tiered Cloud Logging, Cloud Monitoring,
     and Managed Prometheus (GMP) billable volume after public free-tier allowances.
  4. `compute_executive_financial_ratios`: Computes decimal-exact gross/operating margin, Rule of 40,
     ROIC, and YoY basis-point deltas from public 10-K / financial statements.

How It Is Used:
  - Imported by architecture and FinOps workflows or verified via:
    `PYTHONDONTWRITEBYTECODE=1 python3 -B src/autonomy_engine/cloud_calculators.py --self-test`.
"""

from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
import sys
from typing import Any, Dict, List

sys.dont_write_bytecode = True

CLOUD_ROUTER_VALID_PRIVATE_ASNS = (range(64512, 65535), range(4200000000, 4294967295))
PGA_DNS_FORWARDING_CIDR = "35.199.192.0/19"
HA_VPN_SAFE_MTU_MAX = 1460


def _q2(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def validate_hybrid_vpn_bgp_dns_and_ngfw(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Validates HA VPN IKEv2 route-based config, BGP MED symmetry, MTU <=1460, and DNS CIDR."""
    issues: List[str] = []
    ike_ver = int(cfg.get("ike_version", 2))
    if ike_ver != 2:
        issues.append(f"IKEv{ike_ver} unsupported for GCP HA VPN; require IKEv2.")

    mode = str(cfg.get("vpn_mode", "route_based")).strip().lower()
    if mode != "route_based":
        issues.append("Policy-based selectors fail HA dynamic failover; use route-based dynamic BGP.")

    mtu = int(cfg.get("mtu", 1460))
    if mtu > HA_VPN_SAFE_MTU_MAX:
        issues.append(f"MTU {mtu} exceeds safe HA VPN ceiling {HA_VPN_SAFE_MTU_MAX} bytes (fragmentation risk).")

    local_asn = int(cfg.get("cloud_router_asn", 65001))
    peer_asn = int(cfg.get("peer_asn", 65002))
    if local_asn == peer_asn:
        issues.append(f"BGP ASN collision: cloud_router_asn == peer_asn ({local_asn}); use distinct eBGP ASNs.")
    if not any(local_asn in r for r in CLOUD_ROUTER_VALID_PRIVATE_ASNS):
        issues.append(f"Cloud Router ASN {local_asn} is outside RFC 6996 private ASN ranges.")

    tunnels = cfg.get("tunnels") or []
    if len(tunnels) < 2:
        issues.append(f"HA VPN 99.99% SLA requires >=2 tunnels across interfaces 0 and 1 (found {len(tunnels)}).")
    else:
        meds = [t.get("med") for t in tunnels if isinstance(t, dict) and "med" in t]
        if len(meds) >= 2 and cfg.get("active_active") is True and len(set(meds)) > 1:
            issues.append(f"Asymmetric BGP MED values {meds} break active-active ECMP routing.")

    if cfg.get("private_dns_forwarding"):
        cidrs = [str(c) for c in (cfg.get("allowed_dns_source_cidrs") or [])]
        if PGA_DNS_FORWARDING_CIDR not in cidrs:
            issues.append(f"Cloud DNS outbound forwarding requires allowing {PGA_DNS_FORWARDING_CIDR} on NGFW.")

    return {"valid": len(issues) == 0, "issues": issues, "checked_mtu": mtu, "tunnel_count": len(tunnels)}


def lint_stratigraph_l7_to_l3_topology(model: Dict[str, Any]) -> Dict[str, Any]:
    """Lints layered L7-to-L3 cloud architecture graphs for orphans, skips, and unencrypted sensitive flows."""
    nodes = {str(n["id"]): n for n in (model.get("nodes") or []) if isinstance(n, dict) and n.get("id")}
    edges = [e for e in (model.get("edges") or []) if isinstance(e, dict)]
    findings: List[Dict[str, str]] = []
    connected = set()

    for e in edges:
        src = str(e.get("source") or "")
        dst = str(e.get("target") or "")
        if src not in nodes or dst not in nodes:
            findings.append({"code": "STRAT-001", "message": f"Dangling edge {src} -> {dst}"})
            continue
        connected.add(src)
        connected.add(dst)
        sl = int(nodes[src].get("layer", 0))
        dl = int(nodes[dst].get("layer", 0))
        if sl and dl and abs(sl - dl) > 2:
            findings.append({"code": "STRAT-002", "message": f"Layer-skip violation {src}(L{sl}) -> {dst}(L{dl})"})
        if e.get("sensitive") is True and e.get("encrypted", True) is False:
            findings.append({"code": "STRAT-003", "message": f"Unencrypted sensitive flow {src} -> {dst}"})

    for nid in sorted(nodes):
        if nid not in connected and len(nodes) > 1:
            findings.append({"code": "STRAT-004", "message": f"Orphan node `{nid}` has zero topology edges"})

    return {"passed": len(findings) == 0, "node_count": len(nodes), "edge_count": len(edges), "findings": findings}


def estimate_observability_tiered_billable_volume(
    log_gib_month: float = 0.0,
    monitoring_mib_month: float = 0.0,
    gmp_million_samples_month: float = 0.0,
) -> Dict[str, Any]:
    """Estimates monthly Cloud Logging, Monitoring, and GMP billable quantities after public free tiers."""
    log_free_gib = Decimal("50")
    mon_free_mib = Decimal("150")

    log_billable = max(Decimal("0"), Decimal(str(log_gib_month)) - log_free_gib)
    mon_billable = max(Decimal("0"), Decimal(str(monitoring_mib_month)) - mon_free_mib)
    gmp_samples = max(Decimal("0"), Decimal(str(gmp_million_samples_month)))

    # Standard public list-price reference tiers ($0.50/GiB logs; tiered monitoring & GMP)
    log_est_usd = log_billable * Decimal("0.50")
    mon_tier1 = min(mon_billable, Decimal("100000"))
    mon_tier2 = max(Decimal("0"), mon_billable - Decimal("100000"))
    mon_est_usd = mon_tier1 * Decimal("0.2580") + mon_tier2 * Decimal("0.1510")

    gmp_t1 = min(gmp_samples, Decimal("50000"))
    gmp_t2 = max(Decimal("0"), gmp_samples - Decimal("50000"))
    gmp_est_usd = gmp_t1 * Decimal("0.06") + gmp_t2 * Decimal("0.04")

    total = log_est_usd + mon_est_usd + gmp_est_usd
    return {
        "billable_log_gib": _q2(log_billable),
        "billable_monitoring_mib": _q2(mon_billable),
        "gmp_million_samples": _q2(gmp_samples),
        "estimated_monthly_list_usd": {
            "logging": _q2(log_est_usd),
            "monitoring": _q2(mon_est_usd),
            "managed_prometheus": _q2(gmp_est_usd),
            "total": _q2(total),
        },
        "note": "Reference public list-rate estimate only; apply contracted discounts separately.",
    }


def compute_executive_financial_ratios(
    revenue: float,
    prior_revenue: float,
    gross_profit: float,
    operating_income: float,
    free_cash_flow: float,
    invested_capital: float = 0.0,
    prior_operating_margin_pct: float = 0.0,
) -> Dict[str, Any]:
    """Computes decimal-exact growth, margins, Rule of 40, ROIC, and YoY operating margin bps."""
    rev = Decimal(str(revenue))
    prev = Decimal(str(prior_revenue))
    gp = Decimal(str(gross_profit))
    op = Decimal(str(operating_income))
    fcf = Decimal(str(free_cash_flow))
    ic = Decimal(str(invested_capital))

    if rev <= 0:
        return {"error": "revenue must be > 0"}
    yoy_growth_pct = ((rev - prev) / prev * Decimal("100")) if prev > 0 else Decimal("0")
    gross_margin_pct = gp / rev * Decimal("100")
    op_margin_pct = op / rev * Decimal("100")
    fcf_margin_pct = fcf / rev * Decimal("100")
    rule_of_40 = yoy_growth_pct + fcf_margin_pct
    roic_pct = (op / ic * Decimal("100")) if ic > 0 else Decimal("0")
    yoy_op_bps = (op_margin_pct - Decimal(str(prior_operating_margin_pct))) * Decimal("100")

    return {
        "yoy_revenue_growth_pct": _q2(yoy_growth_pct),
        "gross_margin_pct": _q2(gross_margin_pct),
        "operating_margin_pct": _q2(op_margin_pct),
        "fcf_margin_pct": _q2(fcf_margin_pct),
        "rule_of_40": _q2(rule_of_40),
        "roic_pct": _q2(roic_pct),
        "yoy_operating_margin_bps": _q2(yoy_op_bps),
    }


def run_self_test() -> Dict[str, Any]:
    vpn_ok = validate_hybrid_vpn_bgp_dns_and_ngfw({
        "ike_version": 2, "vpn_mode": "route_based", "mtu": 1460,
        "cloud_router_asn": 65001, "peer_asn": 65002,
        "tunnels": [{"med": 100}, {"med": 100}], "active_active": True,
        "private_dns_forwarding": True, "allowed_dns_source_cidrs": [PGA_DNS_FORWARDING_CIDR],
    })
    vpn_bad = validate_hybrid_vpn_bgp_dns_and_ngfw({"mtu": 1500, "cloud_router_asn": 65001, "peer_asn": 65001, "tunnels": [{}]})
    strat = lint_stratigraph_l7_to_l3_topology({
        "nodes": [{"id": "web", "layer": 7}, {"id": "db", "layer": 3}],
        "edges": [{"source": "web", "target": "db", "sensitive": True, "encrypted": False}],
    })
    o11y = estimate_observability_tiered_billable_volume(log_gib_month=150, monitoring_mib_month=250, gmp_million_samples_month=100)
    fin = compute_executive_financial_ratios(1200, 1000, 840, 240, 264, invested_capital=1600, prior_operating_margin_pct=18.0)
    ok = (
        vpn_ok["valid"] is True
        and vpn_bad["valid"] is False and len(vpn_bad["issues"]) >= 3
        and strat["passed"] is False and any(f["code"] == "STRAT-003" for f in strat["findings"])
        and o11y["billable_log_gib"] == "100.00"
        and fin["rule_of_40"] == "42.00"
        and fin["yoy_operating_margin_bps"] == "200.00"
    )
    return {"verdict": "PASS" if ok else "FAIL", "rule_of_40": fin["rule_of_40"], "o11y_total_usd": o11y["estimated_monthly_list_usd"]["total"]}


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-Room Cloud & FinOps Calculators (v1.6.0)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, indent=2))
        return 0 if res["verdict"] == "PASS" else 1
    print(json.dumps(run_self_test(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
