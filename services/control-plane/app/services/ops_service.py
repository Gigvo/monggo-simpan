"""Lab SKJ operational metrics: EC:4 capacity (Tabel 2.4), PUE (Tabel 5.1), SLA (Tabel 4.7), TCO (Tabel 4.6)."""


def get_capacity_simulation() -> dict[str, object]:
    """Return Lab SKJ 4-node EC:4 storage capacity math and Production Phase 1 reference."""
    return {
        "erasure_coding": "EC:4 (12 data + 4 parity blocks, 75% efficiency, 4-drive / 1-node fault tolerance)",
        "lab_skj": {
            "topology": "4 node × 4 disk × 250 GB",
            "raw_tb": 4.0,
            "usable_tb": 3.0,
            "healing_buffer_tb": 0.3,
            "effective_tb": 2.7,
        },
        "production_phase_1": {
            "topology": "4 node × 12 disk × 10 TB",
            "raw_tb": 480.0,
            "usable_tb": 360.0,
            "healing_buffer_tb": 36.0,
            "effective_tb": 324.0,
        },
    }


def get_pue_analysis(it_watts: int = 1150, non_it_watts: int = 800) -> dict[str, object]:
    """Calculate Power Usage Effectiveness (PUE = P_Total / P_IT) per Tabel 5.1."""
    safe_it = max(it_watts, 1)
    total_watts = safe_it + max(non_it_watts, 0)
    pue = round(total_watts / safe_it, 2)
    return {
        "it_power_watts": safe_it,
        "non_it_power_watts": max(non_it_watts, 0),
        "total_power_watts": total_watts,
        "pue": pue,
        "baseline_pue": 1.70,
        "target_pue": 1.50,
        "within_target": pue <= 1.50,
        "thermal_btu_per_hour": round(safe_it * 3.412, 1),
    }


def get_sla_matrix() -> list[dict[str, str]]:
    """Return Service Level Agreement matrix (Tabel 4.7)."""
    return [
        {
            "parameter": "Ketersediaan (Availability)",
            "lab_skj": "99,5% / bulan (maks. downtime 3,6 jam/bln)",
            "production": "99,9% / bulan (maks. downtime 43,8 mnt/bln)",
        },
        {
            "parameter": "Durabilitas Data",
            "lab_skj": "99,999999% (8 nines)",
            "production": "99,9999999% (9 nines)",
        },
        {
            "parameter": "Target Latensi API (p95, objek <= 10 MB)",
            "lab_skj": "< 150 ms",
            "production": "< 100 ms",
        },
        {
            "parameter": "Waktu Respons Insiden Sev-1",
            "lab_skj": "Respons <= 30 mnt, pulih <= 4 jam",
            "production": "Respons <= 15 mnt, pulih <= 1 jam",
        },
    ]


def get_tco_summary() -> dict[str, object]:
    """Return 3-year TCO, BEP, and Payback metrics (Tabel 4.6)."""
    return {
        "lab_skj": {
            "capex_idr": 88_000_000,
            "opex_3yr_idr": 108_000_000,
            "tco_3yr_idr": 196_000_000,
            "effective_cost_per_tb_month_idr": 2_016_460,
        },
        "production_phase_1": {
            "capex_idr": 480_000_000,
            "opex_3yr_idr": 432_000_000,
            "tco_3yr_idr": 912_000_000,
            "effective_cost_per_tb_month_idr": 78_189,
            "bep_tb": 120,
            "bep_utilization_pct": 37.0,
            "payback_years_at_80pct": 2.86,
        },
    }
