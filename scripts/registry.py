#!/usr/bin/env python3
"""Black community groups and colleges, state by state, from public federal files.

Afromaps' hand-checked listings go deep in Ohio. In the states with the most Black residents they were thin (about 2 for
every 100,000 Black residents in Florida, Texas and New York in December 2026). This fills the gap from the same public
files every state shares, and keeps every field each file gives:

    IRS Exempt Organizations Business Master File   every tax-exempt group in the state: name, address, EIN, kind of
                                                   work (NTEE), 501(c) type, ruling year, latest return period
    IRS Form 990-N (e-Postcard) bulk file           the website small groups give the IRS each year
    IRS Form 990 and 990-EZ e-file returns          the website, phone number and mission larger groups give the IRS
    NCES IPEDS directory and fall enrollment        colleges: the federal HBCU flag, address, map point, Black share
    U.S. Census Bureau geocoder                     a map point for each street address

A group is listed when its name says it is a Black, African American, African or Caribbean community group (or it is
one of the named Black organizations: NAACP branches, Urban Leagues, the Divine Nine, Prince Hall lodges, The Links,
Jack and Jill and the like), it is a charity, civic group, business league, social club, fraternal society or
veterans' group in good standing, it is not a private foundation or a congregation, its name does not say its work is
in another country, it has filed with the IRS since 2022, and either its own website loads over https or it gave the
IRS a phone number (a chapter of a national Black organization with neither is listed with the national website,
which points people to chapters). A small group's street (income and assets both under $50,000) is never kept: it is often a home.
The in-care-of name names a person and is never kept. PO boxes get no map point.

Colleges are listed when the federal file flags them as an HBCU, or at least 40 percent of their undergraduates are
Black (the share the federal government uses for Predominantly Black Institutions). The pages say "share of
students", not that a college holds that designation, because it takes an application this build cannot see.

    python3 scripts/registry.py SRC [FL TX NY ...]      download what is missing into SRC, then write data/registry/<st>.json

It needs irs.gov, nces.ed.gov and the Census geocoder, so it runs in GitHub Actions (.github/workflows/registry.yml).
scripts/build.py reads data/registry/ and shows these listings on the state pages, after the hand-checked ones, and
leaves out any group that already has a hand-checked listing (same EIN, same website or same name).
"""
import argparse
import csv
import html
import io
import json
import re
import struct
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
OUT = DATA / 'registry'
STATES = json.loads((DATA / 'states.json').read_text(encoding='utf-8'))
TODAY = date.today().isoformat()
UA = 'Mozilla/5.0 (compatible; AfromapsBot/1.0; +https://afromaps.org/about.html)'
DEFAULT_STATES = ('FL', 'TX', 'NY', 'GA', 'MI', 'MS', 'NC', 'LA', 'NJ', 'CA', 'SC', 'PA', 'MD', 'IN', 'VA', 'IL', 'AR',
                  'TN', 'AL', 'AZ', 'MA', 'MO', 'NV', 'OK', 'KY', 'CT', 'MN', 'WA', 'WI', 'CO', 'DE', 'KS')
# The states below the median depth on Afromaps' gap table in December 2026 (WA, WI, CO, DE and KS fell below it
# once the first 27 filled in). The monthly run refreshes all of them.
csv.field_size_limit(10 ** 8)

BMF = 'https://www.irs.gov/pub/irs-soi/eo_{st}.csv'
BMF_PAGE = 'https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf'
EPOSTCARD = 'https://apps.irs.gov/pub/epostcard/data-download-epostcard.zip'
EPOSTCARD_PAGE = 'https://www.irs.gov/charities-non-profits/tax-exempt-organization-search-bulk-data-downloads'
XML_DIR = 'https://apps.irs.gov/pub/epostcard/990/xml/{year}/'
IPEDS = 'https://nces.ed.gov/ipeds/datacenter/data/{name}.zip'
IPEDS_PAGE = 'https://nces.ed.gov/ipeds/datacenter/DataFiles.aspx'
IRS_SEARCH = 'https://apps.irs.gov/app/eos/'
CENSUS_URL = 'https://geocoding.geo.census.gov/geocoder/geographies/addressbatch'
CENSUS_PAGE = 'https://geocoding.geo.census.gov/geocoder/'

# ------------------------------------------------------------------ who a group is for, from its name
# "Black" only counts beside a word that says it means people: "Black Nurses", "Black Chamber", not "Black Bear".
BLACK = re.compile(
    r"\bblack[- ](women|woman|womens|men|mens|man|girls?|boys?|youth|families|family|nurses|physicians|doctors|dentists|"
    r"lawyers|attorneys|judges|engineers|educators|teachers|school|professionals?|business\w*|chamber|history|heritage|"
    r"arts?|artists?|cultur\w*|film\w*|theat(er|re)|music\w*|dance|farmers?|community|communities|lives|led|owned|"
    r"student\w*|alumni|caucus|leaders?|leadership|health|mental|maternal|mothers?|moms?|fathers?|dads?|parents?|pride|"
    r"excellence|wall street|economic\w*|empowerment|equity|unity|alliance|coalition|united|veterans?|police|officers?|"
    r"firefighters?|journalists?|press|writers?|book\w*|literary|children|kids|scholars?|scholarships?|achievers|expo|"
    r"enterprise\w*|entrepreneur\w*|realtors?|contractors?|pilots?|aviators?|golf\w*|cowboys?|rodeo|lgbt\w*|queer|trans|"
    r"gay|lesbian|futures?|voters?|vote|votes|political|agenda|power|joy|genius|girl|boy|brilliance|wellness|birth\w*|"
    r"doulas?|midwi\w*|men's|women's|male|female|american|americans|people|folks|residents|neighborhood|history month|"
    r"collective|network|institute|museum|archives?|studies|scientists?|tech\w*|data|coders?|developers?|investors?|"
    r"accountants?|architects?|planners|social workers|psychologists?|counselors?|therapists?|administrators|"
    r"public|government|employees|workers|labor|trade|media|reparations|liberation|freedom|land|food|farm\w*|growers?|"
    r"cannabis|wealth|homeowners?|homebuyers?|church\w*|clergy|ministers)\b"
    r"|\bblacks in\b|\bblack (and|&) brown\b|\bnational black\b|\bconcerned black\b|\bblack-owned\b", re.I)
AFRICAN = re.compile(
    r"\bafrican[- ]?americans?\b|\bafro[- ]?(american|caribbean|latin[oaxe]?s?|centric|cuban|brazilian|descendants?|"
    r"futuris\w*)?\b|\bafricana\b|\bafrikan\b|\bpan[- ]?african\w*\b|\bafrican\b|\bafro\w*\b", re.I)
AFRICAN_NOT = re.compile(
    r"\bafrican (violets?|wildlife|safari|lions?|elephants?|wild ?dogs?|gr[ae]y parrots?|cichlids?|grey|penguins?|"
    r"art (and )?antiques?|methodist|episcopal|orthodox|baptist|christian)\b|\bsouth african\b|\bafro (comb|pick)\b|"
    r"\bafro?tc\b|\bafrotc\w*\b", re.I)
PEOPLE = (r"haitians?|haitian[- ]american\w*|jamaicans?|jamaican[- ]american\w*|trinidadians?|tobagonians?|trini|"
          r"guyanese|barbadians?|bajans?|grenadians?|bahamians?|kittitians?|antiguans?|belizeans?|garifuna|"
          r"west indians?|caribbean[- ]americans?|nigerians?|nigerian[- ]american\w*|ghanaians?|ethiopians?|ethiopian[- ]american\w*|"
          r"eritreans?|somalis?|somali[- ]american\w*|sudanese|liberians?|sierra leoneans?|cameroonians?|congolese|kenyans?|"
          r"senegalese|ivorians?|togolese|beninese|gambians?|guineans?|igbos?|yorubas?|ugandans?|rwandans?|burundians?|"
          r"zimbabweans?|zambians?|malawians?|tanzanians?|malians?|cape verdeans?|oromos?|amharas?|tigray\w*|burkinabe|"
          r"gullah|geechee|freedmen")
PEOPLE_RE = re.compile(rf"\b({PEOPLE})\b", re.I)
LAND = (r"haiti|jamaica|trinidad|tobago|guyana|barbados|grenada|st\.? vincent|bahamas|st\.? kitts|antigua|belize|"
        r"nigeria|ghana|ethiopia|eritrea|somalia|somaliland|sudan|south sudan|liberia|sierra leone|cameroon|congo|kenya|"
        r"senegal|cote d.?ivoire|ivory coast|togo|benin|gambia|guinea|uganda|rwanda|burundi|zimbabwe|zambia|malawi|"
        r"tanzania|mali|cape verde|burkina faso|tigray|africa|west africa|east africa|caribbean")
LAND_RE = re.compile(rf"\b({LAND})\b", re.I)
NAMED = re.compile(
    r"\bnaacp\b|\bnational association for the advancement of colored people\b|\burban league\b|"
    r"\b(100|one hundred) black\b|\bnational council of negro women\b|\bnegro\b|\bcolored (women|people|citizens)\b|"
    r"\bprince hall\b|\bimproved benevolent (and )?protective order of elks\b|\bibpoew\b|"
    r"\balpha phi alpha\b|\balpha kappa alpha\b|\bkappa alpha psi\b|\bomega psi phi\b|\bdelta sigma theta\b|"
    r"\bphi beta sigma\b|\bzeta phi beta\b|\bsigma gamma rho\b|\biota phi theta\b|\bthe links,? (inc|incorporated)\b|"
    r"\blinks incorporated\b|\bjack (and|&) jill of america\b|\btop ladies of distinction\b|\bcontinental societies\b|"
    r"\bmontford point\b|\btuskegee airmen\b|\bbuffalo soldiers?\b|\bjuneteenth\b|\bkwanzaa\b|\bhbcus?\b|"
    r"\bhistorically black\b|\bsickle cell\b|\bmocha moms\b|\bsistahs?\b|\bmelanin\b|\bunderground railroad\b|"
    r"\bemancipation (day|park|proclamation|celebration|festival)\b|\bame( zion)?\b|\ba\.m\.e\.|\bafrican methodist episcopal\b|\bchristian methodist episcopal\b|"
    r"\bchurch of god in christ\b|"
    r"^(the )?national (bar|medical|dental|pharmaceutical) association\b|\bnational association of black\b|\bnational society of black\b|\bnational coalition of 100\b|"
    r"\bchums,? inc\b|\bmoles,? inc\b|\bthe girl friends,? inc\b|\bdrifters,? inc\b|\bnational smart set\b|"
    r"\bdelta research and educational foundation\b", re.I)
# Named groups whose name does not say Black: "National Bar Association" is the Black bar; the others in NAMED do.
JOIN = re.compile(
    r"\bnaacp\b|advancement of colored people|urban league|\b(100|one hundred) black\b|negro women|prince hall|"
    r"order of elks|ibpoew|alpha phi alpha|alpha kappa alpha|kappa alpha psi|omega psi phi|delta sigma theta|"
    r"phi beta sigma|zeta phi beta|sigma gamma rho|iota phi theta|\blinks\b|jack (and|&) jill|top ladies|"
    r"continental societies|chums|moles|girl friends|drifters|smart set|coalition of 100|eastern star|"
    r"national (bar|medical|dental|pharmaceutical) association|national (association|society) of black|"
    r"blacks in government|black (nurses|engineers|accountants|journalists|mba|social workers|psychologists)", re.I)
# A congregation or religious order: Afromaps lists community work, so a church's own development corporation,
# food pantry or housing arm stays, the congregation itself does not.
RELIGIOUS = re.compile(
    r"\b(church|churches|ministr(y|ies)|parish(es)?|temples?|mosques?|masjid|islamic|catholics?|baptists?|methodists?|"
    r"episcopal|presbyterians?|lutherans?|evangel\w*|pentecost\w*|apostol\w*|christians?|congregations?|missions?|bible|"
    r"gospel|worship|seminary|diocese|cathedral|chapel|tabernacle|holiness|adventist|jehovah|calvary|nazarene|"
    r"assembly of god|cogic|church of god|jesus|christ|god|believers|deliverance|fellowship|kingdom|zion)\b", re.I)
CHURCH_ARM = re.compile(r"\b(community development|development corp\w*|cdc|food pantry|housing|outreach center|"
                        r"senior|health|charities|family life center|social services|empowerment center)\b", re.I)
# Names that say the work is in another country ("Hope for Haiti", "Friends of Ghana", "Kenya Water Project").
ABROAD = re.compile(
    rf"\b(in|for|to|into)\s+(the\s+)?(rural\s+|northern\s+|southern\s+)?({LAND})\b"
    rf"|\b({LAND})\s+(relief|missions?|orphan\w*|aid|outreach|projects?|children|kids|villages?|water|medical|clinics?|"
    rf"schools?|hospitals?|wells|development|foundation|fund|hope|education|scholarship\w*)\b"
    rf"|\b(hope for|help(ing)? (the )?|aid (to|for)|relief for|support for|schools for|water for|bridges? to|"
    rf"friends of|partners for|partners in)\s*(the\s+)?({LAND}|{PEOPLE})\b"
    rf"|\b(of|for)\s+({PEOPLE})\s+(children|orphans|kids|villages?|girls|daughters)\b", re.I)
HERE_WORDS = re.compile(
    r"\b(associations?|club|clubs|community|communities|center|centre|society|council|chamber|league|federation|"
    r"alliance|coalition|union|nurses|physicians|professionals?|alumni|americans?|usa|u\.?s\.?a?|united states|"
    r"arts?|cultur\w*|heritage|festival|parade|day|youth|women|men|families|family|diaspora|immigrants?|"
    r"of (greater|metro\w*|north|south|east|west|central)\w*|florida|texas|new york|houston|dallas|austin|miami|"
    r"orlando|tampa|jacksonville|brooklyn|bronx|queens|harlem|buffalo|rochester|syracuse|albany|san antonio|"
    r"fort worth|tallahassee|lauderdale|broward|dade|palm beach)\b", re.I)


# A country or region name alone counts only beside words that say it is a community here ("Ghana Association of
# Houston"), and never for Jamaica (also a Queens neighborhood) or the Caribbean (cruises, restaurants, fishing).
LOCAL = re.compile(r"\b(associations?|community|communities|center|centre|society|council|chamber|league|federation|"
                   r"coalition|union|diaspora|immigrants?|americans?|nurses|physicians|professionals?|alumni|women|"
                   r"cultural|heritage|families)\b", re.I)
CARIBBEAN_HERE = re.compile(r"\bcaribbean (american|community|communities|cultur\w*|heritage|diaspora|people|women|"
                            r"association|chamber|carnival|day|immigrants?|families|students?)\b", re.I)


# With an African, Caribbean or country word, these say the work is overseas or not a community here.
OVERSEAS = re.compile(
    r"\b(orphan\w*|orphange|childrens? (haven|fund)|angels? childrens|reconstruction|wildlife|malaria|smart climate|"
    r"agriculture|villages?|cemeter\w*|jewry|jewish|philatel\w*|soccer federation|football federation|bobsled|"
    r"skeleton|basketball federation|sharing association|charit(y|ies)|charties|relief|genocide|"
    r"north afric\w*|middle east|indo[- ]caribbean|natives? of|nationals of|republic of|hospital\w*|"
    r"radiology|outreach|mission\w*|wells?|water|solutions to african|dream academy|education initiative|"
    r"educational foundation|education fund|childrens? education|for african children)\b"
    rf"|\b(of|in)\s+(\w+\s+){{0,2}}({LAND})(\s+(inc|incorporated|corp|usa))?\s*$", re.I)
AFRO_WORD = re.compile(rf"\b(afric\w*|afro\w*|afrik\w*|{LAND}|{PEOPLE})\b", re.I)


# Checked by hand against the December 2026 run of 27 states: names that matched a Black-community word by
# accident (snowmobile clubs called Drifters, a pony society split as "North AME Rica", Grenada and Indian
# Trail as town names), and groups whose own filing says the work is abroad.
# Added after the WA, WI, CO, DE and KS run of December 13: a snowsports body and an American Legion post split as
# "AME Rica", a snowmobile club, a Native Head Start group, and groups whose work is abroad.
NOT_HERE = re.compile(r"\b(sno-?drifters|lake of the woods drifters|golden triangle drifters|shipowners?|"
                      r"chamber music festival|ame ric\w*|rock arts?|indian trail|rotary international|lions clubs|"
                      r"snowsports|indian head start|tooth fairy|kenyan school project|conservation cent(er|re)|"
                      r"journey house|serving african children|mingrid|childrens aid group|happy haitian education|"
                      r"olympic ice hockey)\b", re.I)
ABROAD_LANDS = (r"africa|haiti|kenya|uganda|ghana|nigeria|liberia|mali|sahel|tanzania|ethiopia|eritrea|somalia|sudan|"
                r"rwanda|cameroon|senegal|zimbabwe|zambia|malawi|congo|sierra leone|guinea|togo|benin|belize|burundi|"
                r"burkina faso|niger|gambia|botswana|mozambique|angola")
ABROAD_PLACE = re.compile(
    rf"\b(in|throughout|across|located in)\s+(([A-Z][\w'-]*,?|the|rural|northern|southern|eastern|western|west|east|"
    rf"north|south|central|sub-saharan)\s+){{0,2}}({ABROAD_LANDS})\b")
ABROAD_TOKEN = re.compile(
    r"\b(orphans?|orphanages?|parentless|africa's|african continent|rural africans?|villages?)\b"
    r"|\b(ugandan|kenyan|ghanaian|nigerian|liberian|malian|haitian|tanzanian|ethiopian|eritrean|sudanese|rwandan|"
    r"cameroonian|congolese|tz)\s+(children|orphans|villages?|schools?|communities)\b", re.I)
COMMUNITY_WORK = re.compile(r"\b(communit\w*|members?|families|individuals|scholarships?|students?|neighbors?)\b", re.I)
HERE_WORD = re.compile(r"\b(americans?|america|united states|u\.s\.|usa|here|local|our community|county|city|refugees?|"
                       r"immigrants?|living in|resettle\w*|state of|neighborhoods?|" + "|".join(
                           re.escape(s['name'].lower()) for s in STATES.values()) + r")\b", re.I)
LAST_LAND = re.compile(rf"\b({ABROAD_LANDS})(\s+(inc|incorporated|corp|nfp))?\s*$", re.I)


def abroad(name, mission, ntee, city):
    """True when a group the name filter let in is not a Black community group here after all."""
    ntee = (ntee or '').upper()
    if NOT_HERE.search(name) or re.search(r'snowmobil', mission, re.I):
        return True
    land = re.search(r'\b(grenada|trinidad|jamaica|lagos|cairo|havana|lebanon|liberia|nigeria)\b', name, re.I)
    if land and city and land.group(1).upper() in city.upper() and not NAMED.search(name):
        return True   # a town of that name (Grenada MS, Trinidad CO, Cairo IL), not the country
    if NAMED.search(name) or (city and re.search(rf"\b{re.escape(city)}\b", name, re.I)):
        return False
    if HERE_WORD.search(f'{name} {mission}'):
        return False
    if ABROAD_PLACE.search(mission) or LAST_LAND.search(name):
        return True
    if not ntee.startswith('A') and ABROAD_TOKEN.search(mission):
        return True
    # International development and relief groups with no community here in their own words.
    return ntee.startswith('Q') and bool(AFRO_WORD.search(name)) and not COMMUNITY_WORK.search(mission)


def who_for(name):
    if AFRO_WORD.search(name) and OVERSEAS.search(name) and not (NAMED.search(name) or BLACK.search(name)
                                                                 or re.search(r"\bafrican[- ]americans?\b", name, re.I)):
        return False
    return _who_for(name)


def _who_for(name):
    """True when a group's name says it is a Black, African American, African or Caribbean community group."""
    if RELIGIOUS.search(name) and not CHURCH_ARM.search(name):
        return False
    if NAMED.search(name) or BLACK.search(name):
        return True
    if AFRICAN.search(name) and not AFRICAN_NOT.search(name):
        return not ABROAD.search(name) or bool(HERE_WORDS.search(name))
    if PEOPLE_RE.search(name):
        return not ABROAD.search(name)
    if CARIBBEAN_HERE.search(name) and not ABROAD.search(name):
        return True
    lands = {re.sub(r'\W+', ' ', m.group(0).lower()).strip() for m in LAND_RE.finditer(name)} - {'jamaica', 'caribbean', 'st vincent'}
    if lands:
        return bool(LOCAL.search(name)) and not ABROAD.search(name)
    return False


# ------------------------------------------------------------------ what a group does: an Afromaps section
NTEE_MAJOR = {
    'A': 'arts, culture and humanities', 'B': 'education', 'C': 'environment', 'D': 'animals', 'E': 'health care',
    'F': 'mental health', 'G': 'health', 'H': 'medical research', 'I': 'crime prevention and legal help',
    'J': 'jobs and employment', 'K': 'food and nutrition', 'L': 'housing', 'M': 'public safety and disaster relief',
    'N': 'sports and recreation', 'O': 'youth development', 'P': 'human services', 'Q': 'international affairs',
    'R': 'civil rights and advocacy', 'S': 'community improvement', 'T': 'philanthropy and grantmaking',
    'U': 'science and technology', 'V': 'social science', 'W': 'public and societal benefit', 'X': 'religion',
    'Y': 'mutual and membership benefit', 'Z': 'other'}
SKIP_NTEE = set('CDMUVX')
KIND = {'03': 'nonprofit', '04': 'civic group', '06': 'business league', '07': 'social club', '08': 'fraternal society',
        '10': 'fraternal society', '19': "veterans' group"}
BUSINESS = re.compile(r"\b(chamber|business|businesses|entrepreneur\w*|merchants|commerce|contractors|realtors|"
                      r"economic development|investors|wall street|enterprise)\b", re.I)
VETS = re.compile(r"\b(veterans?|vets|montford point|tuskegee airmen|buffalo soldiers?|american legion|vfw)\b", re.I)
ROOTS = re.compile(r"\b(genealog\w*|family history|ancestr\w*|descendants?)\b", re.I)
SCHOLAR = re.compile(r"\b(scholarships?|students?|school|schools|academy|college|university|educat\w*|tutor\w*|"
                     r"literacy|stem|hbcus?)\b", re.I)
CULTURE = re.compile(r"\b(history|historical|museum|heritage|arts?|cultur\w*|festival|juneteenth|kwanzaa|carnival|"
                     r"theat(er|re)|dance|music|film|choir|choral|ensemble|poetry|literary|book)\b", re.I)
HEALTH = re.compile(r"\b(health|nurses|physicians|doctors|medical|dental|sickle cell|maternal|doulas?|midwi\w*|"
                    r"wellness|mental|cancer|hiv|aids|diabetes)\b", re.I)


def need_for(name, ntee, sub):
    major = (ntee or 'Z')[0]
    if sub == '19' or VETS.search(name) or (ntee or '').startswith('W30'):
        return 'veterans'
    if JOIN.search(name) or sub in ('07', '08', '10'):
        return 'join'
    if sub == '06' or BUSINESS.search(name) or (ntee or '').startswith(('S41', 'S43', 'S46', 'W60')):
        return 'business'
    if ROOTS.search(name):
        return 'roots'
    if CULTURE.search(name) and major in 'AZN':
        return 'culture'
    if HEALTH.search(name) and major not in 'AB':
        return 'health'
    if major in 'EFGH':
        return 'health'
    if major == 'B' or (major in 'TO' and SCHOLAR.search(name)) or re.search(r'\bscholarships?\b', name, re.I):
        return 'school'
    return {'A': 'culture', 'I': 'legal', 'J': 'work', 'K': 'aid', 'L': 'housing', 'N': 'gather', 'O': 'lead',
            'P': 'aid', 'Q': 'culture', 'R': 'organize', 'T': 'fund', 'W': 'lead', 'Y': 'join'}.get(
        major, 'own' if (ntee or '').startswith(('S20', 'S21', 'S22', 'L')) else 'organize')


# ------------------------------------------------------------------ small cleaners
ACRONYMS = {'NAACP', 'CDFI', 'CDFIS', 'NABJ', 'NBNA', 'BLM', 'NSBE', 'USA', 'US', 'LLC', 'II', 'III', 'IV', 'NE', 'NW', 'SE', 'SW', 'PO', 'HBCU', 'HBCUS', 'YMCA', 'YWCA',
            'CDC', 'NYC', 'DC', 'HIV', 'AIDS', 'STEM', 'IBPOEW', 'PHA', 'NCNW', 'NABSE', 'NSBE', 'NABA', 'NABJ', 'NBMBAA',
            'NOBLE', 'BMWK', 'AKA', 'CEO', 'MLK', 'VA', 'VFW', 'TX', 'FL', 'NY', 'GA', 'MI', 'CA', 'PA', 'IL', 'AR', 'AZ', 'MA', 'MO', 'OK', 'KY', 'WA', 'WI', 'IA', 'UNCF', 'AME', 'CME', 'NPHC', 'LGBT',
            'LGBTQ', 'GED', 'ESL', 'MBA', 'CPA', 'RN', 'PHD'}
SMALL = {'of', 'the', 'and', 'for', 'de', 'del', 'la', 'las', 'los', 'el', 'y', 'at', 'in', 'on', 'to', 'a', 'an', 'or', 'by'}
STATE_ABBRS = set(STATES) | {'OH'}
SOCIAL = ('facebook.com', 'instagram.com', 'linkedin.com', 'twitter.com', 'x.com', 'tiktok.com', 'youtube.com',
          'linktr.ee', 'notavailable.org', 'example.com', 'example.org', 'none.com', 'na.com', 'gmail.com', 'yahoo.com')
POBOX = re.compile(r'\b(p\.?\s*o\.?\s*box|post office box|pob\b|box\s+\d+|pmb\b)|(\bunit|#)\s*#?\s*\d{4,}\b', re.I)
PARKED = re.compile(r'domain (is|may be) for sale|buy this domain|this domain is parked|parked free|hugedomains|'
                    r'sedoparking|dan\.com|afternic|domain has expired|account suspended|godaddy\.com/domainsearch|'
                    r'future home of something quite cool|website coming soon|under construction', re.I)


def smart_title(text):
    """ALL CAPS becomes Normal Case. Mixed-case text is somebody's own spelling and is left alone."""
    text = re.sub(r'\s+', ' ', (text or '').strip())
    if not text or not text.isupper():
        return text
    first = [True]

    def word(m):
        tok = m.group(0)
        was_first, first[0] = first[0], False
        if tok in ACRONYMS:
            return tok
        if re.fullmatch(r'\d+(ST|ND|RD|TH)', tok):
            return tok.lower()
        if tok in ('ST', 'DR', 'FT', 'MT', 'JR', 'SR'):
            return tok.capitalize()
        if re.search(r'\d', tok) or len(tok) == 1:
            return tok
        if not re.search(r'[AEIOUY]', tok) and len(tok) <= 4:
            return tok
        if tok.lower() in SMALL and not was_first:
            return tok.lower()
        if tok.startswith('MC') and len(tok) > 3:
            return 'Mc' + tok[2:].capitalize()
        if tok.startswith("O'") and len(tok) > 3:
            return "O'" + tok[2:].capitalize()
        return tok.capitalize()
    return re.sub(r"[A-Za-z0-9']+", word, text)


STREET_WORDS = {'ST': 'St', 'RD': 'Rd', 'DR': 'Dr', 'LN': 'Ln', 'CT': 'Ct', 'PL': 'Pl', 'BLVD': 'Blvd', 'PKWY': 'Pkwy',
                'HWY': 'Hwy', 'CIR': 'Cir', 'STE': 'Ste', 'TRL': 'Trl', 'FWY': 'Fwy', 'EXPY': 'Expy', 'SQ': 'Sq', 'TER': 'Ter',
                'PLZ': 'Plz', 'XING': 'Xing', 'BLDG': 'Bldg', 'FL': 'Fl', 'RM': 'Rm', 'APT': 'Apt'}


def street_title(text):
    t = smart_title(text)
    return re.sub(r"\b[A-Z]{2,4}\b", lambda m: STREET_WORDS.get(m.group(0), m.group(0)), t) if (text or '').isupper() else t


def phone10(raw):
    d = re.sub(r'\D', '', raw or '')
    if len(d) == 11 and d[0] == '1':
        d = d[1:]
    d = d[:10]
    if len(d) != 10 or d[0] in '01' or d[3] in '01' or len(set(d)) <= 2 or d[3:6] == '555':
        return ''
    return f'{d[:3]}-{d[3:6]}-{d[6:]}'


def zip5(raw):
    m = re.match(r'\d{5}', (raw or '').strip())
    return m.group(0) if m else ''


def clean_url(raw):
    u = (raw or '').strip().rstrip('.,;')
    if not u or re.search(r'\s', u) or len(u) > 150 or '@' in u:
        return ''
    m = re.match(r'(?i)(https?)://', u)
    if m:
        u = u[m.end():]
    parts = re.match(r'([^/?#]*)(.*)', u)
    host, rest = parts.group(1).lower(), parts.group(2)
    if host.startswith('www.www.'):
        host = host[4:]
    if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}', host) or any(host == b or host.endswith('.' + b) for b in SOCIAL):
        return ''
    return f'https://{host}{"" if rest in ("", "/") else rest}'


def sentence(text, city=''):
    """A mission the IRS has in capitals, in normal case, with the words that keep their capitals."""
    t = re.sub(r'\s+', ' ', (text or '').strip()).strip(' .;:-')
    if not t:
        return ''
    if t.isupper():
        t = t.lower()
        t = re.sub(r'(^|[.!?]\s+)([a-z])', lambda m: m.group(1) + m.group(2).upper(), t)
        for w in ('african', 'american', 'americans', 'black', 'caribbean', 'haitian', 'jamaican', 'nigerian', 'ghanaian',
                  'ethiopian', 'somali', 'liberian', 'christian', 'florida', 'texas', 'new york', 'houston', 'dallas', 'austin',
                  'miami', 'orlando', 'tampa', 'jacksonville', 'brooklyn', 'harlem', 'bronx', 'queens', 'san antonio',
                  'juneteenth', 'kwanzaa', 'martin luther king', 'english', 'spanish', 'creole', 'africa', 'god',
                  'dominican republic', 'united states', 'america', 'americans', 'latino', 'hispanic') + tuple(
                      re.sub(r'\\.\?', '.', w) for w in LAND.split('|')):
            t = re.sub(rf'\b{w}\b', w.title(), t)
        if city:
            t = re.sub(rf'\b{re.escape(city.lower())}\b', city, t)
        for w in ACRONYMS | {'NAACP', 'HBCU', 'HBCUS'}:
            t = re.sub(rf'\b{w.lower()}\b', w, t)
        t = re.sub(r'\bi\b', 'I', t)
    if len(t) > 240:
        cut = t[:240]
        t = cut[:cut.rfind('.') + 1] if cut.rfind('.') > 80 else cut.rsplit(' ', 1)[0] + '…'
    return t if t.endswith(('.', '!', '?', '…')) else t + '.'


# ------------------------------------------------------------------ downloads
def get(url, timeout=180):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410) or attempt == 3:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 3:
                raise
        time.sleep(5 * (attempt + 1))


def fetch_to(dest, url, member=None):
    if dest.exists() and dest.stat().st_size > 0:
        return True
    print('fetching', url, flush=True)
    try:
        blob = get(url, timeout=600)
    except urllib.error.HTTPError as exc:
        print(f'  not there ({exc.code})', flush=True)
        return False
    if member:
        zf = zipfile.ZipFile(io.BytesIO(blob))
        names = [n for n in zf.namelist() if re.fullmatch(member, n.split('/')[-1], re.I)]
        if not names:
            print('  no member like', member, 'in', zf.namelist()[:10], flush=True)
            return False
        blob = zf.read(sorted(names)[-1])
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(blob)
    return True


def fetch_all(src, states):
    for st in states:
        fetch_to(src / 'bmf' / f'eo_{st.lower()}.csv', BMF.format(st=st.lower()))
    fetch_to(src / 'epostcard.txt', EPOSTCARD, r'.*\.txt')
    this = date.today().year
    for year in range(this - 3, this + 1):
        fetch_to(src / 'xml' / f'index_{year}.csv', XML_DIR.format(year=year) + f'index_{year}.csv')
    for year in range(this - 1, this - 5, -1):     # the newest year with both files
        if (fetch_to(src / 'ipeds' / f'hd{year}.csv', IPEDS.format(name=f'HD{year}'), rf'hd{year}(_rv)?\.csv')
                and fetch_to(src / 'ipeds' / f'ef{year}a.csv', IPEDS.format(name=f'EF{year}A'), rf'ef{year}a(_rv)?\.csv')):
            break


def read_csv(path):
    raw = path.read_bytes()
    for enc in ('utf-8-sig', 'latin-1'):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    return list(csv.DictReader(io.StringIO(text)))


def amount(row, k):
    try:
        return int(row.get(k) or 0)
    except ValueError:
        return 0


# ------------------------------------------------------------------ the IRS lists
def load_bmf(src, states):
    out = {}
    seen = Counter()
    for st in states:
        path = src / 'bmf' / f'eo_{st.lower()}.csv'
        if not path.exists():
            print('!! no IRS file for', st, flush=True)
            continue
        for r in read_csv(path):
            r = {k: (v or '').strip() for k, v in r.items() if k}
            seen['rows'] += 1
            if r.get('STATE') != st:
                continue
            name, alt = r.get('NAME', ''), r.get('SORT_NAME', '')
            both = f'{name} {alt}'
            if not who_for(both):
                continue
            seen['named'] += 1
            ntee = r.get('NTEE_CD', '').upper()
            if r.get('SUBSECTION') not in KIND or r.get('STATUS') != '01':
                seen['not an allowed 501(c) type in good standing'] += 1
                continue
            if r.get('FOUNDATION') in ('02', '03', '04'):
                seen['private foundation'] += 1
                continue
            if ntee[:1] in SKIP_NTEE and not NAMED.search(both):
                seen['outside what Afromaps lists (environment, animals, religion, science)'] += 1
                continue
            row = {k: v for k, v in r.items() if k != 'ICO'}   # the in-care-of name names a person
            small = amount(r, 'INCOME_AMT') < 50000 and amount(r, 'ASSET_AMT') < 50000
            if small:
                row.pop('STREET', None)
                row['_street_left_out'] = 'small group; its IRS address may be a home'
            out[r['EIN']] = {'ein': r['EIN'], 'name': name, 'alt': alt if alt and alt.upper() not in name.upper() else '',
                             'city': r.get('CITY', ''), 'state': st, 'zip': zip5(r.get('ZIP')), 'ntee': ntee,
                             'sub': r.get('SUBSECTION'), 'period': r.get('TAX_PERIOD', ''), 'bmf': row,
                             'url': '', 'phone': '', 'filed': '', 'mission': ''}
    print('IRS Business Master File:', dict(seen), 'kept', len(out), flush=True)
    return out


def load_epostcard(src, orgs):
    """Website and latest year from the 990-N e-Postcards (pipe-delimited: EIN | tax year | name | gross receipts under |
    terminated | period begin | period end | website | ...)."""
    path = src / 'epostcard.txt'
    if not path.exists():
        return
    hits = 0
    with path.open(encoding='latin-1') as fh:
        for line in fh:
            f = line.rstrip('\r\n').split('|')
            if len(f) < 8 or f[0] not in orgs:
                continue
            o = orgs[f[0]]
            year = f[1].strip()
            if f[4].strip().upper() in ('T', 'TRUE', 'Y'):
                o['terminated'] = True
            if year >= o.get('postcard', ''):
                o['postcard'] = year
                url = clean_url(f[7])
                if url:
                    o['url'] = url
                    hits += 1
    print('990-N e-Postcards: websites for', hits, 'groups', flush=True)


class Remote:
    """Read parts of a file on a web server that answers byte-range requests, without downloading all of it."""

    def __init__(self, url):
        self.url = url
        req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=60) as resp:
            self.size = int(resp.headers['Content-Length'])

    def range(self, start, length):
        end = min(start + length, self.size) - 1
        req = urllib.request.Request(self.url, headers={'User-Agent': UA, 'Range': f'bytes={start}-{end}'})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    if resp.status != 206:
                        raise IOError(f'{self.url} does not answer byte ranges')
                    blob = resp.read()
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt == 3:
                    raise
                time.sleep(3 * (attempt + 1))
        if len(blob) != end - start + 1:
            raise IOError(f'{self.url} sent {len(blob)} bytes for a range of {end - start + 1}')
        return blob


class RemoteFile(io.RawIOBase):
    def __init__(self, remote):
        self.r, self.pos = remote, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.r.size + off
        return self.pos

    def readinto(self, b):
        n = min(len(b), self.r.size - self.pos)
        if n <= 0:
            return 0
        b[:n] = self.r.range(self.pos, n)
        self.pos += n
        return n


def zip_members(url):
    remote = Remote(url)
    zf = zipfile.ZipFile(io.BufferedReader(RemoteFile(remote), buffer_size=1 << 20))
    return {info.filename.split('/')[-1].split('_')[0]: (remote, info)
            for info in zf.infolist() if info.filename.endswith('.xml')}


def member_bytes(remote, info):
    head_len = 30 + len(info.filename.encode()) + 1024
    blob = remote.range(info.header_offset, head_len + info.compress_size)
    if blob[:4] != b'PK\x03\x04':
        raise IOError('not a zip entry')
    n, m = struct.unpack('<HH', blob[26:30])
    data = blob[30 + n + m:30 + n + m + info.compress_size]
    return zlib.decompress(data, -15) if info.compress_type == zipfile.ZIP_DEFLATED else data


def tag(xml, name):
    m = re.search(rf'<(?:\w+:)?{name}>([^<]*)</', xml)
    return html.unescape(m.group(1)).strip() if m else ''


def load_efile(src, orgs):
    """Website, phone, mission and full name from each group's newest Form 990 or 990-EZ, read out of the IRS zips."""
    cache_path = src / 'xml' / 'found.json'
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    newest = {}
    for path in sorted((src / 'xml').glob('index_*.csv')):
        for r in read_csv(path):
            ein = (r.get('EIN') or '').strip().zfill(9)
            if ein not in orgs or r.get('RETURN_TYPE', '').strip() not in ('990', '990EZ'):
                continue
            key = (r.get('TAX_PERIOD', ''), r.get('SUB_DATE', ''))
            if ein not in newest or key > newest[ein][0]:
                newest[ein] = (key, r.get('OBJECT_ID', '').strip(), (r.get('XML_BATCH_ID') or '').strip(), path.stem[-4:],
                               r.get('RETURN_TYPE', '').strip())
    print('e-filed 990 or 990-EZ for', len(newest), 'groups', flush=True)
    for ein, v in newest.items():
        orgs[ein]['filed'] = v[0][0]
        orgs[ein]['return'] = v[4]
    todo = {ein: v for ein, v in newest.items() if v[1] not in cache}
    by_batch = defaultdict(list)
    unbatched = []
    for ein, (key, obj, batch, year, _) in todo.items():
        (by_batch[(year, batch)] if batch else unbatched).append((ein, obj))
    if unbatched:
        for year in sorted({newest[e][3] for e, _ in unbatched}):
            for mm in range(1, 13):
                for letter in 'ABCDEFGH':
                    by_batch[(year, f'{year}_TEOS_XML_{mm:02d}{letter}')].extend(
                        [(e, o) for e, o in unbatched if newest[e][3] == year])
    jobs = []
    for (year, batch), items in sorted(by_batch.items()):
        try:
            members = zip_members(XML_DIR.format(year=year) + f'{batch}.zip')
        except urllib.error.HTTPError as exc:
            if exc.code not in (404, 403):
                print('  ', batch, 'HTTP', exc.code, flush=True)
            continue
        except Exception as exc:
            print('  ', batch, 'could not be read:', str(exc)[:120], flush=True)
            continue
        jobs += [(ein, obj) + members[obj] for ein, obj in items if obj in members]
        print('  ', batch, len(members), 'returns', flush=True)

    def one(job):
        ein, obj, remote, info = job
        xml = member_bytes(remote, info).decode('utf-8', 'replace')
        filer = re.search(r'<(?:\w+:)?Filer>(.*?)</(?:\w+:)?Filer>', xml, re.S)
        f = filer.group(1) if filer else ''
        name = ' '.join(x for x in (tag(f, 'BusinessNameLine1Txt') or tag(f, 'BusinessNameLine1'),
                                    tag(f, 'BusinessNameLine2Txt') or tag(f, 'BusinessNameLine2')) if x)
        return obj, {'url': tag(xml, 'WebsiteAddressTxt'), 'phone': tag(f, 'PhoneNum'), 'name': name,
                     'mission': (tag(xml, 'ActivityOrMissionDesc') or tag(xml, 'MissionDesc')
                                 or tag(xml, 'PrimaryExemptPurposeTxt'))[:600]}

    done = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        for fut in as_completed([pool.submit(one, j) for j in jobs]):
            try:
                obj, found = fut.result()
            except Exception as exc:
                print('   a return could not be read:', str(exc)[:100], flush=True)
                continue
            cache[obj] = found
            done += 1
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache))
    print('read', done, 'new returns;', len(cache), 'in all', flush=True)
    for ein, v in newest.items():
        found = cache.get(v[1])
        if not found:
            continue
        o = orgs[ein]
        o['url'] = clean_url(found['url']) or o['url']
        o['phone'] = phone10(found['phone']) or o['phone']
        o['mission'] = found.get('mission', '')
        o['name990'] = found.get('name', '')


def alive(o):
    """Filed something with the IRS since 2022, and not marked as ended."""
    if o.get('terminated'):
        return False
    return max(o.get('period', ''), o.get('filed', ''), (o.get('postcard') or '') + '12') >= '202201'


# ------------------------------------------------------------------ colleges
def load_colleges(src, states):
    hd = sorted((src / 'ipeds').glob('hd*.csv'))
    ef = sorted((src / 'ipeds').glob('ef*a.csv'))
    if not hd or not ef:
        return {}, ''
    year = ef[-1].stem[2:6]
    colleges = {r['UNITID']: r for r in read_csv(hd[-1])
                if r.get('STABBR') in states and r.get('CYACTIVE') == '1' and r.get('CONTROL') in ('1', '2')}
    levels = defaultdict(dict)
    for r in read_csv(ef[-1]):
        if r.get('UNITID') in colleges:
            levels[r['UNITID']][r.get('EFALEVEL', '').strip()] = r
    out = defaultdict(list)
    for uid, r in colleges.items():
        e = levels[uid].get('2') or levels[uid].get('1')
        hbcu = r.get('HBCU') == '1'
        share = None
        if e:
            try:
                total, black = int(e['EFTOTLT']), int(e['EFBKAAT'])
                share = round(100 * black / total) if total else None
            except (KeyError, ValueError):
                total = 0
        else:
            total = 0
        if not hbcu and not (share is not None and share >= 40 and total >= 500):
            continue
        out[r['STABBR']].append({'unitid': uid, 'hbcu': hbcu, 'share': share, 'total': total, 'ipeds': r})
    return out, year


# ------------------------------------------------------------------ website checks and map points
def check(url):
    """'ok' when the page loads over https and is not a parked domain; 'refused' when the server turns robots away
    (the page is there); '' otherwise."""
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,*/*'})
        with urllib.request.urlopen(req, timeout=20) as resp:
            if not resp.geturl().startswith('https://'):
                return ''
            body = resp.read(200000).decode('utf-8', 'replace')
        return '' if PARKED.search(body) or len(body.strip()) < 200 else 'ok'
    except urllib.error.HTTPError as exc:
        return 'refused' if exc.code in (401, 403, 406, 429) else ''
    except Exception:
        return ''


def check_all(urls):
    out = {}
    print('checking', len(urls), 'websites', flush=True)
    with ThreadPoolExecutor(max_workers=24) as pool:
        for url, res in zip(urls, pool.map(check, urls)):
            out[url] = res
    print('  loads:', sum(1 for v in out.values() if v == 'ok'), 'refuses robots:',
          sum(1 for v in out.values() if v == 'refused'), flush=True)
    return out


def geocode(rows):
    """rows: [(tag, street, city, state, zip)] -> {tag: result}. Census batches of up to 10,000."""
    out = {}
    for i in range(0, len(rows), 9000):
        buf = io.StringIO()
        csv.writer(buf).writerows(rows[i:i + 9000])
        boundary = uuid.uuid4().hex
        body = io.BytesIO()
        for name, val in (('benchmark', 'Public_AR_Current'), ('vintage', 'Current_Current')):
            body.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{val}\r\n'.encode())
        body.write(f'--{boundary}\r\nContent-Disposition: form-data; name="addressFile"; filename="a.csv"\r\n'
                   'Content-Type: text/csv\r\n\r\n'.encode())
        body.write(buf.getvalue().encode('utf-8') + f'\r\n--{boundary}--\r\n'.encode())
        req = urllib.request.Request(CENSUS_URL, data=body.getvalue(), method='POST',
                                     headers={'Content-Type': f'multipart/form-data; boundary={boundary}', 'User-Agent': UA})
        try:
            text = urllib.request.urlopen(req, timeout=900).read().decode('utf-8', 'replace')
        except Exception as exc:
            print('!! Census geocoder:', repr(exc)[:200], flush=True)
            continue
        for f in csv.reader(io.StringIO(text)):
            if len(f) >= 8 and f[2] == 'Match':
                lon, lat = (float(x) for x in f[5].split(','))
                res = {'type': f[3], 'matched': f[4], 'lat': round(lat, 6), 'lon': round(lon, 6), 'tiger_line_id': f[6],
                       'side': f[7]}
                if len(f) >= 12:
                    res.update(state_fips=f[8], county_fips=f[9], tract=f[10], block=f[11])
                out[f[0]] = res
    return out


# ------------------------------------------------------------------ the build
# The IRS second name line is sometimes a person (an officer, or the sole member of an LLC). Afromaps leaves out
# personal names, so a second line that reads like one is dropped.
ORG_WORD = re.compile(
    r"\b(chap\w*|lodge|assoc\w*|club|inc|foundation|fund|societ\w*|league|cent(er|re)|council|network|alliance|"
    r"coalition|collective|committee|team|festival|ministr\w*|museum|project|program\w*|school|academy|institute|"
    r"services?|group|union|org\w*|chamber|frat\w*|soror\w*|post|auxiliary|temple|court|assembly|consistory|alumn\w*|"
    r"graduate|connection|communit\w*|famil\w*|church|conference|federation|partnership|initiative|movement|circle|"
    r"caucus|board|guild|co-?op\w*|house|home|market|farm|ensemble|choir|orchestra|thea\w+|players|dance|arts?|"
    r"cultur\w*|heritage|histor\w*|black|african?|afro\w*|caribbean|haitian|jamaican|natl|national|international|"
    r"intl|america\w*|usa|state|county|city|metro\w*|greater|area|region\w*|district|division|province|branch|local|"
    r"section|links|corp\w*|llc|trust|grand|royal|prince|hall|masons?|shrine|daughters|sons|sisters|brothers|women|"
    r"men|youth|kids|children|girls|boys|scholarship|education\w*|health|medical|nurses|lawyers|engineers|veterans?|"
    r"soldiers|motorcycle|riders|business|economic|development|housing|empower\w*|outreach|support|care|unity|united|"
    r"professionals|affiliate|jurisdiction|juneteenth|celebration|alpha|beta|gamma|delta|epsilon|zeta|eta|theta|iota|"
    r"kappa|lambda|omicron|sigma|upsilon|omega)\b", re.I)


def person_name(alt):
    a = smart_title(alt.strip())   # the IRS file is in capitals
    if re.search(r"\b(mbr|jr|sr)\.?$", a, re.I):
        return True
    toks = a.split()
    if not 2 <= len(toks) <= 3 or sum(len(t) > 2 for t in toks) < 2:
        return False
    if not all(re.fullmatch(r"[A-Z][a-z'\u2019]{2,}(-[A-Z][a-z'\u2019]{2,})?|[A-Z]\.?", t) for t in toks):
        return False
    low = a.lower()
    if ORG_WORD.search(a) or any(s['name'].lower() in low for s in STATES.values()) or low.split()[-1] in KNOWN_CITIES:
        return False
    return True


KNOWN_CITIES = set()


def display_name(o):
    name = html.unescape(o['name'])
    full = html.unescape(o.get('name990', ''))
    if len(name) >= 64 and len(full) > len(name) and full.upper().startswith(name.upper()[:20]):
        name = full
    elif len(name) >= 70:
        name = re.sub(r'(\s+(and|of|for|the|in|on|to|at|&|-|,))+$', '', name.rsplit(' ', 1)[0], flags=re.I)
    name = smart_title(name)
    if o['alt'] and len(o['alt']) < 60 and not re.fullmatch(r'[%#\d\s-]*', o['alt']) and not person_name(o['alt']):
        name += ', ' + smart_title(o['alt'])
    return name


CITY_WORDS = {'BCH': 'Beach', 'PLM': 'Palm', 'FT': 'Fort', 'PT': 'Port', 'PRT': 'Port', 'ST': 'St.', 'SPGS': 'Springs',
              'SPG': 'Springs', 'HTS': 'Heights', 'HGTS': 'Heights', 'CTR': 'Center', 'LK': 'Lake', 'LKS': 'Lakes',
              'MT': 'Mount', 'TERR': 'Terrace', 'TER': 'Terrace', 'GDNS': 'Gardens', 'GRDNS': 'Gardens', 'VLG': 'Village',
              'IS': 'Island', 'ISL': 'Island', 'SHRS': 'Shores', 'JCT': 'Junction', 'LAUD': 'Lauderdale', 'N': 'North',
              'S': 'South', 'E': 'East', 'W': 'West', 'RCHY': 'Richey', 'GRV': 'Grove', 'SPRGS': 'Springs', 'CY': 'City',
              'PK': 'Park', 'BLF': 'Bluff', 'BLFS': 'Bluffs', 'HBR': 'Harbor', 'AFB': 'AFB', 'STA': 'Station'}


def city_name(raw):
    """The IRS file shortens city names to fit 22 letters ("WEST PALM BCH", "NEW PRT RCHY"): spell the usual ones out."""
    if not (raw or '').isupper():
        return raw or ''
    words = raw.split()
    return ' '.join(CITY_WORDS[w] if w in CITY_WORDS and len(words) > 1 and (w not in ('N', 'S', 'E', 'W') or i == 0)
                    else smart_title(w) for i, w in enumerate(words))


def place_of(city, st):
    return f'{city_name(city)}, {STATES[st]["name"]}'


# A chapter of a national Black organization that gives the IRS no phone or website (most file the short 990-N) is
# still listed, with a way to reach it: the national organization's own website, which points people to chapters.
# The national site has to load when the build runs, or the chapter is left out as before.
PARENTS = (
    (r"\bnaacp\b|advancement of colored people", 'the NAACP', 'https://naacp.org/'),
    (r"\burban league\b", 'the National Urban League', 'https://nul.org/'),
    (r"\b(100|one hundred) black men\b", '100 Black Men of America', 'https://100blackmen.org/'),
    (r"\bnational council of negro women\b", 'the National Council of Negro Women', 'https://ncnw.org/'),
    (r"\balpha phi alpha\b", 'Alpha Phi Alpha', 'https://apa1906.net/'),
    (r"\balpha kappa alpha\b", 'Alpha Kappa Alpha', 'https://aka1908.com/'),
    (r"\bkappa alpha psi\b", 'Kappa Alpha Psi', 'https://kappaalphapsi1911.com/'),
    (r"\bomega psi phi\b", 'Omega Psi Phi', 'https://oppf.org/'),
    (r"\bdelta sigma theta\b", 'Delta Sigma Theta', 'https://www.deltasigmatheta.org/'),
    (r"\bphi beta sigma\b", 'Phi Beta Sigma', 'https://pbs1914.org/'),
    (r"\bzeta phi beta\b", 'Zeta Phi Beta', 'https://zphib1920.org/'),
    (r"\bsigma gamma rho\b", 'Sigma Gamma Rho', 'https://sgrho1922.org/'),
    (r"\biota phi theta\b", 'Iota Phi Theta', 'https://iotaphitheta.org/'),
    (r"\bthe links\b|\blinks,? inc", 'The Links', 'https://linksinc.org/'),
    (r"\bjack (and|&) jill\b", 'Jack and Jill of America', 'https://jackandjillinc.org/'),
)


def parent_of(o):
    text = f"{o.get('name990', '')} {o['name']} {o['alt']}"
    return next(((label, url) for rx, label, url in PARENTS if re.search(rx, text, re.I)), None)


def group_listing(o, site, st, parent=None):
    city = city_name(o['city'])
    sub = o['sub']
    need = need_for(f"{o['name']} {o['alt']}", o['ntee'], sub)
    mission = sentence(html.unescape(o['mission'] or ''), city)
    if mission and len(mission) >= 25 and not re.search(r'schedule o|see attached|see statement|^n/?a\b|none\.?$', mission, re.I):
        what = f'From its IRS filing: {mission}'
    else:
        topic = NTEE_MAJOR.get((o['ntee'] or 'Z')[0], 'other')
        what = (f'A {KIND[sub]} in {city} that the IRS files under {topic}.' if o['ntee'] else
                f'A {KIND[sub]} in {city}, listed in the IRS exempt organizations file.')
    if site and o['phone']:
        start = f'Visit its website, or call {o["phone"]}.'
    elif site:
        start = 'Visit its website for programs, meetings and how to take part.'
    elif o['phone']:
        start = f'Call {o["phone"]}.'
    else:
        start = (f'It gives the IRS no phone or website of its own: reach it through {parent[0]}, whose national website '
                 'points people to local chapters.')
    row = {'id': f'{st.lower()}-irs-{o["ein"]}', 'name': display_name(o), 'place': place_of(o['city'], st), 'need': need,
           'what': what, 'who': f'Based in {city} (IRS record)', 'start': start, 'phone': o['phone'],
           'url': site or (parent[1] if parent and not o['phone'] else IRS_SEARCH), 'site': site,
           'source': BMF.format(st=st.lower()), 'checked': TODAY, 'reg': 'irs', 'ein': o['ein'], 'bmf': o['bmf']}
    if parent and not site and not o['phone']:
        row['parent'] = {'name': parent[0], 'url': parent[1]}
    for k in ('mission', 'filed', 'return', 'postcard', 'name990'):
        if o.get(k):
            row.setdefault('irs_returns', {})[k] = html.unescape(o[k]) if isinstance(o[k], str) else o[k]
    return row


def college_listing(c, site, st, year):
    r = c['ipeds']
    city = r.get('CITY', '').strip()
    bits = []
    if c['hbcu']:
        bits.append('A historically Black college or university (HBCU) in the federal college directory.')
    if c['share'] is not None:
        bits.append(f'{c["share"]} percent of its {c["total"]:,} undergraduates are Black (federal college data, fall {year}).')
    phone = phone10(r.get('GENTELE'))
    row = {'id': f'{st.lower()}-ipeds-{c["unitid"]}', 'name': r['INSTNM'].strip(), 'place': f'{city}, {STATES[st]["name"]}',
           'need': 'school', 'what': ' '.join(bits), 'who': 'Students and families looking at college',
           'start': 'See admissions and financial aid on its website' + (f', or call {phone}.' if phone else '.'),
           'phone': phone, 'url': site or IPEDS_PAGE, 'site': site, 'source': IPEDS_PAGE, 'checked': TODAY,
           'reg': 'college', 'ipeds': {k: v for k, v in r.items() if k and v}, 'enrollment': {
               'year': year, 'undergraduates': c['total'], 'black_share': c['share']}}
    street = r.get('ADDR', '').strip()
    try:
        lat, lon = float(r.get('LATITUDE')), float(r.get('LONGITUD'))
        row['address'] = {'street': street, 'city': city, 'state': st, 'zip': zip5(r.get('ZIP')), 'from': 'federal college directory',
                          'line': ', '.join(x for x in (street, city, f'{st} {zip5(r.get("ZIP"))}'.strip()) if x)}
        row['point'] = {'lat': round(lat, 6), 'lon': round(lon, 6), 'match': 'IPEDS'}
    except (TypeError, ValueError):
        pass
    return row


def build(src, states):
    orgs = load_bmf(src, states)
    for step in (load_epostcard, load_efile):
        try:
            step(src, orgs)
        except Exception as exc:   # one source failing still leaves the others
            print('!!', step.__name__, 'failed:', repr(exc)[:300], flush=True)
    living = {e: o for e, o in orgs.items() if alive(o)
              and not abroad(o.get('name990') or o['bmf'].get('NAME', ''), o['mission'] or '',
                             o['bmf'].get('NTEE_CD', ''), o['bmf'].get('CITY', ''))}
    KNOWN_CITIES.update(str(o['bmf'].get('CITY', '')).lower() for o in orgs.values())
    print('filed since 2022:', len(living), 'of', len(orgs), flush=True)
    try:
        colleges, college_year = load_colleges(src, states)
    except Exception as exc:
        print('!! colleges failed:', repr(exc)[:300], flush=True)
        colleges, college_year = {}, ''
    # One address given by several groups is a national or umbrella site, not the group's own.
    uses = Counter(o['url'] for o in living.values() if o['url'])
    for o in living.values():
        if o['url'] and uses[o['url']] > 2:
            o['url'] = ''
    urls = sorted({o['url'] for o in living.values() if o['url']} | {url for _, _, url in PARENTS} |
                  {clean_url(c['ipeds'].get('WEBADDR', '')) for rows in colleges.values() for c in rows} - {''})
    answers = check_all(urls)
    OUT.mkdir(parents=True, exist_ok=True)
    for st in states:
        rows = []
        for o in sorted((o for o in living.values() if o['state'] == st), key=lambda o: o['ein']):
            site = o['url'] if answers.get(o['url']) else ''
            # Some false matches only show once the name is title-cased ("AME Rican Legion").
            parent = None if (site or o['phone']) else parent_of(o)
            if parent and not answers.get(parent[1]):
                parent = None
            if (site or o['phone'] or parent) and not NOT_HERE.search(display_name(o)):
                rows.append(group_listing(o, site, st, parent))
        # Chapters filed at their national office (all of a sorority's chapters at its Chicago headquarters ZIP, say) do
        # not say where the chapter meets, so they are left out.
        central = Counter((r['parent']['name'], r['bmf'].get('ZIP', '')) for r in rows if 'parent' in r)
        rows = [r for r in rows if 'parent' not in r or central[(r['parent']['name'], r['bmf'].get('ZIP', ''))] <= 3]
        # The same group under two EINs (a chapter and its foundation filing alike) is listed once.
        seen, kept = {}, []
        for r in sorted(rows, key=lambda r: (-bool(r['site']), -bool(r['phone']), r['id'])):
            legal = re.sub(r'\b(inc|incorporated|corp|corporation|the)\b', '', r['bmf'].get('NAME', r['name']).lower())
            k = (re.sub(r'[^a-z0-9]', '', legal), r['place'])
            if 'parent' in r:   # chapters share the national legal name: tell them apart by their chapter name
                k = k + (r['name'].lower(),)
            # Projects of one group filed under its name (housing funds, chapters' foundations) share its phone.
            k2 = (r['phone'], re.sub(r'[^a-z0-9]', '', legal)[:24], r['place']) if r['phone'] else None
            if k not in seen and (k2 is None or k2 not in seen):
                seen[k] = 1
                if k2:
                    seen[k2] = 1
                kept.append(r)
        rows = kept
        for c in colleges.get(st, []):
            url = clean_url(c['ipeds'].get('WEBADDR', ''))
            rows.append(college_listing(c, url if answers.get(url) else '', st, college_year))
        # Street points: a group that is not small and has a street that is not a PO box.
        todo = []
        for r in rows:
            b = r.get('bmf')
            if b and b.get('STREET') and not POBOX.search(b['STREET']):
                todo.append((r['id'], b['STREET'], b.get('CITY', ''), st, zip5(b.get('ZIP'))))
        geo = geocode(todo) if todo else {}
        for r in rows:
            g = geo.get(r['id'])
            if not g:
                continue
            b = r['bmf']
            m = re.search(r',\s*([A-Z]{2}),\s*(\d{5})$', g['matched'])
            if not m or m.group(1) != st or m.group(2) != zip5(b.get('ZIP')):
                continue   # the Census put it somewhere other than the ZIP the IRS has: no point
            r['geocode'] = g
            street, city, z = street_title(b['STREET']), city_name(b.get('CITY', '')), zip5(b.get('ZIP'))
            r['address'] = {'street': street, 'city': city, 'state': st, 'zip': z, 'from': 'IRS record',
                            'line': f'{street}, {city}, {st} {z}'}
            r['point'] = {'lat': g['lat'], 'lon': g['lon'], 'match': g['type']}
        rows.sort(key=lambda r: (r['need'], r['name'].lower()))
        data = {
            'note': 'Written by scripts/registry.py from federal files. Do not edit by hand. Every field each file gives is kept, '
                    'except the IRS in-care-of name (a person) and the street of a small group (often a home).',
            'built_on': TODAY,
            'sources': {'irs_bmf': BMF_PAGE, 'irs_bmf_file': BMF.format(st=st.lower()), 'irs_990n': EPOSTCARD_PAGE,
                        'irs_990_efile': EPOSTCARD_PAGE, 'ipeds': IPEDS_PAGE, 'census_geocoder': CENSUS_PAGE},
            'college_year': college_year,
            'counts': {'groups': sum(1 for r in rows if r['reg'] == 'irs'), 'colleges': sum(1 for r in rows if r['reg'] == 'college'),
                       'at_a_street_address': sum(1 for r in rows if 'point' in r),
                       'by_section': dict(sorted(Counter(r['need'] for r in rows).items()))},
            'listings': rows,
        }
        (OUT / f'{st.lower()}.json').write_text(json.dumps(data, ensure_ascii=False, indent=0) + '\n', encoding='utf-8')
        print(f'{st}: {data["counts"]}', flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src', type=Path)
    ap.add_argument('states', nargs='*', default=list(DEFAULT_STATES))
    ap.add_argument('--no-fetch', action='store_true', help='use only what is already in SRC')
    a = ap.parse_args()
    states = [s.upper() for s in a.states]
    bad = [s for s in states if s not in STATES]
    if bad:
        sys.exit(f'not in data/states.json: {bad}')
    if not a.no_fetch:
        fetch_all(a.src, states)
    build(a.src, states)


if __name__ == '__main__':
    main()
