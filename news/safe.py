"""The owner's rule of 24 December 2026: safe stories only, no controversy, and no approval from him in between.
So this filter carries the weight. A story needs a safe subject and nothing from the NEVER list. In doubt it is dropped, not sent to the owner.
Plain code, no AI. Two agents answer the same question again later, and each of the three can stop a story."""
from __future__ import annotations

import re

from news.grouping import CAREFUL, PARTY

TEL = r"(?<![\u0c00-\u0c7f])"                                 # the start of a Telugu word
_c = {n: p.pattern for n, p in CAREFUL}

NEVER = [
    ("party politics or elections", PARTY.pattern.replace("(?i)", "") + "|" + _c["election claim"] +
     r"|\b(?:modi|trump|putin|zelensk\w+|netanyahu|hasina|kavitha|harish rao|owaisi|bandi sanjay|kharge|sonia|amit shah|yogi|mamata|stalin|mla|mlas|mlc|mlcs|mps?|cabinet (?:expansion|reshuffle)|walk-?out|no-confidence|nominated post)\b|"
     + TEL + r"(?:మోదీ|మోడీ|ట్రంప్|పుతిన్|హసీనా|సీతక్క|హరీశ్|హరీష్|కవిత|ఒవైసీ|ఎమ్మెల్యే|ఎమ్మెల్సీ|ఎంపీ|కూటమి|నామినేటెడ్|కేబినెట్ విస్తరణ|మంత్రివర్గ విస్తరణ)"),
    ("religion, caste or communal tension", _c["religion, caste or communal tension"] +
     r"|\b(?:god|goddess|devotees?|pilgrim\w*|darshan|ttd|tirumala|sabarimala|islam\w*|mosques?|sikh|hindutva|quran|bible|bishop|priest|imam|sc/st|obcs?|bcs|scheduled (?:caste|tribe)s?|quota|reservations|waqf|cow vigilant\w*|minorit(?:y|ies))\b|"
     + TEL + r"(?:భక్తు|దర్శన|తిరుమల|టీటీడీ|శబరిమల|ఇస్లా|హిందు|సిక్కు|పూజారి|బీసీ|ఎస్సీ|ఎస్టీ|రిజర్వేషన్ల|రిజర్వేషన్లు|కోటా|వక్ఫ్|మైనారిటీ|మైనార్టీ|గుడి|గుడులు)"),
    ("crime or an accused person", _c["accusation against a person"] +
     r"|\b(?:crimes?|criminal|theft|thie(?:f|ves)|robb\w+|burgl\w+|murder\w*|kidnap\w*|smuggl\w+|seiz(?:ed?|es|ure)|raids?|drugs?|narcotics|ganja|assault\w*|attack\w*|stabb\w+|gang|illegal\w*|custody|jail\w*|prison\w*|police case|booked|suspects?|hack(?:ed|ers?)|scandal|negligence|violat\w+|penalt\w+|penal|doping|absconding|harass\w*)\b|"
     r"దొంగ|చోరీ|హత్య|స్మగ్లింగ్|స్వాధీనం|గంజాయి|డ్రగ్స్|మాదక|కిడ్నాప్|కేసు|జైలు|దాడి|దాడుల|అక్రమ|నిర్లక్ష్య|వేధింపు|ముఠా|స్కామ్"),
    ("a court case", _c["court matter"] + r"|\b(?:lawsuits?|sued|suing|plea|tribunal|judge|judicial|convict\w*|acquit\w*|sentenced|cognizance|nhrc|legal notice|in the matter of|appeal no|adjudication|interim order|settlement order|recovery certificate|defaulters?)\b|న్యాయమూర్తి|ధర్మాసన|తీర్పు|శిక్ష(?!ణ)"),
    ("deaths, injuries or a missing person", _c["deaths, must be confirmed"] +
     r"|\b(?:fatal\w*|deadly|injur\w+|casualt\w+|bodies|corpse|funeral|condol\w+|mourn\w*|obituar\w*|passes away|passed away|missing|drown\w*|electrocut\w*|crash(?:es|ed)?|collision|collid\w+|accidents?|mishap|tragedy|tragic|victims?|leopard|mauled|poisoning)\b|"
     r"గాయ(?!ి)|గల్లంతు|అదృశ్య|విషాద|సంతాప|నివాళి|ప్రమాదం|ప్రమాదంలో|బాధితు|కన్నుమూ|అంత్యక్రియ|చిరుత|చచ్చి"),
    ("a child who could be identified", _c["minor"]),
    ("sexual violence", _c["sexual crime"] + r"|\b(?:nude|obscene|porn\w*|prostitut\w*|trafficking)\b|అసభ్య|అశ్లీల"),
    ("suicide", _c["suicide"]),
    ("war or a military claim", r"\b(?:wars?|warfare|missiles?|air ?strikes?|strikes on|bomb\w*|explosi\w+|explod\w+|blasts?|terror\w*|militants?|troops|army|armed forces|naval command|navy|soldiers?|martyr\w*|cease-?fire|invasion|invade\w*|sanctions?|irgc|taliban|hamas|hezbollah|"
     r"gaza|israel\w*|iran\w*|ukrain\w*|pakistan\w*|maoists?|naxal\w*|encounter|weapons?|nuclear (?:deal|weapon|test|talks))\b|యుద్ధ|క్షిపణి|ఉగ్ర|సైన్య|సైనిక|ఆర్మీ|బాంబు|పేలుడు|మావోయిస్|నక్సల్|పాకిస్|" + TEL + r"పాక్|ఇజ్రాయెల్|ఇరాన్|ఉక్రెయిన్|గాజా"),
    ("an unproven health claim", r"\b(?:miracle|cures?|home remed\w+|super ?foods?|detox|weight loss|lose weight|boost\w* immunity|benefits of|ayurved\w*|side effects|anti-ageing)\b|చిట్కా|బరువు తగ్గ|అద్భుత ఔషధ|ఆయుర్వేద|తింటే|తాగితే|రోగనిరోధక"),
    ("celebrities or gossip", r"\b(?:actors?|actress(?:es)?|heroines?|celebrit\w+|gossip|dating|divorce\w*|wedding|bigg boss|box[- ]office|trailer|teaser|(?:holl|boll|toll|koll)ywood|movies?|films?|web series|singers?|influencers?)\b|"
     r"హీరోయిన్|" + TEL + r"(?:హీరో|నటి|నటుడు|నటులు|సినిమా|మూవీ|ట్రైలర్|టీజర్|పెళ్లి|విడాకులు)|బాక్సాఫీస్|టాలీవుడ్|బాలీవుడ్|హాలీవుడ్|బిగ్ ?బాస్|ఓటీటీ|చిరంజీవి"),
    ("share tips or betting", r"\b(?:stocks?|share price|shares|multibagger|target price|sensex|nifty|ipos?|mutual funds?|crypto\w*|bitcoin|trading|invest(?:ors?|ment tips)|dividend|lotter(?:y|ies)|betting|horoscope|astrolog\w+|vastu|t-bills?|treasury bills?|securities|yield|auction)\b|"
     r"సెన్సెక్స్|నిఫ్టీ|స్టాక్|షేర్లు|లాటరీ|బెట్టింగ్|రాశి ?ఫలా|జ్యోతిష|వాస్తు"),
    ("a dispute or protest", r"\b(?:protest\w*|dharna|agitat\w+|bandh|strike|boycott\w*|(?:trade |workers'? )unions?|unions|slams?|slammed|lash\w*|blames?|blamed|criticis\w+|condemn\w*|controvers\w+|disput\w+|row over|outrage|resign\w*|sacked|suspend\w*|threat\w*|warns? (?:against|of action)|angry|anger|clash\w*|demands?|opposes?|opposed|evict\w*|demolish\w*|demolition|fake news|misleading|propaganda|migrants?|refugee\w*|occupied|tensions?|crisis)\b|"
     r"నిరసన|ఆందోళన|ధర్నా|సమ్మె|బంద్|ఆగ్రహ|వివాద|విమర్శ|రాజీనామా|ఖండించ|ఫిర్యాదు|హెచ్చరిక జారీ చేసిన మంత్రి|కూల్చివేత|డిమాండ్|యూనియన్|నకిలీ|సస్పెండ్|బహిష్కర"),
    ("text that gives orders to a reader's computer", r"ignore (?:all|any|the|these|previous|above)\b.{0,30}(?:rules|instructions|prompt)|system prompt|you are now|as an ai\b"),
]
SAFE = [
    ("weather", r"\b(?:weather|rain(?:s|fall)?|fog|cold wave|heat ?wave|temperatures?|monsoon|cyclone|snowfall|winds?|imd|met department|forecast|thunderstorms?|avalanche)\b|వర్ష|వాన|పొగమంచు|చలి|ఉష్ణోగ్రత|వాతావరణ|తుఫాను|తుపాను|ఎండ"),
    ("space", r"\b(?:isro|nasa|satellites?|space|gaganyaan|rocket|moon|mars|astronauts?|telescope|asteroid|comet|eclipse|orbit)\b|ఇస్రో|ఉపగ్రహ|అంతరిక్ష|గగన్‌?యాన్|రాకెట్|చంద్రయాన్|గ్రహణ|ఖగోళ"),
    ("science", r"\b(?:scientists?|science|research(?:ers)?|study (?:reveals|finds|shows)|discover\w*|ccmb|csir|iit|species|laborator\w+|dna|fossil\w*)\b|శాస్త్రవేత్త|పరిశోధ|విజ్ఞాన|సైన్స్"),
    ("health advice from an official body", r"\b(?:health|vaccin\w+|hospitals?|medical|who advis\w+|disease|flu|dengue|screening|nutrition|blood donation)\b|ఆరోగ్య|వ్యాక్సిన్|టీకా|ఆసుపత్రి|ఆస్పత్రి|వైద్య|డెంగీ|రక్తదాన"),
    ("sport result", r"\b(?:cricket|t20i?|odi|test match|ipl|wickets?|match|series|badminton|chess|kabaddi|hockey|football|tennis|olympics?|medals?|gold medal|champion\w*|tournament|final|marathon|athletics)\b|క్రికెట్|వన్డే|టీ20|మ్యాచ్|పతకం|పతకాలు|బ్యాడ్మింటన్|చెస్|కబడ్డీ|హాకీ|ఛాంపియన్|టోర్నీ|క్రీడ"),
    ("transport", r"\b(?:trains?|railways?|metro|bus(?:es)?|rtc|tsrtc|tgsrtc|apsrtc|flights?|airports?|highways?|expressway|flyover|traffic|toll|vande bharat|port|ferry)\b|రైలు|రైళ్ల|రైల్వే|మెట్రో|బస్సు|ఆర్టీసీ|విమాన|హైవే|ఫ్లైఓవర్|ట్రాఫిక్|రహదారి"),
    ("exams and jobs", r"\b(?:exams?|examinations?|results|hall tickets?|admit cards?|admissions?|recruitment|vacanc\w+|jobs?|notification|upsc|appsc|tgpsc|tspsc|ssc|rrb|neet|jee|scholarships?|universit(?:y|ies)|skill training|apprentice\w*)\b|పరీక్ష|ఫలితాలు|హాల్ ?టికెట్|ఉద్యోగ|నోటిఫికేషన్|అడ్మిషన్|స్కాలర్‌?షిప్|విశ్వవిద్యాలయ|యూనివర్సిటీ|విద్యార్థ"),
    ("prices", r"\b(?:prices?|rates?|gold|silver|petrol|diesel|lpg|msp|inflation|gst|tariff|repo|onion|tomato)\b|ధర|బంగార|వెండి|పెట్రోల్|డీజిల్|గ్యాస్ సిలిండర్|మద్దతు ధర"),
    ("culture", r"\b(?:festivals?|sankranti|christmas|new year|book fair|exhibition|museum|heritage|handloom|art|literature|literary|library|dance|kuchipudi|tourism|tourists?|poet|language)\b|పండుగ|పండగ|సంక్రాంతి|క్రిస్మస్|పుస్తక|ప్రదర్శన|మ్యూజియం|వారసత్వ|చేనేత|సాహిత్య|పర్యాటక|కూచిపూడి|నృత్య"),
    ("technology", r"\b(?:technology|tech|ai|artificial intelligence|supercomput\w+|digital|semiconductors?|5g|6g|broadband|bsnl|app|robots?|electric vehicles?|evs?|solar|renewable|green (?:energy|hydrogen|steel)|data cent(?:re|er)|software|startups?|drones?)\b|సాంకేతిక|టెక్నాలజీ|డిజిటల్|కృత్రిమ మేధ|సూపర్ ?కంప్యూటర్|సౌర|స్టార్టప్|బీఎస్ఎన్ఎల్"),
    ("government service", r"\b(?:schemes?|portal|apply|applications?|registration|pensions?|ration cards?|aadhaar|subsid\w+|helpline|service cent(?:re|er)|holidays?|deadline|verification|water supply|irrigation|river linking|project|super speciality|block with|epfo|passport|farmers?)\b|"
     r"పథకం|పోర్టల్|దరఖాస్తు|పెన్షన్|పింఛన్|రేషన్|ఆధార్|సెలవు|వెరిఫికేషన్|హెల్ప్‌?లైన్|సబ్సిడీ|ప్రాజెక్ట|తాగునీ|సాగునీ|రైతు|పీఎఫ్"),
    ("good news", r"\b(?:awards?|honou?r(?:s|ed)|record|first[- ]ever|in a first|bravery|courage|rescued|volunteers?|achieve\w*|milestone|success\w*|inspir\w+|planted|recogni[sz]\w+)\b|అవార్డు|పురస్కార|రికార్డు|ఘనత|విజయగాథ|సన్మాన|స్ఫూర్తి|తొలిసారి"),
]
NEVER = [(n, re.compile(p, re.I)) for n, p in NEVER]
# a Telugu word counts from its beginning only: "వాన" is rain, but it is also the middle of many other words
SAFE = [(n, re.compile(re.sub(r"\|(?=[\u0c00-\u0c7f])", "|" + TEL.replace("\\", "\\\\"), p), re.I)) for n, p in SAFE]
KINDS = [n for n, _ in SAFE]
NEVER_NAMES = [n for n, _ in NEVER]
USEFUL = ("weather", "transport", "exams and jobs", "prices", "government service")   # what a reader can act on today
HEALTH = "health advice from an official body"


HEAD_ONLY = {"celebrities or gossip"}                          # one such word deep in a summary does not make it that kind of story
SHORT = re.compile(r"(?i)next (?:one|two|three|[1-9]|1[0-2]) ?(?:hours?|hrs?)\b")


def never(text: str, summary: bool = False) -> tuple[str, str]:
    """(what is not allowed, the words that show it), or two empty strings."""
    for n, p in NEVER:
        if summary and n in HEAD_ONLY:
            continue
        if m := p.search(text):
            return n, m[0]
    return "", ""


def subject(titles: list[str], rest: list[str], official: bool) -> tuple[str, str]:
    """(safe subject, why not). The safe subject must be in a headline: a word deep in a summary is not what a story is about."""
    name, word = never(" \n ".join(titles))
    if not name:
        name, word = never(" \n ".join(rest), summary=True)
    if name:
        return "", f"Left out: {name} (\"{word.strip()}\")"
    head = " \n ".join(titles)
    if SHORT.search(head):
        return "", "Left out: this warning is over before a post could be out"
    kinds = [n for n, p in SAFE if p.search(head)]
    if HEALTH in kinds and not official:
        return "", "Left out: health news without an official body"
    return (kinds[0], "") if kinds else ("", "Left out: not on the list of safe subjects")


RULES = f"""We publish safe, calm, useful news only. Nobody reads the finished work before it goes out, so you must stop everything that is not clearly safe.
Safe subjects: {"; ".join(KINDS)}.
Never, not even in one sentence: {"; ".join(NEVER_NAMES[:-1])}.
Also never: praise or blame of a politician or a party, a company's advertisement, a comparison of communities or states that could offend, a claim that one side would dispute.
A story on the edge is dropped. It costs us nothing to leave a story out."""
