# 01 · Discovery

*Draft written from the Part 1 domain research. Replace the wording with your own notes where it differs.*

## The client (demo)
**RheinChem** – a chemical plant in Ludwigshafen on the Rhine. Raw materials arrive by sea in Rotterdam
and travel up the Rhine by barge. Trucks on the A61/A1 are the fallback.
A second demo client, **NordLink Forwarding**, runs Baltic feeder ships (Lübeck ↔ HaminaKotka) and trucks.

## The problem
Logistics managers find out about disruptions too late, because the warning signs are scattered across
sources nobody watches together:

| Signal | Where it lives today | Who loses money and why |
|---|---|---|
| Rhine low water at **Kaub** | PEGELONLINE gauge website | Barges load far less → more barges needed, freight rates jump, deliveries slip (2018, 2022) |
| Autobahn closures / jams | Autobahn GmbH traffic info | The truck fallback is blocked exactly when barges fail |
| Strikes, blockades | News | Ports, rail or roads stop without notice |
| Ships waiting at anchor | AIS ship maps | Cargo arrives at the transshipment point late |

## Stakeholders
- **Logistics / supply-chain manager** – receives alerts, decides on actions (book capacity, reroute).
- **Plant planning** – needs a few days' warning to adjust production.
- **IT** – wants alerts inside existing systems (SAP/TMS) → REST API.

## Success metrics
| Metric | Target | How it is measured |
|---|---|---|
| Early warning | Low-water risk flagged **≥ 24 h** before the threshold is crossed | Rule 1 projects the 3 h trend 24 h ahead |
| Alert usefulness | ≥ 70 % of alerts rated "useful" | 👍/👎 feedback (dashboard + API) → `agent.alert_feedback` |
| Data freshness | Water < 45 min, roads < 30 min, ships < 5 min | dbt source freshness, dashboard health page |
| Noise | Long-known roadworks never reach the client as MEDIUM/HIGH | Severity rules + LLM classification |
| Onboarding | New client in **30 minutes** | One YAML file + `make onboard` (see 05_onboarding.md) |

## Scope decisions
- Public data gives the **shared risk picture**; shipment-level tracking comes from the client's own
  systems via the API (out of scope for public data).
- Rules **decide** risk; the LLM only **explains** it (see ADR 0003).
