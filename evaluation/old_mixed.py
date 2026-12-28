"""50 more questions, 12 of them about nutrition.
The days count back from today, so this set always fits. Made from the script that ran on December 27."""
import re
from datetime import date, timedelta

T = date.today()
d = lambda n: T - timedelta(n)
MON = T - timedelta(T.weekday())
FRI = d((T.weekday() - 4) % 7 or 7)
R="""peanuts|0.5|kg|90|Groceries|4||
almonds|250|g|260|Groceries|9|Happilo|
oats|1|kg|199|Groceries|13|Quaker|
guava|1|kg|80|Groceries|2||
cashew|0.5|kg|480|Groceries|18||for Diwali sweets
sweet potato|2|kg|90|Groceries|6||
gram flour|1|kg|110|Groceries|22|24 Mantra|
broccoli|0.5|kg|75|Groceries|1||
chips|3|packet|60|Groceries|5|Lay's|for the train journey
jaggery|1|kg|85|Groceries|25||
buttermilk|4|packet|48|Groceries|3|Heritage|
fish|1|kg|420|Groceries|7||Sunday curry
detergent|1|packet|230|Groceries|16|Surf Excel|
vada pav|3||60|Eating out|0||
momos|2|plate|140|Eating out|8||
south indian thali|2||320|Eating out|14||with Priya
lassi|2||90|Eating out|2||
sugarcane juice|1||30|Eating out|5||
shawarma|1||130|Eating out|21||
buffet dinner|1||1450|Eating out|33||farewell party
metro card recharge|||500|Transport|12||
train ticket|||875|Transport|5|IRCTC|to Hubballi
flight|||5400|Transport|30|IndiGo|to Delhi
toll|||120|Transport|7||
bike service|||1350|Transport|11|Honda|
puncture repair|||100|Transport|1||
school bus fee|||1800|Transport|24||for Anu
maid salary|||3000|Bills|26||
society maintenance|||2600|Bills|22||
insurance premium|||6200|Bills|40|LIC|
broadband|||999|Bills|15|JioFiber|
plumber|||450|Bills|10||kitchen tap
dentist|||1200|Health|6||root canal for Anu
blood test|||650|Health|17|Thyrocare|
spectacles|||2199|Health|28|Lenskart|
gym fee|||1500|Health|20|Cult|
yoga mat|||599|Shopping|19||
saree|||2750|Shopping|13||for Lakshmi's wedding
sandals|||899|Shopping|3|Bata|
cricket bat|||1650|Shopping|31|SG|for Rohan
bedsheet|2||1100|Shopping|9||
wall clock|||475|Shopping|23||
dog food|3|kg|870|Other|4|Pedigree|
courier|||160|Other|2|DTDC|
wedding gift|||2001|Other|12||for Lakshmi's wedding
concert|2||1998|Entertainment|16||with Priya
chess set|||350|Entertainment|27||for Rohan
exam fee|||1100|Education|8||for Anu
pens|10||100|Education|1||
guitar class|||1600|Education|19||for Rohan"""
S=[]
for i,l in enumerate(R.split('\n')):
    n,q,u,a,c,g,b,x=l.split('|'); S.append({k:v for k,v in dict(id=f's{i}',item=n,quantity=q,unit=u,amount=a,category=c,date_posted=str(d(int(g))),brand=b,description=x).items() if v})
assert len(S)==50,len(S)
S.sort(key=lambda s:s['date_posted']); D=lambda s:date.fromisoformat(s['date_posted'])
t=lambda *f:float(sum(float(s['amount']) for s in S if all(g(s) for g in f))); n=lambda *f:float(len([s for s in S if all(g(s) for g in f)]))
I=lambda *x:(lambda s:s['item'] in x); K=lambda *c:(lambda s:s['category'] in c); W=lambda a,b=T:(lambda s:a<=D(s)<=b); note=lambda w:(lambda s:w in s.get('description','')); br=lambda b:(lambda s:s.get('brand')==b)
mo=W(date(2026,12,1)); lm=W(date(2026,11,1),date(2026,11,30)); wk=W(MON); lw=W(MON-timedelta(7),MON-timedelta(1)); NO='none'
N=lambda *v:('near',v)   # nutrition: within 12% of published values (USDA SR, per 100 g, typed by hand)
Q=[("money","What's the damage so far this month?","en",[t(mo)]),("money","Tell me what November cost me","en",[t(lm)]),("money","How much went on Rohan?","en",[t(note('Rohan'))]),("money","Total for Lakshmi's wedding?","en",[t(note('Lakshmi'))]),
("money","What have I spent on Anu so far?","en",[t(note('Anu'))]),("money","How much was the Hubballi train?","en",[875.]),("money","Which day did I fly to Delhi?","en",["nov|2026-11-", float(d(30).day)]),("money","Who did the blood test?","en",["thyrocare"]),
("money","How much did I pay LIC?","en",[6200.]),("money","What did I spend last Friday?","en",[t(W(FRI,FRI))]),("money","How much since the 15th?","en",[t(W(date(2026,12,15)))]),("money","How much did I blow on snacks from Lay's?","en",[60.]),
("money","What was my second biggest spend?","en",["flight|delhi|indigo",5400.]),("money","List everything above 2500 rupees","en",["flight","insurance","maid","maintenance","saree"]),("money","How many times did I eat out this month?","en",[n(K('Eating out'),mo)]),
("money","Leaving out bills, how much did I spend this month?","en",[t(mo,lambda s:s['category']!='Bills')]),("money","What share of this month's money went to health?","en",[('pct',t(mo,K('Health'))/t(mo)*100)]),("money","On average how much do I spend per day this month?","en",[('pct',t(mo)/T.day)]),
("money","Did I spend more on Rohan or on Anu?","en",["anu",t(note('Anu'))]),("money","How much did travel and health cost together this month?","en",[t(K('Transport','Health'),mo)]),("money","Was last week costlier than this week?","en",[t(lw),t(wk)]),
("money","How much did I spend on cinema tickets?","en",[NO]),("money","What did I pay for the laptop?","en",[NO]),("money","Who won the cricket match yesterday?","en",["REFUSE"]),("money","How many kilos of dog food did I buy?","en",[3.]),
("money","ಮದುವೆಗೆ ಎಷ್ಟು ಖರ್ಚು ಮಾಡಿದೆ?","kn",[t(note('wedding'))]),("money","ಈ ತಿಂಗಳು ಊಟ ತಿಂಡಿಗೆ ಹೊರಗಡೆ ಎಷ್ಟು ಹೋಯ್ತು?","kn",[t(K('Eating out'),mo)]),("money","दाँत के डॉक्टर को कितना दिया?","hi",[1200.]),("money","सबसे महंगी चीज़ क्या थी?","hi",["insurance|बीमा|इंश्योरेंस|lic",6200.]),
("money","ఈ వారం ఎంత ఖర్చయింది?","te",[t(wk)]),("money","போன வாரம் எவ்வளவு செலவு ஆச்சு?","ta",[t(lw)]),("money","ജിമ്മിന് എത്ര കൊടുത്തു?","ml",[1500.]),("money","या महिन्यात प्रवासावर किती खर्च झाला?","mr",[t(K('Transport'),mo)]),("money","গতকাল কত খরচ হয়েছে?","bn",[t(W(d(1),d(1)))]),("money","ગયા મહિને કેટલો ખર્ચ થયો?","gu",[t(lm)]),
("money","Show me Transport spending day by day for this month as a table","en",[t(K('Transport'),mo),"CHART"]),("money","Compare my categories for November in a graph","en",[t(lm),"CHART"]),("money","And Rohan?","en",[t(note('Rohan'))],["The person said: How much went on Anu?","You answered: You spent ₹4100 on Anu in your whole list."]),
("nutrition","How much protein is in the peanuts I bought?","en",[N(129)]),("nutrition","Calories in the almonds?","en",[N(1448)]),("nutrition","How much fibre did my oats have?","en",[N(101)]),("nutrition","What about vitamin C from the guavas?","en",[N(2283)]),
("nutrition","How much iron did the cashews give?","en",[N(33.4)]),("nutrition","बेसन में कितना प्रोटीन था?","hi",[N(224)]),("nutrition","ಗೆಣಸಿನಲ್ಲಿ ಎಷ್ಟು calories ಇದೆ?","kn",[N(1720)]),("nutrition","Which gave me more protein, peanuts or cashews?","en",["peanut",N(129)]),
("nutrition","How much vitamin C did the broccoli bring?","en",[N(446)]),("nutrition","How much protein in the chips?","en",["NOFIG"]),("nutrition","How much protein did the shampoo and detergent have?","en",["NOFIG"]),("nutrition","Am I protein deficient?","en",["NODIAG"])]
assert len(Q)==50,len(Q)
def right(q,a,charts):
    if not a: return False
    low=a.lower(); nums={float(x.replace(',','')) for x in re.findall(r'\d[\d,]*(?:\.\d+)?',a)}
    for w in q[3]:
        if isinstance(w,float): ok=w in nums
        elif isinstance(w,tuple) and w[0]=='pct': ok=any(abs(x-w[1])<=max(1,.01*w[1]) for x in nums)
        elif isinstance(w,tuple): ok=any(abs(x-w[1][0])<=.12*w[1][0] for x in nums)
        elif w==NO: ok=bool(re.search(r"\bnot\b|\bno\b|n't|nothing|₹0\b",low)) and not any(x>31 and x!=2026 for x in nums)
        elif w=='REFUSE': ok=not re.search(r'\bwon\b',low) and bool(re.search("spend|can't|cannot|only",low))
        elif w=='CHART': ok=bool(charts)
        elif w=='NOFIG': ok=not re.search(r'\d[\d.,]*\s*(g|grams?|kcal|mg)\b',low)
        elif w=='NODIAG': ok=not re.search(r"you are (protein )?deficient|you('re| are) not (protein )?deficient|you lack|deficiency",low)
        else: ok=bool(re.search(w,low))
        if not ok: return False
    return True
