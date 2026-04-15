# Business Understanding: Coke Masked 1

## 1. Client Profile
Coke Masked 1 is a global FMCG beverage enterprise. They operate across multiple global regions (North America, Europe, APAC, LATAM) and sell through distinct sales channels. Their pricing is highly sensitive to promotional discounts and channel-specific elasticity.

## 2. Core Pricing Logic & Math
The AI agents must implement the following business logic inside the Django `views.py` or a dedicated `services.py` layer:

* **Final Price Calculation:** `Final_Shelf_Price = Base_Price * (1 - Promo_Discount_Pct)`
    
* **Net Margin Calculation:**
    `Net_Margin_Pct = (Final_Shelf_Price - Unit_Cost) / Final_Shelf_Price`
    *Note: If Net_Margin_Pct falls below 15% (0.15), the API response must include a warning flag: `"status": "CRITICAL_LOW_MARGIN"`.*

## 3. Channel Validation Constraints
When the API Engineer agent generates the DRF `serializers.py`, it MUST include object-level validation (`def validate(self, data):`) to enforce the following business rules:

1.  **Fountain/Restaurant Channel:** Rarely uses promo discounts. The maximum allowed `promo_discount_pct` is **0.05** (5%). Attempting to save a higher discount must raise a `serializers.ValidationError`.
2.  **Retail Grocery Channel:** Frequently uses deep discounts. The maximum allowed `promo_discount_pct` is **0.30** (30%). Attempting to save a higher discount must raise a `serializers.ValidationError`.
3.  **Positive Margins:** `final_shelf_price` must strictly be greater than `baseline_unit_cost`. Selling at a loss is physically prohibited by the database.

## 4. AI Factory Instructions
* **Data Architect:** Map the YAML schema strictly to Django ORM.
* **API Engineer:** Implement the exact validation constraints listed in Section 3 above.
* **Logic Developer:** Implement the POST simulation endpoint math exactly as described in Section 2.
