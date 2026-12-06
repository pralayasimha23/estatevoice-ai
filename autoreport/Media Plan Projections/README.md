# Urbanrise Media Plan Projections & Data Warehouse

This directory contains the universal media plan projection engine, executive budget management system, machine learning & deep learning models, database warehouse, and benchmarking utilities for Urbanrise marketing operations.

---

## 🚀 Quick Start Guide (Windows Command Prompt)

### 1. Moving to the Scripts Folder
In Windows Command Prompt (`cmd`), `cd` by itself cannot change drive letters from `C:` to `D:`. Use **either** of these methods:

* **Method 1 (One-Liner with `/d` flag - Recommended)**:
  ```cmd
  cd /d "D:\autoreport\autoreport\Media Plan Projections\Scripts"
  ```
* **Method 2 (Two-Step)**:
  ```cmd
  D:
  cd "autoreport\Media Plan Projections\Scripts"
  ```

---

### 2. Running Projections

| Model Approach | Command | Key Characteristics |
| :--- | :--- | :--- |
| **Hybrid MMM + Time Series** | `python generate_projected_media_plan.py --month 10 --mm+timeseries` | **Best Practical Combination**. Uses non-linear MMM Hill saturation to allocate budgets under spends, and ARIMA time series to dynamically forecast CPL and sales conversion velocity. |
| **Deep Learning (Neural MMM)** | `python generate_projected_media_plan.py --month 10 --deep` | **Highest Non-linear Accuracy** (MAPE 60.3%). Learns non-linear Hill saturation curves and cross-channel synergy layers (Meta + Google) via gradient descent. |
| **Google Meridian MMM** | `python generate_projected_media_plan.py --month 10 --mmm` | Bayesian Marketing Mix Model using MCMC sampling and statistical Hill saturation. |
| **ARIMA Time Series Forecaster** | `python generate_projected_media_plan.py --month 10 --arima` | Auto-Regressive Integrated Moving Average time-series model (AIC order search) capturing channel momentum & temporal trend. |
| **XGBoost Planner** | `python generate_projected_media_plan.py --month 10 --xgb` | Gradient boosted trees modeling multi-channel non-linear interactions and tabular response curves. |
| **Weighted Average (Baseline)**| `python generate_projected_media_plan.py --month 10` | 3-Month decaying weighted average: **50%** (Month-1) + **30%** (Month-2) + **20%** (Month-3). |

*(Note: `--mm+timeseries`, `--mmm+timeseries`, `--mmm-timeseries`, and `--hybrid` are aliases. `--dl` is an alias for `--deep`, `--xgb` for `--xgboost`, and `--sarima` for `--arima`. You can pass `--month 9`, `--month 10`, `--month 11`, etc.).*

---

## 💼 Executive Monthly Budget Input (`Monthly_Budget_Input.xlsx`)

### Location:
`D:\autoreport\autoreport\Media Plan Projections\Monthly_Budget_Input.xlsx`

### Overview & Purpose:
Instead of manually typing 50+ granular line items every month, management can enter high-level budgets per project directly in this workbook. The engine automatically ingests these figures, optimizes the channel split, and calculates all downstream metrics.

### Input Table Schema:
| Column | Description | Example |
| :--- | :--- | :--- |
| **Month** | Target projection month (`YYYY-MM`) | `2026-11` |
| **Project** | Project name (`On Cloud 33`, `The World of Joy`, `Green Garland`, `SIITA`) | `On Cloud 33` |
| **Paid Digital Budget (₹)** | Management-assigned budget for Meta, Google, Partnerships | `₹35,00,000` |
| **Other Marketing Budget (₹)** | Offline budget: Hoardings, BTL, Print, Influencers | `₹25,00,000` |
| **Total Marketing Budget (₹)** | Excel formula: `Paid Digital + Other Marketing` | `₹60,00,000` |
| **Channel Partner (CP) Budget (₹)**| Channel Partner commission envelope | `₹55,00,000` |
| **Referrals & Loyalty Budget (₹)** | Referrals & BA Loyalty budget | `₹5,00,000` |
| **Salaries & Incentives (₹)** | Sales/presales team salaries & incentives | `₹57,00,000` |
| **Grand Total Project Budget (₹)** | Excel formula: `Total Marketing + CP + Referrals + Salaries` | `₹1,77,00,000` |
| **Notes / Strategy** | Campaign focus, festive season adjustments, etc. | `November Festive Push` |

---

## 🧠 Budget Optimization & Constancy Logic

Across all three planning models, the system strictly enforces the **Total Budget Invariance Rule**:

1. **Total Budget is 100% Constant**:
   The management-approved total project envelope (or total marketing envelope) is **locked**. The sum of all allocated channels always matches the total budget down to the exact rupee.
2. **Channel Distribution is Dynamically Optimized**:
   Within that fixed budget, money is dynamically shifted to the highest-performing channels based on diminishing return curves learned from historical actuals.

```
                  ┌──────────────────────────────────────────────┐
                  │ Fixed Total Project Budget (e.g. ₹62.5 Lakhs)│
                  │              (LOCKED CONSTANT)               │
                  └──────────────────────┬───────────────────────┘
                                         │
                    Deep Learning Neural Optimization
                    (Learned from past months' actuals)
                                         │
       ┌─────────────────────────────────┼─────────────────────────────────┐
       ▼                                 ▼                                 ▼
┌──────────────┐                 ┌──────────────┐                 ┌──────────────┐
│   Meta Ads   │                 │  Google Ads  │                 │Outdoor & BTL │
│ Higher Share │                 │ Higher Share │                 │ Leaner Share │
│  (High ROI)  │                 │ (High Intent)│                 │ (Diminishing)│
└──────┬───────┘                 └──────┬───────┘                 └──────┬───────┘
       │                                │                                │
       └────────────────────────────────┼────────────────────────────────┘
                                         ▼
                  ┌──────────────────────────────────────────────┐
                  │    Sum of Channels = EXACTLY ₹62.5 Lakhs     │
                  └──────────────────────┴───────────────────────┘
```

### Real Comparison from October 2026 Plan (One City - OC33):
| Channel / Item | 1. Weighted Average (Baseline) | 2. Meridian MMM (Bayesian) | 3. Deep Learning (Neural MMM) |
| :--- | :---: | :---: | :---: |
| **Google Search & Demand Gen** | ₹14,00,000 | ₹14,51,299 | **₹14,66,071** |
| **Meta Ads** | ₹16,00,000 | ₹25,87,662 | **₹15,68,401** |
| **Partnerships** | ₹2,50,000 | ₹2,91,126 | **₹6,84,248** |
| **Paid Digital Subtotal** | *₹32,50,000* | *₹43,30,087* | *₹37,18,720* |
| **Hoardings (Outdoor)** | ₹25,00,000 | ₹13,37,662 | **₹11,62,785** |
| **Influencer Shooting** | ₹5,00,000 | ₹5,82,251 | **₹13,68,495** |
| **Other Marketing Subtotal** | *₹30,00,000* | *₹19,19,913* | *₹25,31,280* |
| **TOTAL PROJECT MARKETING BUDGET** | **₹62,50,000** | **₹62,50,000** | **₹62,50,000** |

---

## 📈 Downstream Calculation Funnel

Once budgets are assigned to channels, the engine automatically populates Excel formulas:

1. **Leads Generated**:
   $$\text{Leads} = \frac{\text{Allocated Spend (Col K)}}{\text{Projected CPL (Col L)}}$$
2. **Valid Leads**:
   $$\text{Valid Leads} = \text{Leads (Col J)} \times \text{Validity Rate (Col E)}$$
3. **Site Visits (SV)**:
   $$\text{Site Visits} = \text{Leads (Col J)} \times \text{Leads-to-SV Rate (Col D)}$$
4. **Sales Closures**:
   $$\text{Sales Closures} = \text{Site Visits (Col H)} \times \text{SV-to-Sales Rate (Col C)}$$
5. **Executive Summary Tabs**:
   Automatically links and refreshes formulas in `Sales Summary`, `Budget Summary`, `Presales SV Target`, and `Agency Wise`.

---

## 🗂️ Project & Folder Architecture

```
D:\autoreport\autoreport\
├── Media Plan Projections\
│   ├── Monthly_Budget_Input.xlsx           <-- Executive high-level monthly budget input
│   ├── README.md                           <-- Master reference handbook (this file)
│   ├── Database and Data\
│   │   ├── marketing_data.db               <-- SQLite database with historical actuals
│   │   ├── Marketing_Plan_Inputs_Master.xlsx <-- Granular configuration & fallback inputs
│   │   └── All_Months_Marketing_Data_2026.xlsx
│   └── Scripts\
│       ├── generate_projected_media_plan.py <-- Universal Projection Engine
│       ├── deep_learning_media_planner.py   <-- TensorFlow/Keras Neural MMM architecture
│       ├── meridian_mmm.py                  <-- Google Meridian Bayesian MMM
│       ├── compare_three_methods.py         <-- Model benchmark vs actuals
│       └── project_wise_comparison.py       <-- Project-by-project breakdown
└── Media Plans\
    └── Projected Media Plans\              <-- Output Excel workbooks
        ├── 2026-10 - ... Projected (Deep Learning).xlsx
        ├── 2026-10 - ... Projected (MMM).xlsx
        └── 2026-10 - ... Projected.xlsx
```

---

## 🔬 Deep Learning Neural MMM Architecture (`NeuralMMM`)

* **Framework**: TensorFlow 2.21.0 / Keras with Python 3.11.
* **Non-Linear Saturation**: Parameterized learnable Hill function:
  $$S(x) = \frac{x^\gamma}{x^\gamma + K^\gamma} \times \beta$$
  where $K > 0$ (half-saturation point), $\gamma \in (0, 1]$ (concavity/slope), and $\beta > 0$ (efficiency scalar).
* **Cross-Channel Synergy**: Dense MLP with ReLU activation that captures multi-channel interactions (e.g., top-of-funnel Meta awareness driving bottom-of-funnel Google search queries).
* **Entity Embeddings**: Project-level latent embeddings capturing distinct demand dynamics across Hyderabad micro-markets (Gachibowli, Bachupally, Patancheru, etc.).
* **Differentiable Optimizer**: Softmax logit reparameterization trained via Adam optimizer to maximize total predicted valid leads subject to the budget constraint $\sum \text{Budget}_c = B_{\text{total}}$.

---
*Maintained for Urbanrise Marketing Operations & Media Planning Automation.*
