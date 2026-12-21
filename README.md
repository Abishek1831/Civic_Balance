# CIVIC-BALANCE · WardWise

GoodFellas' RE:IMAGINE 2026 project for HED8-THK-04 compares municipal project portfolios under a fixed budget.

## Browser prototype

Download `index.html` and open it in a browser. Change the budget or balanced ward floor and select Compare scenarios. The standalone page includes the five-project synthetic pilot. Its portfolio choices were checked against the Python solver across budgets 0–25 lakh and coverage floors 0–4. Public hosting is pending.

## Command-line demo

With Python 3.8 or later, run from the repository root:

```sh
python wardwise.py --budget 10 --min-wards 2
python -m unittest -v
```

The pilot includes five synthetic projects across four fictional wards. Costs are in whole lakh rupees. Support, need and environmental benefit are illustrative scores from 0 to 100.

Each policy maximizes the sum of selected project scores under the same budget. Popularity uses support alone. Need uses need alone. Balanced uses 30% support, 50% need and 20% environmental benefit, plus a configurable minimum count of distinct wards. These weights are pilot assumptions. Any ward can count toward the pilot floor. Infeasible coverage is reported explicitly. Ties prefer lower spending, then the first portfolio encountered in sample order.

At ₹10 lakh, popularity funds the Central park and footpath. Need and balanced both fund the East drainage project and South waste collection point. All three spend ₹10 lakh. These outcomes describe the sample data only.

## Architecture and next milestone

The browser planner mirrors a command-line reference solver that enumerates portfolios for small datasets. Its results provide test cases for the planned OR-Tools engine. The next milestone is a FastAPI endpoint for scenario comparison, followed by the Next.js planner dashboard, PostgreSQL-backed proposal review, and Tamil/English resident intake. Deployment and user validation are pending.
