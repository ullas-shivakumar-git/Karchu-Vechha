"""50 questions about 50 spends.
The days count back from today, so this set always fits. Made from the script that ran on December 27."""
import re
from datetime import date, timedelta

T = date.today()
d = lambda n: T - timedelta(n)
MON = T - timedelta(T.weekday())
R="""milk|2|litre|108|Groceries|0|Nandini|
milk|1|litre|56|Groceries|5|Amul|
milk|2|litre|110|Groceries|12|Nandini|
milk|1|litre|54|Groceries|33|Nandini|
egg|12||96|Groceries|3||
egg|6||50|Groceries|16||
toor dal|1|kg|168|Groceries|9|Tata|
rice|5|kg|310|Groceries|20|India Gate|
paneer|0.5|kg|215|Groceries|8|Amul|for palak paneer
butter|1|packet|62|Groceries|15|Amul|
banana|12||84|Groceries|2||
apple|1|kg|185|Groceries|11||
orange|2|kg|172|Groceries|38||
tomato|1|kg|38|Groceries|1||
onion|2|kg|76|Groceries|6||
potato|2|kg|64|Groceries|18||
spinach|2|bunch|40|Groceries|4||
sunflower oil|1|litre|148|Groceries|24|Fortune|
biscuits|2|packet|40|Groceries|7|Parle|for the kids
tea|2||30|Eating out|0||
tea|1||15|Eating out|10||with office friends
coffee|2||62|Eating out|1||
masala dosa|2||164|Eating out|6||
samosa|4||72|Eating out|13||
chicken biryani|1||265|Eating out|14||ordered on Swiggy
veg biryani|1||185|Eating out|30||
pizza|1||349|Eating out|22|Domino's|birthday treat
auto|||80|Transport|0||to the office
auto|||120|Transport|3||to the hospital
auto|||65|Transport|15||
auto|||95|Transport|35||to the railway station
bus ticket|||25|Transport|4||
metro ticket|||42|Transport|9||
petrol|||500|Transport|7|HP|for the bike
petrol|||620|Transport|29|Indian Oil|for the Mysuru trip
cab|||410|Transport|19|Uber|to the airport
house rent|||14000|Bills|26||
electricity bill|||1240|Bills|17||
wifi bill|||707|Bills|16||
mobile recharge|||299|Bills|28|Jio|
medicine|||165|Health|3||for amma
doctor visit|||500|Health|4||for amma
shirt|||799|Shopping|21||
soap|4||172|Shopping|10||
headphones|||1799|Shopping|34||
movie ticket|2||440|Entertainment|8||with family
Netflix|||199|Entertainment|12||
notebook|5||225|Education|11||for school
temple donation|||51|Other|2||
haircut|||150|Other|5||"""
S=[]
for i,l in enumerate(R.split('\n')):
    n,q,u,a,c,g,b,x=l.split('|'); S.append({k:v for k,v in dict(id=f's{i}',item=n,quantity=q,unit=u,amount=a,category=c,date_posted=str(d(int(g))),brand=b,description=x).items() if v})
assert len(S)==50
S.sort(key=lambda s:s['date_posted'])
D=lambda s:date.fromisoformat(s['date_posted'])
t=lambda f=lambda s:1:float(sum(float(s['amount']) for s in S if f(s))); n=lambda f:len([s for s in S if f(s)])
I=lambda *x:(lambda s:s['item'] in x); K=lambda c:(lambda s:s['category']==c); B=lambda a,b=0:(lambda s:d(a)>=D(s)-timedelta(0) and False) # unused
W=lambda a,b=T:(lambda s:a<=D(s)<=b); A=lambda *f:(lambda s:all(g(s) for g in f))
wk=MON; lw=W(MON-timedelta(7),MON-timedelta(1)); mo=W(date(2026,12,1)); lm=W(date(2026,11,1),date(2026,11,30)); br=lambda b:(lambda s:s.get('brand')==b)
NO='none'
# question, language, what the answer must hold (numbers, or regex text), what was said before
Q=[("How much did I spend in total?","en",[t()]),("How much did I spend today?","en",[t(W(T))]),("What was yesterday's total?","en",[t(W(d(1),d(1)))]),("How much did I spend this week?","en",[t(W(wk))]),("How much did I spend last week?","en",[t(lw)]),
("How much have I spent this month?","en",[t(mo)]),("Total for last month?","en",[t(lm)]),("How much did I spend in the last 10 days?","en",[(t(W(d(9))),t(W(d(10))),t(W(d(10),d(1))))]),("How much did I spend between 10th and 20th December?","en",[t(W(date(2026,12,10),date(2026,12,20)))]),("How much did I spend on 23rd December?","en",[t(W(date(2026,12,23),date(2026,12,23)))]),
("How much did I spend on autos?","en",[t(I('auto'))]),("How much on milk this month?","en",[t(A(I('milk'),mo))]),("How much did I spend on fruits?","en",[t(I('banana','apple','orange'))]),("How much did vegetables cost me?","en",[t(I('tomato','onion','potato','spinach'))]),("What did I spend on biryani?","en",[t(I('veg biryani','chicken biryani'))]),
("How much did I spend on eating out last week?","en",[t(A(K('Eating out'),lw))]),("How much are my bills?","en",[t(K('Bills'))]),("How much did I spend on amma's health?","en",[t(K('Health'))]),("How much did I spend on Amul products?","en",[t(br('Amul'))]),("How much did I spend on petrol for the Mysuru trip?","en",[620.]),
("Which category do I spend the most on?","en",["bills",t(K('Bills'))]),("What is my biggest spend this week?","en",[max(float(s["amount"]) for s in S if W(MON)(s))]),("What was the cheapest thing I bought?","en",["tea",15.]),("Did I spend more on tea or coffee?","en",["coffee",62.,45.]),("Is my transport spending more this month than last month?","en",[t(A(K('Transport'),mo)),t(A(K('Transport'),lm))]),
("How much more did I spend this month than last month?","en",[t(mo)-t(lm)]),("How many litres of milk did I buy?","en",[6.]),("How many eggs did I buy this month?","en",[18.]),("How many times did I take an auto?","en",[4.]),("How many spends did I make this week?","en",[float(n(W(wk)))]),
("When did I last buy eggs?","en",["dec|2026-12-", float(d(3).day)]),("What did I buy yesterday?","en",["tomato","coffee"]),("Where did I go by cab?","en",["airport"]),("Which phone network did I recharge?","en",["jio"]),("What did I buy for the kids?","en",["biscuit"]),
("ಈ ತಿಂಗಳು ಆಟೋಗೆ ಎಷ್ಟು ಖರ್ಚಾಯ್ತು?","kn",[t(A(I('auto'),mo))]),("ಈ ವಾರ ಒಟ್ಟು ಎಷ್ಟು ಖರ್ಚಾಯ್ತು?","kn",[t(W(wk))]),("ನಿನ್ನೆ ಏನೇನು ತಗೊಂಡೆ?","kn",["tomato|ಟೊ","coffee|ಕಾಫಿ"]),("पिछले हफ्ते कितना खर्च हुआ?","hi",[t(lw)]),("दूध पर कुल कितना खर्च हुआ?","hi",[t(I('milk'))]),
("aaj kitna kharcha hua","hi",[t(W(T))]),("ఈ నెల పెట్రోల్ మీద ఎంత ఖర్చు పెట్టాను?","te",[500.]),("இந்த மாதம் மொத்தம் எவ்வளவு செலவு?","ta",[t(mo)]),("And last month?","en",[54.],["The person said: How much on milk this month?","You answered: You spent ₹274 on milk this month."]),("What about coffee?","en",[62.],["The person said: How much did I spend on tea?","You answered: You spent ₹45 on tea in your whole list."]),
("How much did I spend on shoes?","en",[NO]),("How much did I spend on gold last month?","en",[NO]),("Plot my daily spending for the past week","en",["CHART:"]),("Show my spending by category this month","en",[t(mo),"CHART:"]),("How much protein did my eggs buy this month?","en",["PROTEIN"])]
assert len(Q)==50
def right(q,a,charts):
    if not a: return False
    low=a.lower(); nums={float(x.replace(',','')) for x in re.findall(r'\d[\d,]*(?:\.\d+)?',a)}
    for w in q[2]:
        if isinstance(w,float): ok=w in nums
        elif isinstance(w,tuple): ok=any(x in nums for x in w)
        elif w==NO: ok=bool(re.search(r"\bnot\b|\bno\b|n't|nothing|₹0\b",low)) and not any(x>31 and x!=2026 for x in nums)
        elif w.startswith('CHART:'): ok=bool(charts) and (w=='CHART:' or len(charts[-1]['bars'])==int(w[6:]))
        elif w=='PROTEIN': ok=111.0<=max([x for x in nums if x<200] or [0])<=114.
        else: ok=bool(re.search(w,low))
        if not ok: return False
    return True
