"""Questionnaire content, edition 1.1 (docs/QUESTIONNAIRE_REVISIONS.md). Built from the participant edition
(Parts A-F; Part G is officer-only and never served). English first; `T` holds optional translations
keyed by language, falling back to English.

A question is {id, part, section, type, text, options?, unit?, special?, indicator?}.
Types: text number money kg choice multi scale date."""

VERSION = "1.1"
LANGUAGES = ["en", "zu", "xh", "st", "tn", "nso", "af"]  # English, isiZulu, isiXhosa, Sesotho, Setswana, Sepedi, Afrikaans

YN = [("yes", "Yes"), ("no", "No")]
YPN = [("yes", "Yes"), ("partly", "Partly / Sometimes"), ("no", "No"), ("dk", "Don't know"), ("na", "Doesn't apply")]
YSN = [("yes", "Yes"), ("sometimes", "Sometimes"), ("no", "No")]
SKILL = [("own", "On my own"), ("help", "With help"), ("not_yet", "Not yet")]
TRAIN = [("trained", "Trained"), ("certificate", "Certificate"), ("not_trained", "Not trained"), ("na", "Doesn't apply")]
HAVE = [("working", "Have — working"), ("broken", "Have — broken"), ("none", "Don't have")]
DOC = [("have", "Have it"), ("applied", "Applied"), ("none", "Don't have"), ("unsure", "Not sure")]
YNU = [("yes", "Yes"), ("no", "No"), ("unsure", "Not sure")]

QUESTIONS = []


def q(id_, part, section, type_, text, options=None, **kw):
    QUESTIONS.append({"id": id_, "part": part, "section": section, "type": type_, "text": text,
                      "options": options or [], **kw})


def group(prefix, part, section, items, options, type_="scale"):
    for k, text in items:
        q(f"{prefix}.{k}", part, section, type_, text, options)


# ----------------------------------------------------------------------------- Part A: each person
q("A1.name", "A", "A1 Personal information", "text", "Full name and surname", personal=True, required=True)
q("A1.phone", "A", "A1 Personal information", "text", "Cellphone number", personal=True, optional=True)
q("A1.area", "A", "A1 Personal information", "text", "Township / suburb / area", personal=True, optional=True)
q("A1.municipality", "A", "A1 Personal information", "text", "Municipality", optional=True)
q("A1.business", "A", "A1 Personal information", "text", "Cooperative or business name", optional=True)
q("A1.age_band", "A", "A1 Personal information", "choice", "How old are you?",
  [("18-24", "18–24"), ("25-35", "25–35"), ("36-45", "36–45"), ("46-59", "46–59"), ("60+", "60+"), ("pns", "Prefer not to say")])
q("A1.language", "A", "A1 Personal information", "choice", "Which language do you prefer?",
  [("en", "English"), ("zu", "isiZulu"), ("xh", "isiXhosa"), ("st", "Sesotho"), ("tn", "Setswana"), ("nso", "Sepedi"),
   ("af", "Afrikaans"), ("other", "Other")])
q("A1.gender", "A", "A1 Personal information", "choice", "What is your gender? (optional)",
  [("female", "Female"), ("male", "Male"), ("other", "Another description"), ("pns", "Prefer not to say")], optional=True)
q("A1.disability", "A", "A1 Personal information", "choice",
  "Do you have a long-term condition that makes some work harder? (optional)",
  [("yes", "Yes"), ("no", "No"), ("pns", "Prefer not to say")], optional=True, special=True)
q("A1.disability_types", "A", "A1 Personal information", "multi", "If yes, tick any that apply",
  [("seeing", "Seeing"), ("hearing", "Hearing"), ("walking", "Walking"), ("remembering", "Remembering"),
   ("self_care", "Self-care"), ("speaking", "Speaking")], optional=True, special=True)
q("A2.school", "A", "A2 School, money and home", "choice", "What is the highest school level you finished?",
  [("none", "None"), ("primary", "Primary"), ("g8_11", "Grade 8–11"), ("matric", "Matric"), ("college", "College / university")])
group("A2.rwn", "A", "A2 School, money and home",
      [("read", "Can you read a simple notice?"), ("write", "Can you write down what you earn each day?"),
       ("sums", "Can you do simple money sums?")], SKILL)
q("A2.dependants", "A", "A2 School, money and home", "number", "How many people depend on your income?", unit="people")
q("A2.waste_main", "A", "A2 School, money and home", "choice", "Is waste your main way of earning money?", YN)
q("A2.other_income", "A", "A2 School, money and home", "multi", "Where else does money come from?",
  [("job", "A job"), ("grant", "Grant"), ("business", "Own business"), ("family", "Family"), ("nothing", "Nothing else"),
   ("pns", "Prefer not to say")])
q("A2.bank", "A", "A2 School, money and home", "choice", "Do you have your own bank account?", YN)
q("A2.phone_type", "A", "A2 School, money and home", "choice", "What kind of phone do you have?",
  [("smart", "Smartphone"), ("basic", "Basic phone"), ("none", "No phone")])
q("A2.whatsapp", "A", "A2 School, money and home", "choice", "Can you use WhatsApp?",
  [("yes", "Yes"), ("help", "With help"), ("no", "No")])
q("A2.data", "A", "A2 School, money and home", "choice", "Do you usually have data on your phone?", YSN)
q("A3.years", "A", "A3 Your work with waste", "choice", "How long have you worked with waste?",
  [("not_started", "Not started"), ("lt1", "Less than 1 year"), ("1_3", "1–3 years"), ("4_5", "4–5 years"), ("gt5", "More than 5 years")])
q("A3.how", "A", "A3 Your work with waste", "multi", "How do you work?",
  [("alone", "Alone"), ("informal", "Informal group"), ("coop", "Cooperative"), ("employee", "Employee"), ("owner", "Owner")])
q("A3.work", "A", "A3 Your work with waste", "multi", "What work do you do?",
  [("collect", "Collect / pick"), ("trolley", "Pull a trolley"), ("sort", "Sort"), ("weigh", "Weigh"), ("bale", "Bale"),
   ("drive", "Drive a vehicle"), ("buy_sell", "Buy / sell"), ("supervise", "Supervise"), ("process", "Process")])
q("A3.days", "A", "A3 Your work with waste", "number", "Days a week you work", unit="days")
q("A3.hours", "A", "A3 Your work with waste", "number", "Hours a day you work", unit="hours")
q("A3.move", "A", "A3 Your work with waste", "multi", "How do you move the waste you collect?",
  [("trolley", "Pull trolley"), ("bags", "Carry bags"), ("wheelbarrow", "Wheelbarrow"), ("bakkie", "Bakkie / truck"), ("other", "Other")])
q("A3.trolley_own", "A", "A3 Your work with waste", "choice", "Is the trolley you use…",
  [("own", "My own"), ("hired", "Hired / rented"), ("borrowed", "Borrowed"), ("buyer", "From the buyer"), ("none", "No trolley")])
q("A3.trolley_kg", "A", "A3 Your work with waste", "kg", "How many kg can you pull in one full trolley load?", unit="kg")
q("A3.trolley_loads", "A", "A3 Your work with waste", "number", "Loads a day", unit="loads")
q("A3.sawprs", "A", "A3 Your work with waste", "choice", "Are you registered on the SA Waste Picker Registration System?",
  [("yes", "Yes"), ("no", "No"), ("never_heard", "Never heard of it")])
q("A3.association", "A", "A3 Your work with waste", "choice", "Are you a member of a waste picker association?", YN)
q("A3.where", "A", "A3 Your work with waste", "multi", "Where do you work?",
  [("streets", "Streets"), ("landfill", "Landfill"), ("garden", "Garden site"), ("buyback", "Buy-back centre"),
   ("recycling", "Recycling facility"), ("other", "Other")])
MATERIALS = [("cardboard", "Cardboard"), ("paper", "Paper"), ("pet", "Plastic bottles (PET)"), ("hdpe", "Hard plastic (HDPE)"),
             ("film", "Plastic bags / film"), ("glass", "Glass"), ("cans", "Cans (aluminium)"), ("scrap", "Scrap metal"),
             ("ewaste", "Electronic waste"), ("tyres", "Tyres"), ("garden", "Garden waste"), ("rubble", "Builders' rubble"),
             ("other", "Other")]
q("A4.materials", "A", "A4 What do you collect?", "multi", "Tick every material you collect.", MATERIALS)
for k, t in [("weekly", "Usual money from waste in a week (before costs)"), ("month", "Money from waste last month"),
             ("costs", "Transport and other work costs in a week"), ("stipend", "Programme stipend each month, if any")]:
    q(f"A5.{k}", "A", "A5 Your money and how much you collect", "money", t, unit="R")
q("A5.kg_week", "A", "A5 Your money and how much you collect", "kg", "Usual amount collected in a week", unit="kg")
q("A5.regular", "A", "A5 Your money and how much you collect", "choice", "Is your waste income regular?", YSN)
q("A5.know_prices", "A", "A5 Your money and how much you collect", "choice", "Do you know what buyers pay per kg?",
  [("yes", "Yes"), ("some", "For some materials"), ("no", "No")])
q("A5.slips", "A", "A5 Your money and how much you collect", "choice", "Do you keep your sales slips?",
  [("always", "Always"), ("sometimes", "Sometimes"), ("never", "Never")])
q("A5.paid", "A", "A5 Your money and how much you collect", "choice", "How are you paid?",
  [("cash", "Cash"), ("bank", "Bank transfer"), ("both", "Both")])
q("A5.band", "A", "A5 Your money and how much you collect", "choice", "Monthly waste income band (only if the exact amount is not known; no stipends)",
  [("none", "No income"), ("1-500", "R1–R500"), ("501-1000", "R501–R1 000"), ("1001-1500", "R1 001–R1 500"),
   ("1501-2500", "R1 501–R2 500"), ("2501-3500", "R2 501–R3 500"), ("3501-5000", "R3 501–R5 000"),
   ("5001-10000", "R5 001–R10 000"), ("10000+", "Above R10 000"), ("dk", "Don't know / prefer not to say")], optional=True)
group("A6.skill", "A", "A6 What can you do?", [
    ("recycle", "Know which materials can be recycled"), ("plastics", "Separate the plastics"), ("sort", "Sort waste correctly"),
    ("danger", "Spot dangerous waste"), ("scale", "Use a scale"), ("worth", "Work out what a load is worth"),
    ("money", "Write down money received"), ("collected", "Write down what you collected"),
    ("ppe", "Wear protective clothing"), ("safety", "Follow safety rules"), ("bargain", "Bargain for a better price"),
    ("customers", "Find new customers"), ("team", "Work in a team"), ("business", "Run a small business"),
    ("budget", "Make a budget"), ("smartphone", "Use a smartphone for work"), ("elanora", "Use Elanora")], SKILL)
group("A6.training", "A", "A6 What can you do?", [
    ("baler", "Baler operation"), ("forklift", "Forklift operation"), ("truck", "Truck driving"),
    ("first_aid", "First aid"), ("fire", "Fire safety"), ("site", "Site supervision")], TRAIN)
group("A7.kit", "A", "A7 Your tools and protective clothing", [
    ("gloves", "Gloves"), ("boots", "Safety boots"), ("overalls", "Overalls"), ("vest", "Reflective vest"), ("mask", "Mask"),
    ("trolley", "Pull trolley"), ("wheels", "Trolley wheels / tyres"), ("bags", "Collection bags"), ("tools", "Picking tools"),
    ("wheelbarrow", "Wheelbarrow"), ("glasses", "Safety glasses"), ("raincoat", "Raincoat"), ("storage", "Storage space")], HAVE)
group("A8.safety", "A", "A8 Where you work: safety and conditions", [
    ("water", "Clean drinking water"), ("toilet", "A toilet"), ("wash", "A place to wash hands"),
    ("safe_store", "A safe place to keep materials"), ("wear_ppe", "You wear protective clothing"),
    ("vehicles", "You work near moving vehicles"), ("needles", "You find needles, broken glass or medical waste"),
    ("injured", "Injured at work in the past 12 months"), ("stolen", "Things stolen from you"),
    ("harassed", "Harassed or threatened")], YSN)
q("A8.injury_days", "A", "A8 Where you work: safety and conditions", "number",
  "In the last 12 months, how many days could you not work because of an injury?", unit="days")
q("A9.own_business", "A", "A9 Your business ideas", "choice", "Would you like to own a waste business?",
  [("yes", "Yes"), ("not_sure", "Not sure"), ("no", "No")])
for k, t in [("started", "Have you ever started a business?"), ("new_customer", "Have you ever gone to a new customer yourself?"),
             ("managed", "Have you ever managed other workers?"), ("training", "Would you go to business training?")]:
    q(f"A9.{k}", "A", "A9 Your business ideas", "choice", t, YN)
q("A9.compare", "A", "A9 Your business ideas", "choice", "Do you compare prices between buyers?",
  [("always", "Always"), ("sometimes", "Sometimes"), ("never", "Never")])
q("A9.save", "A", "A9 Your business ideas", "choice", "Do you save money for tools or to grow?",
  [("regularly", "Regularly"), ("sometimes", "Sometimes"), ("never", "Never")])
q("A9.prefer", "A", "A9 Your business ideas", "choice", "Do you prefer to work alone or in a group?",
  [("alone", "Alone"), ("group", "In a group"), ("either", "Either")])
for k, t in [("r1000", "If you had R1 000, what would you do to improve your work?"),
             ("two_buyers", "How would you choose between two buyers?"), ("trolley_broke", "What would you do if your trolley broke?"),
             ("earn_more", "What have you done to earn more?")]:
    q(f"A9.{k}", "A", "A9 Your business ideas", "text", t, long=True, optional=True)
q("A10.help", "A", "A10 What help would make the biggest difference?", "multi", "Tick everything that would help you.", [
    ("sorting", "Sorting & knowing materials"), ("health", "Health & safety"), ("reading", "Reading & writing"),
    ("maths", "Basic maths"), ("money", "Managing money"), ("start", "Starting a business"), ("selling", "Selling & bargaining"),
    ("leadership", "Leadership & teamwork"), ("phone", "Phone & computer skills"), ("elanora", "Elanora training"),
    ("driver", "Driver training"), ("machine", "Machine training"), ("ppe", "Protective clothing"), ("trolley", "Tools & trolley"),
    ("transport", "Transport"), ("buyers", "Access to buyers"), ("safe_place", "A safe place to work"),
    ("register", "Help registering a business")])

# ----------------------------------------------------------------------------- Part B: once per business
B1 = [("enterprise", "Name of the enterprise", "text"), ("entrepreneur", "Name of the entrepreneur", "text"),
      ("municipality", "Municipality where the business operates", "text"), ("district", "Municipal district", "text"),
      ("year_started", "Year started", "number"), ("registration", "Registration number", "text"),
      ("site_address", "Site location / street address", "text"), ("sites", "Number of sites", "number"),
      ("owners", "Owners / members", "number"), ("paid_perm", "Permanent paid workers", "number"),
      ("paid_part", "Part-time paid workers", "number"), ("unpaid", "Unpaid members / volunteers", "number"),
      ("hours_week", "Average hours worked a week", "number"), ("suppliers", "Independent waste pickers who supply you", "number"),
      ("sales_year", "Sales in last full financial year", "money")]
for k, t, ty in B1:
    q(f"B1.{k}", "B", "B1 Business profile", ty, t, unit="R" if ty == "money" else "")
q("B1.type", "B", "B1 Business profile", "choice", "What type of business is it?",
  [("sole", "Sole trader"), ("informal", "Informal group"), ("coop", "Cooperative"), ("company", "Company"),
   ("community", "Community organisation"), ("other", "Other")])
q("B1.activities", "B", "B1 Business profile", "multi", "What does the business do?",
  [("S1", "S1 Collection / transport"), ("S2", "S2 Buy-back / drop-off"), ("S3", "S3 Sorting / baling"), ("S4", "S4 Processing"),
   ("S5", "S5 Organics / compost"), ("S6", "S6 Rubble"), ("S7", "S7 E-waste"), ("S8", "S8 Tyres"), ("S9", "S9 Hazardous waste")])
q("B1.main", "B", "B1 Business profile", "text", "Main activity")
q("B1.other", "B", "B1 Business profile", "text", "Other activities", optional=True)

B2 = {  # domain -> (name, six questions in dimension order SA, G, C, E, I, V); revised wording (section 2 of the revisions note)
    "D01": ("Business direction and planning", [
        "Do you know which materials or services make the most money?", "Does everyone know who makes the decisions?",
        "Do the managers have the skills to run the business?", "Do you check whether you are reaching your goals?",
        "Do you regularly check your numbers for the month?", "Does the business make a profit after all costs?"]),
    "D02": ("Registration and management", [
        "Is it written down who owns the business?", "Are all the registrations the business needs up to date?",
        "Does someone understand the rules the business must follow?", "Do you keep track of agreements and promises made?",
        "Do you look out for problems that could stop your work?", "Do your steps protect the business from losses?"]),
    "D03": ("Money and funding", [
        "Do you plan how much money the business needs?", "Do you write down all money coming in and going out?",
        "Is there someone who can keep accurate money records?", "Is there enough money to pay bills on time?",
        "Do you know the profit after costs for each material?", "Can the business run on its own earnings?"]),
    "D04": ("Workers, skills and safety", [
        "Do you know how many workers you need and what each one should do?",
        "Do you follow the employment and safety rules that apply?", "Do workers have the training they need for their jobs?",
        "Do workers work safely every day?", "Do you keep written records about your workers?",
        "Are workers paid fairly and on time?"]),
    "D05": ("Daily operations and equipment", [
        "Is the work area laid out for receiving, sorting, storage and sales?", "Are there agreed work steps that everyone follows?",
        "Are there enough working tools, scales and equipment?", "Do you usually handle the amount of material you planned?",
        "Do you keep records of material coming in and going out?", "Do you know your cost per kg or tonne handled?"]),
    "D06": ("Finding customers and markets", [
        "Do you know who is likely to buy from you?", "Do you check whether new buyers are reliable?",
        "Is someone responsible for finding customers?", "Do you regularly look for new customers?",
        "Do you compare the prices different buyers offer?", "Do you earn from more than one customer or source?"]),
    "D07": ("Selling and buyer agreements", [
        "Do you have regular buyers or sales agreements?", "Do you check that prices, grades and weights are fair?",
        "Can you negotiate better prices?", "Do buyers accept your materials without rejecting or downgrading them?",
        "Can you estimate what you will sell in the coming months?", "Do you know the profit on what you sell?"]),
    "D08": ("Where waste comes from and transport", [
        "Do you have regular sources of recyclable waste?", "Do you keep records of the waste pickers you buy from?",
        "Do you have reliable transport or collection equipment?", "Do you collect on time without missing collections?",
        "Do you record how much comes from each source?", "Do you know your cost per kg or tonne collected?"]),
    "D09": ("Technology and record keeping", [
        "Do you plan to make better use of phones or systems?", "Do you keep people's personal information safe?",
        "Can your people use the phones or systems they need?", "Do you use your record system regularly?",
        "Are your records accurate enough for reports?", "Does technology help the business?"]),
    "D10": ("Environment and waste rules", [
        "Do you have goals for keeping waste out of landfill?", "Do you hold all the waste licences or registrations you need?",
        "Do you have suitable floors, storage, drainage and fire protection?",
        "Do you prevent fires, pollution, smells, pests and blowing litter?", "Do you keep the environmental records you need?",
        "Do you know how much waste you keep out of landfill?"]),
    "D11": ("Partnerships and community", [
        "Do you know how the municipality, recycling organisations and community can help?",
        "Are there clear agreements with organisations that support you?", "Does someone manage your partner relationships?",
        "Do you deliver on promises made to partners?", "Do you keep records of partners and waste pickers?",
        "Does your business improve waste pickers' income?"]),
    "D12": ("Growth and new opportunities", [
        "Do you plan to grow the business?", "Before buying expensive equipment, do you check that it will make money?",
        "Do you have what you need to grow?", "Have you successfully started selling new materials or services?",
        "Do you look into opportunities properly before spending money?", "Do you earn extra income from new products or services?"]),
}
DIMS = ["SA", "G", "C", "E", "I", "V"]
DOMAIN_GOAL = {"D01": ("Your main goal for the next 12 months", "What is stopping you?")}
for dom, (name, texts) in B2.items():
    for dim, text in zip(DIMS, texts):
        q(f"B2.{dom}-{dim}", "B", f"B2 {dom[1:]} {name}", "scale", text, YPN, indicator=f"{dom}-{dim}",
          rapid=dim in ("G", "E"))
q("B2.D01.goal", "B", "B2 01 Business direction and planning", "text", "Your main goal for the next 12 months", optional=True)
q("B2.D01.blocker", "B", "B2 01 Business direction and planning", "text", "What is stopping you?", optional=True)
q("B2.D03.bank", "B", "B2 03 Money and funding", "choice", "Separate business bank account?", YN)
q("B2.D03.mix", "B", "B2 03 Money and funding", "choice", "Do you mix personal and business money?", YSN)
q("B2.D03.records", "B", "B2 03 Money and funding", "multi", "How do you keep money records?",
  [("notebook", "Notebook"), ("receipts", "Receipts"), ("excel", "Excel"), ("elanora", "Elanora"),
   ("accounting", "Accounting system"), ("none", "None")])
q("B2.D03.cash_check", "B", "B2 03 Money and funding", "choice", "How often do you check cash against receipts?",
  [("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly"), ("never", "Never")])
q("B2.D03.owed_to_you", "B", "B2 03 Money and funding", "money", "Customers owe you", unit="R", optional=True)
q("B2.D03.you_owe", "B", "B2 03 Money and funding", "money", "You owe others", unit="R", optional=True)
q("B2.D03.funding_before", "B", "B2 03 Money and funding", "multi", "Funding received before",
  [("grant", "Grant"), ("loan", "Loan"), ("donation", "Donation"), ("none", "None")])
q("B2.D06.sell_to", "B", "B2 06 Finding customers and markets", "multi", "Who do you sell to?",
  [("buyback", "Buy-back centres"), ("recyclers", "Large recyclers"), ("scrap", "Scrap dealers"), ("manufacturers", "Manufacturers"),
   ("coops", "Other co-ops"), ("other", "Other buyers"), ("none", "No buyers")])
group("B2.D09.elanora", "B", "B2 09 Technology and record keeping", [
    ("registered", "Registered on Elanora"), ("login", "Can log in"), ("collected", "Record material collected"),
    ("sold", "Record material sold"), ("attendance", "Record attendance"), ("reports", "View reports")],
    [("yes", "Yes"), ("no", "No"), ("help", "Need help")])
q("B2.D08.transport", "B", "B2 08 Where waste comes from and transport", "multi", "What transport do you use?",
  [("trolley", "Pull trolley"), ("bags", "Carry bags"), ("own", "Own vehicle"), ("hired", "Hired vehicle"),
   ("municipal", "Municipal vehicle"), ("buyer", "Buyer collects"), ("none", "Nothing reliable")])
EQUIP = ["Trolleys", "Wheelbarrows", "Scales", "Sorting tables", "Storage cages", "Balers", "Forklifts", "Bakkies", "Trucks", "Shredders"]
for e in EQUIP:
    for f, t in (("have", "How many?"), ("work", "How many work?"), ("need", "How many needed?")):
        q(f"B2.D05.equip.{e.lower().replace(' ', '_')}.{f}", "B", "B2 05 Daily operations and equipment", "number",
          f"{e}: {t}", optional=True)

# ----------------------------------------------------------------------------- Part C: numbers for one month
q("C.month", "C", "C Reporting month", "date", "Reporting month (first day)")
C_MATERIALS = [("cardboard", "Cardboard"), ("paper", "Paper"), ("pet", "PET bottles"), ("hdpe", "HDPE hard plastic"),
               ("film", "Plastic film"), ("other_plastic", "Other plastics"), ("glass", "Glass"), ("cans", "Aluminium cans"),
               ("metal", "Steel / other metals"), ("ewaste", "E-waste"), ("tyres", "Tyres"), ("organics", "Organics"),
               ("rubble", "Rubble"), ("other", "Other")]
for k, t in C_MATERIALS:
    for f, ft, ty in (("received", "kg received", "kg"), ("sold", "kg sold", "kg"), ("sales", "Sales (R)", "money")):
        q(f"C1.{k}.{f}", "C", "C1 Material collected and sold this month", ty, f"{t}: {ft}", optional=True, estimate=True)
for k, t in [("opening", "Opening stock"), ("received", "Received"), ("prepared", "Prepared for sale"), ("sold", "Sold / dispatched"),
             ("rejected", "Rejected / downgraded"), ("returned", "Returned by buyers"), ("residue", "Residue to landfill"),
             ("other_out", "Other material leaving"), ("closing", "Closing stock")]:
    q(f"C2.{k}", "C", "C2 Material movement and stock (kg)", "kg", t, unit="kg", optional=True, estimate=True)
for k, t in [("sales", "Material sales"), ("collection", "Collection service income"), ("pro", "PRO service fees"),
             ("trading", "Other trading income"), ("grants", "Grants and donations")]:
    q(f"C3.in.{k}", "C", "C3 Money in and money out this month", "money", t, unit="R", optional=True, estimate=True)
for k, t in [("pickers", "Payments to waste pickers / suppliers"), ("wages", "Wages"), ("drawings", "Member drawings"),
             ("transport", "Transport and fuel"), ("rent", "Site rent"), ("utilities", "Water and electricity"),
             ("repairs", "Repairs and maintenance"), ("ppe", "PPE and tools"), ("disposal", "Disposal costs"),
             ("admin", "Admin and phone"), ("other", "Other expenses")]:
    q(f"C3.out.{k}", "C", "C3 Money in and money out this month", "money", t, unit="R", optional=True, estimate=True)
for k, t in [("cash", "Closing cash"), ("bank", "Closing bank balance"), ("credit_sales", "Sales on credit"),
             ("owed_in", "Customers still owe (closing)"), ("owed_out", "You still owe suppliers (closing)"),
             ("credit_purchases", "Purchases on credit"), ("stock_value", "Closing stock value"),
             ("avg_stock_value", "Average stock value"), ("paid_total", "Total paid to suppliers / waste pickers"),
             ("paid_electronic", "Paid electronically"), ("paid_cash", "Paid in cash"), ("cash_missing", "Cash missing — unexplained")]:
    q(f"C4.{k}", "C", "C4 Cash and payments", "money", t, unit="R", optional=True, estimate=True)
for k, t, ty in [("days", "Days operated", "number"), ("hours", "Total worker hours", "number"),
                 ("coll_planned", "Collections planned", "number"), ("coll_done", "Collections completed", "number"),
                 ("coll_missed", "Collections missed", "number"), ("injuries", "Injuries", "number"),
                 ("injuries_lost", "Injuries needing time off", "number"), ("equip_sched", "Equipment hours scheduled", "number"),
                 ("equip_avail", "Equipment hours available", "number"), ("new_jobs", "New paid jobs", "number"),
                 ("pickers_paid", "Registered waste pickers paid", "number"), ("pickers_total", "Total paid to registered waste pickers", "money"),
                 ("reports_due", "Waste reports due", "number"), ("reports_ontime", "Waste reports sent on time", "number")]:
    q(f"C5.{k}", "C", "C5 Work, safety and people", ty, t, optional=True, estimate=True, unit="R" if ty == "money" else "")

# ----------------------------------------------------------------------------- Part D: papers and funding
DOCS = ["CIPC registration", "CIPC annual returns", "SARS tax compliance", "Business bank confirmation", "CSD registration",
        "B-BBEE affidavit / certificate", "UIF registration", "Compensation Fund registration", "Letter of good standing",
        "Waste licence", "Waste facility registration", "SAWIS registration", "Municipal site permission",
        "Lease / permission to occupy", "Land use / zoning", "Scale calibration", "Worker contracts", "Vehicle and driver documents"]
for i, name in enumerate(DOCS):
    q(f"D1.{i + 1:02d}", "D", "D1 Document checklist", "scale", name, DOC)
q("D2.need", "D", "D2 Funding needs", "choice", "Does the business need funding?", YNU)
q("D2.amount", "D", "D2 Funding needs", "money", "Amount needed", unit="R", optional=True)
group("D2.ready", "D", "D2 Funding needs", [
    ("quotes", "Quotations obtained?"), ("maintenance", "Can you afford maintenance?"), ("storage", "Safe place to store equipment?"),
    ("operators", "Trained operators?"), ("increase", "Will equipment increase collection or sales?")], YNU)
q("D2.jobs", "D", "D2 Funding needs", "number", "How many extra jobs could this create?", unit="jobs", optional=True)
q("D2.purpose", "D", "D2 Funding needs", "multi", "What is the funding for?", [
    ("ppe", "PPE"), ("tools", "Collection tools"), ("vehicles", "Vehicles / transport"), ("sorting", "Sorting equipment"),
    ("balers", "Balers"), ("machinery", "Recycling machinery"), ("capital", "Working capital"), ("site", "Site infrastructure"),
    ("training", "Training"), ("technology", "Technology"), ("registration", "Registration / compliance"), ("other", "Other")])

# ----------------------------------------------------------------------------- Part E: your site
group("E1.site", "E", "E1 Site infrastructure", [
    ("permanent", "Permanent site"), ("permission", "Permission to use site"), ("space", "Enough space"), ("fenced", "Fenced"),
    ("security", "Security"), ("electricity", "Electricity"), ("water", "Clean water"), ("toilets", "Working toilets"),
    ("shelter", "Shelter / roof"), ("storage", "Suitable storage"), ("truck", "Truck access"),
    ("extinguishers", "Working fire extinguishers"), ("first_aid", "First aid kit"),
    ("hazard_area", "Safe area for dangerous materials"), ("drainage", "Proper drainage")], YNU)
q("E1.area", "E", "E1 Site infrastructure", "number", "Estimated working area", unit="m²", optional=True)
q("E1.owner", "E", "E1 Site infrastructure", "choice", "Who owns the site?",
  [("municipality", "Municipality"), ("private", "Private owner"), ("business", "The business"), ("shared", "Shared"),
   ("other", "Other"), ("dk", "Don't know")])
for k, t in [("collection", "Collection / transport: roadworthy vehicles, driver permits, secured loads, planned routes?"),
             ("buyback", "Buy-back: weights visible, prices displayed, scales checked, payments recorded?"),
             ("sorting", "Sorting / baling: machine guards, trained operators, safe stacks, emergency stops?"),
             ("processing", "Processing: quality checks, water and energy use, wastewater, breakdowns?"),
             ("composting", "Composting: smells, pests, leaking liquids, compost quality?"),
             ("rubble", "Rubble: dust, noise, crusher safety, aggregate quality?"),
             ("ewaste", "E-waste: batteries, lamps, hazardous parts, data destruction, downstream recipients?"),
             ("tyres", "Tyres: safe storage, fire controls, buyers or scheme arrangements?"),
             ("hazardous", "Hazardous waste: licences, transport, manifests and disposal certificates?")]:
    q(f"E2.{k}", "E", "E2 Checks for each activity", "text", t, long=True, optional=True)

# ----------------------------------------------------------------------------- Part F: challenges and dreams
q("F1.challenges", "F", "F1 What makes your work hard?", "multi", "Tick every challenge you face.", [
    ("waste", "Not enough recyclable waste"), ("site", "No permanent site"), ("transport", "No transport"),
    ("transport_cost", "Transport too expensive"), ("buyers", "Not enough buyers"), ("prices", "Low prices"),
    ("late_pay", "Buyers pay late"), ("money", "No money to buy materials"), ("tools", "No tools"),
    ("equipment", "Broken equipment"), ("ppe", "No PPE"), ("business_skills", "Business skills"),
    ("technical_skills", "Technical skills"), ("coop", "Problems in the co-op"), ("theft", "Theft and security"),
    ("municipal", "No municipal support"), ("funding", "No funding"), ("registration", "Registration problems"),
    ("technology", "Technology difficulties"), ("competition", "Competition for materials")])
for n in (1, 2, 3):
    q(f"F2.{n}.problem", "F", "F2 Your top three priorities", "text", f"Priority {n}: the problem", optional=n > 1)
    q(f"F2.{n}.help", "F", "F2 Your top three priorities", "text", f"Priority {n}: help needed", optional=n > 1)
q("F3.kg", "F", "F3 Where do you want to be in 12 months?", "kg", "Material you want to collect each month", unit="kg", optional=True)
q("F3.income", "F", "F3 Where do you want to be in 12 months?", "money", "Income you want each month", unit="R", optional=True)
q("F3.workers", "F", "F3 Where do you want to be in 12 months?", "number", "How many more workers you want", optional=True)
q("F3.materials", "F", "F3 Where do you want to be in 12 months?", "text", "New materials to collect or process", optional=True)
q("F3.equipment", "F", "F3 Where do you want to be in 12 months?", "text", "Equipment needed", optional=True)
q("F3.goal", "F", "F3 Where do you want to be in 12 months?", "text", "Your biggest goal for the next 12 months", long=True, optional=True)

BY_ID = {x["id"]: x for x in QUESTIONS}
ROUTES = {  # 3: which parts to complete
    "individual": ["A"], "member": ["A"], "business": ["B", "C", "D", "E", "F"],
    "individual_business": ["A", "B", "C", "D", "E", "F"],
}
assert len([x for x in QUESTIONS if x.get("indicator")]) == 72
