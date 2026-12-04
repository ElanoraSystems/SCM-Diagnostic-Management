"""Seed content for the intervention knowledge base (spec 8) and the KPI dictionary (7.4).

All entries are PROVISIONAL: the 72 x 6 generic ladder is generated from the response ladder below and
the nine seed rules are copied from Exhibit 18. SCM replaces them through the admin; templates are
versioned with the methodology, so approved assessments never change."""

from apps.methodology.models import Indicator

from .models import ActionTemplate

# 7.4 KPI dictionary: code -> (name, unit, direction, linked indicators)
KPI_DICTIONARY = {
    "recovery_rate": ("Recovery rate", "%", "higher", ["D05-E"]),
    "residue_rate": ("Residue rate", "%", "lower", ["D05-E", "D10-V"]),
    "mass_balance_variance": ("Mass-balance variance", "%", "zero", ["D05-I"]),
    "rejection_rate": ("Offtaker rejection rate", "%", "lower", ["D07-E"]),
    "gross_margin_per_tonne": ("Gross margin per tonne", "R/t", "higher", ["D07-V", "D03-I"]),
    "cost_per_tonne": ("Cost per tonne processed / collected", "R/t", "lower", ["D05-V", "D08-V"]),
    "debtor_days": ("Debtor days", "days", "lower", ["D03-E"]),
    "cash_conversion_gap": ("Cash conversion gap", "days", "lower", ["D03-E"]),
    "ltifr": ("Lost-time injury frequency rate", "rate", "lower", ["D04-E"]),
    "equipment_availability": ("Equipment availability", "%", "higher", ["D05-E", "D08-E"]),
    "electronic_payment_share": ("Electronic payment share", "%", "higher", ["D03-G", "D08-G"]),
    "sawis_timeliness": ("SAWIS reporting timeliness", "%", "higher", ["D10-I"]),
    "landfill_diversion": ("Landfill diversion", "t", "higher", ["D10-V"]),
    "jobs_fte": ("Full-time-equivalent jobs", "FTE", "higher", ["D11-V", "D04-V"]),
    "reclaimer_income": ("Total paid to registered reclaimers", "R", "higher", ["D11-V", "D04-V"]),
}

LADDER = {  # generic response ladder, one entry per maturity level
    0: "Absent: agree an owner and put a first simple control for {t} in place within 30 days.",
    1: "Informal: write down how {t} is done today so it can be repeated by anyone.",
    2: "Structured: apply {t} consistently across the whole operation and keep simple records.",
    3: "Integrated: review the records for {t} every month and fix what they show.",
    4: "Data-driven: set a target for {t} and track its trend against agreed KPIs.",
    5: "Sustained: keep {t} under annual review and share what works with other enterprises.",
}
DIM_STAGE = {"SA": 3, "G": 3, "C": 2, "E": 5, "I": 5, "V": 5}  # default VCAM stage by dimension
RESOURCE_INDICATORS = {"D04-E", "D05-C", "D08-C", "D09-C", "D10-C"}  # Exhibit 19 stage 4 triggers
EQUIPMENT_RISK = {"D04-E", "D05-C"}
MARKET_LINKAGE = {"D06-E", "D07-E"}

SEED_RULES = [  # Exhibit 18 (code, indicator, levels, trigger, investigate, action, containment, kpi, stage, validated?)
    ("SEED-D04-E", "D04-E", (0, 1), "Unsafe baler or forklift operation observed",
     "Observation, incident log, operator certificates",
     "Lock-out procedure; competent person review; certified operators only",
     "Stop the unsafe activity immediately", "Zero uncontrolled hazards at re-inspection; LTIFR", 2, False),
    ("SEED-D10-G", "D10-G", (0, 1), "No registration where required", "Activity list and threshold check; site plan",
     "Prepare and submit the registration or licence application with competent support; interim compliance plan",
     "Stop or limit regulated activities until the licence position is confirmed",
     "Registration certificate obtained; conditions register in place", 3, False),
    ("SEED-D10-E", "D10-E", (0, 1), "Fire risk in bale or tyre storage",
     "Stack heights, separation, extinguishers, housekeeping",
     "Re-layout storage, fire breaks, equipment servicing, emergency drill",
     "Reduce stack heights and clear fire breaks today", "Inspection findings closed; drills logged", 4, True),
    ("SEED-D03-G", "D03-G", (0, 1), "Untraceable cash payments", "Purchase register vs weigh slips vs cash-ups",
     "Daily cash-up and reconciliation; separate weighing from paying; phase in electronic payment",
     "Start a daily cash-up and record every payment now", "Cash variance below 1% of purchases; electronic share rising", 3, False),
    ("SEED-D07-G", "D07-G", (0, 1), "Uncalibrated or disputed scales", "Calibration certificate; test weights; supplier complaints",
     "Calibrate and certify the scale; display weights to sellers; keep a dispute log",
     "Stop trading on the disputed scale until it is checked", "Valid calibration; disputes per month", 4, True),
    ("SEED-D03-E", "D03-E", (0, 1), "Liquidity stress", "Bank statements, debtors ageing, offtaker terms",
     "13-week cash forecast; renegotiate offtaker terms; weekly collections review", "",
     "Debtor days; forecast error", 3, False),
    ("SEED-D05-I", "D05-I", (0, 2), "No mass balance", "Weigh slips, stock counts",
     "Daily weighing discipline; monthly mass balance; variance investigation", "",
     "Mass-balance variance 5% or less", 5, False),
    ("SEED-D07-E", "D07-E", (0, 2), "High rejection rate", "Offtaker quality reports; sorting observation",
     "Grade specifications at the sorting line; contamination checks; supplier feedback", "",
     "Rejection rate; price realised vs grade", 5, False),
    ("SEED-D08-G", "D08-G", (0, 2), "Reclaimers unregistered or unrecorded", "Supplier register; SAWPRS status",
     "Register suppliers with consent; record transactions per supplier; fair-price notice", "",
     "Share of reclaimer purchases that are traceable", 3, False),
]


def ensure_templates(methodology):
    """Idempotently create the seed rules and the 72 x 6 generic ladder for a methodology version."""
    if ActionTemplate.objects.filter(methodology=methodology).exists():
        return
    rows = []
    for code, ind, (lo, hi), trig, inv, act, cont, kpi, stage, validated in SEED_RULES:
        rows.append(ActionTemplate(
            methodology=methodology, code=code, indicator_code=ind, level_min=lo, level_max=hi, trigger=trig,
            investigate=inv, action=act, success_kpi=kpi, vcam_stage=stage, containment=bool(cont),
            containment_action=cont, requires_validated_cause=validated, equipment_risk=ind in EQUIPMENT_RISK,
            market_linkage=ind in MARKET_LINKAGE))
    for i in Indicator.objects.filter(version=methodology).select_related("dimension"):
        for lvl in range(6):
            stage = 4 if i.code in RESOURCE_INDICATORS else DIM_STAGE[i.dimension.code]
            rows.append(ActionTemplate(
                methodology=methodology, code=f"GEN-{i.code}-{lvl}", indicator_code=i.code, level_min=lvl,
                level_max=lvl, trigger=f"{i.code} scores {lvl}", action=LADDER[lvl].format(t=i.title.lower()),
                success_kpi=f"{i.code} reaches level {min(lvl + 1, 5)} at re-assessment", vcam_stage=stage,
                requires_validated_cause=i.code in RESOURCE_INDICATORS, equipment_risk=i.code in EQUIPMENT_RISK,
                market_linkage=i.code in MARKET_LINKAGE))
    ActionTemplate.objects.bulk_create(rows)
