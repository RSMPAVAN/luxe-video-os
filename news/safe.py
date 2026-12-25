"""The owner's bible of 25 December 2026: politics, government decisions, GOs, state, national and international news, technology and AI are covered,
together with the earlier safe subjects. Never reality shows. Not controversial, not judging, no predictions, no hype, and no approval from him in between.
So this filter carries the weight. A story needs a subject we cover and nothing from the NEVER list. In doubt it is dropped, not sent to the owner.
Plain code, no AI. Two agents answer the same question again later, and each of the three can stop a story."""
from __future__ import annotations

import re

from news.grouping import CAREFUL

TEL = r"(?<![\u0c00-\u0c7f])"                                 # the start of a Telugu word
Z = r"[\s\u200c-]*"                                           # Telugu and Hindi names are written together, apart or with a joiner
# the owner: never reality shows or anything related to them. Names of the shows seen in Telugu, Hindi and English news, and words only such shows use
REALITY = (r"\b(?:reality (?:tv|shows?|series|star)|bigg? ?boss|big brother (?:house|season|\d+)|celebrity big brother|(?:telugu )?indian idol|american idol|khatron ke khiladi|roadies|splitsvilla|masterchef|shark tank|lock ?upp|nach baliye|jhalak dikhh?la jaa|"
           r"dance india dance|super dancer|india'?s (?:best dancer|got talent)|(?:america|britain)'?s got talent|sa re ga ma pa|super singer|swarabhishekam|padutha theeyaga|dhee (?:season|show|\d+)|jabardasth|kaun banega crorepati|kbc (?:\d+|season|contestant)|"
           r"meelo evaru koteeswarudu|love is blind|love island|the traitors|the kardashians|rise and fall|temptation island|housemates?|wild ?card (?:entry|entries|contestant)|(?:eviction|elimination) (?:round|week|episode)|contestants?)\b|"
           + "|".join(x.replace("_", Z) for x in ("రియా?లి?టీ_షో", "బిగ్_?బాస్", "ఇండియన్_ఐడల్", "ఐడల్_సీజన్", "ఖత్రోం_కే_ఖిలాడీ", "మాస్టర్_?షెఫ్", "షార్క్_ట్యాంక్", "జబర్దస్త్", "ఢీ_(?:షో|సీజన్|డ్యాన్స్)", "పాడుతా_తీయగా", "సరిగమప", "సూపర్_సింగర్",
                       "కౌన్_బనేగా", "మీలో_ఎవరు_కోటీశ్వరుడు", "హౌస్_?మేట్", "వైల్డ్_?కార్డ్_ఎంట్రీ", "కంటెస్టెంట్", "ఎలిమినేషన్",
                       "रियलिटी_शो", "रिएलिटी_शो", "बिग_?बॉस", "इंडियन_आइडल", "खतरों_के_खिलाड़ी", "ख़तरों_के_खिलाड़ी", "मास्टर_?शेफ", "शार्क_टैंक", "रोडीज", "स्प्लिट्सविला", "लॉक_?अप_शो", "झलक_दिखला_जा", "नच_बलिए", "सा_रे_गा_मा_पा", "कौन_बनेगा_करोड़पति",
                       "कंटेस्टेंट", "वाइल्ड_?कार्ड_एंट्री")))
# a guess about what will happen. An official weather warning is not one: it is said by the office whose work it is
GUESS = (r"\b(?:opinion polls?|exit polls?|pre-?poll|mood of the nation|seat projection|poll of polls|(?:survey|poll)s? (?:predicts?|projects?|gives|shows? \w+ (?:ahead|leading))|predict(?:s|ed|ion|ions)?|prophec\w+|speculat\w+|"
         r"(?:will|may|could|might|would|(?:set|likely|expected|poised|sure|certain|bound|tipped|favou?rites?) to) (?:easily )?(?:win|lose|sweep|storm to|return to power|come to power|retain power|form (?:the )?(?:next )?government)\b(?! toss)|"
         r"front-?runners?|landslide (?:likely|expected)|who will win|political future|(?:price|prices|rates?|gold|silver) (?:may|might|could|will|likely to|expected to|set to) (?:rise|fall|drop|jump|surge|crash|touch|cross|hit)|"
         r"(?:next|future) (?:cm|pm|chief minister|prime minister)|war (?:may|could|will)|will (?:replace|destroy) (?:all|every|humans?|jobs))\b|"
         r"ఎగ్జిట్ ?పోల్|ఒపీనియన్ ?పోల్|సర్వేలో (?:ముందంజ|తేలిం)|జోస్యం|భవిష్యవాణి|ఊహాగాన|గెలుపు ఖాయం|ఓటమి ఖాయం|గెలవబోతు|గెలుస్తుంద|గెలుస్తార|గెలిచే అవకాశ|ఓడిపోతార|ఓడిపోతుంద|అధికారంలోకి (?:వస్తా|వచ్చే|రావడం)|(?:పెరిగే|తగ్గే|పడిపోయే) (?:అవకాశ|ఛాన్స్)|(?:కాబోయే|తదుపరి) (?:సీఎం|పీఎం|ముఖ్యమంత్రి|ప్రధాని)|"
         r"एग्जिट ?पोल|एग्ज़िट ?पोल|ओपिनियन ?पोल|भविष्यवाणी|अटकल|जीत (?:तय|पक्की)|हार तय|जीतेग|जीतेंग|हारेग|जीत सकत|सत्ता में (?:आएग|आएंग|लौटेग)|(?:बढ़|घट|गिर) सकते? हैं|अगला (?:मुख्यमंत्री|प्रधानमंत्री)|अगले (?:मुख्यमंत्री|प्रधानमंत्री)")
QUARREL = (r"\b(?:traitors?|insult\w*|jibes?|(?:takes? a |a )?(?:dig|swipe)s? at|hits? (?:out|back)|hardens? attack|war of words|face-?off|mocks?|mocked|ridicul\w+|jumla|liars?|corrupt\w*|fascis\w+|dictator\w*|scams?|dismiss(?:es|ed)? (?:\w+ ){0,3}(?:claims?|charges?|speculation)|rubbish(?:es|ed)|"
           r"under fire|questions? (?:the )?(?:government|govt|cm|pm|bjp|congress|tdp|ysrcp|brs)|dares?|challenges? (?:cm|pm|bjp|congress|tdp|ysrcp|brs|rival\w*|opposition)|targets? (?:cm|pm|bjp|congress|tdp|ysrcp|brs|modi|rahul|jagan|naidu|revanth|kcr|ktr|opposition|centre)|"
           r"betray\w*|appeasement|vendetta|conspirac\w+|horse-?trading|defected|defections?|previous (?:regime|government)|leadership (?:equation|change|tussle|row)|ticket (?:selection|race|fight)|solo poll|deplor\w+|exposed|expos(?:e|es) |rebels?|infighting|rift|feud|poach\w*|vandalis\w+)\b|"
           r"ద్రోహ|ఎద్దేవా|ధ్వజమెత్త|మండిపడ్డ|మండిపాటు|నిప్పులు చెరి|సెటైర్|దుయ్యబట్ట|విరుచుకుప|విరుచుకు ప|దూషణ|తిట్ట|కుట్ర|ఫిరాయింపు|చిచ్చు|కౌంటర్ ఎటాక్|స్ట్రాంగ్ కౌంటర్|కౌంటర్ ఇచ్చ|మాటల యుద్ధ|సవాల్ విసి|బూతు|నిలదీ|ఎండగట్ట|అసత్యా|అబద్ధ|భయపడుత|నాశనం|డ్రామా|పన్నాగ|మాయాజాల|నవ్వులాట|ఇంటికి పంప|పక్కదారి|ఆపరేషన్ ఆకర్ష్|కలకలం|గత పాలకు|గత ప్రభుత్వ|పాలనలో విద్య|\"\n           r\"[:：]\s*(?:ఎమ్మెల్యే|ఎమ్మెల్సీ|ఎంపీ|మాజీ|కేటీఆర్|కేసీఆర్|హరీశ్|హరీష్|కవిత|బండి సంజయ్|కిషన్ రెడ్డి|జగన్|డీకే అరుణ|రామచందర్ రావు|పీసీసీ|టీపీసీసీ)|\"\n           r\"" + TEL + r"ఫైర్(?! సేఫ్టీ| స్టేషన్| ఇంజ|మన్)|"
           r"गद्दार|पलटवार|हमला बोल|निशाना साध|तंज|आरोप|भ्रष्टाचार|घोटाल|साज़िश|साजिश|अपमान|विवाद|बगावत|दल-?बदल")
# words that make our own text loud. Reports may use them, we never do
HYPE = re.compile(r"!|\b(?:shock(?:ing|er|ed|s)?|sensation\w*|breaking news|breaking(?=:)|unbelievable|incredible|mind-?blowing|jaw-?dropping|explosive|bombshell|game-?chang\w+|blockbuster|must[- ](?:see|watch|read)|you won'?t believe|stunn(?:ing|ed|s)|spectacular|"
                  r"insane|viral(?! fever| infection| hepat)|massive|thrill\w+|historic (?:decision|win|victory|moment|day)|revolutionary|goosebumps|big alert|never before)\b|"
                  r"షాకింగ్|" + TEL + r"షాక్|సంచలన|సెన్సేషన|బ్రేకింగ్|దిమ్మ ?తిరిగే|మైండ్ ?బ్లో|మైండ్ ?బ్లాక్|అదిరిపో|అదిరిం|దుమ్ము ?రేప|బిగ్ ?అలర్ట్|బాంబు పేల్చ|కళ్లు చెదిరే|ఊహించని|నమ్మలేని|వైరల్(?! ఫీవర్| జ్వర)|చారిత్రాత్మక|చారిత్రక నిర్ణయ|అద్భుత|గేమ్ ?ఛేంజర్|గేమ్ ?చేంజర్|గూస్ ?బంప్స్|"
                  r"चौंका|सनसनी|ब्रेकिंग|धमाक|तहलका|हैरान कर|अविश्वसनीय|वायरल|ऐतिहासिक|ज़बरदस्त|जबरदस्त|महाधमाका|गेम ?चेंजर|रोंगटे|बिग अलर्ट|शॉकिंग", re.I)
MAYBE = re.compile(r"\b(?:likely to|expected to|may soon|might|probably|tipped to|set to become)\b|అయ్యే అవకాశాలు ఉన్నాయి|ఉండొచ్చ|ఉండవచ్చ|కావచ్చ|शायद|हो सकता है|हो सकती है|होने की संभावना", re.I)
_c = {n: p.pattern for n, p in CAREFUL}

NEVER = [
    ("a reality show", REALITY),
    ("an opinion poll, a forecast or an election quarrel", _c["election claim"] + "|" + GUESS),
    ("a quarrel between parties", QUARREL),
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
     r"gaza|occupation|maoists?|naxal\w*|encounter|weapons?|nuclear (?:deal|weapon|test|talks))\b|యుద్ధ|క్షిపణి|ఉగ్ర|సైన్య|సైనిక|ఆర్మీ|బాంబు|పేలుడు|మావోయిస్|నక్సల్|గాజా"),
    ("an unproven health claim", r"\b(?:miracle|cures?|home remed\w+|super ?foods?|detox|weight loss|lose weight|boost\w* immunity|benefits of|ayurved\w*|side effects|anti-ageing)\b|చిట్కా|బరువు తగ్గ|అద్భుత ఔషధ|ఆయుర్వేద|తింటే|తాగితే|రోగనిరోధక"),
    ("celebrities or gossip", r"\b(?:actors?|actress(?:es)?|heroines?|celebrit\w+|gossip|dating|divorce\w*|wedding|box[- ]office|trailer|teaser|(?:holl|boll|toll|koll)ywood|movies?|films?|web series|singers?|influencers?)\b|"
     r"హీరోయిన్|" + TEL + r"(?:హీరో|నటి|నటుడు|నటులు|సినిమా|మూవీ|ట్రైలర్|టీజర్|పెళ్లి|విడాకులు)|బాక్సాఫీస్|టాలీవుడ్|బాలీవుడ్|హాలీవుడ్|ఓటీటీ|చిరంజీవి"),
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
    ("government decision", r"\b(?:cabinet|govern(?:ment|or)|govt|g\.?o\.?(?: ?ms| ?rt| no)|gos|ordinance|gazette|notif(?:y|ies|ied)|approv\w+|sanction(?:s|ed)|guidelines|polic(?:y|ies)|ministry|minister|cm|chief secretary|collectors?|commissioner|commission|census|budget|finance bill|"
     r"mission|yojana|municipal\w*|panchayat\w*|trai|rbi|niti aayog)\b|ప్రభుత్వ|సర్కార్|కేబినెట్|మంత్రివర్గ|మంత్రి|ముఖ్యమంత్రి|సీఎం|జీవో|జీఓ|ఉత్తర్వు|ఆమోదం|మార్గదర్శక|కలెక్టర్|కమిషన|కార్పొరేషన్|బడ్జెట్|జనగణన|గెజిట్|చట్టం|నిధులు|పంచాయతీ|మున్సిప"),
    ("politics", r"\b(?:parliament|lok sabha|rajya sabha|assembly|legislative|legislators?|bills?|speaker|president|vice[- ]president|vp|prime minister|pm|mps?|mlas?|mlcs?|appoint\w*|nominat\w+|sworn|swears|oath|takes charge|assumes (?:charge|office)|elections?|elected|polling|"
     r"by-?polls?|by-?elections?|election commission|eci|bjp|congress|tdp|ysrcp|brs|jana ?sena|aap|dmk|cpi|cpm|nda|party)\b|పార్లమెంట్|లోక్‌?సభ|రాజ్యసభ|అసెంబ్లీ|శాసనసభ|శాసనమండలి|బిల్లు|స్పీకర్|రాష్ట్రపతి|ప్రధాని|ప్రధానమంత్రి|ఎంపీ|ఎమ్మెల్యే|ఎమ్మెల్సీ|నియామక|నియమి|ప్రమాణ ?స్వీకార|బాధ్యతలు|ఎన్నిక|పోలింగ్|"
     r"బీజేపీ|కాంగ్రెస్|టీడీపీ|వైసీపీ|బీఆర్ఎస్|జనసేన|పార్టీ"),
    ("international news", r"\b(?:united nations|un|unesco|world bank|imf|g20|g7|brics|quad|asean|saarc|european (?:union|commission|council|parliament)|eu|nato|summit|treat(?:y|ies)|trade (?:deal|agreement|talks)|agreements?|mou|bilateral|ambassadors?|embassy|consulate|foreign (?:minister|secretary|office)|"
     r"state visit|cooperation|visas?|earthquakes?|white house|united states|america|uk|china|japan|russia|france|germany|bangladesh|nepal|sri lanka|australia|canada|brazil)\b|ఐక్యరాజ్య|అంతర్జాతీయ|విదేశాంగ|ఒప్పంద|శిఖరాగ్ర|సదస్సు|రాయబార|వీసా|భూకంప|అమెరికా|చైనా|జపాన్|రష్యా|బ్రిటన్|ఫ్రాన్స్|జర్మనీ|బంగ్లాదేశ్|నేపాల్|శ్రీలంక"),
    ("economy", r"\b(?:exports?|imports?|gdp|economy|industr(?:y|ies|ial)|manufactur\w+|msmes?|production|factory|plant|corridor|tax(?:es)?|banks?|seafood|power transmission)\b|ఎగుమతు|దిగుమతు|ఆర్థిక|పరిశ్రమ|ఎంఎస్ఎంఈ|ఉత్పత్తి|ఫ్యాక్టరీ|పన్ను|బ్యాంక్|డిపాజిట్"),
]
NEVER = [(n, re.compile(p, re.I)) for n, p in NEVER]
# a Telugu word counts from its beginning only: "వాన" is rain, but it is also the middle of many other words
SAFE = [(n, re.compile(re.sub(r"\|(?=[\u0c00-\u0c7f])", "|" + TEL.replace("\\", "\\\\"), p), re.I)) for n, p in SAFE]
_GUESS = re.compile(GUESS, re.I)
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


def own_words(text: str, kind: str = "") -> tuple[str, str]:
    """(what is wrong, the words that show it) in text we wrote ourselves: loud words, and guesses. Only a weather office may say what is likely."""
    if m := HYPE.search(text):
        return "loud words", m[0]
    if m := _GUESS.search(text):
        return "a prediction", m[0]
    if kind != "weather" and (m := MAYBE.search(text)):
        return "a prediction", m[0]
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
    return (kinds[0], "") if kinds else ("", "Left out: not one of our subjects")


RULES = f"""We publish calm, useful, neutral news. Nobody reads the finished work before it goes out, so you must stop everything that is not clearly safe.
Subjects we cover: {"; ".join(KINDS)}.
Politics is told as plain facts only: who was appointed, which bill, order (GO) or decision was passed, what an office officially said, election dates, results declared by the Election Commission. Name the office or person and what was decided, and nothing about who is right, who gains or what comes of it.
Never, not even in one sentence: {"; ".join(NEVER_NAMES[:-1])}.
Also never: anything about a reality show or the people in it, praise or blame of a politician or a party, a prediction or a guess, loud or excited words, a company's advertisement, a comparison of communities or states that could offend, a claim that one side would dispute.
A weather office's own warning is a fact, not a prediction. A story on the edge is dropped. It costs us nothing to leave a story out."""
