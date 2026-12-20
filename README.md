<div align="center">

<img src="quality_one/public/images/qualityone-logo.svg" width="72" alt="QualityOne logo">

# QualityOne

**Manufacturing quality management on ERPNext**

AQL Sampling (ISO 2859-1) · Inspection Lots from Receipts, Job Cards, Production & Deliveries · Quality Holds · SPC & Capability · Nonconformances & MRB · 8D CAPA · FMEA · Supplier Quality & SCARs · Gauge Calibration & R&R

![Frappe](https://img.shields.io/badge/Frappe-v14%20%7C%20v15%20%7C%20v16-0089FF?logo=frappe&logoColor=white)
![ERPNext](https://img.shields.io/badge/ERPNext-required-2F9E44)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)

</div>

---

QualityOne is a quality management system for manufacturers who run ERPNext. Goods received on a Purchase Receipt, parts finished on a Job Card, batches produced by a Manufacture entry and goods about to leave on a Delivery Note each get an **inspection lot**. The lot takes its sampling plan from the item's inspection plan, following the ISO 2859-1 tables and switching rules. Until the lot is accepted, the stock sits on a **quality hold**, and ERPNext refuses to move it.

Inspectors enter readings on a shop-floor grid that marks every value against its limits and shows the verdict as they type. A rejected lot raises a **nonconformance**. Its dispositions (scrap, rework, return to supplier, sort, use as is) go through MRB approval and are carried out with real Stock Entries, Purchase Returns and reinspection lots. Readings also feed **SPC charts** with run rules and capability indices. Serious or repeating problems become **8D CAPAs**, and supplier problems become **SCARs**, which suppliers answer on a web page without logging in. Gauges are tracked through **calibration**: when one is found out of tolerance, QualityOne lists every lot that was measured with it.

## Table of contents

- [Features](#features)
- [How a lot flows](#how-a-lot-flows)
- [Modules and DocTypes](#modules-and-doctypes)
- [Installation](#installation)
- [Getting started](#getting-started)
- [Sampling: ISO 2859-1](#sampling-iso-2859-1)
- [Quality holds](#quality-holds)
- [SPC and capability](#spc-and-capability)
- [Nonconformances and MRB](#nonconformances-and-mrb)
- [CAPA (8D) and FMEA](#capa-8d-and-fmea)
- [Supplier quality](#supplier-quality)
- [Calibration and gauge R&R](#calibration-and-gauge-rr)
- [ERPNext integration](#erpnext-integration)
- [Roles and permissions](#roles-and-permissions)
- [Reports, pages and print formats](#reports-pages-and-print-formats)
- [Automation](#automation)
- [Demo data](#demo-data)
- [Running tests](#running-tests)
- [Project structure](#project-structure)
- [Technical highlights](#technical-highlights)
- [License](#license)

## Features

### Inspection
- **Inspection plans** for each item and stage: *Incoming*, *In-Process* (optionally for one operation), *Final* and *Outgoing*. A plan can be specific to one supplier.
- **Characteristics** are either *variables* (measured against a nominal value and limits, e.g. diameter 20.00 ± 0.03 mm) or *attributes* (pass or fail). Each one belongs to a defect class: *critical*, *major* or *minor*.
- **Sampling methods**:
  - AQL by ISO 2859-1 (levels S-1 to S-4, I, II and III, with the switching rules)
  - a fixed sample
  - a percentage of the lot
  - 100% inspection
  - a fixed number of units for single characteristics, such as five pieces for an SPC subgroup
- **Plan preview** with the code letter, the sample size and Ac/Re for each class under normal, tightened and reduced inspection. It also draws the OC curve and gives the AOQL, the 95% acceptance point and the LTPD.
- **Inspection lots** are created automatically from ERPNext documents, one per batch, or by hand. Each lot works out its plan from the lot size and the supplier's switching state.
- **Judging the lot**:
  - Defective units are counted per class within that class's sample, so a unit with two major defects counts once.
  - A lot can be rejected as soon as a class reaches its rejection number. Acceptance needs every reading.
  - Readings are refused from gauges that are overdue for calibration or have failed it.
- **Inspection Station**, a shop-floor page:
  - a grid of units against characteristics, filled from the keyboard (Enter moves down)
  - limits checked as each value is typed
  - a gauge chosen for each characteristic
  - a running verdict, then *Save and Decide*

### Quality holds
- **A hold for every lot**: a lot whose plan says *hold until accepted* puts its batch (or the item in that warehouse) on a hold. Accepting the lot releases it; rejecting it changes the reason to *Rejected Lot*.
- **Held stock cannot leave**: ERPNext refuses Stock Entries, Delivery Notes and stock-updating Sales Invoices that take held stock out of its warehouse. The stock entries and returns QualityOne makes for dispositions are the only exception.
- **Holds from other records**: manual holds, and holds raised by nonconformances, customer complaints and out-of-tolerance gauges.
- **Batch status**: Batches show their quality status (*Pending*, *Released*, *Rejected*, *On Hold*).

### SPC
- **Chart types**: X̄-R, X̄-S, individuals and moving range (I-MR) and p charts. They fill automatically from decided lots, or subgroups can be typed in.
- **Control limits** either follow a rolling baseline or are frozen. Subgroups with an assignable cause can be excluded.
- **Signals** for the eight Nelson run rules on the location chart, and points beyond the limits on the range, S or moving-range chart. A point outside the limits can raise an NCR automatically.
- **Capability**: Cp, Cpk, Pp, Ppk and the expected PPM outside the specification, classed as *Capable*, *Marginal* or *Not Capable*.

### Nonconformance
- **NCRs from many sources**: rejected lots, SPC signals, customer complaints, calibration failures, suppliers, audits or by hand. Each NCR has defect codes, containment and a hold on the stock.
- **MRB dispositions**:
  - *Use as is*
  - *Rework*: a transfer to the rework warehouse plus a reinspection lot
  - *Scrap*: a transfer to the scrap warehouse, or a Material Issue
  - *Return to supplier*: a Purchase Receipt return against the original receipt
  - *Sort and reinspect*: a 100% reinspection lot
- **MRB approval**: critical and major dispositions need a QMS Manager to approve them, and changing an approved plan needs approval again.
- **Cost of poor quality**: scrapped material at valuation rate, plus labour, other costs and the extra cost of each disposition.
- **Repeat detection**: the same item and defect within a window suggests a CAPA. Critical NCRs require one.
- **Customer complaints** with response due dates, an investigation (NCR plus a hold on the batch), an 8D CAPA, a draft credit note and an emailed response with the 8D report attached.

### CAPA and FMEA
- **8D CAPAs**:
  - D1 team, D2 problem described with 5W2H, D3 containment
  - D4 five whys and a 6M fishbone, with the root cause and why the problem was not detected
  - D5 and D6 actions, each assigned as a ToDo
  - D7 prevention, D8 effectiveness check
- **Stage worked out from the content**: the CAPA moves from *Containment* to *Root Cause*, *Action Plan*, *Implementation* and *Verification* as each part is filled in.
- **Closing rules**: a CAPA can only close when its actions are done and the effectiveness check says *Effective*. The effectiveness check is due a set number of days after the actions are done. Recurrences (new NCRs for the same item and defect since implementation) are counted.
- **Process and design FMEAs** with RPN, new RPN after actions and action priority (*High* for high severity or an RPN over the threshold). High-priority rows open a preventive CAPA.

### Supplier quality
- **Approved supplier list** for each supplier, or for each supplier and item:
  - statuses: *Approved*, *Conditional*, *Probation*, *Suspended* and *Disqualified*
  - suspended and disqualified suppliers are refused on Purchase Orders
  - items marked *Approved Supplier Required* need a valid approval
- **SCARs**:
  - The supplier gets a tokenised link and answers containment, root cause, corrective and preventive actions on a web page.
  - Answers are reviewed and accepted, or sent back with a new link for another round.
  - Response times are tracked.
- **Discontinuation (ISO 2859-1)**: five lots rejected on tightened inspection suspend the supplier for the item and raise a SCAR.
- **Monthly scorecards** with PPM, lot acceptance, NCRs, SCAR responsiveness, a weighted score and a grade from A to D.

### Calibration
- **Gauges** with intervals, custodians, check points and tolerance. Their status (*Calibrated*, *Due Soon*, *Overdue*, *Failed*) decides whether they may be used.
- **Calibrations**: as-found and as-left readings at each point, the error and the test uncertainty ratio (TUR), the result and the next due date.
- **Impact assessment**: when a gauge is out of tolerance as found, every decided lot measured with it since the last good calibration is listed. One click raises an NCR and puts the accepted batches on hold.
- **Gauge R&R** by the average-and-range method or by two-way ANOVA: EV, AV, GRR, PV, %GRR, % of tolerance and the number of distinct categories, with a verdict.

## How a lot flows

```
 Purchase Receipt ─┐                         ┌─ Accept ──► hold released, SPC subgroup, switching state
 Job Card ─────────┤                         │
 Manufacture SE ───┼─► Inspection Lot ──────►┤
 Delivery Note ────┘   (plan from the item,  └─ Reject ──► hold kept (Rejected Lot) ──► Nonconformance
 (draft)                ISO 2859-1 tables,                                                │
                        supplier's severity)                         MRB approval ◄───────┤
                              │                                                           ▼
                        quality hold on            Stock Entry (scrap / rework) · Purchase Return
                        the batch                   reinspection lot · use as is ──► close NCR, release hold
                                                                                          │
                                                       CAPA (8D) ◄── critical or repeat ──┤
                                                       SCAR to the supplier ◄─────────────┘
```

## Modules and DocTypes

33 DocTypes in 7 modules. All carry the **QMS** prefix, because ERPNext already has *Quality Inspection*, *Non Conformance* and *Quality Action*.

| Module | DocTypes |
|---|---|
| **QMS Setup** | QualityOne Settings, QMS Defect Code, QMS Inspection Characteristic, QMS Inspection Plan (+ Plan Characteristic) |
| **QMS Inspection** | QMS Inspection Lot (submittable, + Result, Reading), QMS Quality Hold, QMS Sampling State |
| **QMS SPC** | QMS SPC Chart, QMS SPC Subgroup, QMS SPC Signal |
| **QMS Nonconformance** | QMS Nonconformance (+ NCR Defect, NCR Disposition), QMS Customer Complaint |
| **QMS CAPA** | QMS CAPA (+ Team Member, Why, Cause, Action), QMS FMEA (+ FMEA Row) |
| **QMS Suppliers** | QMS Approved Supplier, QMS Supplier Corrective Action, QMS Supplier Scorecard |
| **QMS Calibration** | QMS Gauge, QMS Calibration (submittable, + Point, Impact), QMS Gauge Study (+ Reading) |

## Installation

QualityOne needs ERPNext. Use the branch that matches your bench:

| Branch | Frappe / ERPNext | Python |
|---|---|---|
| [`version-16`](https://github.com/usama425/QualityOne/tree/version-16) | v16 | 3.14 |
| [`version-15`](https://github.com/usama425/QualityOne/tree/version-15) | v15 | 3.10 or newer |
| [`version-14`](https://github.com/usama425/QualityOne/tree/version-14) | v14 | 3.10 or newer |

```bash
cd ~/frappe-bench
bench get-app erpnext --branch version-16     # if it is not installed yet
bench get-app https://github.com/usama425/QualityOne --branch version-16   # or version-15 / version-14

bench --site your-site.local install-app erpnext quality_one
bench --site your-site.local migrate
```

On install, QualityOne adds:
- **Roles**: QMS Manager, QMS Engineer, QMS Inspector and QMS Auditor, with read access to the ERPNext records quality work links to (items, batches, warehouses, suppliers, customers, receipts, deliveries, work orders and job cards).
- **Eleven defect codes** (dimension out of tolerance, burr, scratch, dent, corrosion, functional failure, wrong material, damaged packaging, label error, missing documents, contamination).
- **Six characteristics** (outer diameter, length, hardness, surface finish, thread fit, label and packaging).
- **Custom fields**:
  - *Quality Inspection* status on Purchase Receipt, Delivery Note and Stock Entry
  - *Quality Status* on Batch
  - *Approved Supplier Required* on Item
  - links from Stock Entries, Purchase Receipt returns and credit notes back to the NCR or complaint that made them

There are no Python or JavaScript dependencies beyond Frappe and ERPNext.

## Getting started

1. Open **QualityOne Settings** and pick the company. Set the *rejected*, *scrap* and *rework* warehouses if you want dispositions to move stock between warehouses.
2. Create an **inspection plan** for an item, for example *Incoming* with AQL level II, major 1.0 and minor 2.5. Then add its characteristics with their limits. The *Sampling Plan Preview* shows what a lot of 1,000 would look like.
3. Receive the item on a **Purchase Receipt**. When it is submitted, a lot appears for each batch, with the batch on hold.
4. Open the **Inspection Station**, pick the lot, choose the gauges and type the readings. Press *Save and Decide*.
5. Rejected? Open the **NCR**, add dispositions, approve them as a QMS Manager, then carry them out. Close the NCR when every unit has been dealt with.
6. Add an **SPC chart** for a measured characteristic (or press *Load Past Lots* on it) to see the process over time.

The **Quality Cockpit** page shows everything that needs attention on one screen.

## Sampling: ISO 2859-1

| Piece | Source |
|---|---|
| Sample size code letter | Table 1, lot size × inspection level (S-1 … S-4, I, II, III) |
| Normal inspection plans | Table 2-A, single sampling. The table is diagonal, so it is stored as one sequence of acceptance numbers plus the arrows ("use the first plan below / above"), and the arrows are followed to the plan, which may change the sample size |
| Tightened inspection | the normal plan one AQL step tighter |
| Reduced inspection | the sample size of the Table 2-C column (two code letters smaller) with that letter's normal acceptance number |
| Switching rules | clause 9: normal → tightened when 2 of 5 or fewer consecutive lots are rejected; tightened → normal after 5 consecutive acceptances; normal → reduced when the switching score reaches 30, production is steady and reduced inspection is allowed in settings; reduced → normal on a rejection; discontinued after 5 rejections on tightened |

Tightened and reduced plans are close approximations of Tables 2-B and 2-C, not copies of them. Where a contract requires the exact tables, use fixed-sample plans with the contractual numbers.

The details:
- **Critical defects** always have zero acceptance, on the largest sample of the lot.
- **Switching states** are kept for each plan, item and supplier.
- **Cancelling a lot** restores the switching state, if no later lot has been judged since.
- **Lot size** is counted in stock units, rounded up. A lot of 12.5 kg counts as 13.

The OC curve, the AOQ/AOQL and the producer and consumer points use the binomial distribution (`utils/sampling.py`).

## Quality holds

A hold names an item, and optionally a batch and a warehouse. A `validate` hook on **Stock Entry**, **Delivery Note** and **Sales Invoice** (when it updates stock) compares every outgoing row with the active holds. It reads the batch from the row or from its Serial and Batch Bundle (v15+). Matching rows are refused, with the hold and the reason. Purchase Receipt returns are never blocked, because sending stock back is how most holds end. Documents that QualityOne makes for a disposition carry the NCR and are allowed through.

Holds without a batch hold the whole item in that warehouse, so use batches for items you inspect on receipt.

## SPC and capability

| Chart | Points | Spread chart | Sigma within |
|---|---|---|---|
| X̄-R | first *n* readings of each lot (2 – 25) | range | R̄ / d₂ |
| X̄-S | first *n* readings of each lot | standard deviation | S̄ / c₄ |
| I-MR | lot mean | moving range | MR̄ / 1.128 |
| p | defective units ÷ units inspected | — (limits vary with *n*) | √(p̄(1 − p̄)/n) |

Control chart constants:
- **d₂ and d₃** come from the standard table for subgroups of 2 to 25. The tests check d₂ against numerical integration of the range distribution.
- **c₄** is computed exactly from the gamma function, and **A₂, A₃, B₃, B₄, D₃ and D₄** are derived from them.

Rules 1 to 8 (Nelson) can be switched on per chart; 1, 2, 3, 5 and 6 are on by default. Each new violation becomes a **QMS SPC Signal**, which you investigate and close with the assignable cause.

## Nonconformances and MRB

| Disposition | What happens |
|---|---|
| Use As Is | done; the stock is released when the NCR closes |
| Scrap | Stock Entry to the scrap warehouse (or a Material Issue when none is set) |
| Return to Supplier | Purchase Receipt return against the receipt row of the rejected lot; otherwise a transfer to the rejected warehouse |
| Rework | transfer to the rework warehouse and a reinspection lot; done when that lot is accepted |
| Sort and Reinspect | a 100% reinspection lot; done when it is accepted |

How the dispositions are carried out:
- **Stock documents** are drafts unless *Submit Disposition Stock Entries* is on. Submitting or cancelling them updates the disposition row.
- **Closing an NCR** needs:
  - MRB approval, where it applies
  - dispositions that cover the whole quantity and are all done
  - a CAPA, when one is required

  Closing releases the holds.

## CAPA (8D) and FMEA

A CAPA can be opened from an NCR, a complaint, a SCAR, an SPC signal, an FMEA or by hand. It carries the links back to them.
- **Actions** become ToDos for their owners, and the ToDos close when the action is done.
- **The effectiveness check** is due a set number of days after the last action is done (90 by default). Recurrences since then are counted from new NCRs for the same item and defect code.
- **The 8D report** prints every discipline, and is attached when a complaint response is emailed.

## Supplier quality

- **SCAR links**: the link sent to the supplier carries a random token. Only its HMAC (keyed with the site's encryption key) is stored, and each new round makes a new token. The page is public but rate-limited, and only accepts an answer while the SCAR is waiting for one.
- **Scorecard score**: 50% PPM (full marks at or under the PPM target, falling to zero at ten times the target), 30% lot acceptance and 20% SCAR responsiveness. Parts with no data drop out and the rest are reweighted.
- **Grades**: A from 90, B from 75, C from 60, otherwise D. The latest grade, score and PPM are copied onto the supplier's approved-supplier records.

## Calibration and gauge R&R

- **Check points**: each calibration point checks `|reading − reference| ≤ tolerance` as found and as left. When a point is not adjusted, its as-found value counts as as-left.
- **Results**: the as-left result decides the gauge's next due date. The as-found result decides whether lots were at risk.
- **Average and range method**: uses the AIAG MSA 4th edition constants (K₁, K₂, K₃). The results are standard deviations, and the % of tolerance uses 6 × GRR.
- **ANOVA method**: the classic crossed two-way model, with the interaction counted as reproducibility. The ANOVA table is shown on the study.
- **Verdict**: under 10% GRR is acceptable, 10–30% conditionally acceptable, above 30% not acceptable.

## ERPNext integration

| ERPNext document | QualityOne |
|---|---|
| Purchase Receipt (submit) | incoming lot per row and batch, hold on the batch; returns made by dispositions mark the row done |
| Job Card (submit) | in-process lot for the operation |
| Stock Entry *Manufacture* (submit) | final lot per finished batch, hold |
| Delivery Note (draft save) | outgoing lot per row, kept in step with the row; submit refused until accepted when the plan blocks delivery |
| Stock Entry / Delivery Note / Sales Invoice (validate) | held stock refused |
| Purchase Order (validate) | approved supplier list checked |
| Sales Invoice return | draft credit note from a complaint |
| Item, Batch, Supplier and the documents above | a *Quality* section with lots, holds and NCRs, and quality buttons |
| Delivery Note | *Certificates of Analysis* for the accepted lots |

Decided lots never block cancelling the document they came from.

## Roles and permissions

| Role | Can |
|---|---|
| QMS Manager | everything, including MRB approval, cancelling NCRs and CAPAs, credit notes, resuming discontinued suppliers, releasing holds of pending or rejected lots |
| QMS Engineer | plans, SPC, NCRs, CAPAs, FMEAs, SCARs, gauges and calibrations; closes NCRs and CAPAs |
| QMS Inspector | inspection lots (and deciding them), readings, holds, NCRs, calibrations, subgroups |
| QMS Auditor | reads everything |

## Reports, pages and print formats

**Pages**
- **Quality Cockpit**:
  - KPIs: lots to inspect, lot acceptance, holds, open and critical NCRs, cost of poor quality this month, CAPAs and overdue actions, complaints, overdue SCARs, gauges, SPC signals and charts that are not capable
  - weekly accepted and rejected lots
  - a defect Pareto
  - lists of what needs doing
- **Inspection Station**: the reading grid described above.

**Reports**
| Report | Shows |
|---|---|
| QMS Lot Acceptance | lots, acceptance %, units inspected and defectives by item, supplier, stage, inspector, month or single lots; filter by gauge used |
| QMS Process Capability | every chart with Cp, Cpk, Pp, Ppk, expected PPM and open signals |
| QMS Defect Pareto | defects by code, category, item or supplier with cumulative % and the vital few |
| QMS Cost of Poor Quality | material, labour, other and disposition costs by month, item, source, supplier or internal/external failure |
| QMS NCR Aging | open NCRs by age bucket and what each is waiting for |
| QMS CAPA Tracker | stage, 8D step, open and overdue actions, effectiveness and recurrences |
| QMS Supplier Quality | PPM, lot acceptance, NCRs, SCARs, score and grade for any period |
| QMS Calibration Schedule | gauges due within N days, overdue, failed or never calibrated |

**Print formats**
- QMS Certificate of Analysis
- QMS 8D Report
- QMS Nonconformance Report
- QMS Calibration Certificate

**Workspace**: six number cards, four charts, shortcuts and links to every list and report. On Frappe v16, a dock with one sidebar per module.

## Automation

A daily job:
- updates gauge status
- rebuilds this month's supplier scorecards (and last month's during its first five days)
- reminds people of overdue CAPA actions, due effectiveness checks, late complaint responses and unanswered SCARs
- on Mondays, emails each gauge custodian their gauges that are due

Reminders are bell notifications, sent at most once per document and subject each day. QualityOne Settings has a *Run Daily Checks Now* button.

## Demo data

*QualityOne Settings → Load Demo Data* creates two items, a supplier, a customer, three gauges, two plans and an SPC chart. It then plays ten weeks of incoming lots through the real code:
- a drifting batch is rejected, which switches the supplier to tightened inspection and back to normal
- the NCR gets an MRB-approved sort with a reinspection lot
- an 8D CAPA is opened, and the supplier answers a SCAR
- a customer complaint is investigated
- an FMEA, a gauge R&R study and an out-of-tolerance calibration list the lots measured with the gauge
- three months of scorecards are built

No stock is moved, so the demo works on any ERPNext site with a company.

## Running tests

```bash
# pure maths: sampling, SPC, R&R, scores (no database)
bench --site your-site.local run-tests --app quality_one --module quality_one.tests.test_calculations

# integration: lots, holds, NCRs, SPC, SCARs, calibration, CAPA (needs ERPNext)
bench --site your-site.local run-tests --app quality_one --module quality_one.tests.test_quality_one
```

The pure tests (56) check the ISO 2859-1 tables against published plans, the arrows, tightened and reduced plans and the switching rules. They also check binomial and hypergeometric OC values, the AOQL, the control chart constants (including d₂ by numerical integration), all eight run rules, capability indices, both gauge R&R methods, supplier scores, FMEA priorities, calibration status and CAPA stages.

## Project structure

```
quality_one/
├── api.py                  # desk actions, inspection station, cockpit, supplier page endpoint
├── hooks.py · install.py · tasks.py
├── utils/
│   ├── sampling.py         # ISO 2859-1 tables, OC curves, switching rules (pure)
│   ├── spc.py              # constants, limits, run rules, capability (pure)
│   ├── msa.py              # gauge R&R: average & range, ANOVA (pure)
│   ├── calculations.py     # conformity, scores, FMEA, calibration, CAPA stages (pure)
│   ├── plans.py · inspection.py · holds.py · spc_engine.py
│   ├── nonconformance.py · capa.py · suppliers.py · calibration.py
│   ├── erpnext.py          # custom fields, document events, dispositions
│   └── notify.py · reports.py · demo.py · settings.py · roles.py
├── qms_setup/ qms_inspection/ qms_spc/ qms_nonconformance/ qms_capa/ qms_suppliers/ qms_calibration/
├── www/scar.html           # supplier answers a SCAR
├── templates/emails/       # SCAR request, complaint response, calibration digest
└── tests/
```

## Technical highlights

- **Pure maths**: all of it lives in modules with no Frappe imports, so it is unit tested without a site.
- **ISO table as one sequence**: Table 2-A is stored as one diagonal sequence plus its arrows, and a lookup follows the arrows. There is no 26 × 16 copy of the table.
- **Per-class judging**: defective units are counted per class on that class's own sample, so a lot can be rejected early while acceptance still needs every reading.
- **Holds at the stock layer**: they are enforced by validate hooks on ERPNext's own stock documents. Batches are read from Serial and Batch Bundles on v15+ and from the batch field on v14.
- **Real ERPNext documents**: dispositions create Stock Entries and Purchase Returns, and documents that came from QualityOne are recognised by a link field.
- **SPC refresh**: an SPC chart refreshes its limits, signals and capability in its own `validate`, so the form always shows the current numbers.
- **Undoable lots**: switching states are snapshotted on each lot, so cancelling the latest lot undoes its effect.
- **Supplier tokens**: SCAR tokens are stored only as HMACs, rotate every round and are checked in constant time.

## Contributing

Bug reports, ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup, code style and how to run the tests, and use the [issue forms](https://github.com/usama425/QualityOne/issues/new/choose) to report a bug or request a feature.

Security problems should be reported privately as described in [SECURITY.md](SECURITY.md).

## License

MIT. See [license.txt](license.txt).
