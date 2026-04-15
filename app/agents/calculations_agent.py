"""
AI Orchestrator – Calculations Agent.

Generates the entire calculation engine:
  - application/scenario_builder/__init__.py
  - application/scenario_builder/scenario_creation.py
  - application/scenario_builder/price_scenario_calculation.py
  - application/scenario_builder/helper_functions.py
  - application/common/__init__.py
  - application/common/dynamic_filters.py

This is the MOST COMPLEX agent — it must replicate:
  - Base scenario CSV build (52-week window, present/absent split, aggregation)
  - Price scenario calculation (25 formulas, VTM, year1/year2 dual output)
  - Output summary aggregation (KPI cards, comparison tables, price change details)
  - Dynamic cascading filter logic
"""
from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent


class CalculationsAgent(BaseAgent):
    """Generates the entire calculation/scenario-builder engine."""

    agent_name = "calculations_agent"

    @property
    def system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    def user_prompt(self, context: dict[str, Any]) -> str:
        parts: list[str] = [
            "# Task: Generate the Calculation Engine\n",
            "\n## Files to Generate\n"
            "1. `application/scenario_builder/__init__.py`\n"
            "2. `application/scenario_builder/scenario_creation.py`\n"
            "3. `application/scenario_builder/price_scenario_calculation.py`\n"
            "4. `application/scenario_builder/helper_functions.py`\n"
            "5. `application/common/__init__.py`\n"
            "6. `application/common/dynamic_filters.py`\n",
        ]

        arch = context.get("architecture")
        if arch:
            parts.append(f"\n## Architecture Spec\n```\n{arch}\n```\n")

        ref_files = context.get("reference_files", {})
        for path, content in ref_files.items():
            parts.append(f"\n## Reference: {path}\n```python\n{content}\n```\n")

        for path, content in self.prior_outputs.items():
            if any(k in path for k in ["models", "exceptions", "validators"]):
                parts.append(f"\n## Already Generated: {path}\n```python\n{content}\n```\n")

        parts.append(
            "\n## Instructions\n"
            "1. Read ALL three reference calculation files.\n"
            "2. Generate each file adapted for the tenant's column names and formulas.\n"
            "3. Write each file using `write_tenant_file`.\n"
            "4. Import from the already-generated models/exceptions/validators.\n"
        )
        return "\n".join(parts)


_SYSTEM_PROMPT = """You are the Calculations Agent in a multi-agent AI software factory.

## Your Task
Generate the COMPLETE calculation engine for a new tenant backend. You produce 6 files.

## File 1: `application/scenario_builder/scenario_creation.py`
This is the CORE file. Must contain:

### Base Scenario Functions:
- `load_base_input_data()` — Load master CSV from DatabricksWorkspace volume_client
- `load_vtm_data()` — Load VTM matrix CSV
- `compute_units_gained(vtm_df, data_df, path, year)` — VTM unit transfer calc
- `create_and_save_base_scenario_csv(base_scenario)` → (blob_path, kpis_dict)
  Steps: filter → 52-week window → present/absent split → aggregate → combine → upload
- `run_base_scenario_in_background(base_scenario_id)` — Thread entry point
- `_build_52_week_window(start_year, start_week)` → list of (year, week) tuples
- `_aggregate_sku_data(df, is_absent)` — 20+ derived columns
- `_combine_agg_data(present_agg, absent_agg)` — Re-aggregate with ratio recalc
- `_compute_base_kpis(combined_df)` → dict matching model KPI fields

### Price Scenario Functions:
- `run_price_scenario_v2_in_background(base_id, price_id, name, payload)` — Thread entry
- `_apply_formulas_and_sum(present, absent, payload, keys, cols, year, vtm, path)`
- `_apply_price_formulas(df, year, vtm_df, path)` — ALL 25 pricing formulas
- `_derive_output_cols(df, year_label)` — new_pi, new_gross_margin_percent
- `_compute_price_kpis(output_df, base_scenario)` → dict matching PriceScenario KPI fields
- `_normalise_payload_pct_cols(df, cols)` — % string to decimal conversion
- `_mark_scenario_failed(id)` — Error recovery

### Critical: _apply_price_formulas must include:
```
a. new_pi = new_price / category_price
b. price_change = (new_price / current_full_price) - 1
c. unit_change_percent_delta_v = price_change * gross_pe
d. share_sku_within_category = sales / category_sales
e. r_share_x_r_exit_pe = share * retailer_category_exit_pe
f. category_retailer_exit_percent = r_share_x_r_exit_pe * price_change
g. category_retailer_exit = category_retailer_exit_percent * base_units
h. unit_change_delta_v2 = formula.where(price_change <= 0, formula - cat_exit)
   With organic growth: * (1 + organic_growth) ** year
i. VTM override: compute_units_gained when vtm_df is available
j. new_units = unit_gain + unit_change_delta_v2 + base_units
k. new_volume = new_units * packsize
l. new_sales_value = new_units * new_price
n. new_gross_revenue = new_sales_value * (1 - new_retailer_margin_percent)
o. new_trade_spend = new_gross_revenue * new_trade_spend_pct
q. new_net_revenue = new_gross_revenue - new_trade_spend
r. new_variable_costs_per_unit = variable_cost_per_unit * (1 + increment_pct)
s. new_variable_costs = new_variable_costs_per_unit * new_units
t. new_l1_cm = new_net_revenue - new_variable_costs
u. new_l1_cm_percent = new_l1_cm / new_net_revenue
v. new_additional_cost = additional_cost_per_unit * (1 + increment_pct)
w. new_gross_margin = new_l1_cm - new_additional_cost * new_units
x. new_gross_margin_percent = new_gross_margin / safe_new_gross_revenue
```

## File 2: `application/scenario_builder/price_scenario_calculation.py`
- Column name constants (COL_RETAILER, COL_UPC, etc.) sourced from CONFIG
- CalculationResult dataclass
- PriceScenarioCalculation class with the 14 base formulas
- TEMPLATE_DISPLAY_COLS, KPI_OUTPUT_COLS, SKU_KEY_COLS

## File 3: `application/scenario_builder/helper_functions.py`
- build_output_summary(output_df) → KPI summary dict
- build_comparison_table(output_dfs, view_by, kpi_col) → comparison dict
- build_price_change_details(output_df, level) → price change list
- df_to_excel_bytes(df, sheet_name) → bytes
- _safe_sum, _safe_div utilities

## File 4: `application/common/dynamic_filters.py`
- get_filter_options_from_df(df, filters) — cascading dropdown logic
- get_next_52_weeks(df) — week dropdown options
- apply_scenario_filters(df, filters) — apply filter dict to DataFrame
- get_base_filter_options(df) — cross-filter options for output views

## Critical Rules
- MUST use DatabricksWorkspace volume_client for all IO (read_from_volume, upload_to_volume)
- MUST import from already-generated exceptions.py and validators.py
- Column names MUST come from CONFIG (settings/base.py)
- ALL formulas must be present — missing ANY formula = broken output
- Year 1 and Year 2 dual output with organic growth compounding
- Present/absent week splitting with previous-year fallback
- Write COMPLETE code — no "..." or "pass" placeholders
"""
