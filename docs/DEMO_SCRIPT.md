# Demo video script (3–4 minutes)

1. **The problem (20 s)** – "In 2022 the Rhine at Kaub fell so low that barges could only carry part of their load.
   The warning signs were public – scattered across gauges, traffic sites and news."
2. **Dashboard map (40 s)** – choose RheinChem: barge route along the Rhine, Kaub in red, truck fallback on the
   A61/A1, live road events on the route. Switch to NordLink: ships at anchor off HaminaKotka.
3. **River watch (20 s)** – the Kaub line against the red 100 cm limit.
4. **Trigger a risk live (60 s)** – set the threshold to 200 in `clients/rheinchem_demo.yaml`,
   run `make onboard && make risk && make agent` → HIGH alert waiting for approval → Approve → phone notification.
5. **Under the hood (40 s)** – Prefect runs, dbt tests, the LLM evaluation (62 % → 74 % → guardrail),
   the five agent guardrails, green CI.
6. **FDE (20 s)** – "A new client is one YAML file. Here's the API their SAP would call." Show `/docs`.
7. **Close (10 s)** – GitHub link.
