# Business Understanding: Coke (Coca-Cola)

## 1. Client Profile
Coca-Cola is a global beverage company operating across 200+ countries. Their pricing tool manages
retail pricing optimization for carbonated soft drinks (CSD), water, juice, and energy drinks across
multiple retail channels (Grocery, C-Store, Mass, Drug, Club).

The key business challenge is optimizing trade spend and shelf pricing across a diverse portfolio of
brands (Coca-Cola, Sprite, Fanta, Dasani, Minute Maid, Monster) while maintaining market share
against competitors (Pepsi, Dr Pepper).

## 2. Core Pricing Logic / Math

Coke uses a **volume-based elasticity model** similar to the Rich Foods reference but with
beverage-industry-specific adjustments:

### Key Formulas:
* **Price Change Calculation:** `price_change = (new_price / current_price) - 1`
* **Unit Volume Impact:** `unit_change_delta = price_change * price_elasticity * base_units * (1 + organic_growth) ** year`
* **New Units:** `new_units = base_units + unit_change_delta + unit_gain`
* **New Gross Revenue:** `new_gross_revenue = new_units * new_price * (1 - retailer_margin_percent)`
* **New Trade Spend:** `new_trade_spend = new_gross_revenue * trade_spend_percent`
* **New Net Revenue:** `new_net_revenue = new_gross_revenue - new_trade_spend`
* **New COGS:** `new_cogs = new_units * cogs_per_unit * (1 + cogs_increment_pct)`
* **New Gross Profit:** `new_gross_profit = new_net_revenue - new_cogs`
* **New Gross Margin %:** `new_gross_margin_pct = new_gross_profit / new_gross_revenue * 100`
* **New L1 CM:** `new_l1_cm = new_net_revenue - (new_units * variable_cost_per_unit * (1 + variable_cost_increment_pct))`
* **New L1 CM %:** `new_l1_cm_pct = new_l1_cm / new_net_revenue * 100`

### Price Elasticity Model:
Coke uses **cross-price elasticity** in addition to own-price elasticity. The VTM (Velocity Transfer
Matrix) captures volume transfers between brands when prices change. For example, a Coca-Cola price
increase may drive volume to Pepsi (cross-brand) or to Sprite (cross-category within portfolio).

### Organic Growth:
Year-over-year organic growth is applied per category and compounds for multi-year scenarios:
`base_units_adjusted = base_units * (1 + organic_growth_pct) ** year`

## 3. Channel Validation Constraints

1. **Grocery Channel:** Must have retailer_margin between 20-35%. Trade spend cannot exceed 25% of gross revenue.
2. **C-Store Channel:** Minimum pack price of $0.99 for singles. Retailer margins typically 30-45%.
3. **Mass/Club Channel:** Must support multi-pack pricing (pack_count > 1). Volume thresholds apply.
4. **Drug Channel:** Limited SKU selection. Price points must be rounded to nearest $0.49/$0.99.

## 4. AI Factory Instructions

* **Data Architect:** Map the YAML schema strictly to Django ORM. Use the same UUID primary key pattern, status state machine, and filter-as-TextField pattern from Rich Foods.
* **Exceptions Agent:** Replicate Rich Foods exception hierarchy. Rename root class to `CokePricingError`.
* **Calculations Agent:** Implement ALL pricing formulas above. The VTM pattern is critical — Coke has significant cross-brand competition. Organic growth compounds per year.
* **Views Agent:** Follow the exact FBV pattern with @api_view, @swagger_auto_schema, and threading for async calculation. Volume IO via DatabricksWorkspace.
* **Storage Agent:** Config class must map ALL columns from the CSV. Use the same DatabricksWorkspace volume_client pattern.
