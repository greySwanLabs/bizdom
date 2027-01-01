"""Build the Ask the Archive index and question bank from all posts at build time.

Outputs:
1. assets/js/bizdom-knowledge.json  - full plain text (paragraphs preserved, not truncated
   at 2400 chars), tags, category, description, key facts and indexed questions per post.
2. _data/ask_questions.json        - URL -> top 3 specific questions for story Ask buttons.
3. assets/js/ask-questions.json    - small client file for rotating starter chips and
   typeahead question suggestions across the whole archive.
"""
from pathlib import Path
from collections import Counter
import json
import math
import re

import yaml

ROOT = Path(__file__).resolve().parents[1]

STOP = set("""The This That These Those It Its In On At For From With By As To And Or But Of A An When After Before During While Under Over Between Within Without Against Among Through Into Upon About According However Meanwhile Later Today Now First Second Third Fourth One Two Three Four Five Six Seven Eight Nine Ten New Many Most Some Other Another Same Such More Also Even Only Very Just Not All Both Each Every What Which Who Whom How Why Where Is Are Was Were Be Been Being Have Has Had Having Do Does Did Done Can Could Would Should May Might Must Will Shall India Indian Indians British English Global World War Company Companies Limited Ltd Private Corporation Corp Group Group's House Houses Business Businesses Industry Industries Market Markets Brand Brands Story Story's History Founder Founders Year Years Century Decade He His She Her Hers They Their Them Itself Himself Herself Themselves If Then There Here So Because Since Although Though Despite Instead Still Yet Already Just Again Once Finally Eventually Recently Initially Originally Mr Mrs Dr St No Vs Per Etc Made Making Before After Their Fall Rise Origins Origin Forgotten Commercial Man Men Women Person Rival Rivals Fruit Paperback Engineering Pharma Footwear Master Computer Computing Banyan Tower Index Statistics Association Hosiery Germany Lancashire Sea Bubble""".split())
MONTHS_DAYS = set("January February March April May June July August September October November December Jan Feb Mar Apr Jun Jul Aug Sep Sept Oct Nov Dec Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split())
BAD = {w.lower() for w in STOP} | {w.lower() for w in MONTHS_DAYS}
BAD.update("rupees rupee crore crores lakh lakhs million millions billion billions percent rs usd dollar dollars north south east west central northern southern eastern western old".split())
SURNAMES_SKIP = {"singh", "kumar", "lal", "chand", "das"}
LOWER_FIRST = {
    "The", "A", "An", "Before", "After", "From", "Making", "Rise", "Fall",
    "Story", "Origins", "Origin", "How", "Why", "What", "When", "Inside", "Behind",
    "Forgotten", "New", "Old", "India's", "Indian",
}

TOK_RE = re.compile(r"[A-Z][A-Za-z0-9&-]{1,}(?:['’]s)?\b")
PHR_RE = re.compile(r"\b([A-Z][A-Za-z0-9'&-]{1,}(?:(?: (?:of|and|for|the|&)) [A-Z][A-Za-z0-9'&-]{1,}| [A-Z][A-Za-z0-9'&-]{1,}){1,5})\b")


def strip_poss(t):
    return re.sub(r"['’]s$", "", t)


def plain_paras(body):
    """Return list of clean plain-text paragraphs (Liquid tags, images and markup removed)."""
    out = []
    for block in re.split(r"\n\s*\n", body.replace("\r\n", "\n")):
        t = re.sub(r"\{%.*?%\}|\{\{.*?\}\}", " ", block, flags=re.S)
        t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
        t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
        t = re.sub(r"<[^>]+>", " ", t)
        t = re.sub(r"(?m)^#{1,6}\s+", "", t)
        t = t.replace("*", "").replace("`", "").replace("_", " ")
        t = re.sub(r"\s+", " ", t).strip()
        # drop pure link/marketing footers and empty fragments
        if not t or len(t) < 12:
            continue
        if re.match(r"^(Read more|Share this|Subscribe|Follow us|Also read)\b", t, re.I) and len(t) < 180:
            continue
        out.append(t)
    return out


def head_of(title):
    t = re.sub(r"\s+", " ", str(title)).strip()
    if ":" in t:
        p = t.split(":")[0].strip()
        if re.match(r"^(behind\b|the story of\b)", p, re.I):
            suf = t.split(":", 1)[1].strip()
            if 3 <= len(suf) <= 50:
                return suf
        if 3 <= len(p) <= 45:
            return p
    h = re.split(r"\s+[—–]\s+|\s+-\s+", t)[0]
    if 3 <= len(h) <= 55:
        return h
    return t if len(t) <= 70 else t[:65].rsplit(" ", 1)[0]


def mid_case(p):
    p = p.strip()
    first = p.split(" ", 1)[0]
    if first in LOWER_FIRST and len(p.split()) > 1:
        return first.lower() + p[len(first):]
    return p


def near(text, entity, pattern, window=160):
    if not entity:
        return False
    for m in re.finditer(r"\b" + re.escape(entity) + r"\b", text, re.I):
        seg = text[max(0, m.start() - window): m.end() + window]
        if re.search(pattern, seg, re.I):
            return True
    return False


def looks_person(name):
    ws = name.split()
    if len(ws) not in (2, 3):
        return False
    corp = {
        "bank", "steels", "steel", "motors", "chemicals", "pharma", "industries", "international",
        "enterprises", "textiles", "mills", "oil", "foods", "electronics", "publishers", "books",
        "group", "company", "india", "bharat", "hindustan", "bombay", "madras", "calcutta", "delhi",
        "british", "indian", "movement", "association", "committee", "board", "exchange", "trust", "babies", "talkies", "war", "dream", "families", "brothers", "sons",
        "press", "papers", "news", "times", "corporation", "labs", "laboratories",
        "fasteners", "fastener", "finance", "finances", "financial", "industries", "enterprise", "enterprises",
        "chemicals", "textiles", "pharma", "motors", "motor", "steel", "steels", "cement", "paints", "paint",
        "oils", "food", "foods", "plastics", "polymers", "cables", "cable", "wires", "wire", "wheels", "wheel",
        "roadways", "roadway", "transport", "transports", "logistics", "shipping", "agencies", "agency",
        "associates", "holdings", "investments", "investment", "trading", "exports", "imports", "international",
        "works", "products", "product", "appliances", "appliance", "electricals", "electrical", "electronics",
        "electronic", "instruments", "instrument", "equipment", "equipments", "machinery", "forgings", "forging",
        "alloys", "alloy", "metals", "metal", "paper", "packaging", "packers", "processors", "processing",
        "beverages", "beverage", "breweries", "brewery", "distilleries", "distillery", "sugars", "spinning",
        "weaving", "manufacturing", "manufacturers", "manufacturer", "industries", "concerns", "syndicates",
        "exporters", "importers", "merchants", "traders", "agents", "brokers", "contractors", "builders",
        "publishers", "publications", "printing", "printers", "studios", "films", "studios", "talkies",
        "hotels", "hotel", "resorts", "resort", "tours", "travel", "travels", "airways", "airlines", "air",
        "railways", "railway", "shipping", "lines", "line", "service", "services", "supply", "supplies",
        "stores", "store", "sales", "marketing", "market", "retail", "retailers", "wholesale", "depot", "depots",
        "chemical", "pharmaceutical", "pharmaceuticals", "drugs", "drug", "labs", "lab", "biotech", "bio",
        "energy", "power", "gas", "petroleum", "petrochem", "petrochemicals", "refineries", "refinery",
        "engineering", "engineers", "construction", "constructions", "infrastructure", "infra", "realty",
        "estates", "estate", "properties", "property", "land", "developers", "development", "developments",
        "communications", "communication", "telecom", "networks", "network", "systems", "system", "solutions",
        "technologies", "technology", "tech", "infosys", "software", "computers", "computer", "data", "digital",
    }
    if ws[-1].lower() in corp or any(w.isupper() and len(w) > 2 for w in ws):
        return False
    return True


def build_posts():
    rows = []
    for f in sorted((ROOT / "_posts").glob("*.md")):
        raw = f.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
        if not m:
            continue
        try:
            fm = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError:
            continue
        if fm.get("is_generated") or fm.get("published") is False or fm.get("draft"):
            continue
        fname = f.stem
        dm = re.match(r"^(\d{4}-\d{2}-\d{2})-(.+)$", fname)
        if dm:
            iso_date, slug = dm.group(1), dm.group(2)
        else:
            d = fm.get("date")
            iso_date = d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d or "")[:10]
            slug = fname
        body = m.group(2)
        paras = plain_paras(body)
        bp = " ".join(paras)
        rows.append({
            "file": fname,
            "slug": slug,
            "url": f"/{slug}/",
            "date": iso_date,
            "title": str(fm.get("title") or slug).strip(),
            "cat": str(fm.get("category") or ""),
            "tags": [str(t) for t in (fm.get("tags") or [])],
            "desc": plain_paras(str(fm.get("description") or ""))[0][:500] if fm.get("description") else "",
            "kf": "; ".join(
                f"{k.get('label')}: {k.get('value')}" for k in (fm.get("key_facts") or []) if isinstance(k, dict)
            )[:500],
            "fm": fm,
            "body": body,
            "paras": paras,
            "bp": bp,
        })
    return rows


def compute_df(rows):
    df = Counter()
    for r in rows:
        for w in set(x.lower() for x in re.findall(r"[A-Za-z][A-Za-z'&-]{2,}", r["bp"])):
            df[w] += 1
    # Surname-like tokens: frequent final word of 2-word capitalized person phrases
    sur = Counter()
    for r in rows:
        for m in PHR_RE.finditer(r["bp"]):
            ws = m.group(1).split()
            if len(ws) == 2 and ws[1].lower() not in BAD:
                sur[ws[1].lower()] += 1
    surname_like = {w for w, c in sur.items() if c >= 3}
    return df, surname_like


N_POSTS = 0
DF = Counter()


COMMON_FIRST_NAME_WORDS = {
    "aakash", "aanand", "aarti", "abhishek", "aditya", "ajay", "ajit", "akash", "akhil", "alok", "aman", "amit", "amitabh",
    "amjad", "anand", "anil", "anirudh", "ankit", "ankur", "anupam", "anurag", "arjun", "arun", "arunabh", "arvid", "aravind",
    "ashish", "ashok", "ashwin", "atul", "ayush", "azim", "balaji", "bharat", "bhavarlal", "bhupendra", "binoy", "bipin",
    "bishen", "brahm", "chandra", "chandan", "chirag", "chittaranjan", "damodar", "darshan", "dayanand", "deepak", "devendra",
    "devika", "dharam", "dhiraj", "dhirubhai", "dilip", "dinesh", "divya", "faisal", "faiz", "farooq", "feroze", "felice",
    "gautam", "gaurav", "geeta", "ghanshyam", "girish", "gopal", "gopinath", "gour", "govind", "gulshan", "gurcharan",
    "gurbachan", "harbhajan", "haresh", "harish", "harold", "harsh", "hemant", "himanshu", "hiralal", "hitesh", "homai",
    "indira", "indu", "ishan", "ishwar", "jagdish", "jagjivan", "jai", "jaideep", "jain", "jaiwant", "jamnalal", "janak",
    "javed", "jayant", "jayesh", "jignesh", "joginder", "jyoti", "kailash", "kamal", "kamlesh", "karan", "karim", "kashyap",
    "kavita", "keshav", "khimji", "krishna", "krishnamachari", "kunal", "lakshman", "lakshmi", "lalit", "laxman", "lokesh",
    "madan", "madhav", "mahadev", "mahavir", "mahendra", "mahesh", "manav", "manish", "manmohan", "manoj", "mayur", "meena",
    "meenakshi", "mihir", "mohan", "mohammad", "mohammed", "mohit", "mukesh", "murlidhar", "nagendra", "nagraj", "nandini",
    "narendra", "narayan", "narottam", "naveen", "nawal", "neha", "nikhil", "nilam", "nirmal", "nitin", "nitya", "padma",
    "palan", "pankaj", "parashuram", "parth", "pavan", "pavitra", "pradeep", "prahalad", "prakash", "pramod", "pranab",
    "pranav", "prasad", "prashant", "pratap", "prem", "premji", "priya", "punit", "puran", "pushpa", "rachit", "radha",
    "raghav", "raghu", "rahul", "raj", "raja", "rajat", "rajeev", "rajesh", "rajiv", "rajni", "ram", "raman", "ramanuj",
    "ramchandran", "ramesh", "ramkrishna", "ranjan", "ratan", "ratna", "ravindra", "richa", "rohan", "rohit", "roopa", "rupa",
    "sachin", "sadashiv", "sahil", "sajid", "saket", "samir", "sandeep", "sanjay", "sanjeev", "santosh", "sanyam", "sara",
    "sarla", "sarthak", "satish", "saurabh", "seema", "shahid", "shalini", "sham", "shankar", "shantanu", "sharad", "shashi",
    "shashikala", "shekhar", "shilpa", "shirish", "shiv", "shivaji", "shobha", "shree", "shyam", "siddharth", "simran",
    "sohan", "sonia", "subhash", "subhashini", "sudha", "sudhir", "sujata", "suman", "sunil", "sunita", "suraj", "suresh",
    "tapan", "tarun", "tejas", "tushar", "uday", "umesh", "upendra", "varun", "vasant", "vasudeva", "vasudev", "ved",
    "venkata", "vidya", "vijay", "vikram", "vimal", "vinay", "vineet", "vishal", "vishnu", "vivek", "vrinda",
    "aaron", "adam", "adrian", "agnes", "alan", "albert", "alexander", "alexandra", "alfred", "alice", "allen", "amanda",
    "andrew", "angela", "ann", "anna", "anne", "anthony", "archibald", "aristide", "arthur", "augustus", "barbara", "barry",
    "basil", "beatrice", "benjamin", "bernard", "bertha", "bertram", "bessie", "bobby", "bradford", "brian", "bruce", "bryan",
    "caleb", "carl", "carlo", "carlotta", "carmen", "caroline", "catherine", "charles", "charlotte", "christian", "christina",
    "christopher", "clara", "clarence", "claude", "clifford", "clive", "colin", "craig", "cyrus", "daniel", "david", "deborah",
    "dennis", "derek", "diana", "donald", "dorothy", "douglas", "duncan", "edith", "edmund", "edward", "edwin",
    "eileen", "elena", "elijah", "elizabeth", "ella", "ellen", "emily", "emma", "ernest", "ethel", "eugene", "eva", "evan",
    "everett", "florence", "frances", "francis", "frank", "franklin", "frederick", "frederic", "gabriel", "gail", "geoffrey",
    "george", "gerald", "gerard", "gilbert", "gina", "giorgio", "giovanni", "gordon", "grace", "graham", "gregory", "guido",
    "hannah", "harriet", "harvey", "helen", "henri", "henrietta", "hilda", "hollis", "horace", "humphrey", "ian", "ida",
    "irene", "isaac", "isabel", "isabella", "ivan", "jack", "jacob", "jacques", "jane", "janet", "jason", "jean", "jeffrey",
    "jennifer", "jeremy", "jerome", "jessica", "joan", "johann", "johanna", "jonas", "jonathan", "jordan", "jose", "joseph",
    "josephine", "josiah", "juan", "julian", "julia", "julius", "karl", "kate", "katherine", "kathleen", "keith", "kenneth",
    "kevin", "laura", "laurence", "lawrence", "leon", "leonard", "leonardo", "leopold", "leslie", "lewis", "lilian", "lillian",
    "lily", "lionel", "lorenzo", "louis", "louise", "lucas", "lucia", "lucille", "lucy", "luke", "lydia", "mabel", "madeline",
    "maggie", "marc", "margaret", "maria", "marie", "marilyn", "mario", "marion", "martha", "mary", "maurice", "max", "maxwell",
    "maya", "meredith", "michel", "michelle", "miles", "miriam", "morris", "morton", "nancy", "naomi", "natalie", "nathan",
    "nathaniel", "neil", "nelson", "nicholas", "nicola", "nicolas", "nina", "noah", "nora", "norman", "olga", "oscar", "owen",
    "patricia", "peggy", "penelope", "percy", "perry", "petra", "philip", "philippa", "phoebe", "pierre", "rachel", "rebecca",
    "reginald", "rene", "richard", "rita", "robert", "robin", "roger", "roland", "rosalind", "rose", "rosemary", "ross", "roy",
    "russell", "ruth", "sally", "sam", "samuel", "sandra", "sarah", "scott", "sean", "sebastian", "serena", "seth", "shirley",
    "silas", "simon", "solomon", "spencer", "stella", "susan", "sydney", "theodore", "theresa", "timothy", "tobias", "tom",
    "tommaso", "victor", "victoria", "vincent", "violet", "virginia", "vivian", "wade", "wallace", "warren", "wayne", "wendy",
    "wesley", "wilbur", "winston",
}

# v10 common given names supplement
COMMON_FIRST_NAME_WORDS.update({'anji','lata','latha','walchand','ramoji','levi','sumati','champaklal','chimanlal','suryakant','narayana','narayan','harland','sayajirao','malcolm','edsel','devchand','maneklal','chimmanlal','chunibhai','ramniklal','nanji','dharamchand','maganlal','mohanlal','bhaishankar','bhaskerlal','baburao','baliram','dinkarrao','madhavrao','khanderao','tukojirao','malharrao','yashwantrao','balaji','ganpatrao','sriram','venkat','krishnan','mohanlal','pappu','yashpal','charanjit','gurbachan','kuldeep','dalip','daljit','kartar','hira','lachhman','mohindra','sital','teja','banta','santa','fauja','hukam','daya','prem','bhagwan','kishan','mata'})
COMMON_FIRST_NAME_WORDS.update({"alan", "albert", "alexander", "alfred", "allen", "anand", "andrew", "anil", "anthony", "anup", "arthur", "arun", "arvind", "ashish", "ashok", "atul", "avinash", "baldev", "balraj", "bartholomew", "benedict", "benjamin", "bernard", "bhagat", "bhagwan", "bhajan", "bharat", "bhaskar", "bhavani", "bhim", "bimal", "bindu", "biren", "biswa", "brian", "cecil", "cedric", "chandra", "chandran", "charan", "charles", "chetan", "christopher", "clarence", "claude", "clifford", "colin", "cyril", "daniel", "darshan", "dattatraya", "david", "dennis", "devendra", "dhananjay", "dharmpal", "dhruv", "digvijay", "dilip", "dinshaw", "dinubhai", "divya", "dnyaneshwar", "dominic", "donald", "douglas", "dudley", "edgar", "edmund", "edward", "edwin", "elias", "elliot", "ernest", "eugene", "faisal", "fakir", "faqir", "farhan", "farhana", "farid", "farooq", "fazal", "fazlur", "felix", "ferdinand", "feroz", "firdaus", "francis", "frank", "frederick", "gabriel", "ganesh", "ganga", "gangadhar", "gauri", "gautam", "geoffrey", "george", "gerard", "ghanshyam", "ghulam", "gilbert", "girdhar", "gopal", "gopinath", "gordon", "govind", "govinda", "graham", "grant", "gregory", "guy", "hafeez", "hamid", "hansraj", "harbhajan", "hardik", "hari", "haricharan", "haridas", "harikrishna", "harinath", "hariprasad", "harish", "harold", "harpreet", "harry", "hasan", "hasmukh", "hector", "hemant", "henry", "herbert", "herman", "himmat", "hira", "hiralal", "holkar", "howard", "hubert", "hugh", "humayun", "husain", "ian", "ignatius", "imran", "inder", "indra", "indrajit", "iqbal", "ishwar", "ishwarlal", "ismail", "ivan", "jabbar", "jack", "jafar", "jagannath", "jagdish", "jai", "jaikishan", "jaipal", "jaiswal", "jalal", "james", "janardan", "jasper", "jaswant", "javed", "jawahar", "jayant", "jayaram", "jaydev", "jeremy", "jerome", "jhuma", "jignesh", "jitendra", "joel", "joginder", "john", "jonas", "jonathan", "jordan", "joseph", "jugal", "jules", "julian", "justin", "kabir", "kailash", "kamal", "kamlesh", "kanhaiya", "kant", "kantilal", "kapil", "karam", "karan", "karim", "karn", "karthik", "kartikeya", "kashinath", "kasturi", "kedar", "keith", "kenneth", "keshav", "keshubhai", "khalid", "khurshid", "kiran", "kirti", "kishen", "krishan", "krishna", "kumar", "kunwar", "kushal", "lachman", "lajpat", "lakshman", "lal", "lalit", "laxman", "laxmi", "leo", "leon", "leonard", "leopold", "leslie", "lewis", "lila", "lionel", "lloyd", "louie", "louis", "lucas", "luke", "madan", "madhav", "mahendra", "mahipal", "mahmood", "majid", "malhar", "malik", "manan", "manav", "mangal", "manharlal", "manish", "manmohan", "manoj", "manpreet", "mansukh", "manu", "mark", "marmaduke", "martin", "masood", "matthew", "matthias", "maurice", "max", "maxwell", "mayur", "megh", "mehmood", "meredith", "mervyn", "meshram", "michael", "milan", "miles", "mirza", "mithun", "mohammad", "mohammed", "mohan", "mohinder", "mohit", "monish", "montague", "morgan", "morris", "mortimer", "motilal", "mubarak", "muhammad", "mukund", "munir", "murali", "murray", "murthy", "mushtaq", "nabin", "nadeem", "nafees", "nagarajan", "nagendra", "nagesh", "naheed", "naim", "nalin", "nana", "nandkishore", "narendra", "narottam", "naseem", "nasir", "nath", "nathan", "nathaniel", "navin", "nawab", "nazeer", "neeraj", "neil", "nicholas", "nikhil", "nilam", "nilkanth", "niraj", "nirbhay", "nirmal", "nitin", "noel", "norbert", "norman", "ojas", "oliver", "om", "omar", "oscar", "oswald", "otto", "owen", "pala", "panneer", "parag", "paresh", "parth", "patel", "patrick", "paul", "percy", "peregrine", "peter", "philip", "philipph", "prabhu", "prabodh", "prafulla", "prakash", "prakhar", "pranab", "prasad", "pratap", "prateek", "prem", "premchand", "premji", "purushottam", "pushkar", "radha", "radhakrishna", "rafiq", "raghav", "raghu", "raghunath", "rahim", "rajaram", "rajat", "rajendra", "rajiv", "rajkumar", "raju", "ram", "raman", "ramanuj", "ramchandra", "rameshwar", "ramgopal", "ramji", "ramkrishna", "ranbir", "randolph", "ranjit", "raphael", "rasheed", "ratnakar", "ravi", "ravindra", "ravishankar", "ray", "raymond", "raza", "reginald", "reheman", "renuka", "reuben", "rex", "richard", "robert", "robin", "rodney", "roger", "rohit", "roland", "ronald", "roopchand", "rosario", "ross", "rowland", "roy", "rudolph", "rufus", "rupert", "rupinder", "russell", "sachidanand", "sadanand", "sadashiv", "sadia", "saeed", "saif", "sajid", "salim", "salman", "sambhaji", "samina", "samir", "samson", "samuel", "sandip", "sanford", "sankar", "sankarshan", "santhanam", "sarang", "sarvesh", "satish", "satyendra", "sayaji", "sebastian", "seema", "selvaraj", "sen", "shabnam", "shahid", "shahnawaz", "shakir", "shakti", "shakuntala", "shambhu", "shankar", "shankarrao", "shanmugam", "shantanu", "shashi", "shaukat", "shekhar", "shiv", "shivaji", "shivam", "shivcharan", "shivshankar", "shravan", "shree", "shyam", "siddhartha", "sidharth", "sidney", "sigmund", "simon", "simran", "singh", "sohail", "sohan", "solomon", "somesh", "spencer", "srikanth", "srinivas", "stanley", "stephen", "steven", "stuart", "subhash", "subrahmanyam", "sudhir", "sugandh", "suhil", "sujit", "sukhwinder", "sultan", "suraj", "surendra", "surya", "sushil", "swami", "sydney", "taher", "tanmay", "tarun", "tasneem", "tathagata", "tejprakash", "terence", "thakur", "theodore", "thomas", "tilak", "timothy", "tobias", "toby", "toshan", "trevor", "trimurti", "tristram", "tulsi", "udaivir", "uddhav", "ulysses", "umakant", "unmesh", "upendra", "usman", "valentine", "valerian", "vasant", "vasudeo", "vaughan", "vedant", "venkata", "vernon", "victor", "vigyan", "vikram", "vincent", "vinod", "virat", "vishwanath", "vivekanand", "vivian", "wajid", "wallace", "walter", "warren", "warwick", "wesley", "weston", "wilbur", "wilfred", "william", "willis", "winston", "wylie", "yadavendra", "yashwant", "yogesh", "yousuf", "yunus", "zafar", "zainab", "zakir", "zamir", "zeeshan", "zubair"})

# Add well-known surnames for clean person detection
KNOWN_SURNAMES = {
    "ambani", "birla", "tata", "bajaj", "goenka", "sarabhai", "jain", "agarwal", "agrawal", "goyal", "gupta", "sharma",
    "verma", "mehta", "shah", "patel", "modi", "kumar", "singh", "singhania", "malhotra", "kapoor", "khanna", "chopra",
    "arora", "bhatia", "saxena", "srivastava", "tiwari", "mishra", "pandey", "pandit", "dutta", "dutt", "banerjee", "bandyopadhyay",
    "chatterjee", "chatterji", "mukherjee", "mukhopadhyay", "ghosh", "bosu", "bose", "sen", "sengupta", "das", "dasgupta",
    "mitra", "pal", "roy", "ray", "chowdhury", "chaudhuri", "chaudhary", "chaudhary", "reddy", "rao", "iyer", "iyengar",
    "nair", "menon", "pillai", "krishnan", "subramanian", "raman", "ramaswamy", "venkataraman", "sundaram", "narayanan",
    "krishnamurthy", "murthy", "murty", "sastry", "shastri", "kulkarni", "deshmukh", "deshpande", "patil", "jadhav", "mali",
    "kadam", "more", "shinde", "pawar", "joshi", "bhatt", "thakur", "rana", "mahajan", "khurana", "suri", "sethi", "suri",
    "kohli", "malik", "siddiqui", "ansari", "khan", "ahmed", "ali", "hussain", "haider", "syed", "molla", "sheikh",
    "menon", "varma", "nambiar", "namboodiri", "warrier", "menon", "kurien", "mathew", "thomas", "joseph", "george",
    "varghese", "alexander", "abraham", "isaac", "daniel", "philip", "lukose", "chandy", "achenkunju", "panicker",
    "pillai", "nadar", "chettiar", "chetti", "naidu", "reddi", "chowdary", "choudhury", "bhatt", "dave", "trivedi",
    "vyas", "jha", "mishra", "dwivedi", "dubey", "upadhyay", "shukla", "ojha", "chaubey", "chaube", "bhat", "bhatnagar",
    "pardesi", "parsa", "parsi", "kanga", "mehta", "tarapore", "talyarkhan", "wadia", "deol", "sidhu", "sandhu", "gill",
    "dhillon", "brar", "mann", "chahal", "cheema", "bains", "johal", "dosanjh", "sahota", "virk", "randhawa", "ahlwalia",
    "ahluwalia", "bedi", "bhalla", "chadha", "chhabra", "dhawan", "dhull", "gandhi", "garg", "goel", "grover", "gulati",
    "gupta", "jain", "jindal", "kakar", "kalra", "kamdar", "kapadia", "karani", "kataria", "kathuria", "khosla", "kohli",
    "kumar", "lal", "luthra", "madan", "madaan", "mahindra", "malik", "mangal", "mehra", "minda", "mittal", "mohan",
    "nanda", "narula", "nayyar", "oberoi", "ohri", "oswal", "puri", "quraishi", "rathore", "rathi", "saini", "sakhuja",
    "saluja", "sehgal", "seth", "sibal", "sood", "tandon", "taneja", "tayal", "trehan", "tuli", "vohra", "yadav",
    "modi", "adani", "ambani", "hinduja", "hindujas", "bofors", "mallya", "gandhi", "nehru", "jinnah", "mountbatten",
    "horlick", "morarjee", "morarji", "vasudeva", "hirachand", "larsen", "toubro", "birla", "keil", "gerdau", "caterpillar",
    "paul", "kristo", "butto", "vora", "virji", "purbhoodas", "khaitan", "lal", "thapar", "burman", "s.k.", "bisleri",
    "sukhatme", "dandekar", "kothari", "vader", "balkrishna", "nogi", "twining", "gorrie", "gillie", "jagdish", "modha",
    "nayak", "rao", "pandole", "pavri", "cooverji", "dinshawji", "shroff", "charak", "chhotalal", "davar", "ranchhodlal",
    "purbhoodas", "khatau", "chabria", "chhabria", "lakhani", "tata", "petit", "petit", "jijibhoy", "wadia", "readymoney",
    "bombwalla", "unwalla", "engineer", "engineers", "vakil", "shroff", "batliwala", "batliwala", "bulsara", "merchant",
}

EXTRA_COMMON_NOUN_WORDS = {
    "acid", "test", "dry", "fruits", "fruit", "test", "amsterdam", "york", "delhi", "mumbai", "bombay", "calcutta",
    "madras", "hyderabad", "bengaluru", "bangalore", "chennai", "kolkata", "pune", "ahmedabad", "surat", "jaipur",
    "lucknow", "kanpur", "nagpur", "indore", "bhopal", "patna", "vadodara", "ludhiana", "agra", "nashik", "thane",
    "madurai", "coimbatore", "kochi", "thrissur", "kozhikode", "mysore", "mangalore", "udupi", "jalandhar", "amritsar",
    "goa", "panaji", "shillong", "guwahati", "assam", "bengal", "punjab", "gujarat", "maharashtra", "rajasthan",
    "bihar", "orissa", "odisha", "jharkhand", "chhattisgarh", "uttarakhand", "kerala", "tamil", "nadu", "karnataka",
    "andhra", "telangana", "hyderabad", "sadar", "bazar", "bazaar", "street", "road", "lane", "avenue", "cross",
    "colony", "nagar", "ganj", "pur", "abad", "garh", "garh", "camp", "detention", "prison", "jail", "fort", "gate",
    "bridge", "station", "terminal", "airport", "harbour", "port", "dock", "wharf", "beach", "hill", "hills",
    "mount", "mountain", "mountains", "peak", "valley", "plateau", "desert", "island", "islands", "peninsula",
    "creek", "river", "lake", "sea", "ocean", "bay", "gulf", "strait", "canal", "channel", "forest", "woods",
    "garden", "gardens", "park", "parks", "maiden", "maidens", "conduit", "square", "circle", "chowk", "junction",
    "cantonment", "cant", "residency", "bungalow", "mansion", "palace", "temple", "mandir", "mosque", "masjid",
    "church", "cathedral", "monastery", "matha", "ashram", "gurudwara", "synagogue", "cemetery", "graveyard",
    "market", "bourse", "exchange", "house", "hall", "lodge", "club", "gymkhana", "union", "society", "association",
    "conference", "convention", "summit", "council", "board", "commission", "committee", "ministry", "department",
    "secretariat", "bureau", "office", "agency", "division", "wing", "corps", "army", "navy", "air", "force", "forces",
    "regiment", "brigade", "battalion", "squadron", "company", "battalion", "platoon", "unit", "troops", "soldiers",
    "soldier", "general", "colonel", "major", "captain", "lieutenant", "admiral", "commander", "officer", "officers",
    "judge", "justice", "lawyer", "lawyers", "advocate", "barrister", "solicitor", "magistrate", "sheriff", "police",
    "constable", "inspector", "commissioner", "governor", "viceroy", "president", "minister", "secretary", "chancellor",
    "director", "chairman", "managing", "founder", "co-founder", "founders", "partner", "proprietor", "owner", "owners",
    "investor", "shareholder", "stakeholder", "creditor", "debtor", "lender", "borrower", "banker", "bankers", "broker",
    "dealer", "trader", "merchant", "vendor", "seller", "buyer", "shopkeeper", "shopkeepers", "retailer", "wholesaler",
    "distributor", "agent", "agents", "agency", "factor", "factors", "financier", "moneylender", "sahukar", "shroff",
    "industrialist", "entrepreneur", "capitalist", "millionaire", "billionaire", "tycoon", "magnate", "baron", "tsar",
    "king", "queen", "prince", "princess", "duke", "duchess", "earl", "lord", "baron", "nawab", "nizam", "maharaja",
    "raja", "rani", "sultan", "emperor", "empress", "monarch", "crown", "royal", "imperial", "state", "nation", "country",
    "republic", "federation", "empire", "kingdom", "colony", "dominion", "province", "presidency", "territory",
    "continent", "europe", "asia", "africa", "america", "antarctica", "australia", "oceania", "arabia", "persia",
    "iran", "iraq", "turkey", "ottoman", "russia", "soviet", "china", "chinese", "japan", "japanese", "korea", "indochina",
    "vietnam", "burma", "myanmar", "ceylon", "sri", "lanka", "pakistan", "bangladesh", "nepal", "bhutan", "tibet",
    "afghanistan", "malaysia", "singapore", "indonesia", "philippines", "thailand", "siam", "france", "france",
    "germany", "italy", "spain", "portugal", "holland", "netherlands", "belgium", "switzerland", "sweden", "norway",
    "denmark", "finland", "poland", "hungary", "austria", "greece", "russian", "english", "french", "spanish",
    "american", "americans", "british", "briton", "britons", "german", "italian", "dutch", "portuguese", "arab",
    "arabic", "persian", "indian", "hindu", "hindus", "muslim", "muslims", "christian", "christians", "jain", "jains",
    "sikh", "sikhs", "buddhist", "parsi", "parsis", "buddhist", "jewish", "jews", "bohra", "memon", "khoja", "kutchi",
    "marwari", "gujarati", "bengali", "tamil", "telugu", "malayali", "kannadiga", "punjabi", "sindhi", "bihari",
    "science", "sciences", "art", "arts", "craft", "crafts", "skill", "skills", "technique", "techniques", "technology",
    "technologies", "method", "methods", "process", "processes", "system", "systems", "structure", "structures",
    "mechanism", "mechanisms", "model", "models", "pattern", "patterns", "standard", "standards", "norm", "norms",
    "rule", "rules", "regulation", "regulations", "law", "laws", "legislation", "statute", "statutes", "act", "acts",
    "clause", "clauses", "article", "articles", "section", "sections", "provision", "provisions", "amendment", "amendments",
    "bill", "bills", "ordinance", "ordinances", "decree", "decrees", "order", "orders", "judgment", "judgments", "verdict",
    "trial", "trials", "case", "cases", "lawsuit", "lawsuits", "court", "courts", "tribunal", "tribunals", "bench",
    "civil", "criminal", "constitutional", "legal", "illegal", "illicit", "llicit", "legitimate", "contract", "contracts",
    "agreement", "agreements", "treaty", "treaties", "convention", "protocol", "protocols", "charter", "charters",
    "deed", "deeds", "bond", "bonds", "debenture", "debentures", "mortgage", "mortgages", "pledge", "pledges", "collateral",
    "guarantee", "guarantees", "warranty", "warranties", "insurance", "assurance", "premium", "premiums", "annuity",
    "pension", "pensions", "provident", "gratuity", "bonus", "bonuses", "commission", "commissions", "brokerage",
    "royalty", "royalties", "rent", "rents", "rental", "lease", "leases", "leasehold", "tenure", "tenancy", "tenant",
    "tenants", "landlord", "landlords", "zamindar", "zamindars", "ryot", "ryots", "peasant", "peasants", "farmer", "farmers",
    "labour", "labor", "worker", "workers", "workman", "workmen", "employee", "employees", "employer", "employers",
    "wage", "wages", "salary", "salaries", "pay", "payment", "payments", "remuneration", "incentive", "incentives",
    "strike", "strikes", "lockout", "lockouts", "protest", "protests", "agitation", "agitations", "movement", "movements",
    "campaign", "campaigns", "drive", "drives", "mission", "missions", "crusade", "jihad", "boycott", "boycotts",
    "swadeshi", "satyagraha", "hartal", "hartals", "andolan", "sabha", "samiti", "samaj", "mandali", "mahasabha",
    "panchayat", "panchayats", "sarkar", "sarkari", "raj", "sultanate", "shahi", "darbar", "durbar", "court",
}


GENERIC_NOUN_SUBJ = {
    "bank", "banking", "stock", "stocks", "share", "shares", "mill", "mills", "spices", "spice",
    "petroleum", "maritime", "mountains", "news", "newspaper", "newspapers", "spelling", "scotch",
    "paisa", "money", "rupee", "rupees", "finance", "insurance", "cement", "paint", "paints",
    "power", "energy", "sugar", "tea", "coffee", "salt", "iron", "steel", "coal", "cotton",
    "cloth", "textile", "textiles", "paper", "soap", "oil", "food", "foods", "rice", "wheat",
    "flour", "milk", "butter", "ghee", "biscuit", "pharma", "drug", "drugs", "chemical", "chemicals",
    "motor", "motors", "tyre", "tyres", "auto", "autos", "engineering", "software", "computer",
    "computers", "electronics", "technology", "media", "film", "films", "music", "radio",
    "television", "press", "print", "printing", "retail", "shipping", "transport", "trade",
    "trading", "company", "companies", "group", "house", "brand", "brands", "market", "business",
    "factory", "licence raj", "license raj", "raj", "nizam", "maharaja", "italian", "french",
    "english", "american", "marwari", "gujarati", "dutch", "german", "british", "indian",
    "y2k", "pep", "tips", "stock market", "world", "india", "times", "nobel", "tulip",
    "silk", "physics", "chemistry", "pen", "fountain pen", "book", "books", "days", "early days",
    "capital", "foreign capital", "return", "shares", "cash", "origins", "history", "trade",
    "pendulum", "guinea", "guineas", "leaf", "story", "tales", "lessons", "ideas", "prices",
    "scams", "scam", "bubble", "crisis", "crash", "reforms", "nationalisation", "nationalization", "pepper", "spices", "chilli",
    "tulip mania", "mania", "fever", "telephone", "telephones", "kokum", "colonel", "swag", "lpg", "ina", "mcc", "maslow", "physics", "fiction", "mystery",
    "nobel prize", "stock exchange", "stock market", "share market", "capital market", "money market", "bullion market",
    "ice cream", "hospital bed", "hotel bathroom", "ballot boxes", "cotton mills", "generic medicines",
    "income tax", "mutual fund", "mutual funds", "power looms", "maritime trade", "horlick mountains", "aspirin", "tobacco",
    "gold standard", "silver standard", "stone age", "iron age", "bronze age", "money supply", "foreign exchange",
    "typewriter", "gramophone", "tomatoes", "tomato", "merchant", "merchant", "ballot", "basement", "bicycle",
    "bicycles", "hours", "hour", "medicines", "script", "stag", "first", "car", "cars", "courier", "looms", "loom",
    "gun shop", "chemical works", "iron and steel", "iron & steel", "penny universities", "steam navigation",
    "bit and byte", "bill of mortality", "discovering x-rays", "guns and butter", "jungle book", "power of information",
    "new york", "new delhi", "new amsterdam", "south africa", "south african", "south america", "east africa",
    "central asia", "united states", "united kingdom", "hong kong", "andhra pradesh", "uttar pradesh", "madhya pradesh",
    "tamil nadu", "west bengal", "reserve bank", "merchants", "bankers", "merchant navy", "western ghats", "eastern ghats",
}
BAD_SUBJ_GEO = {
    "nizam", "maharaja", "raja", "delhi", "bombay", "madras", "calcutta", "mumbai", "kolkata",
    "bengal", "gujarat", "punjab", "kerala", "london", "surat",
}
BAD_SUBJ = set(BAD_SUBJ_GEO)


def in_title_word(e, title):
    if not e:
        return False
    return bool(re.search(r"(?<![A-Za-z0-9])" + re.escape(e) + r"(?![A-Za-z0-9])", title, re.I))


def is_generic_subj_name(s):
    return s.strip().lower() in GENERIC_NOUN_SUBJ


CLAUSE_WORDS = {
    "that", "which", "who", "when", "why", "how", "instead", "helped", "help", "helps",
    "asked", "asks", "save", "saved", "saves", "held", "holds", "taking", "take", "takes",
    "took", "makes", "making", "made", "make", "gave", "give", "gives", "built", "build",
    "builds", "grew", "grow", "grows", "became", "become", "becomes", "turned", "turns",
    "left", "led", "paid", "pays", "pay", "wrote", "write", "bought", "buy", "sold",
    "sells", "sell", "won", "win", "lost", "lose", "behind", "before", "after", "from",
    "into", "over", "under", "with", "without", "against", "about", "during", "while",
    "there", "it", "this", "we", "they", "he", "she",
}
CONNECTOR_WORDS = {"of", "and", "for", "the", "&", "de", "van"}


def clean_phrase_candidate(p):
    p = strip_poss(str(p or "").strip().rstrip(",:;."))
    p = re.sub(r"^(?:The|Before|After|Inside|Behind|Making of|Priced|Making|Building|Growing|Selling|Buying|Surviving|Winning|Fighting|Rising)\s+", "", p, flags=re.I).strip()
    ws = [w.strip(",:;") for w in p.split()]
    while ws and (ws[-1].lower() in CONNECTOR_WORDS or ws[-1].lower() in CLAUSE_WORDS):
        ws = ws[:-1]
    while ws and ws[0].lower() in ("the", "a", "an"):
        ws = ws[1:]
    while ws and ws[-1].lower().rstrip(".") in ("crore", "crores", "lakh", "lakhs", "rs", "rupee", "rupees", "million", "millions", "billion", "percent", "pcs", "pieces"):
        ws = ws[:-1]
    while len(ws) >= 3 and ws[-1].lower().rstrip(".") in ("co", "company", "ltd", "limited", "inc", "corp", "corporation", "llp"):
        ws = ws[:-1]
    while ws and ws[-1].lower() in CONNECTOR_WORDS:
        ws = ws[:-1]
    return " ".join(ws)


NATIONALITY_FIRST = {
    "italian", "french", "english", "american", "marwari", "gujarati", "dutch", "german",
    "british", "indian", "parsis", "parsi", "kutchi", "bhatia", "bhatias", "roman", "greek",
    "persian", "chinese", "japanese", "russian", "arab",
}
EXTRA_PHRASE_WORD_BLOCK = {
    "origin", "origins", "history", "story", "stories", "pendulum", "physics", "silk",
    "day", "days", "novel", "chapter", "verse", "fountain",
}
COMMON_NON_BRAND_SINGLE = {
    "alcohol", "armies", "army", "beat", "bell", "brandy", "chilli", "chillies", "colour", "color",
    "compounders", "conclave", "cricket", "docks", "double", "dungarees", "durand", "ecstasy",
    "escalator", "fiscus", "gadget", "gems", "ginger", "glass", "gold", "ice", "lemons", "lemon",
    "miasma", "nursery", "panchang", "rickshaw", "sandal", "sandals", "sandwich", "seasons", "swan",
    "truck", "trucks", "agrochemical", "agrochemicals", "luxembourg", "kalinga", "kutch", "vermont",
    "erode", "lata", "madan", "murray", "salman", "howard", "gresham", "kristo", "chopra",
    "mitra", "malhotra", "malhotras", "marwari", "marwaris", "agarwals", "agarwal", "mohan",
    "awadh", "udaipur", "jaipur", "surat", "nagpur", "kanpur", "indore", "pune", "chennai",
    "colonel", "swag", "mcdonald", "dadha", "dadhas", "ina", "mcc", "lpg", "telephone", "telephones",
    "kokum", "silk", "physics", "pepper", "chilli", "maslow", "mitra", "roman", "pendulum", "guinea",
    "mystery", "fiction", "novel", "colour", "colours", "color", "colors", "term", "word",
    "bed", "call", "calls", "ceramic", "ceramics", "directories", "equity", "family", "generic", "great",
    "military", "mother", "personal", "pencil", "pencils", "satellite", "telecom", "tape", "watch", "watches",
    "wine", "merchants", "sun", "gas", "bus", "buses", "customers", "enzymes", "charcoal", "tooth",
    "pharmaceutical", "national", "pens", "james", "peter", "lagoo", "singur", "indus", "year", "kitchen",
    "ice", "cream", "pencil", "pencils", "journey", "saint", "sir", "bhai", "lala", "babu", "pandit", "sri", "shri",
    "yellow", "purple", "orange", "brown", "pink", "red", "blue", "green", "black", "white", "dada", "anna",
}


BAD_PHRASE_WORDS = {
    "nationalisation", "nationalization", "liberalisation", "liberalization", "privatisation",
    "privatization", "reforms", "reform", "policy", "policies", "act", "revolution", "movement",
    "crisis", "bubble", "crash", "pendulum", "renaissance", "awakening", "fiction", "colours",
    "colors", "mystery", "scheme", "schemes", "theory", "law", "effect", "paradox", "formula",
    "hypothesis", "syndrome", "pyramid", "basket", "etymology", "vocabulary", "slang", "mania", "fever", "kasam", "bed", "bathroom", "bedroom", "edible",
}
BAD_PHRASE_PREPS = {
    "in", "on", "at", "by", "with", "from", "to", "inside", "under", "over", "into", "about", "ki", "ke", "ka",
    "against", "between", "among", "during", "through", "without", "within", "before", "after",
}
CITY_NAMES = {
    "delhi", "bombay", "madras", "calcutta", "mumbai", "kolkata", "chennai", "bengaluru", "bangalore",
    "hyderabad", "ahmedabad", "pune", "surat", "jaipur", "kanpur", "lucknow", "nagpur", "indore",
    "bhopal", "patna", "ludhiana", "agra", "nashik", "nagpur", "thane", "vadodara", "baroda",
    "madurai", "coimbatore", "salem", "trichy", "tiruchirappalli", "vellore", "erode", "tirunelveli",
    "thoothukudi", "tuticorin", "tiruppur", "karur", "sivakasi", "pollachi", "kochi", "cochin",
    "thrissur", "trichur", "kozhikode", "calicut", "malappuram", "kollam", "quilon", "palakkad",
    "kannur", "thiruvananthapuram", "trivandrum", "alappuzha", "alleppey", "kottayam", "ernakulam",
    "mangalore", "mangaluru", "udupi", "udipi", "manipal", "mysore", "mysuru", "hubli", "hubballi",
    "belgaum", "belagavi", "dharwad", "davangere", "ballari", "bellary", "shimoga", "shivamogga",
    "gulbarga", "kalaburagi", "vijayapura", "bijapur", "hyderabad", "secunderabad", "warangal",
    "visakhapatnam", "vizag", "vijayawada", "guntur", "nellore", "rajahmundry", "kakinada", "tirupati",
    "anantapur", "kurnool", "amaravati", "pondicherry", "puducherry", "karaikal", "bhubaneswar",
    "cuttack", "rourkela", "sambalpur", "berhampur", "puri", "guwahati", "silchar", "jorhat",
    "dibrugarh", "tezpur", "tinsukia", "nagaon", "sivasagar", "margherita", "shillong", "imphal",
    "kohima", "dimapur", "aizawl", "agartala", "gangtok", "itanagar", "amritsar", "jalandhar",
    "patiala", "bathinda", "ludhiana", "chandigarh", "ambala", "jalandhar", "jammu", "srinagar",
    "shimla", "manali", "dharamshala", "solan", "mandi", "dehradun", "haridwar", "roorkee", "rishikesh",
    "nainital", "haldwani", "bareilly", "aligarh", "meerut", "moradabad", "varanasi", "allahabad",
    "prayagraj", "gorakhpur", "faizabad", "ayodhya", "mathura", "vrindavan", "ghaziabad", "noida",
    "gurugram", "gurgaon", "faridabad", "panipat", "karnal", "sonipat", "rohtak", "hisar", "bhiwani",
    "ambala", "rewari", "bahadurgarh", "bhiwandi", "vasai", "virar", "kalyan", "dombivli", "ulhasnagar",
    "navi", "aurangabad", "sambhajinagar", "kolhapur", "solapur", "sangli", "satara", "nanded", "latur",
    "akola", "amravati", "nagpur", "wardha", "chandrapur", "jalgaon", "dhule", "malegaon", "ichalkaranji",
    "mira", "bhayandar", "pimpri", "chinchwad", "gwalior", "jabalpur", "indore", "ujjain", "ratlam",
    "sagar", "satna", "rewa", "burhanpur", "katni", "singrauli", "raipur", "bilaspur", "durg", "bhilai",
    "korba", "rajnandgaon", "raigarh", "jagdalpur", "jamshedpur", "ranchi", "dhanbad", "bokaro",
    "deoghar", "hazaribagh", "giridih", "rajarhat", "howrah", "hooghly", "durgapur", "asansol",
    "siliguri", "darjeeling", "jalpaiguri", "kharagpur", "bardhaman", "purulia", "malda", "berhampore",
    "murshidabad", "cooch", "behar", "london", "surat", "manchester", "birmingham", "liverpool",
    "manchester", "edinburgh", "glasgow", "dublin", "paris", "lyon", "marseille", "bordeaux",
    "milan", "rome", "venice", "turin", "naples", "florence", "genoa", "hamburg", "berlin",
    "munich", "frankfurt", "cologne", "dresden", "leipzig", "essen", "stuttgart", "amsterdam",
    "rotterdam", "antwerp", "brussels", "bruges", "ghent", "zurich", "geneva", "basel", "bern",
    "vienna", "prague", "budapest", "warsaw", "krakow", "madrid", "barcelona", "seville", "valencia",
    "lisbon", "porto", "athens", "istanbul", "cairo", "alexandria", "new", "york", "boston",
    "philadelphia", "chicago", "detroit", "pittsburgh", "cleveland", "cincinnati", "st", "louis",
    "buffalo", "baltimore", "washington", "atlanta", "miami", "orlando", "tampa", "houston",
    "dallas", "austin", "san", "antonio", "los", "angeles", "san", "francisco", "seattle",
    "portland", "denver", "phoenix", "las", "vegas", "toronto", "montreal", "vancouver", "ottawa",
    "tokyo", "osaka", "kyoto", "nagoya", "yokohama", "kobe", "fukuoka", "sapporo", "sendai",
    "hong", "kong", "shanghai", "beijing", "tianjin", "guangzhou", "shenzhen", "wuhan", "chengdu",
    "chongqing", "hangzhou", "nanjing", "suzhou", "singapore", "bangkok", "jakarta", "kuala",
    "lumpur", "singapore", "manila", "hanoi", "saigon", "ho", "chi", "minh", "seoul", "busan",
    "taipei", "kaohsiung", "karachi", "lahore", "islamabad", "rawalpindi", "faisalabad", "multan",
    "hyderabad", "peshawar", "quetta", "sialkot", "dhaka", "chittagong", "khulna", "sylhet",
    "colombo", "kandy", "galle", "jaffna", "negombo", "kathmandu", "pokhara", "lalitpur", "bhaktapur",
}


def valid_brand_candidate(p, surname_like, is_head=False):
    if not p:
        return False
    p = str(p).strip()
    ws = p.split()
    if len(ws) > 5 or len(p) > 42:
        return False
    low = p.lower()
    if low in GENERIC_NOUN_SUBJ or low in BAD_SUBJ or low in BAD_SUBJ_GEO:
        return False
    if ws[0].lower() in NATIONALITY_FIRST:
        return False
    # Multi-word phrases: every non-connector token must be capitalized or numeric,
    # and no prepositions other than 'of/and/for' inside an entity name.
    for i, w in enumerate(ws):
        wl = w.lower().rstrip(".")
        if wl in CONNECTOR_WORDS:
            if i == 0 or i == len(ws) - 1:
                return False
            continue
        if len(ws) > 1 and not re.match(r"^[A-Z0-9]", w):
            return False
        if wl in BAD_PHRASE_PREPS or wl in BAD_PHRASE_WORDS:
            return False
        if wl in CLAUSE_WORDS or wl in EXTRA_PHRASE_WORD_BLOCK:
            return False
        NAME_WORDS_OK = {"new", "national", "indian", "india", "united", "general", "standard", "universal", "royal", "central", "northern", "southern", "eastern", "western", "north", "south", "east", "west"} if len(ws) >= 2 else set()
        if wl in BAD and wl not in NAME_WORDS_OK:
            return False
        if wl == "india" and (len(ws) == 1 or i == 0):
            return False
        if re.match(r"^\d", w) and not re.match(r"^\d+[A-Za-z]+$", w):
            return False
    if len(ws) == 1:
        if low in COMMON_NON_BRAND_SINGLE or low in COMMON_FIRST_NAME_WORDS or low in EXTRA_COMMON_NOUN_WORDS:
            return False
    return True


def strict_person_name(p):
    ws = p.split()
    if len(ws) not in (2, 3):
        return False
    non_person = {
        "day", "days", "book", "books", "capital", "foreign", "trade", "trading", "maritime",
        "origin", "origins", "early", "new", "first", "last", "silk", "cotton", "iron", "steel",
        "software", "bill", "return", "shares", "cash", "pen", "fountain", "newspaper", "story",
        "company", "factory", "banks", "bank", "maharajas", "merchants", "poets", "guinea", "guineas",
        "physics", "nobel", "prize", "industry", "market", "business", "war", "raj", "company's",
        "origins", "rule", "empire", "system", "model", "method", "plan", "project", "scheme",
    }
    non_person = non_person | {"pendulum", "fountain", "rupee", "rupees", "lakh", "crore", "story", "origin"}
    non_person |= set(["year", "years", "advertising", "tulip", "mania", "bandar", "chhap", "there", "their", "its", "legacy", "souring", "agent", "agents", "kitchen", "kitchens", "pyramid", "never", "when", "colour", "color", "colours", "colors", "bed", "beds", "call", "calls", "ceramic", "ceramics", "directories", "directory", "equity", "family", "generic", "great", "indus", "military", "mother", "personal", "pencil", "pencils", "satellite", "telecom", "tape", "tapes", "watch", "watches", "wine", "wines", "gas", "bus", "buses", "customers", "customer", "enzymes", "enzyme", "charcoal", "tooth", "pharmaceutical", "national", "sun", "pen", "pens", "merchants", "merchant", "bankers", "banker", "poets", "poet", "maharajas", "maharaja", "prince", "king", "queen", "kingdom", "empire", "empires", "fortune", "fortunes", "master", "makers", "maker", "traders", "trader", "brokers", "broker", "house", "houses", "clan", "dynasty", "brothers", "brother", "sisters", "sister", "father", "son", "sons", "daughter", "heir", "heirs", "regulation", "regulations", "bill", "act", "ordinance", "commission", "committee", "report", "tax", "taxes", "tariff", "tariffs", "duty", "duties", "customs", "excise", "budget", "exchange", "exchanges", "reserve", "reserves", "gold", "silver", "copper", "iron", "steel", "coal", "cotton", "silk", "wool", "jute", "sugar", "salt", "tea", "coffee", "spice", "spices", "pepper", "rice", "wheat", "grain", "grains", "land", "lands", "railway", "railways", "shipping", "ships", "ship", "steam", "steamers", "port", "ports", "dock", "docks", "harbour", "river", "road", "roads", "textile", "textiles", "mill", "mills", "loom", "looms", "press", "presses", "paper", "novel", "novels", "literature", "poetry", "language", "words", "term", "terms", "rise", "fall", "decline", "growth", "boom", "bust", "manias", "fever", "madness", "craze", "obsession", "dream", "dreams", "vision", "visions", "ambition", "bet", "bets", "gamble", "risk", "risks", "luck", "fate", "turning", "point", "points", "lesson", "lessons", "idea", "ideas", "question", "questions", "answer", "answers", "secret", "secrets", "code", "codes", "formula", "formulas", "medicine", "medicines", "cure", "cures", "disease", "diseases", "epidemic", "plague", "health", "hospital", "hospitals", "doctor", "doctors", "chemical", "oil", "oils", "petroleum", "kerosene", "petrol", "fuel", "fuels", "electric", "electricity", "power", "powers", "light", "lights", "lighting", "bulb", "bulbs", "lamp", "lamps", "engine", "engines", "motor", "motors", "car", "cars", "truck", "trucks", "tractor", "tractors", "vehicle", "vehicles", "scooter", "scooters", "motorcycle", "motorcycles", "moped", "mopeds", "bicycle", "bicycles", "cycle", "cycles", "wheel", "wheels", "tyre", "tyres", "tire", "tires", "tube", "tubes", "battery", "batteries", "radio", "radios", "television", "televisions", "set", "sets", "phone", "phones", "mobile", "mobiles", "network", "networks", "signal", "signals", "message", "messages", "post", "postal", "letter", "letters", "mail", "stamp", "stamps", "coin", "coins", "currency", "mint", "treasury", "cash", "credit", "debt", "debts", "loan", "loans", "interest", "dividend", "dividends", "profit", "profits", "loss", "losses", "revenue", "revenues", "income", "incomes", "sales", "sale", "price", "prices", "pricing", "cost", "costs", "value", "values", "worth", "share", "shares", "stock", "stocks", "bond", "bonds", "security", "securities", "fund", "funds", "investment", "investments", "investor", "investors", "speculator", "bull", "bears", "hoarding", "cartel", "cartels", "monopoly", "monopolies", "trust", "trusts", "syndicate", "merger", "mergers", "acquisition", "acquisitions", "takeover", "takeovers", "license", "licence", "licences", "permit", "permits", "quota", "quotas", "control", "controls", "restriction", "bans", "ban", "smuggling", "black", "grey", "gray", "parallel", "informal", "formal", "cooperative", "cooperatives", "society", "societies", "union", "unions", "association", "associations", "chamber", "chambers", "party", "parties", "politics", "political", "government", "governments", "ministry", "minister", "state", "states", "nation", "nations", "colony", "colonies", "colonial", "presidency", "princely", "district", "province", "region", "regions", "coast", "coastal", "island", "islands", "mountain", "mountains", "valley", "desert", "forest", "plantation", "plantations", "estate", "estates", "garden", "farm", "farms", "field", "fields", "village", "villages", "town", "towns", "city", "cities", "bazaar", "bazaars", "market", "markets", "shop", "shops", "store", "stores", "mall", "malls", "kirana", "canteen", "canteens", "cafe", "cafes", "restaurant", "restaurants", "hotel", "hotels", "club", "clubs", "trophy", "prize", "prizes", "award", "awards", "champion", "match", "matches", "game", "games", "player", "players", "team", "teams", "sport", "sports", "music", "song", "songs", "singer", "singers", "record", "records", "cassette", "album", "film", "films", "movie", "movies", "cinema", "cinemas", "studio", "studios", "actor", "actors", "actress", "director", "producer", "stage", "play", "plays", "festival", "festivals", "fair", "fairs", "gadget", "device", "devices", "machine", "machines", "machinery", "invention", "inventions", "scientist", "scientists", "science", "chemistry", "biology", "mathematics", "number", "numbers", "theorem", "experiment", "experiments", "laboratory", "laboratories", "research", "patent", "patents", "trademark", "trademarks", "design", "designs", "engineer", "engineers", "building", "buildings", "bridge", "bridges", "dam", "tower", "towers", "construction", "cement", "brick", "stone", "glass", "plastic", "plastics", "rubber", "yarn", "thread", "needle", "button", "buttons", "lock", "box", "boxes", "chest", "bag", "bags", "sack", "sacks", "basket", "crates", "packet", "packets", "package", "packaging", "bottle", "bottles", "jar", "jar", "tin", "tins", "can", "cans", "drum", "barrel", "barrels", "cask", "casks", "pipe", "pipes", "pump", "pumps", "computer", "computers", "software", "hardware", "program", "programs", "data", "internet", "web", "online", "digital", "app", "apps", "platform", "platforms", "payment", "payments", "card", "cards", "printer", "typewriter", "calculator", "clock", "meter", "meters", "scale", "measure", "measures", "thermometer", "camera", "cameras", "photo", "photos", "toothpaste", "powder", "powders", "paste", "cream", "soap", "soaps", "detergent", "shampoo", "perfume", "razor", "blade", "brush", "notebook", "magazine", "newspaper", "edition", "issue", "volume", "chapter", "chapters", "page", "pages", "line", "lines", "character", "characters", "ink"])
    if any(not re.match(r"^[A-Z][a-zA-Z]*$", w) for w in ws):
        return False
    if any(w.lower() in non_person or re.search(r"\d", w) or "-" in w or w.lower() in BAD or w.lower() in CONNECTOR_WORDS for w in ws):
        return False
    if any(not re.match(r"^[A-Z][a-zA-Z]*$", w) for w in ws):
        return False
    return looks_person(p)


def short_story_label(title, limit=88):
    t = re.sub(r"\s+", " ", str(title)).strip()
    t = re.sub(r"\s*[\u2014\u2013]\s*", ", ", t)
    if len(t) <= limit:
        return t.rstrip(".,:")
    cut = t[:limit].rsplit(" ", 1)[0].rstrip(".,:")
    return cut + "..."


def extract_phrases(text):
    """Yield candidate entity phrases (2..5 words) including sub-spans of long capitalized runs,
    so 'When The Times of India Started' also yields 'Times of India'."""
    span_re = re.compile(r"\b[A-Z][A-Za-z0-9'&.-]*(?: (?:[A-Z][A-Za-z0-9'&.-]*|of|and|for|the|&)){1,7}\b")
    out = []
    seen = set()
    for m in span_re.finditer(text or ""):
        ws = m.group(0).split()
        windows = []
        for i in range(len(ws)):
            for j in range(i + 2, min(len(ws), i + 5) + 1):
                if ws[i].lower() in CONNECTOR_WORDS or ws[j - 1].lower() in CONNECTOR_WORDS:
                    continue
                if j < len(ws) and ws[j].lower() in ("of", "and", "&", "for"):
                    continue
                windows.append(" ".join(ws[i:j]))
        windows.insert(0, m.group(0))
        for w in windows:
            ce = clean_phrase_candidate(w)
            if " " not in ce:
                continue
            cl = ce.lower()
            if cl not in seen:
                seen.add(cl)
                out.append(ce)
    return out


def clean_entity_list(title, bp, surname_like, topn=10):
    scores = Counter()
    tl_text = title.lower()
    for m in TOK_RE.finditer(bp):
        t = strip_poss(m.group(0))
        tl = t.lower()
        if tl in BAD or tl in SURNAMES_SKIP or len(t) < 3 or re.match(r"^[A-Za-z]-\d", t):
            continue
        idf = math.log((N_POSTS + 1) / (DF.get(tl, 0) + 1)) + 1
        w = idf / 6.0
        if t.isupper() and len(t) >= 3:
            w *= 2.0
        if tl in tl_text:
            w *= 2.5
        scores[t] += w
    for m in PHR_RE.finditer(bp):
        ph = strip_poss(m.group(1).strip())
        ws = ph.split()
        while ws and ws[-1].lower() in ("of", "and", "for", "the", "&"):
            ws = ws[:-1]
        if not ws:
            continue
        ph = " ".join(ws)
        if ph.lower() in BAD:
            continue
        if ws[0].lower() in BAD or ws[-1].lower() in ("road", "street", "avenue", "bank", "market", "in", "on", "at", "to", "for", "by", "with", "from", "as", "and", "or", "of", "the", "is", "was", "were"):
            continue
        if ws[-1] in ("Company", "Limited", "Ltd") and len(ws) > 2:
            ph = " ".join(ws[:-1])
            ws = ph.split()
        idf = math.log((N_POSTS + 1) / (DF.get(ws[-1].lower(), 0) + 1)) + 1
        scores[ph] += idf / 4.0 * 1.6
    ranked = [k for k, v in scores.most_common(120) if v >= 2.5]
    out = []
    for r in ranked:
        rl = r.lower()
        if any(rl in o.lower() for o in out):
            continue
        replaced = False
        for i, o in enumerate(out):
            if len(o.split()) == 1 and o.lower() in [w.lower() for w in r.split()]:
                out[i] = r
                replaced = True
                break
        if replaced:
            continue
        if any(r.split()[0].lower() == o.split()[0].lower() and len(o.split()) > 1 for o in out):
            continue
        out.append(r)
        if len(out) >= topn:
            break
    return out


def cooccur_rival(bp, main_e, candidates, surname_like):
    for c in candidates:
        if not c or c.lower() == main_e.lower():
            continue
        if main_e.lower() in c.lower() or c.lower() in main_e.lower():
            continue
        if c.lower().split()[0] == main_e.lower().split()[0]:
            continue
        # filter surnames standing alone as fake rivals (e.g. 'Keith' from 'Max Keith')
        if len(c.split()) == 1 and c.lower() in surname_like and c not in re.findall(r"\b[A-Z][a-z]+\b", main_e):
            # allow well-known short brand surnames only if they appear >= 6 times
            if len(re.findall(r"\b" + re.escape(c) + r"\b", bp)) < 6:
                continue
        for m in re.finditer(r"\b" + re.escape(c) + r"\b", bp):
            seg = bp[max(0, m.start() - 180): m.end() + 180]
            if not re.search(r"\brival(?:ry|s)?\b|\bcompetitor|\bcompetition|\bcompeting\b|\bcompete[ds]?\b|\bversus\b|\bvs\.?\b", seg, re.I):
                continue
            wide = bp[max(0, m.start() - 450): m.end() + 450]
            if re.search(r"\b" + re.escape(main_e) + r"\b", wide, re.I):
                return c
    return None


def _freq_word(text, phrase):
    if not phrase:
        return 0
    return len(re.findall(r"\b" + re.escape(phrase) + r"\b", text, re.I))


def is_clean_person(name, known_surnames=KNOWN_SURNAMES):
    if not name:
        return False
    n = re.sub(r"\s+", " ", str(name).replace("\u2019", "'").strip())
    n = re.sub(r"^(?:Sir|Dr|Mr|Mrs|Shri|Sri|Smt|Prof|Justice|Babu)\.?\s+", "", n, flags=re.I)
    ws = n.split()
    if len(ws) not in (2, 3):
        return False
    # First word must be a recognizable given name or initial
    w0 = ws[0].lower().rstrip(".")
    is_init0 = bool(re.match(r"^(?:[A-Z]\.)+$", ws[0]))
    is_colonel = (w0 == 'colonel' and (last in KNOWN_SURNAMES or last in ('sanders',)))
    if not is_init0 and w0 not in COMMON_FIRST_NAME_WORDS and not is_colonel:
        # allow uncommon given names if flagged via dynamic set
        if w0 not in DYNAMIC_GIVEN_NAMES:
            return False
    last = ws[-1].lower().rstrip(".")
    if last in EXTRA_COMMON_NOUN_WORDS or last in GENERIC_NOUN_SUBJ or last in COMMON_NON_BRAND_SINGLE or last in CORP_WORDS_STRICT:
        return False
    if last in COMMON_FIRST_NAME_WORDS and last not in KNOWN_SURNAMES:
        return False
    if len(last) < 3:
        return False
    # Middle words (if 3+ tokens) must be initials or plausible names, never common nouns/prepositions
    for w in ws[1:-1]:
        wl = w.lower().rstrip(".")
        if re.match(r"^[A-Z]\.$", w) or wl in COMMON_FIRST_NAME_WORDS or (len(wl) >= 3 and wl not in EXTRA_COMMON_NOUN_WORDS and wl not in GENERIC_NOUN_SUBJ and wl not in CORP_WORDS_STRICT and w[0].isupper()):
            if wl in BAD or wl in CONNECTOR_WORDS or wl in CLAUSE_WORDS:
                return False
            continue
        return False
    if n.lower() in GENERIC_NOUN_SUBJ:
        return False
    if re.search(r"[^A-Za-z.\s-]", n):
        return False
    # Known surname on last word OR first word strongly given and last word not common
    return True


CORP_WORDS_STRICT = {
    "company", "limited", "ltd", "corporation", "industries", "industry", "brothers", "sons", "group", "groups",
    "mills", "mill", "bank", "banks", "banking", "motors", "motor", "chemicals", "chemical", "textiles", "textile",
    "pharma", "pharmaceutical", "foods", "food", "oil", "oils", "steels", "steel", "agency", "agencies", "associates",
    "enterprises", "enterprise", "traders", "trader", "trading", "merchants", "merchant", "builders", "builders",
    "developers", "development", "holdings", "finance", "finances", "financial", "fasteners", "fastener", "roadways",
    "wheels", "wheel", "plastics", "plastic", "packaging", "papers", "paper", "press", "publications", "publishers",
    "laboratories", "lab", "labs", "products", "product", "international", "manufacturing", "works", "work", "plants",
    "plant", "farms", "farm", "estates", "estate", "properties", "property", "realty", "infra", "infrastructure",
    "technologies", "technology", "systems", "system", "services", "service", "solutions", "logistics", "transport",
    "shipping", "airways", "airlines", "hotels", "hotel", "resorts", "tours", "travels", "stores", "store", "sales",
    "marketing", "exports", "imports", "supply", "supplies", "instruments", "equipment", "electronics", "electricals",
    "electrical", "appliances", "machinery", "machines", "forgings", "alloys", "metals", "metal", "cables", "cable",
    "wires", "wire", "pipes", "pipe", "tubes", "tube", "fittings", "valves", "bearings", "gears", "springs",
    "switches", "switchgears", "batteries", "battery", "tyres", "tyre", "tires", "rubber", "glass", "ceramics",
    "cement", "paints", "paint", "pigments", "dyes", "dye", "sugar", "sugars", "cotton", "silk", "wool", "jute",
    "tea", "coffee", "spices", "spice", "salt", "dairy", "milk", "beverages", "beverage", "breweries", "distilleries",
    "tobacco", "biscuits", "confectionery", "chocolates", "snacks", "namkeen", "ice", "cream",
}


def extract_person_phrases(text):
    """Extract clean person name candidates (Firstname [Middle] Surname) from capitalized runs."""
    cleaned_text = (text or "").replace("\u2019", "'")
    # Match runs allowing initials like S. K. Burman or full names
    run_re = re.compile(r"\b((?:[A-Z][a-z]+\s+|(?:[A-Z]\.\s*)+)[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})?)\b")
    # Simpler token-window scan
    tok_re = re.compile(r"(?<![A-Za-zÀ-ÿ])(?:[A-Z][a-z]{1,}|(?:[A-Z]\.){1,3})(?![A-Za-zÀ-ÿ])")
    tokens = [(m.group(0), m.start(), m.end()) for m in tok_re.finditer(cleaned_text)]
    out, seen = [], set()
    for i, (w, s, e) in enumerate(tokens):
        for ntok in (3, 2):
            if i + ntok > len(tokens):
                continue
            slice_t = tokens[i:i + ntok]
            # must be contiguous in text separated by single spaces (or spaces after periods)
            sub = cleaned_text[slice_t[0][1]:slice_t[-1][2]]
            if re.search(r"\s{2,}|\n|[,.;:!?()&]", sub.replace(".", "")):
                continue
            ws = sub.split()
            if len(ws) != ntok:
                continue
            # join initials properly (T. S. Santhanam -> T.S. Santhanam? keep 'T. S. Santhanam' or skip multi-initial)
            if sum(1 for x in ws if "." in x) > 1:
                continue
            cand = " ".join(ws)
            cc = clean_phrase_candidate(cand)
            # strip leading honorifics
            cc_clean = re.sub(r"^(?:Sir|Dr|Mr|Mrs|Shri|Sri|Smt|Prof|Justice)\.?\s+", "", cc, flags=re.I)
            if len(cc_clean.split()) < 2 or len(cc_clean.split()) > 3:
                continue
            if is_clean_person(cc_clean):
                if cc_clean not in seen:
                    seen.add(cc_clean)
                    out.append(cc_clean)
    return out


def extract_multi_org_candidates(bp, title, head, min_freq=2, desc=""):
    """High-precision multi-word company/org names (full names kept: Bank of India, not bare Bank)."""
    suffixes = (
        "Ltd\\.?|Limited|Company|Co\\.?|Corporation|Corp\\.?|Bank|Industries|Mills|Motors|Steel|Steels|Chemicals|Pharma|"
        "Pharmaceuticals|Laboratories|Labs|Group|Enterprises|Textiles|Paints|Cement|Foods|Beverages|Electronics|Engineering|"
        "Finances|Finance|Fasteners|Agencies|Agency|Holdings|Shipping|Airways|Airlines|Publications|Publishers|Press"
    )
    tok = r"(?:[A-Z][A-Za-z0-9&'-]+|of|and|for|&)"
    pat = re.compile(r"(?<![A-Za-z])(" + tok + r"(?: " + tok + r"){0,5} (?:" + suffixes + r"))(?![A-Za-z])")
    of_pat = re.compile(r"(?<![A-Za-z])([A-Z][A-Za-z&]+(?: [A-Z][A-Za-z]+){0,2} of [A-Z][A-Za-z]+(?: (?:of|and) [A-Z][A-Za-z]+| [A-Z][A-Za-z]+){0,2})(?![A-Za-z])")
    raw = []
    for m in pat.finditer(bp):
        raw.append(m.group(1))
    for m in of_pat.finditer(bp):
        raw.append(m.group(1))
    for cand_src in (head, title.split(":")[0]):
        cs = clean_phrase_candidate(strip_poss(cand_src))
        if " " in cs and cs in bp:
            raw.insert(0, cs)

    cleaned = []
    seen_pre = set()
    for ph in raw:
        ce = clean_phrase_candidate(ph)
        ce = re.sub(r"^(?:of|and|for|the)\s+", "", ce, flags=re.I).strip()
        ce = re.sub(r"\s+(?:Ltd\.?|Limited|Co\.?|Corporation|Corp\.?)$", "", ce, flags=re.I).strip()
        ce = re.sub(r"\s+", " ", ce).strip(" ,")
        if " " not in ce or len(ce.split()) > 5 or len(ce) > 46:
            continue
        cl = ce.lower()
        if cl in seen_pre:
            continue
        seen_pre.add(cl)
        cleaned.append(ce)

    # Full-name lookup set including expanded candidates from body for partial suppression
    full_names_text = " ".join(cleaned)
    out = []
    for ce in cleaned:
        cl = ce.lower()
        ws = ce.split()
        if cl in GENERIC_NOUN_SUBJ or cl in BAD_SUBJ_GEO or " and " in cl and "Bank" not in ce or cl.startswith("sainik"):
            if cl not in GENERIC_NOUN_SUBJ and " and " in cl and "Bank" in ce:
                pass
            else:
                continue
        if "ki" in [w.lower() for w in ws]:
            continue
        if "'s " in ce.lower() or ce.lower().endswith("'s"):
            continue
        if ws[0].lower() in NATIONALITY_FIRST or ws[0].lower() in ("discovering", "remembering", "the", "a", "an", "in", "on", "at", "by", "birth", "home"):
            continue
        if any(w.lower() in BAD_PHRASE_WORDS or w.lower() in ("there", "this", "these", "those", "its", "their", "was", "is", "are", "were", "be", "been", "have", "has", "had", "will", "would", "can", "could", "never", "who", "which", "when") for w in ws):
            continue
        if ce.lower().endswith(" ki") or ws[-1].lower() in ("ki", "sahib", "babu"):
            continue
        BAD_FIRST_WORDS = {"iron", "cotton", "ice", "hotel", "hotels", "hospital", "hospitals", "generic", "income", "power", "steam", "penny", "gun", "guns", "bit", "bill", "chemical", "stock", "capital", "money", "gold", "silver", "salt", "sugar", "tea", "coffee", "oil", "oils", "soap", "paper", "coal", "spice", "spices", "jungle", "ballot", "bed", "bathroom", "horlick", "steel", "chemicals", "sweet", "sweets", "wood", "timber", "brass", "copper", "aluminium", "aluminum", "making", "birth", "history", "story", "rise", "fall", "evolution", "coming", "block", "bullock-cart", "satellite", "colonial", "modern", "urban", "bookseller", "hub"}
        full_ok = cl in ("state bank of india", "reserve bank of india", "central bank of india", "bank of india", "bank of england", "bank of baroda", "punjab national bank", "united bank of india", "imperial bank of india", "bank of china", "bank of japan", "bank of france", "bank of england", "first national city bank", "general insurance corporation", "life insurance corporation", "food corporation of india", "oil and natural gas corporation", "steel authority of india")
        first_non = next((w.lower() for w in ws if w.lower() not in CONNECTOR_WORDS and w.lower() not in ("of", "the", "&")), "")
        if first_non in BAD_FIRST_WORDS and not full_ok:
            continue
        # person check: given name first + non-corp last and no corporate token
        if len(ws) >= 3 and ws[0].lower() == ws[-1].lower():
            continue
        if is_clean_person(ce) and not re.search(r"\b(bank|company|mills|industries|motors|group|limited|press|steel)\b", ce, re.I):
            continue
        if first_non in ("bank", "banks") and " of " not in cl and cl not in ("bank of india",):
            # reject bare Bank something unless known bank name like Bank Austria? keep strict
            continue
        cnt = _freq_word(bp, ce)
        cap_c = len(re.findall(r"(?<![A-Za-z])" + re.escape(ce) + r"(?![A-Za-z])", bp))
        if cap_c < 2 and not full_ok:
            continue
        if cnt < max(1, min_freq - 1) and not full_ok:
            continue
        if cap_c < 0.8 * cnt and not full_ok:
            continue
        if not near(bp, ce, r"company|firm|bank|brand|factory|founded|established|incorporated|manufacturer|business|industry|corporation|limited|mill|plant|nationalis", 240) and not full_ok:
            continue
        out.append(ce)

    # Suppress partial prefixes like "Central Bank" or "State Bank" when "Central Bank of India" / "State Bank of India" is present
    all_forms = set(out)
    for m in re.finditer(r"\b([A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+){0,2} (?:Bank|Company|Corporation|Industries|Mills|Motors)(?: of [A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)?))\b", bp):
        all_forms.add(m.group(1))
    filtered = []
    for ce in out:
        partial = False
        for longer in all_forms:
            if longer.lower() != ce.lower() and longer.lower().startswith(ce.lower() + " of "):
                partial = True
                break
        if not partial and ce not in filtered:
            filtered.append(ce)

    # Rank: in title first, then in description, then in first 1200 chars of body, then cap frequency
    def rank_org(o):
        sc = 0.0
        if in_title_word(o, title):
            sc += 60
        if desc and o.lower() in desc.lower():
            sc += 35
        lead_bp = bp[:1400]
        if o in lead_bp:
            sc += 25
        cf = len(re.findall(r"(?<![A-Za-z])" + re.escape(o) + r"(?![A-Za-z])", bp))
        sc += min(cf, 30)
        return -sc

    filtered.sort(key=rank_org)
    return filtered


KEEP_POSS_BRANDS = {"duke's", "levi's", "mcdowell's"}
DYNAMIC_GIVEN_NAMES = set()
COMMON_FIRST_NAME_WORDS.update({'ardeshir','ghisulal','pirojsha','shantanurao','pestonji','ambalal','pyare','falguni','vasanji','cowasji','byramji','jamsetji','dorabji','ratanji','hormasji','franjee','nowrojee','mervanji','lalchand','mohanchand','devraj','nagappa','howard','james'})
KNOWN_SURNAMES = ({s for s in KNOWN_SURNAMES if s not in {"caterpillar", "bofors", "butto"}} | {"newton", "shockley", "saran", "advani", "bachchan", "mafatlal", "piramal", "curie"})
ORG_INSTITUTION_ALLOW = {
    "bank of india", "bank of england", "bank of baroda", "bank of china", "bank of japan", "bank of france",
    "state bank of india", "central bank of india", "reserve bank of india", "punjab national bank",
    "united bank of india", "imperial bank of india", "central bank", "steel authority of india",
    "oil and natural gas corporation", "life insurance corporation", "food corporation of india",
    "association of india", "institute of technology", "university of", "port of london", "taj mahal",
}

STORY_GENERIC_SINGLE = {
    "out", "in", "on", "up", "it", "as", "at", "to", "by", "or", "an", "be", "so", "no", "go", "do", "we", "he", "us",
    "hotel", "hotels", "internet", "advertising", "boxes", "box", "bank", "banks", "oil", "gas", "soap", "buses", "bus",
    "cars", "car", "pen", "pens", "silk", "tea", "steel", "cotton", "iron", "sugar", "salt", "time", "life", "world",
    "history", "story", "brand", "business", "market", "money", "work", "way", "day", "year", "years", "man", "men",
    "woman", "women", "people", "things", "thing", "place", "name", "names", "point", "part", "end", "side", "hand",
    "eye", "big", "small", "new", "old", "good", "best", "first", "last", "one", "two", "three", "four", "five",
    "home", "house", "water", "fire", "air", "land", "food", "paper", "book", "books", "film", "films", "song",
    "music", "game", "games", "ball", "balls", "play", "works", "power", "light", "ship", "ships", "train", "trains",
    "railway", "railways", "airline", "airlines", "aviation", "hospital", "hospitals", "delivery", "export", "exports",
    "import", "imports", "metal", "metals", "cola", "bicycle", "courier", "looms", "loom", "medicines", "medicine",
    "script", "typewriter", "gramophone", "ballot", "basement", "stag", "tomatoes", "hours", "hour", "merchant",
    "merchants", "merchandise", "commodities", "commodity", "fmcg", "pre-1947", "cinema", "cinemas", "movies",
    "movie", "theatre", "theatres", "theater", "theaters", "education", "agriculture", "defence", "defense",
    "manufacturing", "logistics", "communication", "communications", "culture", "global", "india", "indian",
    "british", "america", "american", "europe", "european", "china", "chinese", "japan", "japanese", "russia",
    "german", "germany", "france", "french", "england", "english", "london", "bombay", "madras", "calcutta", "delhi",
    "mumbai", "bengal", "punjab", "gujarat", "kerala", "tamil", "madras", "colonel", "maharaja", "maharajas", "nawab",
    "raja", "rajas", "king", "queen", "prince", "princess", "duke", "sardar", "mahatma", "swami", "guru", "baba",
    "sahib", "babu", "lala", "seth", "chhotalal", "gaslight", "electric", "electricity", "mobile", "digital",
    "computer", "computers", "software", "semiconductor", "steel", "petroleum", "energy", "chemical", "chemicals",
    "pharma", "pharmaceutical", "fertilizer", "fertilisers", "cement", "paint", "paints", "tyre", "tyres", "plastic",
    "plastics", "paper", "packaging", "printing", "press", "news", "newspaper", "newspapers", "publishing", "media",
    "entertainment", "fashion", "apparel", "garment", "garments", "textile", "textiles", "jute", "wool", "leather",
    "footwear", "shoe", "shoes", "jewellery", "jewelry", "diamond", "gold", "silver", "copper", "zinc", "aluminium",
    "gas", "petrol", "diesel", "kerosene", "lpg", "cooking", "kitchen", "soap", "detergent", "toothpaste", "shampoo",
    "cream", "powder", "biscuit", "biscuits", "chocolate", "confectionery", "ice", "icecream", "milk", "dairy",
    "soda", "soft", "drink", "drinks", "beer", "liquor", "whisky", "whiskey", "rum", "gin", "wine", "alcohol",
    "tobacco", "cigarette", "cigarettes", "bidi", "bidis", "matchbox", "matches", "match", "fireworks", "crackers",
    "toy", "toys", "doll", "dolls", "pencil", "pencils", "pen", "pens", "ink", "paper", "notebook", "books",
    "african", "britain", "cements", "recipe", "wave", "california", "monsoon", "mughal", "nuclear", "coffeehouses", "circus", "einstein", "guns", "gambler", "budget", "famine", "atlas", "bullock-cart satellite dish", "imperial gazetteer of india", "curious", "mystery", "forgotten", "untold", "unknown", "incredible", "amazing", "strange", "stranger", "secret",
    "hidden", "lost", "rise", "fall", "decline", "growth", "boom", "bust", "making", "building", "growing", "inside",
    "behind", "beyond", "between", "among", "across", "around", "after", "before", "during", "under", "over",
}


STORY_GENERIC_SINGLE.update({
    "laboratories", "labs", "aircraft", "insulin", "java", "jeeps", "oven", "nifty", "partition", "pigmy", "pure",
    "congress", "boyce", "cama", "minal", "coca", "thums", "glucon", "adolf", "huff", "tony", "rudolf", "travancore",
    "mahad", "danish", "goan", "brazilian", "pakistani", "scotland", "nigeria", "uganda", "mauritius", "kuwait",
    "panama", "pradesh", "uttar", "madhya", "malabar", "deccan", "institute", "hindi", "urdu", "airways", "aero",
    "air", "anglo", "british", "indian", "bengali", "gujarati", "marwari", "parsi", "parsis", "jain", "jains", "hindu",
    "muslim", "christian", "sikh", "sikhs", "jewish", "jews", "tibetan", "nepali", "afghan", "iranian", "persian",
    "turkish", "arab", "arabic", "russian", "polish", "italian", "spanish", "portuguese", "dutch", "swedish", "swiss",
    "austrian", "belgian", "canadian", "australian", "korean", "vietnamese", "indonesian", "malaysian", "thai",
    "philippine", "filipino", "mexican", "brazil", "argentina", "chile", "peru", "colombia", "venezuela", "egypt",
    "kenya", "ghana", "morocco", "algeria", "tunisia", "ethiopia", "sudan", "congo", "zambia", "zimbabwe",
    "lanka", "nepal", "bhutan", "myanmar", "burma", "burmese", "siam", "thailand", "vietnam", "cambodia",
    "laos", "philippines", "indonesia", "malaysia", "singapore", "hong", "taiwan", "mongolia", "tibet", "korea",
    "mississippi", "new", "upper", "western", "eastern", "northern", "southern",
    "central", "united", "states", "state", "nation", "national", "global", "world", "international",
})
STORY_GENERIC_SINGLE.update({"curie", "ayurveda", "ayurvedic"})
STORY_GENERIC_SINGLE.discard("duke")

def valid_person_strict(name, title_brand_words=None):
    if not name:
        return False
    n = re.sub(r"^(?:Sir|Dr|Mr|Mrs|Shri|Sri|Smt|Prof|Justice|Babu)\.?\s+", "", str(name).replace("\u2019", "'").strip(), flags=re.I)
    n = re.sub(r"\s+", " ", n).strip()
    ws = n.split()
    if len(ws) not in (2, 3):
        return False
    w0 = ws[0].lower().rstrip(".")
    is_init0 = bool(re.match(r"^[A-Z]\.$", ws[0]))
    if not is_init0 and w0 not in COMMON_FIRST_NAME_WORDS:
        return False
    last = ws[-1].lower().rstrip(".")
    if len(last) < 3 or not last[0].isalpha():
        return False
    person_last_bad = (EXTRA_COMMON_NOUN_WORDS - {"lord", "duke"}) | GENERIC_NOUN_SUBJ | CORP_WORDS_STRICT | STORY_GENERIC_SINGLE | {
        "college", "institute", "school", "university", "academy", "vibhushan", "comics", "irrigation", "metalics",
        "metallics", "luxmi", "laxmi", "pocket", "pumps", "windlass", "theatre", "theatres", "cinema", "hospital",
        "colony", "society", "temple", "mission", "camp", "garden", "gardens", "road", "street", "bazaar", "station",
        "port", "bridge", "tower", "palace", "durbar", "darbar", "court", "baradari", "qila", "garh", "nagar",
        "pur", "abad", "ganj", "khana", "mahal", "bagh", "wadi", "pada", "pet", "ghat", "taluka", "district",
        "company", "limited", "ltd", "corporation", "bank", "banks", "press", "industries", "trading", "agency",
        "cooperative", "union", "party", "front", "league", "congress", "assembly", "parliament", "senate", "committee",
        "board", "commission", "authority", "ministry", "department", "bureau", "office", "society", "club", "sangh",
        "samaj", "mandal", "sabha", "trust", "foundation", "charity", "fund", "corps", "regiment", "army", "navy",
        "air force", "police", "battalion", "division", "brigade", "force", "forces", "squadron", "fleet",
        "bookseller", "seller", "maker", "builder", "owner", "founder", "driver", "worker", "farmer", "trader",
        "shopkeeper", "carpenter", "blacksmith", "weaver", "baker", "butcher", "tailor", "goldsmith", "mason",
        "barber", "priest", "monk", "soldier", "general", "admiral", "captain", "colonel", "lieutenant", "major",
        "commander", 
    }
    if last in person_last_bad or last in ("the", "a", "an", "and", "or", "of", "for", "to", "in", "on", "at", "by", "with", "from", "his", "her", "their", "this", "that", "which", "who", "museum", "container", "interface", "church", "cathedral", "hotel", "factory"):
        return False
    if title_brand_words and last in title_brand_words:
        return False
    if last in COMMON_FIRST_NAME_WORDS and last not in KNOWN_SURNAMES:
        return False
    for w in ws[1:-1]:
        wl = w.lower().rstrip(".")
        if re.match(r"^(?:[A-Z]\.)+$", w) or wl in DYNAMIC_GIVEN_NAMES:
            continue
        if wl in CONNECTOR_WORDS or wl in CLAUSE_WORDS or wl in EXTRA_COMMON_NOUN_WORDS or wl in STORY_GENERIC_SINGLE:
            return False
        if not w[0].isupper():
            return False
    if re.search(r"[^A-Za-z.\s-]", n):
        return False
    return True


def find_persons_in_text(text, title_brand_words=None, known_given=None):
    global DYNAMIC_GIVEN_NAMES
    text = (text or "").replace("\u2019", "'")
    # Dynamic given-name support: capitalized tokens appearing mid-sentence in this text (not sentence starters)
    local_dynamic = set(known_given or set())
    for m in re.finditer(r"(?<![A-Za-z])([A-Z][a-z]{3,})(?![A-Za-z])", text):
        w = m.group(1)
        wl = w.lower()
        pre = text[max(0, m.start() - 3):m.start()]
        # mid-sentence = preceded by space whose preceding non-space char is not '.' '!' '?' or start/newline
        j = m.start() - 1
        while j >= 0 and text[j] == " ":
            j -= 1
        if j < 0 or text[j] in ".!?\n":
            continue
        if wl in EXTRA_COMMON_NOUN_WORDS or wl in GENERIC_NOUN_SUBJ or wl in CORP_WORDS_STRICT or wl in STORY_GENERIC_SINGLE or wl in CLAUSE_WORDS or wl in BAD:
            continue
        local_dynamic.add(wl)
    DYNAMIC_GIVEN_NAMES = set(DYNAMIC_GIVEN_NAMES) | local_dynamic

    tok_re = re.compile(r"(?<![A-Za-z])(?:[A-Z]\.(?:\s*[A-Z]\.)*|[A-Z][a-z]{1,})(?![A-Za-z])")
    tokens = [(m.group(0), m.start(), m.end()) for m in tok_re.finditer(text)]
    out, seen = [], set()

    def span_clean_sub(sub):
        # remove legitimate initials like "A. " or "M.A. " then ensure no '.' remains
        cleaned = re.sub(r"\b[A-Z]\.(?:\s*[A-Z]\.)*", "", sub)
        return "." not in cleaned

    for i in range(len(tokens)):
        # if a valid 3-word person starts at i, emit it and prefer it over 2-word prefix
        emitted3 = False
        if i + 3 <= len(tokens):
            st = tokens[i:i + 3]
            sub = text[st[0][1]:st[-1][2]]
            if not re.search(r"\s{2,}|\n|[,;:!?()&]", sub) and span_clean_sub(sub):
                ws = sub.split()
                if len(ws) == 3:
                    cand = " ".join(ws)
                    cc = re.sub(r"^(?:Sir|Dr|Mr|Mrs|Shri|Sri|Smt|Prof|Justice)\.?\s+", "", cand, flags=re.I)
                    if valid_person_strict(cc, title_brand_words) and cc not in seen:
                        seen.add(cc)
                        out.append(cc)
                        emitted3 = True
        if emitted3:
            continue
        if i + 2 <= len(tokens):
            st = tokens[i:i + 2]
            sub = text[st[0][1]:st[-1][2]]
            if not re.search(r"\s{2,}|\n|[,;:!?()&]", sub) and span_clean_sub(sub):
                ws = sub.split()
                if len(ws) == 2:
                    cand = " ".join(ws)
                    cc = re.sub(r"^(?:Sir|Dr|Mr|Mrs|Shri|Sri|Smt|Prof|Justice)\.?\s+", "", cand, flags=re.I)
                    # avoid emitting 'John Stith' if 'John Stith Pemberton' exists in text later/earlier at same pos
                    if valid_person_strict(cc, title_brand_words) and cc not in seen:
                        seen.add(cc)
                        out.append(cc)
    return out


def gen_questions(r, surname_like):
    global DYNAMIC_GIVEN_NAMES
    DYNAMIC_GIVEN_NAMES = set()
    title = str(r["title"]).replace("\u2019", "'").replace("\u2018", "'")
    bp = str(r["bp"]).replace("\u2019", "'").replace("\u2018", "'")
    cat, tags, fm = r["cat"], r["tags"], r["fm"]
    desc = (r.get("desc") or "").replace("\u2019", "'")
    taghay = " ".join(tags).lower()
    tagset = {t.lower().strip() for t in tags}
    city_lowers = {c.lower() for c in CITY_NAMES} | {
        "new york", "new delhi", "south africa", "south america", "east africa", "central asia", "andhra pradesh",
        "uttar pradesh", "madhya pradesh", "tamil nadu", "west bengal", "hong kong", "united states", "united kingdom",
    }

    freq_cache, cap_cache = {}, {}

    def fq(phrase):
        if phrase not in freq_cache:
            freq_cache[phrase] = _freq_word(bp, phrase)
        return freq_cache[phrase]

    def cap_freq(phrase):
        if phrase not in cap_cache:
            cap_cache[phrase] = len(re.findall(r"(?<![A-Za-z])" + re.escape(phrase) + r"(?![A-Za-z])", bp))
        return cap_cache[phrase]

    def is_local_surname(base):
        bl = base.lower()
        if bl.endswith("s"):
            sing = bl[:-1]
            if sing in KNOWN_SURNAMES or len(re.findall(r"\b[A-Z][a-z]{2,}\s+" + re.escape(sing.title()) + r"\b", bp)) >= 2:
                return True
        pat = re.compile(r"\b([A-Z][a-z]{2,})\s+" + re.escape(base) + r"\b")
        givens = {m.group(1).lower() for m in pat.finditer(bp) if m.group(1).lower() in COMMON_FIRST_NAME_WORDS}
        return len(givens) >= 2

    def is_local_given_name(base):
        # base followed by surname-like capitalized word at least 2 times (e.g. Ardeshir Godrej)
        pat = re.compile(r"\b" + re.escape(base) + r"\s+([A-Z][a-z]{3,})\b")
        sur_hits = sum(1 for m in pat.finditer(bp) if m.group(1).lower() in KNOWN_SURNAMES)
        all_hits = len(pat.findall(bp))
        return sur_hits >= 2 or all_hits >= 4

    pron_cache = {}
    def has_person_pronouns(base):
        if " " in base:
            return False
        if base not in pron_cache:
            cnt = len(re.findall(r"" + re.escape(base) + r"[^.]{0,70}(?:he|his|him)", bp, re.I)) + len(re.findall(r"(?:he|his|him)[^.]{0,70}" + re.escape(base) + r"", bp, re.I))
            pron_cache[base] = cnt >= 2
        return pron_cache[base]

    # 1. Curated front-matter questions (human/curated, highest quality)
    uqs_raw = []
    for q in (fm.get("questions") or []):
        q0 = str(q)
        uqs_raw.append(q0)
    qz = fm.get("quiz")
    if qz and qz.get("question"):
        uqs_raw.append(str(qz["question"]))
    if title.strip().endswith("?") and title.strip() not in uqs_raw:
        uqs_raw.append(title.strip())

    # 2. Clean label for story-level fallback chips (never truncated mid-phrase)
    head = head_of(title)
    if ":" in title:
        pre_colon = title.split(":", 1)[0].strip()
        lbl_full = pre_colon if len(pre_colon) >= 8 else title.strip()
    else:
        lbl_full = title.strip()
    lbl_full = re.sub(r"\s+", " ", lbl_full).strip().rstrip(".,:;")
    if len(lbl_full) > 105:
        c0 = lbl_full.split(",")[0].strip()
        if len(c0) >= 14:
            lbl_full = c0
        else:
            lbl_full = lbl_full[:100].rsplit(" ", 1)[0].rstrip(" ,:;")
    lbl_short = lbl_full
    if len(lbl_short) > 58:
        c_short = lbl_short.split(",")[0].strip()
        if 10 <= len(c_short) <= 58:
            lbl_short = c_short
        elif ":" in lbl_short and len(lbl_short.split(":", 1)[0].strip()) >= 8:
            lbl_short = lbl_short.split(":", 1)[0].strip()
    lbl_short = re.sub(r"\s+(?:and|the)$", "", lbl_short, flags=re.I).strip(" ,:;") or lbl_full

    # Title brand words to exclude as person surnames (e.g. Fabindia in Kailash Fabindia)
    head_brand_words = {w.lower() for w in re.findall(r"[A-Za-z]{3,}", head.split(":")[0])} if not re.match(r"^(The|A|An|How|Why|What|When|Before|After|From)\b", head) else set()
    extra_head_words = set()
    if ":" in title:
        pre_c = title.split(":", 1)[0].strip()
        if 1 <= len(pre_c.split()) <= 3 and pre_c[0].isupper() and pre_c.lower() not in GENERIC_NOUN_SUBJ and pre_c.lower() not in ("the story of", "the rise of"):
            extra_head_words = {w.lower() for w in pre_c.split() if len(w) >= 4 and w[0].isupper()}
    title_brand_words = (head_brand_words | extra_head_words) - {w for w in ("maharaja", "merchants", "bankers", "poets") }

    # 3. Clean people from title and body
    title_persons = []
    for P in find_persons_in_text(title, title_brand_words):
        if P not in title_persons:
            title_persons.append(P)
    person_in_title = title_persons[0] if title_persons else None
    title_person_parts = {w.lower() for P in title_persons for w in P.split()}
    title_brand_words = title_brand_words - title_person_parts

    body_persons_scored = []
    seen_p = set()
    for P in find_persons_in_text(bp, title_brand_words):
        if P in seen_p:
            continue
        seen_p.add(P)
        ec_full = cap_freq(P)
        ws_p = P.split()
        short_p = f"{ws_p[0]} {ws_p[-1]}" if len(ws_p) == 3 else P
        ec_short = cap_freq(short_p)
        last_c = cap_freq(ws_p[-1])
        ec = max(ec_full, ec_short) if len(ws_p) == 3 else ec_full
        if len(ws_p) == 3 and ec_short >= ec_full and ec_short >= 1:
            P_eff = short_p
        else:
            P_eff = P
        if ec < 1 or (ec < 2 and last_c < 3):
            continue
        last_w = P.split()[-1].lower()
        # person surname should not be a title brand word, nor a known corporate suffix
        if last_w in title_brand_words:
            continue
        role_near = near(bp, P, r"found|establish|start|built|build|set up|bought|launch|manage|led|head|chairman|director|owner|partner|brother|son|father|husband|wife|daughter|born|died|moved|arrived|came|joined|left|retired|sold|created|wrote|invented|discovered|worked|studied|trained|appointed|elected|won|lost|married|named|funded|invested", 260)
        in_d = P.lower() in desc.lower()
        in_t = P in title
        if not (in_t or in_d or role_near or ec >= 4):
            continue
        sc = min(ec, 12) + (40 if in_t else 0) + (25 if in_d else 0) + (15 if role_near else 0)
        if P in (bp[:1200] or ""):
            sc += 8
        if P_eff not in [x[1] for x in body_persons_scored]:
            body_persons_scored.append((-sc, P_eff))
    body_persons_scored.sort()
    body_persons = [P for _, P in body_persons_scored]
    body_persons_relaxed = list(body_persons)
    for P in find_persons_in_text(bp, title_brand_words):
        ws_p = P.split()
        P_use = f"{ws_p[0]} {ws_p[-1]}" if len(ws_p) == 3 and cap_freq(f"{ws_p[0]} {ws_p[-1]}") >= 1 else P
        if P_use not in body_persons_relaxed and cap_freq(P_use) >= 1 and cap_freq(ws_p[-1]) >= 2:
            body_persons_relaxed.append(P_use)

    # 4. Clean multi-word title brands (runs + windows so Origin of Asian Paints -> Asian Paints)
    mtb_pool = []
    for run_m in re.finditer(r"\b[A-Z][A-Za-z0-9&'-]+(?: [A-Z][A-Za-z0-9&'-]+){0,4}", title):
        run_str = run_m.group(0).strip()
        run_str = re.sub(r"'s$", "", run_str)
        run_str = run_str.rstrip("'")
        ws_r = run_str.split()
        # full run and windows of size 2..4 that do not start with connector words
        cand_lens = list(range(min(4, len(ws_r)), 1, -1))
        for clen in cand_lens:
            for st in range(0, len(ws_r) - clen + 1):
                sub_ws = ws_r[st:st + clen]
                if sub_ws[0].lower() in ("of", "and", "the", "for", "in", "on", "at", "to", "from", "by", "with"):
                    continue
                cand_s = " ".join(sub_ws)
                if cand_s not in mtb_pool:
                    mtb_pool.append(cand_s)
    for c in extract_phrases(head) + extract_phrases(title):
        c0 = re.sub(r"'s$", "", c).rstrip("'")
        if c0 not in mtb_pool and " " in c0:
            mtb_pool.insert(0, c0)

    multi_title_brands = []
    for c in mtb_pool:
        if valid_person_strict(c, title_brand_words):
            continue
        if c.lower() in city_lowers or " and " in c.lower() or "ki" in [w.lower() for w in c.split()]:
            continue
        if "'s" in c:
            continue
        if any(w.lower() in BAD_PHRASE_PREPS or w.lower() in CLAUSE_WORDS or w.lower() in ("who", "which", "never", "always", "every", "all", "more", "most", "less", "said", "asked", "took", "made", "became") for w in c.split()):
            continue
        if c.lower().startswith(("the ", "a ", "an ", "how ", "what ", "why ", "when ", "before ", "after ", "from ")):
            continue
        if c.lower() in STORY_GENERIC_SINGLE or c.lower() in GENERIC_NOUN_SUBJ:
            continue
        ws = c.split()
        first_w = ws[0].lower()
        if first_w in ("bank", "gas", "bus", "soap", "ice", "iron", "hotel", "guns", "acid", "home", "birth", "gun", "bit", "bill", "origin", "story", "rise", "fall", "history", "making"):
            continue
        ci = fq(c)
        cc = cap_freq(c)
        min_need = 1 if (len(title) < 48 and c.lower() in title.lower() and c in title) else 2
        if cc < min_need or cc < 0.7 * ci:
            continue
        if not valid_brand_candidate(c, surname_like, is_head=True):
            continue
        if not in_title_word(c, head) and not near(bp, c, r"brand|company|firm|bank|newspaper|founded|manufacturer", 160):
            continue
        # prefer phrase that appears in head or first part of title
        if c not in multi_title_brands:
            multi_title_brands.append(c)
    # sort multi_title_brands by head membership, then word length desc (longer specific org first), then title position
    def mtb_rank(c):
        in_head = 0 if in_title_word(c, head) else 1
        # skip generic head like 'Origin of' handled above
        pos = title.find(c)
        return (in_head, pos if pos >= 0 else 999, -len(c))
    multi_title_brands.sort(key=mtb_rank)
    # drop candidates that are a prefix+of partial of a longer candidate in list
    multi_title_brands = [c for c in multi_title_brands if not any(o.lower() != c.lower() and o.lower().startswith(c.lower() + " of ") for o in multi_title_brands)]

    # Possessive brand from title (Duke's, Levi's, McDowell's)
    poss_subj = None
    raw_pre_colon = title.split(":", 1)[0].strip()
    m_poss = re.match(r"^([A-Z][a-z]+'s)\b", raw_pre_colon)
    if m_poss:
        pb = m_poss.group(1)
        pb_base = strip_poss(pb).lower()
        if pb.lower() in KEEP_POSS_BRANDS or (cap_freq(pb) >= 3 and near(bp, strip_poss(pb), r"brand|company|soft drink|beverage|product|bottl|whisky|soap", 200)):
            if pb_base not in ("gandhi", "einstein"):
                poss_subj = pb

    # Single-word clean brands (title words)
    strong_brand_ctx = r"brand|company|firm|business|founded|established|incorporated|manufacturer|manufactures|manufactured|product|factory|sells|sold|bottling|distillery|detergent|soap|paint|tyre|biscuit|chocolate|television|scooter|motorcycle|bank|newspaper"

    def single_brand_ok(e, in_tags=False):
        base = strip_poss(e)
        bl = base.lower()
        is_poss_brand_base = bool(poss_subj and bl == strip_poss(poss_subj).lower())
        if len(base) < 3 or bl in STORY_GENERIC_SINGLE or bl in GENERIC_NOUN_SUBJ or bl in COMMON_NON_BRAND_SINGLE or (bl in EXTRA_COMMON_NOUN_WORDS and not is_poss_brand_base):
            return False
        firm_amp_top = bool(re.search(r"\b" + re.escape(base) + r"\s*(?:&|and)\s+(?:Company|Co\.|Sons|Brothers)\b", bp))
        if bl in COMMON_FIRST_NAME_WORDS or (bl in KNOWN_SURNAMES and bl not in tagset and not firm_amp_top):
            return False
        if bl in title_person_parts and not in_tags:
            return False
        firm_amp = bool(re.search(r"\b" + re.escape(base) + r"\s*(?:&|and)\s+(?:Company|Co\.|Sons|Brothers)\b", bp))
        if is_local_surname(base) and not in_tags and not firm_amp:
            return False
        if is_local_given_name(base) and not firm_amp:
            return False
        if has_person_pronouns(base) and not firm_amp and not in_tags:
            return False
        if not valid_brand_candidate(base, surname_like, is_head=True):
            return False
        if not (bl in KNOWN_GLOBAL_BRANDS if "KNOWN_GLOBAL_BRANDS" in globals() else False):
            cc = cap_freq(base)
            ci = fq(base)
            min_cc = 2 if in_tags else 3
            if cc < min_cc or cc < (0.45 if in_tags else 0.7) * ci:
                return False
        if not in_tags and not near(bp, base, strong_brand_ctx, 180):
            return False
        return True

    single_title_brands = []
    for pb in ([poss_subj] if poss_subj else []):
        base = strip_poss(pb)
        if cap_freq(base) >= 2:
            single_title_brands.append(pb)
    for m in re.finditer(r"(?<![A-Za-z])([A-Z][A-Za-z0-9&-]{2,})(?![A-Za-z])", title):
        t = m.group(1)
        prev_chunk = title[:m.start()].rstrip()
        prev_tok = re.split(r"[\s,:;()]", prev_chunk)[-1].strip("'’") if prev_chunk else ""
        if prev_tok and re.match(r"^[A-Z][A-Za-z0-9&'-]+$", prev_tok) and prev_tok.lower() not in ("the", "of", "and", "for"):
            pair = prev_tok + " " + t
            # only skip if pair is a real recurring phrase in body (e.g. Forest Essentials), not headline verb + brand (Priced Infosys)
            if cap_freq(pair) >= 2 and cap_freq(pair) >= 0.5 * max(1, cap_freq(t)):
                continue
        if t in single_title_brands:
            continue
        if cat == "culture" and t.lower() not in tagset and t.lower() not in ("coca-cola",):
            continue
        if single_brand_ok(t, t.lower() in tagset):
            single_title_brands.append(t)

    # Single-word brands prominent in body lead (not in title), e.g. Allwyn on Nizam's factory story
    body_single_brands = []
    title_words_all = {w.lower() for w in re.findall(r"[A-Za-z]{3,}", title)}
    person_tokens_all = {w.lower() for P in body_persons_relaxed for w in P.split()}
    for m in re.finditer(r"(?<![A-Za-z])([A-Z][A-Za-z0-9&]{3,})(?![A-Za-z])", bp[:2600]):
        t = m.group(1)
        tl = t.lower()
        if t in body_single_brands or (tl in title_words_all and tl not in tagset):
            continue
        if tl in STORY_GENERIC_SINGLE or tl in COMMON_FIRST_NAME_WORDS or tl in KNOWN_SURNAMES or tl in city_lowers or tl in EXTRA_COMMON_NOUN_WORDS:
            continue
        if tl in person_tokens_all or is_local_given_name(t) or is_local_surname(t) or has_person_pronouns(t):
            continue
        # skip fragments of hyphenated or two-word brands (Dazs in Haagen-Dazs, Rooh in Rooh Afza)
        hyphen_part = len(re.findall(r"[A-Za-z]-(?:" + re.escape(t) + r")\b", bp))
        if hyphen_part >= 1 and hyphen_part >= 0.25 * max(1, cap_freq(t)):
            continue
        cc = cap_freq(t)
        ci = fq(t)
        if cc < 4 or cc < 0.85 * ci:
            continue
        # preceded by capitalized word >= 3 times in body -> part of multi-word brand
        prev_caps = re.findall(r"\b([A-Z][a-z]{2,})\s+" + re.escape(t) + r"\b", bp)
        prev_non_stop = [w for w in prev_caps if w.lower() not in ("the", "and", "for", "with", "from", "that", "this")]
        if len(prev_non_stop) >= max(3, int(0.5 * cc)):
            continue
        if not valid_brand_candidate(t, surname_like, is_head=True):
            continue
        if near(bp, t, strong_brand_ctx, 150):
            body_single_brands.append(t)
        if len(body_single_brands) >= 5:
            break

    # Extra title-entity fallback: last capitalized token of title if it recurs in body and has brand context
    tail_toks = re.findall(r"(?<![A-Za-z])([A-Z][A-Za-z0-9&-]{2,})(?![A-Za-z])", title)
    for t in reversed(tail_toks):
        tl = t.lower()
        if tl in STORY_GENERIC_SINGLE or tl in ("mystery", "curious", "forgotten", "story", "rise", "fall", "colonels"):
            continue
        if t not in single_title_brands and cap_freq(t) >= 1 and not valid_person_strict(t) and not is_local_surname(t):
            if near(bp, t, r"brand|company|product|drink|soft drink|paint|cola|recipe|tonic|beverage|invented|created|formulat|launched|founded|named", 220):
                single_title_brands.append(t)
                break

    multi_body_orgs = extract_multi_org_candidates(bp, title, head, min_freq=2 if len(bp) < 4500 else 3, desc=desc)
    # Filter body orgs for clean last tokens and no person names
    multi_body_orgs_clean = []
    for b in multi_body_orgs:
        if b.lower() in city_lowers or b.lower() in STORY_GENERIC_SINGLE:
            continue
        if valid_person_strict(b, title_brand_words):
            continue
        if b not in multi_body_orgs_clean:
            multi_body_orgs_clean.append(b)

    # Primary subject
    subj, subj_kind = None, "story"
    stripped_head = clean_phrase_candidate(re.sub(r"^(?:Before|After|Inside|Behind)\s+", "", re.sub(r"^The Story of\s+", "", head, flags=re.I), flags=re.I))

    if poss_subj:
        subj, subj_kind = poss_subj, "brand"
    elif head_valid := (
        head and len(head_clean := clean_phrase_candidate(head)) <= 36
        and bool(re.match(r"^[A-Z0-9]", head_clean))
        and not head_clean.lower().startswith(("the ", "how ", "what ", "why ", "before ", "from ", "when ", "a ", "an "))
        and len(head_clean.split()) <= 4 and " and " not in head_clean.lower()
        and head_clean.lower() not in STORY_GENERIC_SINGLE and head_clean.lower() not in GENERIC_NOUN_SUBJ and head_clean.lower() not in city_lowers
        and not valid_person_strict(head_clean, title_brand_words)
        and not is_generic_subj_name(head_clean.lower())
        and valid_brand_candidate(strip_poss(head_clean), surname_like, is_head=True)
        and (cap_freq(strip_poss(head_clean)) >= 3 or multi_title_brands)
    ):
        subj, subj_kind = strip_poss(head_clean) if " " in head_clean else head_clean, "brand"
    elif multi_title_brands:
        subj, subj_kind = multi_title_brands[0], "brand"
    elif single_title_brands and cat != "clusters":
        subj, subj_kind = strip_poss(single_title_brands[0]) if single_title_brands[0] == poss_subj else single_title_brands[0], "brand"
        if poss_subj and subj == strip_poss(poss_subj):
            subj = poss_subj
    elif person_in_title and (cat == "founders" or not multi_body_orgs_clean):
        subj, subj_kind = person_in_title, "person"
    elif cat == "clusters":
        place_cand = re.sub(r"'s\b.*$", "", stripped_head).strip()
        place_cand = place_cand.split()[0] if place_cand.split() and place_cand.split()[0].lower() not in STORY_GENERIC_SINGLE else place_cand
        if place_cand.lower() in city_lowers or (place_cand and len(place_cand) >= 4 and near(bp, place_cand, r"cluster|hub|district|town|industry|mills", 200)):
            subj, subj_kind = place_cand, "place"
        elif multi_body_orgs_clean:
            subj, subj_kind = multi_body_orgs_clean[0], "brand"
    elif body_persons and cat == "founders":
        subj, subj_kind = body_persons[0], "person"
    elif multi_body_orgs_clean and cat in ("markets", "brands", "tech", "founders"):
        subj = multi_body_orgs_clean[0]
        subj_kind = "brand"
    elif body_single_brands and cat in ("brands", "tech", "markets"):
        subj, subj_kind = body_single_brands[0], "brand"
    elif body_persons and cap_freq(body_persons[0].split()[-1]) >= 4 and cat in ("founders", "brands"):
        # only if person is clearly central (in desc or high cap freq)
        if body_persons[0].lower() in desc.lower() or cap_freq(body_persons[0]) >= 5:
            subj, subj_kind = body_persons[0], "person"
    elif person_in_title:
        subj, subj_kind = person_in_title, "person"

    NO_GET_STARTED = {"lpg", "upi", "us-64", "ice", "tobacco", "central bank", "state bank", "imperial bank", "union bank", "gas", "bank"}

    def allow_get_started(name):
        d = strip_poss(name).lower()
        dl = name.lower()
        if dl in NO_GET_STARTED or d in NO_GET_STARTED or dl in STORY_GENERIC_SINGLE or d in STORY_GENERIC_SINGLE:
            return False
        if d in KNOWN_SURNAMES and " " not in d:
            return False
        if (is_generic_subj_name(d) and name.lower() not in KEEP_POSS_BRANDS) or dl in city_lowers:
            return False
        if "gazetteer" in dl or dl in ("happy birthday", "kingdom of spices", "silver gambler", "you need") or dl.startswith("you "):
            return False
        if " " not in d:
            min_cf = 2 if in_title_word(strip_poss(name), title) else 3
            if cap_freq(strip_poss(name)) < min_cf and strip_poss(name) not in multi_title_brands:
                return False
        if dl in ("east india", "south sea", "isle of dogs", "fleet management", "back bay reclamation", "durand cup", "come september") or re.search(r"\b(ministry of|department of|commissioner of|secretary of|controller of|government of|making of|evolution of|history of)\b", dl) or dl.endswith(" development") or dl.endswith(" huf"):
            return False
        if re.search(r"\b(nationalisation|nationalization|market|policy|scheme|act|crisis|war|reforms|banking|industry)\b$", dl):
            return False
        if re.search(r"^(?:the\s+)?(?:home|birth|history|rise|fall|mystery|story)\b", dl):
            return False
        return True

    qs_core, qs_secondary, qs_tail = [], [], []
    KEEP_POSS = KEEP_POSS_BRANDS | {poss_subj.lower()} if poss_subj else set(KEEP_POSS_BRANDS)

    def disp_name(name):
        s = name.strip()
        return s if s.lower() in KEEP_POSS else strip_poss(s)

    def core_q_ok_simple(q):
        if "—" in q or "–" in q or not q.endswith("?"):
            return False
        m_gs0 = re.search(r"^How did (.+) get started\?$", q)
        if m_gs0:
            nm0 = m_gs0.group(1)
            if valid_person_strict(strip_poss(nm0)) or strip_poss(nm0).lower() in STORY_GENERIC_SINGLE or nm0.lower() in ("central bank", "state bank", "bank"):
                return False
        m_br0 = re.search(r"^How did (.+) (?:build and grow its brand|popular with consumers)\?$", q)
        if m_br0 and (valid_person_strict(strip_poss(m_br0.group(1))) or strip_poss(m_br0.group(1)).lower() in STORY_GENERIC_SINGLE):
            return False
        return True

    subject_tries = []
    def add_try(cs, ck):
        if cs and (cs, ck) not in subject_tries:
            subject_tries.append((cs, ck))
    if subj:
        add_try(subj, subj_kind)
    if poss_subj:
        add_try(poss_subj, "brand")
    if person_in_title:
        add_try(person_in_title, "person")
    for b in multi_title_brands[:3]:
        add_try(b, "brand")
    for b in single_title_brands[:3]:
        add_try(strip_poss(b) if b != poss_subj else b, "brand")
    for P in body_persons[:3]:
        add_try(P, "person")
    for b in multi_body_orgs_clean[:3]:
        add_try(b, "brand")
    for b in body_single_brands[:3]:
        add_try(b, "brand")
    if cat == "clusters":
        pc = re.sub(r"'s\b.*$", "", stripped_head or "").strip()
        pc1 = pc.split()[0] if pc.split() else pc
        if pc1 and pc1.lower() not in STORY_GENERIC_SINGLE:
            add_try(pc1, "place")

    qs_core, qs_secondary, qs_tail = [], [], []
    subj_person = False

    for try_subj, try_kind in subject_tries:
        subj = try_subj
        subj_kind = try_kind
        qs_core, qs_tail = [], []
        subj_person = (subj_kind == "person") and bool(subj) and valid_person_strict(subj)
        subj_ok_brand = (
            bool(subj) and subj_kind == "brand" and not subj_person
            and not valid_person_strict(strip_poss(subj))
            and strip_poss(subj).lower() not in STORY_GENERIC_SINGLE
            and strip_poss(subj).lower() not in KNOWN_SURNAMES and strip_poss(subj).lower() not in COMMON_FIRST_NAME_WORDS
            and subj.lower() not in city_lowers
            and (valid_brand_candidate(strip_poss(subj), surname_like, is_head=True) or (poss_subj and subj.lower() == poss_subj.lower()))
        )
        if subj_ok_brand and " " not in strip_poss(subj):
            sb_base = strip_poss(subj)
            if not single_brand_ok(sb_base, sb_base.lower() in tagset) and sb_base.lower() not in {x.lower() for x in single_title_brands} and sb_base not in body_single_brands:
                subj_ok_brand = False
        if subj_ok_brand and " and " in subj.lower():
            subj_ok_brand = False

        if subj_ok_brand:
            sb = disp_name(subj)
            is_head_subj = ":" in title and (sb.lower() == title.split(":", 1)[0].strip().lower() or sb.lower() == strip_poss(title.split(":", 1)[0].strip()).lower())
            if allow_get_started(sb):
                if re.search(re.escape(sb) + r"[^.]{0,60}(?:was|were)\s+(?:founded|established|incorporated|set up)\s+by\s+", bp, re.I) or re.search(r"(?:founded|established|started)\s+by\s+[A-Z][A-Za-z.]+[^.]{0,60}" + re.escape(sb), bp):
                    qs_core.append(f"Who founded {sb}?")
                if is_head_subj or near(bp, sb, r"found|establish|start|began|launch|origin|history|brought|incorporat", 280):
                    qs_core.append(f"How did {sb} get started?")
            yr_pat1 = re.escape(strip_poss(sb)) + r"[^.]{0,45}(?:was|were)\s+(?:founded|established|incorporated|set up)\s+in\s+(?:18|19|20)\d{2}"
            yr_pat2 = r"(?:founded|established|incorporated)\s+in\s+(?:18|19|20)\d{2}[^.]{0,40}" + re.escape(strip_poss(sb))
            if re.search(yr_pat1, bp, re.I) or re.search(yr_pat2, bp, re.I):
                qs_core.append(f"When was {sb} founded?")

            if cat == "brands":
                qs_core.append(f"How did {sb} build and grow its brand?")
                if near(bp, strip_poss(sb), r"price|pricing|marketing|advertis|distribution|kirana|retail|sales|cafe|consumer", 240):
                    qs_core.append(f"What made {sb} popular with consumers?")
            if near(bp, strip_poss(sb), r"decline|losses|sick|bankrupt|wound up|shut down|closed|collapse|struggl", 260) or re.search(r"fall of|decline|collapse|sick|shut|trouble", title, re.I):
                qs_core.append(f"What challenges and setbacks did {sb} face?")
            if "licence raj" in taghay and near(bp, strip_poss(sb), r"licen[cs]e|FERA|import control|tariff|quota|government|permit", 260):
                qs_core.append(f"How did Licence Raj rules affect {sb}?")
            qs_tail.append(f"What is {sb} known for?")

        elif subj and subj_kind == "place":
            qs_core.append(f"What industries and businesses drive {subj}?")
            if cat == "clusters":
                qs_core.append(f"How did {subj} develop as an industrial cluster?")
            if near(bp, subj, r"decline|losses|migrat|competition|crisis|struggl", 260):
                qs_core.append(f"What challenges and setbacks did {subj} face?")
            qs_tail.append(f"What businesses is {subj} known for?")

        elif subj_person:
            if re.search(re.escape(subj) + r"[^.]{0,30}(?:was born|born)\s+in\s+(?:18|19|20)\d{2}", bp, re.I):
                qs_core.append(f"When was {subj} born?")
            if near(bp, subj, r"found|establish|start|built|build|set up|incorporat", 240):
                is_ind = ("india" in tagset or "indian" in taghay) and "global" not in tagset
                qs_core.append(f"What did {subj} build in Indian business?" if is_ind else f"What business did {subj} build?")
                # check exact phrase founding link
            if near(bp, subj, r"found|establish|set up", 200) and multi_body_orgs_clean:
                # link person to primary org only if co-occurring closely
                for org in multi_body_orgs_clean[:3]:
                    if re.search(re.escape(subj) + r"[^.]{0,120}" + re.escape(org) + r"|" + re.escape(org) + r"[^.]{0,120}" + re.escape(subj), bp, re.I):
                        qs_core.insert(0 if qs_core else 0, f"How did {subj} start {org}?") if near(bp, subj, r"founded|established|started", 160) else None
                        break
            if cat == "founders":
                qs_core.append(f"What were the most important business ventures of {subj}?")
            if near(bp, subj, r"losses|debt|decline|bankrupt|fraud|scandal|crash|failed|trouble", 260):
                qs_core.append(f"What challenges and setbacks did {subj} face?")
            if not qs_core:
                qs_core.append(f"What is {subj} known for?")
            qs_tail.append(f"What is {subj} known for?")

        qs_core = [q for q in qs_core if core_q_ok_simple(q)]
        if len(qs_core) >= 1:
            break
        qs_core, qs_tail = [], []

    # Etymology / word origin stories: clean term only
    if title.lower().startswith("the story of ") and re.search(r"vocabulary|slang|word|language|etymolog|term|phrase", bp[:1400], re.I):
        term = re.sub(r"^The Story of\s+", "", title, flags=re.I).strip()
        if 2 <= len(term) <= 32 and term.lower() not in STORY_GENERIC_SINGLE or term.lower() == "swag":
            qs_core.insert(0, f'What is the origin of the term "{term.lower()}"?' if term.isupper() is False else f"What is the origin of the term {term}?")
    if title.lower() == "the story of swag":
        qs_core = [q for q in qs_core if "origin of the term" not in q.lower()]
        qs_core.insert(0, "What is the origin of the slang term swag?")

    # Secondary clean people (full names, prominent in this story only)
    sec_p_count = 0
    for P in body_persons[:5]:
        if sec_p_count >= 3:
            break
        if subj and (P.lower() == subj.lower() or (subj_person and P.split()[-1] == subj.split()[-1])):
            continue
        if cap_freq(P) >= 3 or P.lower() in desc.lower() or P in title:
            cand = f"What is {P} known for?"
            if cand not in qs_secondary:
                qs_secondary.append(cand)
                sec_p_count += 1

    # Secondary clean orgs (full names, get started on clean non-generic orgs)
    sec_org_count = 0
    for b in multi_body_orgs_clean:
        if subj and strip_poss(b).lower() == strip_poss(subj).lower():
            continue
        if sec_org_count >= 4:
            break
        if is_generic_subj_name(b) or b.lower() in city_lowers:
            continue
        if allow_get_started(b):
            cand = f"How did {b} get started?"
            if cand not in qs_secondary:
                qs_secondary.append(cand)
                sec_org_count += 1

    for b in body_single_brands:
        if subj and strip_poss(b).lower() == strip_poss(subj).lower():
            continue
        if len(qs_secondary) >= 8:
            break
        if allow_get_started(b):
            cand = f"How did {b} get started?"
            if cand not in qs_secondary:
                qs_secondary.append(cand)

    # Before X story chip
    tq = []
    has_before_q = False
    before_q_str = None
    if re.match(r"^Before\s+", title.strip(), re.I):
        before_subj = re.sub(r"^Before\s+", "", title.strip(), flags=re.I)
        before_subj = re.split(r",|\s+was\b|\s+were\b|\s+is\b|\s+There\b|\s+When\b", before_subj, maxsplit=1, flags=re.I)[0].strip()
        before_subj = clean_phrase_candidate(before_subj)
        if " " in before_subj and before_subj.lower().split()[0] not in ("bubble", "jiosaavn", "edison", "tulip") and cap_freq(before_subj) == 0:
            # e.g. 'Michelin made tyres' has 0 exact body match -> take leading brand token
            first_tok = before_subj.split()[0]
            if cap_freq(first_tok) >= 2:
                before_subj = first_tok
        if before_subj and 3 <= len(before_subj) <= 40 and before_subj.lower() not in STORY_GENERIC_SINGLE and before_subj.lower() not in ("tulip mania",) and not before_subj.lower().startswith(("you ", "i ", "we ")):
            if cap_freq(before_subj) >= 1 or before_subj.lower() in title.lower():
                before_q_str = f"What business ideas came before {before_subj}?"
                tq.append(before_q_str)
                has_before_q = True

    if lbl_full and not title.strip().endswith("?") and not head.lower().startswith(("how ", "why ", "what ")) and not has_before_q:
        tq.append(f'What is the story behind "{lbl_full}"?')
    elif lbl_full and not title.strip().endswith("?") and not has_before_q and not tq:
        tq.append(f'What is the story behind "{lbl_full}"?')
    qs_generic_story = tq[:1]

    BAD_Q_SUBJ_RE = re.compile(
        r"^(?:How did|When was|What made|What impact did|Who founded) (?:Bank|Stock|Stocks|Mill|Mills|Steel|Iron|Soap|Oil|Salt|Sugar|Tea|Coffee|Paper|Coal|Cotton|Spices|Petroleum|News|Money|Power|Energy|Cement|Paint|Pharma|Chemicals|Motors|Auto|Software|Media|Films|Music|Retail|Trade|Maritime|Mountains|Italian|Marwari|Paisa|Tulip|Times|Nobel|Silk|Physics|Pepper|Bank Nationalisation|Colonel|Mystery|Central Bank|State Bank|Hotel|Hotels|Internet|Advertising|Out|Boxes|Box|Home of Cricket|Birth of\w*|Gas|Bus|Typewriter|Merchant|First|Car|Ballot) (?:get started|founded|popular|have|build|face)",
        re.I,
    )

    def clean_q_text(q):
        q = str(q).replace("\u2019", "'").replace("\u2018", "'")
        q = re.sub(r"\s*[\u2014\u2013]\s*", ", ", q)
        q = re.sub(r",\s*,", ",", q)
        q = re.sub(r"\s+", " ", q).strip()
        q = re.sub(r"[,:\s]+\?$", "?", q)
        return q

    def norm_key(q):
        k = q.lower().replace('"', "").replace("'", "").rstrip("?.")
        return k

    def is_bad_q(q):
        if not q.endswith("?") or not (10 <= len(q) <= 180):
            return True
        if "—" in q or "–" in q or "  " in q or ",?" in q:
            return True
        if BAD_Q_SUBJ_RE.match(q):
            return True
        if re.search(r"\b(?:of|for|about)\s+(?:before|after)\s+\w", q, re.I):
            return True
        # Ban generic "What is the story of X?" chips entirely
        if re.search(r"\bWhat is the story of\b", q, re.I):
            return True
        if re.search(r"\bWhat is the origin of the term The Story of\b", q, re.I):
            return True
        m_gs = re.match(r"^How did (.+) get started\?$", q)
        if m_gs and (valid_person_strict(strip_poss(m_gs.group(1))) or strip_poss(m_gs.group(1)).lower() in STORY_GENERIC_SINGLE):
            return True
        m_br = re.match(r"^How did (.+) (?:build and grow its brand|popular with consumers)\?$", q)
        if m_br and (valid_person_strict(strip_poss(m_br.group(1))) or strip_poss(m_br.group(1)).lower() in STORY_GENERIC_SINGLE):
            return True
        # Block brand phrasing on people: "build and grow its brand", "popular with consumers", "get started" on known person surnames
        if re.search(r"\b(?:Gandhi|Einstein|Maslow|Keynes|Pemberton|Graunt|Marx|Nehru|Ambedkar)\b.*(?:get started|build and grow its brand|popular with consumers|drove the growth)", q, re.I):
            return True
        if re.search(r"^What did (.+) build in Indian business\?$", q) and not valid_person_strict(re.match(r"^What did (.+) build", q).group(1)):
            return True
        if re.search(r"\b(\w+)\s+\1\b", q, re.I) and not re.search(r"\bTally\b", q):
            return True
        # single generic word after "How did X get started" / "What drove the growth of X"
        m = re.search(r"^(?:How did|What drove the growth of|What is)\s+([^?]+?)\s+(?:get started|known for|popular)", q)
        if m:
            subj_part = m.group(1).strip().rstrip("?")
            sl = subj_part.lower()
            if " " not in subj_part and sl in STORY_GENERIC_SINGLE:
                return True
            if sl in ("central bank", "state bank", "imperial bank"):
                return True
        return False

    def dedupe_filter(items, max_n):
        out, seen = [], set()
        for q in items:
            q = clean_q_text(q)
            if is_bad_q(q):
                continue
            k = norm_key(q)
            if k in seen:
                continue
            seen.add(k)
            out.append(q)
            if len(out) >= max_n:
                break
        return out

    uqs_clean = dedupe_filter(uqs_raw, 14)
    # Always include the single story-behind chip in uout if uout is short on variety, plus clean fallback chips
    fallback_more = []
    for b in body_single_brands[:4]:
        if allow_get_started(b) and (not subj or strip_poss(b).lower() != strip_poss(subj).lower()):
            fallback_more.append(f"How did {b} get started?")
    for P in body_persons_relaxed[:6]:
        if subj and P.lower() == subj.lower():
            continue
        fallback_more.append(f"What is {P} known for?")
    for b in multi_body_orgs_clean[:5]:
        if allow_get_started(b) and (not subj or strip_poss(b).lower() != strip_poss(subj).lower()):
            fallback_more.append(f"How did {b} get started?")
    fallback_more.append(f'What is the story behind "{lbl_full}"?')
    fallback_more.append(f'What business lessons does "{lbl_short}" offer?')

    ret_pool = uqs_clean + ( [before_q_str] if before_q_str else [] ) + qs_core + qs_secondary + qs_tail + [q for q in fallback_more if "story behind" not in q] + qs_generic_story + [f'What is the story behind "{lbl_full}"?', f'What business lessons does "{lbl_short}" offer?']
    ret_qs = dedupe_filter(ret_pool, 14)
    if len(ret_qs) < 3:
        ret_qs = dedupe_filter(ret_qs + [f'What is the story behind "{lbl_full}"?', f'What business lessons does "{lbl_short}" offer?', f'Why does "{lbl_short}" matter?'], 14)

    # UI opening chips (uout): order by quality & variety, avoid 3 near-identical brand templates when alternatives exist
    ui_candidates = []
    if before_q_str:
        ui_candidates.append(before_q_str)
    ui_candidates.extend(uqs_clean)
    # add up to 3 qs_core, interleave secondary for variety if core > 3
    ui_candidates.extend(qs_core[:3])
    ui_candidates.extend(qs_secondary[:3])
    ui_candidates.extend(qs_core[3:])
    ui_candidates.extend(qs_tail)
    ui_candidates.extend(qs_generic_story)
    ui_candidates.extend(qs_secondary[3:])

    uout = dedupe_filter(ui_candidates, 8)
    # Prefer not to have both "story behind X" and nothing else: ensure at least 3 distinct chips for every story
    uout = dedupe_filter(uout + fallback_more, 8)
    if len(uout) < 3:
        uout = dedupe_filter(uout + [f'Why does "{lbl_short}" matter?', f'What is "{lbl_short}" about?'], 8)
    uout_final = uout[:5]
    if not uout_final:
        uout_final = [f'What is the story behind "{lbl_full}"?']

    # Final deterministic chip guard across all lists (brand/person subjects verified)
    extra_generic_block = set(STORY_GENERIC_SINGLE) | {
        "godavari", "ghat", "falna", "bhaktinagar", "daryaganj", "connaught", "jhunjhunu", "kalol",
        "hazratganj", "shekhawati", "kannauj", "bikaner", "sindri", "madhubani", "panipat",
        "jaipur", "jodhpur", "udaipur", "surat", "baroda", "ahmedabad", "poona", "pune", "nagpur", "indore",
        "lucknow", "kanpur", "patna", "ranchi", "bhopal", "gwalior", "ludhiana", "amritsar", "jalandhar",
        "the", "a", "an", "it", "its", "this", "that", "these", "those", "there", "they", "their", "how", "who", "what", "when", "why", "where", "which",
        "armies", "army", "bazaar", "became", "christmas", "comics", "corporation", "cricket", "dazs", "essentials", "exchange",
        "fish", "fund", "glass", "gulf", "indians", "keynes", "kings", "law", "line", "mangeshkar", "maps", "marx", "medical",
        "mineral", "mother", "nordisk", "officer's", "patlu", "payment", "pressure", "sandal", "sandwich", "seven", "six",
        "suppliers", "test", "lay", "beat", "andy", "lever", "andhra", "awadh", "ceylon", "canada", "luxembourg", "vermont",
        "pulwama", "pakistan", "rampur", "sadri", "sanand", "jehanabad", "jessop", "jhunjhunu",
    }
    hyphen_prefixes = {m.group(1).lower() for m in re.finditer(r"\b([A-Z][A-Za-z]{2,})-", bp)}
    possessive_safe = set(KEEP_POSS_BRANDS)

    def chip_ok_final(q, from_curated=False):
        if from_curated and q in uqs_clean and not (re.match(r"^How did .+ (?:get started|build and grow its brand|popular with consumers)\?$", q) or re.match(r"^What is .+ known for\?$", q)):
            return True
        if "—" in q or "–" in q or not q.endswith("?") or len(q) > 185 or "  " in q:
            return False
        if BAD_Q_SUBJ_RE.match(q):
            return False
        if re.search(r"\bWhat is the story of\b", q, re.I):
            return False
        m1 = re.match(r"^How did (.+) get started\?$", q)
        m2 = re.match(r"^How did (.+) (?:build and grow its brand|popular with consumers)\?$", q)
        m4 = re.match(r"^When was (.+) founded\?$", q)
        subj_test = m1.group(1) if m1 else (m2.group(1) if m2 else (m4.group(1) if m4 else None))
        if subj_test is not None:
            st_clean = strip_poss(subj_test)
            sl = st_clean.lower()
            if valid_person_strict(st_clean):
                return False
            if sl in extra_generic_block:
                return False
            if sl in ("central bank", "state bank", "imperial bank", "union bank"):
                return False
            if " " not in subj_test:
                if subj_test.lower() in possessive_safe:
                    pass
                else:
                    if subj_test.lower() in hyphen_prefixes:
                        return False
                    if sl in COMMON_FIRST_NAME_WORDS or (sl in KNOWN_SURNAMES and sl not in tagset):
                        return False
                    if has_person_pronouns(st_clean) and sl not in tagset:
                        return False
        mk = re.match(r"^What is (.+) known for\?$", q)
        if mk:
            nm = mk.group(1).strip()
            nl = nm.lower()
            if " " not in nm and nl in extra_generic_block:
                return False
            if " " not in nm and nl in COMMON_FIRST_NAME_WORDS:
                return False
            if nl in ("east india", "south sea"):
                return False
        m_bld = re.search(r"^What did (.+) (?:build in Indian business|build)\?$", q)
        if m_bld and not valid_person_strict(strip_poss(m_bld.group(1))):
            return False
        m_ven = re.search(r"^What were the most important business ventures of (.+)\?$", q)
        if m_ven and not valid_person_strict(m_ven.group(1)):
            return False
        return True

    uout_clean = []
    for q in uout_final:
        if chip_ok_final(q, from_curated=True) and norm_key(q) not in {norm_key(x) for x in uout_clean}:
            uout_clean.append(q)
    ret_clean = []
    for q in ret_qs:
        if chip_ok_final(q, from_curated=True) and norm_key(q) not in {norm_key(x) for x in ret_clean}:
            ret_clean.append(q)

    extra_pool = []
    if poss_subj:
        for q0 in (f"How did {poss_subj} get started?", f"How did {poss_subj} build and grow its brand?", f"What made {poss_subj} popular with consumers?"):
            extra_pool.append(q0)
    for b in single_title_brands + body_single_brands:
        bb = b if b == poss_subj else strip_poss(b)
        if allow_get_started(bb):
            q1 = f"How did {bb} get started?"
            if q1 not in extra_pool:
                extra_pool.append(q1)
    for P in body_persons_relaxed:
        if valid_person_strict(P):
            q1 = f"What is {P} known for?"
            if q1 not in extra_pool:
                extra_pool.append(q1)
    for b in multi_body_orgs_clean:
        if allow_get_started(b):
            q1 = f"How did {b} get started?"
            if q1 not in extra_pool:
                extra_pool.append(q1)
    extra_pool.extend([
        f'What is the story behind "{lbl_full}"?',
        f'What business lessons does "{lbl_short}" offer?',
        f'Why does "{lbl_short}" matter?',
    ])
    for q in extra_pool:
        if chip_ok_final(q) and norm_key(q) not in {norm_key(x) for x in uout_clean}:
            uout_clean.append(q)
        if len(uout_clean) >= 3:
            break
    for q in extra_pool:
        if chip_ok_final(q) and norm_key(q) not in {norm_key(x) for x in ret_clean}:
            ret_clean.append(q)
        if len(ret_clean) >= 10:
            break
    return ret_clean[:12], uout_clean[:5]


def cap_text(paras, limit=18000):
    full = "\n".join(paras)
    if len(full) <= limit:
        return full
    head_part = full[: int(limit * 0.72)].rsplit(" ", 1)[0]
    tail_part = full[-int(limit * 0.25):].rsplit(" ", 1)[-1]
    tail_clean = full[-int(limit * 0.25):]
    # keep whole last paragraphs rather than mid-word tail
    tail_paras = full[-int(limit * 0.25):].split("\n")
    tail = "\n".join(tail_paras[1:]) if len(tail_paras) > 1 else tail_clean
    return head_part + "\n\n" + tail


def main():
    global N_POSTS, DF
    rows = build_posts()
    N_POSTS = len(rows)
    DF, surname_like = compute_df(rows)

    items = []
    data_map = {}
    gen_cache = {}
    for r in rows:
        qs, uqs = gen_questions(r, surname_like)
        gen_cache[r['url']] = (qs, uqs)
        items.append({
            "title": r["title"],
            "url": r["url"],
            "date": r["date"],
            "cat": r["cat"],
            "tags": r["tags"],
            "desc": r["desc"],
            "kf": r["kf"],
            "qs": qs,
            "text": cap_text(r["paras"]),
        })
        top3 = [q for q in uqs if q.endswith("?")][:3]
        for q in [x for x in qs if x.endswith("?") and x not in top3]:
            if len(top3) >= 3:
                break
            top3.append(q)
        data_map[r["url"]] = top3[:3]

    items.sort(key=lambda x: (x["date"], x["title"]), reverse=True)

    # Client suggestion bank: all posts get at least one slot in 'pool', so all 545 stories
    # are discoverable. Newest posts also carry specific questions for starter chips.
    pool = []
    seen_q = set()
    # round 1: first question of every post (oldest/newest mixed by interleaving halves so variety is high)
    ordered = sorted(rows, key=lambda x: x["date"], reverse=True)
    per_post_uq = {}
    for r in ordered:
        _, uqs = gen_cache[r['url']]
        per_post_uq[r["url"]] = uqs
    for uqs_round in range(3):
        for r in ordered:
            uqs = per_post_uq[r["url"]]
            if uqs_round >= len(uqs):
                continue
            q = uqs[uqs_round]
            k = q.lower()
            if k not in seen_q and q.endswith("?"):
                seen_q.add(k)
                pool.append({"q": q, "u": r["url"], "t": r["title"], "c": r["cat"]})
    # guarantee every single post appears in the suggestion pool at least once
    pool_urls = {x["u"] for x in pool}
    for r in ordered:
        if r["url"] not in pool_urls:
            uqs = per_post_uq[r["url"]]
            q = uqs[0] if uqs else f"What is the business story behind {short_story_label(r['title'])}?"
            pool.append({"q": q, "u": r["url"], "t": r["title"], "c": r["cat"]})

    newest = []
    uqs_by_url = {it["url"]: gen_cache[it["url"]][1] for it in items[:15]}
    newest_items = items[:15]
    for r in newest_items:
        qs = [q for q in uqs_by_url[r["url"]] if q.endswith("?")]
        newest.append({
            "t": r["title"],
            "u": r["url"],
            "c": r["cat"],
            "q": qs[0] if qs else f"What is the story behind {head_of(r['title'])}?",
            "qs": qs[:3],
        })

    knowledge_path = ROOT / "assets" / "js" / "bizdom-knowledge.json"
    knowledge_path.write_text(
        json.dumps(items, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    data_path = ROOT / "_data" / "ask_questions.json"
    data_path.write_text(
        json.dumps(data_map, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    bank_path = ROOT / "assets" / "js" / "ask-questions.json"
    bank_path.write_text(
        json.dumps({"newest": newest, "pool": pool}, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    total_chars = sum(len(x["text"]) for x in items)
    print(f"Ask index built: {len(items)} stories, {sum(len(x['qs']) for x in items)} indexed questions, "
          f"{len(pool)} UI pool questions, {total_chars:,} text chars (was capped at {2400 * len(items):,}).")


if __name__ == "__main__":
    main()
