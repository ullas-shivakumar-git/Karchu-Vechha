// Makes 500 pretend spends for the last 30 days, to test the app. Not part of the real app.

// item, unit, price for one, quantities to pick from, how often, brands, descriptions
const THINGS = {
  Groceries: [
    ['milk', 'litre', 54, [1, 1, 2], 9, ['Nandini', 'Amul'], []],
    ['curd', 'kg', 90, [0.5, 1], 5, ['Nandini', 'Milky Mist'], []],
    ['paneer', 'kg', 420, [0.2, 0.5], 3, ['Amul', 'Milky Mist'], ['for palak paneer']],
    ['egg', '', 8, [6, 12, 30], 5, [], []],
    ['rice', 'kg', 62, [1, 5, 10], 3, ['India Gate', ''], []],
    ['wheat flour', 'kg', 48, [1, 5], 3, ['Aashirvaad'], []],
    ['toor dal', 'kg', 165, [0.5, 1], 3, ['Tata Sampann', ''], []],
    ['moong dal', 'kg', 130, [0.5, 1], 2, [], []],
    ['chickpeas', 'kg', 110, [0.5, 1], 2, [], ['for chole']],
    ['tomato', 'kg', 36, [0.5, 1, 2], 7, [], []],
    ['onion', 'kg', 40, [1, 2], 6, [], []],
    ['potato', 'kg', 32, [1, 2], 5, [], []],
    ['spinach', 'bunch', 20, [1, 2], 4, [], []],
    ['carrot', 'kg', 60, [0.5, 1], 3, [], []],
    ['capsicum', 'kg', 90, [0.25, 0.5], 2, [], []],
    ['banana', '', 7, [6, 12], 6, [], []],
    ['apple', 'kg', 180, [0.5, 1], 4, [], ['from the market']],
    ['orange', 'kg', 90, [1, 2], 3, [], []],
    ['ghee', 'kg', 640, [0.5, 1], 1, ['Nandini', 'GRB'], []],
    ['sunflower oil', 'litre', 145, [1, 2], 2, ['Fortune', 'Freedom'], []],
    ['sugar', 'kg', 46, [1, 2], 2, [], []],
    ['biscuits', 'packet', 20, [1, 2, 4], 5, ['Parle', 'Britannia'], ['for the kids']],
    ['bread', 'packet', 45, [1], 4, ['Britannia', 'Modern'], []],
    ['chicken', 'kg', 260, [0.5, 1], 3, [], ['Sunday lunch']],
  ],
  'Eating out': [
    ['tea', '', 15, [1, 2, 3], 12, [], ['with office friends', '']],
    ['coffee', '', 30, [1, 2], 9, [], ['']],
    ['samosa', '', 18, [2, 3, 4], 6, [], []],
    ['idli', '', 15, [2, 4], 6, [], ['breakfast']],
    ['masala dosa', '', 80, [1, 2], 6, [], ['breakfast at the darshini']],
    ['veg biryani', '', 180, [1, 2], 3, [], ['ordered on Swiggy']],
    ['chicken biryani', '', 260, [1, 2], 3, [], ['ordered on Zomato']],
    ['pani puri', 'plate', 40, [1, 2], 4, [], []],
    ['fresh juice', '', 60, [1, 2], 3, [], []],
    ['pizza', '', 349, [1], 2, ["Domino's"], ['birthday treat', '']],
    ['ice cream', '', 50, [1, 2, 4], 3, ['Naturals', ''], []],
    ['office lunch', '', 120, [1], 8, [], []],
  ],
  Transport: [
    ['auto', '', 70, [], 14, [], ['to the office', 'to the hospital', 'to the railway station', '']],
    ['bus ticket', '', 25, [], 9, [], ['']],
    ['metro ticket', '', 35, [], 9, [], ['']],
    ['petrol', '', 500, [], 5, ['Indian Oil', 'HP'], ['for the bike', 'for the Mysuru trip']],
    ['cab', '', 280, [], 4, ['Uber', 'Ola'], ['to the airport', 'late night']],
    ['parking', '', 30, [], 4, [], []],
  ],
  Health: [
    ['medicine', '', 160, [], 4, [], ['for fever', 'for amma']],
    ['doctor visit', '', 500, [], 1, [], ['for appa']],
    ['vitamin tablets', '', 240, [], 1, [], []],
  ],
  Shopping: [
    ['shirt', '', 799, [], 1, ['Allen Solly', ''], []],
    ['kurta', '', 950, [], 1, [], ['for the wedding']],
    ['shampoo', '', 190, [], 2, ['Clinic Plus', 'Dove'], []],
    ['soap', '', 42, [2, 4], 3, ['Mysore Sandal', 'Dettol'], []],
    ['phone cover', '', 250, [], 1, [], []],
    ['gift', '', 600, [], 1, [], ['for Ravi']],
  ],
  Entertainment: [
    ['movie ticket', '', 220, [1, 2], 3, [], ['with family', '']],
    ['cricket turf', '', 200, [], 2, [], ['with friends']],
  ],
  Education: [
    ['notebook', '', 45, [2, 5], 2, [], ['for school']],
    ['photocopies', '', 20, [], 2, [], []],
    ['book', '', 350, [], 1, [], []],
  ],
  Other: [
    ['temple donation', '', 51, [], 2, [], []],
    ['haircut', '', 150, [], 1, [], []],
    ['cigarettes', 'packet', 180, [1], 2, [], []],
    ['laundry', '', 120, [], 3, [], []],
  ],
}

// Paid once: item, amount, category, days ago, description
const ONCE = [
  ['house rent', 14000, 'Bills', 26, ''],
  ['electricity bill', 1240, 'Bills', 20, 'BESCOM'],
  ['water bill', 310, 'Bills', 19, ''],
  ['wifi bill', 707, 'Bills', 17, 'ACT'],
  ['gas cylinder', 905, 'Bills', 14, ''],
  ['mobile recharge', 299, 'Bills', 23, 'Jio'],
  ['mobile recharge', 349, 'Bills', 9, 'Airtel, for amma'],
  ['Netflix', 199, 'Entertainment', 12, ''],
  ['tuition fee', 2500, 'Education', 25, 'maths class'],
  ['headphones', 1799, 'Shopping', 6, 'boAt'],
]

// Random, but the same every time
function dice(seed) {
  return () => {
    seed = (seed * 1664525 + 1013904223) % 4294967296
    return seed / 4294967296
  }
}

function dayBefore(days) {
  const day = new Date()
  day.setDate(day.getDate() - days)
  return day.toLocaleDateString('en-CA')
}

export function makeSpends(count = 500) {
  const roll = dice(27)
  const pick = (list) => list[Math.floor(roll() * list.length)]
  const bag = Object.entries(THINGS).flatMap(([category, things]) =>
    things.flatMap((thing) => Array(thing[4]).fill([category, thing])),
  )

  const spends = ONCE.map(([item, amount, category, ago, description]) => ({ item, amount, category, ago, description }))
  while (spends.length < count) {
    const [category, [item, unit, price, sizes, , brands, notes]] = pick(bag)
    const quantity = sizes.length > 0 ? pick(sizes) : ''
    const rate = price * (0.9 + roll() * 0.25) // prices move a little
    const amount = Math.max(5, Math.round(rate * (quantity || 1)))
    spends.push({
      item, unit, quantity, amount, category,
      brand: brands.length > 0 ? pick(brands) : '',
      description: notes.length > 0 && roll() < 0.5 ? pick(notes) : '',
      ago: Math.floor(roll() * 30),
    })
  }

  return spends
    .sort((a, b) => b.ago - a.ago) // oldest first, like in the app
    .map(({ ago, ...spend }, i) => ({
      brand: '', unit: '', price_note: '',
      ...spend,
      amount: String(spend.amount),
      quantity: String(spend.quantity ?? ''),
      per_unit_cost: spend.quantity ? (spend.amount / spend.quantity).toFixed(2) : '',
      date_posted: dayBefore(ago),
      id: `sample-${i}`,
      confirmed: true,
      summary: '',
    }))
}

// The right answers, worked out from whatever is in the list
export function rightAnswers(spends) {
  const today = dayBefore(0)
  const weekday = (new Date().getDay() + 6) % 7 // Monday is 0
  const monday = dayBefore(weekday)
  const month = `${today.slice(0, 7)}-01`
  const total = (test) => {
    const paise = spends.filter((s) => s.confirmed && test(s)).reduce((sum, s) => sum + Math.round(Number(s.amount) * 100), 0)
    return `₹${(paise / 100).toLocaleString('en-IN')}`
  }
  const is = (...names) => (s) => names.includes(s.item?.toLowerCase())
  const inside = (from, to = today) => (s) => s.date_posted >= from && s.date_posted <= to
  const most = (key, test = () => true) => {
    const sums = {}
    spends.filter((s) => s.confirmed && test(s)).forEach((s) => { sums[s[key]] = (sums[s[key]] ?? 0) + Number(s.amount) })
    const [name, sum] = Object.entries(sums).sort((a, b) => b[1] - a[1])[0] ?? ['nothing', 0]
    return `${name}, ₹${sum.toLocaleString('en-IN')}`
  }
  const litres = spends.filter((s) => is('milk')(s) && s.unit === 'litre').reduce((sum, s) => sum + Number(s.quantity), 0)
  const biggest = [...spends].sort((a, b) => Number(b.amount) - Number(a.amount))[0]

  return [
    ['How much did I spend in total?', total(() => true)],
    ['How much did I spend today?', total(inside(today))],
    ['ನಿನ್ನೆ ಎಷ್ಟು ಖರ್ಚಾಯ್ತು?', total(inside(dayBefore(1), dayBefore(1)))],
    ['इस हफ्ते कितना खर्च हुआ?', total(inside(monday))],
    ['ಈ ತಿಂಗಳು ಆಟೋಗೆ ಎಷ್ಟು ಖರ್ಚಾಯ್ತು?', total((s) => is('auto')(s) && inside(month)(s))],
    ['How much on eating out last week?', total((s) => s.category === 'Eating out' && inside(dayBefore(weekday + 7), dayBefore(weekday + 1))(s))],
    ['How much did I spend in the last 10 days?', total(inside(dayBefore(9)))],
    ['Which category do I spend the most on?', most('category')],
    ['What is my biggest spend?', biggest ? `${biggest.item}, ₹${Number(biggest.amount).toLocaleString('en-IN')}` : 'nothing'],
    ['Did I spend more on tea or coffee?', `tea ${total(is('tea'))}, coffee ${total(is('coffee'))}`],
    ['How much did I spend on fruits?', `${total(is('banana', 'apple', 'orange'))} (banana, apple, orange)`],
    ['How many litres of milk did I buy?', `${litres} litres`],
    ['How much on biryani?', total(is('veg biryani', 'chicken biryani'))],
    ['How much did I spend on shoes?', 'nothing, it is not in the list'],
  ]
}
