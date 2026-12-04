# Questionnaire revisions (participant edition, Ed. 1.0 → Ed. 1.1 draft)

Source: `SCM Waste to Work Diagnostic Questionnaire (participant edition).pdf`. These are the agreed changes; SCM approves the final wording. The PDF is not edited here: the digital questionnaire (M18) is built from this file.

## 1. Rule for B2 wording

One question = one idea, answerable with Yes / Partly / No. The 72 questions stay 72 (one per indicator). Where an original question carried a second idea, the second idea moves to a place that already captures it (another Part, or the officer's evidence check in Part G), so nothing is lost.

## 2. Reworded B2 questions

| Code | Original | Revised | Second idea now captured in |
|---|---|---|---|
| D01-C | managers know how to manage workers, money and customers | Do the managers have the skills to run the business? | A6 skills |
| D01-E | set goals and check if you are reaching them | Do you check whether you are reaching your goals? | F3 goals |
| D01-I | regularly check how much you collected, sold and earned | Do you regularly check your numbers for the month? | Part C |
| D01-V | earn enough to pay the owners and still invest | Does the business make a profit after all costs? | C3 money in/out |
| D02-SA | clear agreement on who owns the business or who the members are | Is it written down who owns the business? | G1 registration documents |
| D02-G | business, tax and worker registrations up to date | Are all the registrations the business needs up to date? | D1 checklist (itemised) |
| D02-I | look out for problems that could stop work or cause losses | Do you look out for problems that could stop your work? | D02-V |
| D02-V | stop theft, fraud, fines or losses | Do your steps protect the business from losses? | A8 theft items |
| D03-SA | plan the money needed to run and grow | Do you plan how much money the business needs? | F3 |
| D03-G | write down and check all money in and out | Do you write down all money coming in and going out? | C4 cash check, G1 cash book |
| D03-V | keep going without always borrowing or getting grants | Can the business run on its own earnings? | D2 funding |
| D04-C | workers trained and certified where needed | Do workers have the training they need for their jobs? | A6 training, G1 certificates |
| D04-E | protective clothing and work safely every day | Do workers work safely every day? | A7 PPE list |
| D04-I | record attendance, injuries and days missed | Do you keep written records about your workers? | C5 injuries, G1 attendance register |
| D04-V | check output per worker, paid fairly and on time | Are workers paid fairly and on time? | C5 worker hours |
| D05-G | agreed work steps and cleaning routines followed | Are there agreed work steps that everyone follows? | E1 site checks |
| D05-I | record material coming in, sold, stored and thrown away | Do you keep records of material coming in and going out? | C2 stock |
| D06-E | regularly approach new customers or apply for opportunities | Do you regularly look for new customers? | A9 |
| D07-C | negotiate better prices and payment terms | Can you negotiate better prices? | Buyer table (days until paid) |
| D08-G | record suppliers and payments to waste pickers | Do you keep records of the waste pickers you buy from? | C3 payments |
| D08-I | how much, and what quality, comes from each source | Do you record how much comes from each source? | G1 stock records |
| D09-E | use your record system regularly without big problems | Do you use your record system regularly? | D09 Elanora table |
| D09-V | save time, reduce mistakes or improve the business | Does technology help the business? | none (one idea) |
| D10-SA | goals to keep waste out of landfill and keep the area clean | Do you have goals for keeping waste out of landfill? | D10-E |
| D10-G (critical) | hold the licences or registrations needed, and follow their conditions | Do you hold all the waste licences or registrations you need? | G1 environmental registration, E2 activity checks |
| D10-I | keep environmental records and send in required reports | Do you keep the environmental records you need? | C5 reports due / sent |
| D11-V | help create jobs or improve waste pickers' income | Does your business improve waste pickers' income? | C5 new paid jobs |
| D12-C | people, skills and resources needed to grow | Do you have what you need to grow? | F3 |
| D12-SA | plan to grow or handle new types of waste | Do you plan to grow the business? | F3 new materials |

All other B2 questions are left as they are: each asks one idea or one named concept.

Critical indicators (D02-G, D03-G, D04-G, D04-E, D07-G, D10-G, D10-E) keep their meaning; D02-G, D03-G, D04-E and D10-G were narrowed, and what was dropped is covered by officer verification (G1), so the critical-gap test is not weakened.

## 3. Part G3 (was "J3" in the request)

Remove the Excel reference. Replace the note text with:

> Award the highest fully evidenced anchor. Missing remains null; N/A requires rationale and approval. Record indicator ID, evidence reference, grade, score, rationale, target and reviewer in the diagnostic system.

The D03 question "How do you keep money records?" keeps its Excel tick box: it describes what the participant uses today, not what we use.

## 4. Single reference-number scheme

One format, generated by the system, never typed by the participant or officer:

`{TYPE}-{YY}-{SEQUENCE}-{CHECK}`

| Type | Meaning | Example |
|---|---|---|
| `P` | Participant (beneficiary) | `P-26-000123-4` |
| `E` | Enterprise | `E-26-000045-7` |
| `A` | Assessment | `E-26-000045-7-R1` (enterprise reference plus round number) |

- `YY` is the year the record was created; `SEQUENCE` is six digits, unique per type; `CHECK` is a Luhn check digit so typing mistakes are caught.
- The questionnaire shows one "Reference no." in the page footer (the assessment reference). The cover, consent page and A1 fields are filled in automatically from it.
- The round number (R1, R2 …) ties to the re-assessment points in the plan (6 and 12 months, then annually).

## 5. Gender, youth and disability fields (A1)

Funders in this sector usually report on women, youth and persons with disability, so these are added, configurable (can be hidden per programme) and always optional.

| Field | Options | Notes |
|---|---|---|
| Gender | Female · Male · Another description: ____ · Prefer not to say | Asked once, per participant. |
| Youth | Derived, not asked | Age band 18–24 or 25–35 counts as youth (35 or under). The current bands already allow this. |
| Disability | Do you have a long-term condition that makes some work harder? Yes · No · Prefer not to say; if Yes, tick any: seeing · hearing · walking · remembering · self-care · speaking | Optional. Follows the standard short question set. |

Privacy handling:
- Health and disability information is special personal information under POPIA, so it needs its own consent line, is hidden from everyone except SCM staff with permission, and funders only ever see counts and percentages of a cohort, never named individuals.
- At enterprise level the system computes "women-owned", "youth-owned" and "disability-inclusive" from the members' answers; nobody types these.
- Race and citizenship are not added. Add them only if a named funder requires them in writing.
